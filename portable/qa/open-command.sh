#!/bin/bash
# Exercise the Launch Services file association used when Finder opens a .command.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == macOS ]]
directory=$(mktemp -d "$RUNNER_TEMP/ptds-finder.XXXXXX")
ditto -x -k "$1" "$directory"
app="$directory/PTDS-Workbench-Mac-arm64-sJIA-1.0.3"
py="$app/runtime/python/bin/python3.13"
test ! -e "$HOME/Library/Application Support/PTDS-Workbench-Test-sJIA-1.0.2/research.sqlite"
pid=''
cleanup() { if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null || true; fi; }
trap cleanup EXIT
/usr/bin/open "$app/启动测试台.command"
for i in {1..45}; do
    pid=$(/usr/sbin/lsof -t "$py" 2>/dev/null | head -1 || true)
    if [[ -n "$pid" ]]; then
        port=$(/usr/sbin/lsof -nP -a -p "$pid" -iTCP -sTCP:LISTEN -Fn | sed -n 's/^n127\.0\.0\.1://p' || true)
        if [[ "$port" =~ ^[0-9]+$ ]]; then
            curl --silent --show-error --fail "http://127.0.0.1:$port/ptds/normalization" > "$directory/served.html"
            grep -q 'PTDS' "$directory/served.html"
            python3 portable/qa/api_cases.py "http://127.0.0.1:$port" "$app"
            echo 'PASS: Finder-equivalent open of the shipped .command, listening bundled Python and three H5 cases'
            exit 0
        fi
    fi
    sleep 1
done
echo 'The macOS desktop did not launch the packaged server through Launch Services' >&2
exit 1
