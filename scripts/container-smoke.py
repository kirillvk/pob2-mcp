"""Exercise the container over MCP stdio and verify a shared volume survives restart."""
import contextlib
import json
from pathlib import Path
from queue import Queue
import subprocess
from threading import Thread
from time import monotonic
import uuid
import xml.etree.ElementTree as ET

IMAGE = "pob2-mcp:smoke"
VOLUME = f"pob2-smoke-{uuid.uuid4().hex}"
FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/builds/grenadator.xml"
RUN = ["docker", "run", "--rm", "--network=none", "-v", f"{VOLUME}:/data"]


@contextlib.contextmanager
def session():
    container = f"{VOLUME}-{uuid.uuid4().hex}"
    with subprocess.Popen(
        [*RUN, "--name", container, "-i", IMAGE],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as child:
        stdin, stdout = child.stdin, child.stdout
        assert stdin is not None and stdout is not None
        replies: Queue[str | None] = Queue()

        def read_stdout():
            try:
                for line in stdout:
                    replies.put(line)
            finally:
                replies.put(None)

        Thread(target=read_stdout, daemon=True).start()

        def send(message):
            stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            stdin.flush()

        request_id = 0

        def call(method, params):
            nonlocal request_id
            request_id += 1
            send({"id": request_id, "method": method, "params": params})
            deadline = monotonic() + 120
            while (line := replies.get(timeout=max(0, deadline - monotonic()))) is not None:
                reply = json.loads(line)
                if reply.get("id") == request_id:
                    assert "error" not in reply, reply
                    result = reply["result"]
                    assert not result.get("isError"), result
                    return result
            raise RuntimeError(f"MCP connection closed during {method}")

        try:
            call("initialize", {
                "protocolVersion": "2024-11-05", "capabilities": {},
                "clientInfo": {"name": "container-smoke", "version": "1.0.0"},
            })
            send({"method": "notifications/initialized"})
            yield call
        finally:
            stdin.close()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                subprocess.run(["docker", "rm", "-f", container], check=False, timeout=10)
                child.kill()
                raise
        assert child.returncode == 0, child.returncode


def tool(call, name, **arguments):
    result = call("tools/call", {"name": name, "arguments": arguments})
    return "\n".join(c["text"] for c in result["content"] if c["type"] == "text")


def main():
    subprocess.run(["docker", "volume", "create", VOLUME], check=True)
    try:
        subprocess.run([
            *RUN, "-v", f"{FIXTURE}:/fixture.xml:ro", IMAGE,
            "cp", "/fixture.xml", "/data/builds/original.xml",
        ], check=True)
        with session() as call:
            names = {t["name"] for t in call("tools/list", {})["tools"]}
            assert {"lua_load_build", "set_character_level", "lua_save_build"} <= names
            assert "find_upgrades" not in names
            before = tool(call, "lua_load_build", build_name="original.xml")
            assert "Life: 2,977" in before or "Life: 2977" in before, before
            original = ET.parse(FIXTURE).getroot().find("Build")
            assert original is not None
            original_level = original.attrib["level"]
            level = 80 if original_level != "80" else 81
            tool(call, "set_character_level", level=level)
            tool(call, "lua_save_build", build_name="edited.xml")
        with session() as call:
            after = tool(call, "lua_load_build", build_name="edited.xml")
            assert "Life:" in after and after != before, after
        saved = subprocess.check_output([*RUN, IMAGE, "cat", "/data/builds/edited.xml"])
        build = ET.fromstring(saved).find("Build")
        assert build is not None and build.attrib["level"] == str(level)
        print(f"Verified engine stats and persisted character level {level} across container restarts")
    finally:
        subprocess.run(["docker", "volume", "rm", VOLUME], check=True)


if __name__ == "__main__":
    main()
