FROM node:24-bookworm-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates gcc git libc6-dev make \
    && rm -rf /var/lib/apt/lists/*

# Match the LuaJIT and luautf8 versions in mise.toml. The distribution's
# LuaJIT cannot parse the compound assignments in PoB's Lua sources.
RUN git init -q /tmp/luajit \
    && git -C /tmp/luajit fetch -q --depth 1 https://github.com/LuaJIT/LuaJIT.git 2460b3ff93a1c955de3d62cfc825de7d68dc272e \
    && git -C /tmp/luajit checkout -q FETCH_HEAD \
    && make -C /tmp/luajit -j2 \
    && install -D /tmp/luajit/src/luajit /runtime/bin/luajit \
    && git init -q /tmp/luautf8 \
    && git -C /tmp/luautf8 fetch -q --depth 1 https://github.com/starwing/luautf8.git 1bb70d45208d4033dcc75efee968be70534dd3ab \
    && git -C /tmp/luautf8 checkout -q FETCH_HEAD \
    && mkdir -p /runtime/lib/lua/5.1 \
    && gcc -O2 -fPIC -shared -I/tmp/luajit/src /tmp/luautf8/lutf8lib.c -o /runtime/lib/lua/5.1/lua-utf8.so \
    && LUA_CPATH='/runtime/lib/lua/5.1/?.so;;' /runtime/bin/luajit -e 'assert(require("lua-utf8"))'

WORKDIR /opt/pob2-mcp
COPY package.json pnpm-lock.yaml ./
RUN corepack enable && pnpm install --frozen-lockfile
COPY tsconfig.json pob-pin.json ./
COPY scripts/fetch-pob.sh ./scripts/
RUN bash scripts/fetch-pob.sh && rm -rf vendor/PathOfBuilding-PoE2/.git
COPY src/ ./src/
RUN pnpm build && pnpm install --prod --frozen-lockfile

FROM node:24-bookworm-slim
WORKDIR /opt/pob2-mcp
COPY --from=build /runtime/ /usr/local/
COPY --from=build /opt/pob2-mcp/package.json /opt/pob2-mcp/pob-pin.json ./
COPY --from=build /opt/pob2-mcp/node_modules/ ./node_modules/
COPY --from=build /opt/pob2-mcp/build/ ./build/
COPY --from=build /opt/pob2-mcp/vendor/ ./vendor/
COPY pob-api/ ./pob-api/
COPY data/ ./data/
COPY --chmod=755 scripts/container-entrypoint.sh /usr/local/bin/pob2-entrypoint
ENV NODE_ENV=production \
    POB_DIRECTORY=/data/builds \
    POB_GUIDES_DIRECTORY=/data/guides \
    XDG_STATE_HOME=/data/state \
    POE_TRADE_DISABLED=true
RUN install -d -o node -g node /data
USER node
ENTRYPOINT ["/usr/local/bin/pob2-entrypoint"]
CMD ["node", "/opt/pob2-mcp/build/index.js"]
