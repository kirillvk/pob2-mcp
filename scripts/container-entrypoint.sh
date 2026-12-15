#!/bin/sh
set -eu

# A PVC hides the image's /data directory, so initialize it after mounting.
export POB_DIRECTORY="${POB_DIRECTORY:-/data/builds}"
export POB_GUIDES_DIRECTORY="${POB_GUIDES_DIRECTORY:-/data/guides}"
export XDG_STATE_HOME="${XDG_STATE_HOME:-/data/state}"
mkdir -p "$POB_DIRECTORY" "$POB_GUIDES_DIRECTORY" "$XDG_STATE_HOME"

exec "$@"