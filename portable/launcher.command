#!/bin/bash
set -eu
cd -P -- "$(/usr/bin/dirname "$0")"
ROOT=$PWD
PYTHON="$ROOT/runtime/python/bin/python3.13"
NODE="$ROOT/runtime/node/bin/node"
if [[ ! -x "$PYTHON" || ! -x "$NODE" || ! -x "$ROOT/bin/ptds" ]]; then
    echo '测试包缺少可执行文件。请重新下载完整 ZIP 并解压到本地文件夹。' >&2
    exit 1
fi
# Keep the application independent of user Python, virtualenvs and Node preload hooks.
unset PYTHONHOME PYTHONPATH PYTHONEXECUTABLE __PYVENV_LAUNCHER__ NODE_OPTIONS NODE_PATH
export PTDS_PREVIEW_CLI="$ROOT/bin/ptds" PTDS_H5="$ROOT/h5"
export PTDS_R2="${PTDS_R2:-$ROOT/optional/r2}"
export PTDS_R03="${PTDS_R03:-$ROOT/optional/r03/resources.json}"
if [[ $# -eq 0 ]]; then set -- --open; fi
exec "$PYTHON" -E -s -B -u "$ROOT/server.py" --port 0 \
    --db "$HOME/Library/Application Support/PTDS-Workbench-Test-sJIA-1.0.2/research.sqlite" "$@"
