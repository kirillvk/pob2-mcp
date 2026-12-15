"""Compute the next stable version from Conventional Commits on main."""
import re
import subprocess

# This fork inherited the MCP package's 0.2.2 version at this commit. Do not
# count upstream commits predating it when bootstrapping our first release.
BASE_COMMIT = "1f576bc1c1d97c9023f1f1928c89ea6b892f3c4f"
BASE_VERSION = (0, 2, 2)
VERSION_TAG = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
HEADER = re.compile(r"^(\w+)(?:\([^()\n]+\))?(!)?: .+")
BREAKING = re.compile(r"^BREAKING(?: CHANGE|-CHANGE):\s+\S", re.MULTILINE)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def bump_for(message):
    header = HEADER.match(message)
    if BREAKING.search(message) or (header and header[2]):
        return 3
    if header and header[1] == "feat":
        return 2
    if header and header[1] in {"fix", "perf", "revert"}:
        return 1
    return 0


def next_version(base=BASE_COMMIT, initial=BASE_VERSION):
    version = initial
    # Only tags on the current branch's first-parent history are release markers.
    first_parent = set(git("rev-list", "--first-parent", "HEAD").splitlines())
    for tag in git("tag", "--merged", "HEAD", "--sort=-version:refname").splitlines():
        match = VERSION_TAG.fullmatch(tag)
        if not match or git("rev-parse", f"{tag}^{{commit}}") not in first_parent:
            continue
        if tuple(map(int, match.groups())) > version:
            version = tuple(map(int, match.groups()))
            base = tag
        break
    git("merge-base", "--is-ancestor", base, "HEAD")
    messages = git("log", "--format=%B%x00", f"{base}..HEAD").split("\0")
    bump = max((bump_for(message.strip()) for message in messages), default=0)
    major, minor, patch = version
    if bump == 3:
        return f"{major + 1}.0.0"
    if bump == 2:
        return f"{major}.{minor + 1}.0"
    if bump == 1:
        return f"{major}.{minor}.{patch + 1}"
    return ""


if __name__ == "__main__":
    print(next_version())
