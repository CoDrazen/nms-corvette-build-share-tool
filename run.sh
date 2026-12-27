#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$script_dir"

if [ ! -x "$script_dir/libNOM/Linux/libNOM.io.cli.linux-x64" ]; then
    printf '%s\n' 'Linux converter missing or not executable. See the Git clone setup in README.md.' >&2
    exit 1
fi
for lib in libicudata.so.70 libicui18n.so.70 libicuuc.so.70; do
    if [ ! -f "$script_dir/libNOM/Linux/icu/$lib" ]; then
        printf '%s\n' "Linux ICU dependency missing: $lib. See the Git clone setup in README.md." >&2
        exit 1
    fi
done

if [ -x "$script_dir/python/Linux/bin/python3" ]; then
    python="$script_dir/python/Linux/bin/python3"
elif [ -x "$script_dir/.venv/bin/python" ]; then
    python="$script_dir/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    python=python3
else
    printf '%s\n' 'Python 3 was not found. See the Git clone setup in README.md.' >&2
    exit 1
fi

if ! "$python" -c 'import tkinter' >/dev/null 2>&1; then
    printf '%s\n' 'Tkinter is unavailable in the selected Python. See the Git clone setup in README.md.' >&2
    exit 1
fi
exec "$python" -B "$script_dir/ship_viewer.py" "$@"
