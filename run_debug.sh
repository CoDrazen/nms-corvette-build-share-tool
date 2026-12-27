#!/bin/sh

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
export NMS_CORVETTE_DEBUG_PAIRING=1
export PYTHONUNBUFFERED=1
exec "$script_dir/run.sh" "$@"
