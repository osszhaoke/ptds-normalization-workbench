#!/bin/bash
# Dedicated ephemeral GitHub macOS runner. Keep every change under RUNNER_TEMP.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == macOS && "$(uname -m)" == arm64 ]]
zip=$1
root=$(mktemp -d "$RUNNER_TEMP/ptds-macos.XXXXXX")
logs=$(mktemp -d "$RUNNER_TEMP/ptds-evidence.XXXXXX")
uid=$(id -u)
gid=$(id -g)
mkdir -p "$root"/{bin,usr/bin,usr/lib,dev,tmp,home/test}
for sysfile in /bin/bash /usr/bin/dirname /usr/lib/dyld; do
    cat "$sysfile" > "$root$sysfile"
    chmod 755 "$root$sysfile"
done
for dev in null random urandom zero; do
    read -r major minor <<< "$(python3 -c 'import os,sys; d=os.stat("/dev/"+sys.argv[1]).st_rdev; print(os.major(d),os.minor(d))' "$dev")"
    sudo -n /sbin/mknod "$root/dev/$dev" c "$major" "$minor"
    sudo -n chmod "$(stat -f %Lp "/dev/$dev")" "$root/dev/$dev"
done
in_root() {
    sudo -n /usr/bin/env -i HOME=/home/test TMPDIR=/tmp PATH=/usr/bin:/bin \
        LANG=en_US.UTF-8 /usr/sbin/chroot -u "$uid" -g "$gid" -G "$gid" "$root" "$@"
}
# On systems where dyld cannot use the kernel shared region inside a chroot,
# supply the OS dyld cache. Never copy host developer tools or language runtimes.
if ! in_root /bin/bash -c 'exit 0'; then
    cache=$(find /System/Volumes/Preboot/Cryptexes/OS/System/Library/dyld /System/Library/dyld \
                 -name 'dyld_shared_cache_arm64e' -print 2>/dev/null | head -1 || true)
    [[ -n "$cache" ]] || { echo 'No macOS arm64e shared cache'; exit 1; }
    for dir in /System/Library/dyld /System/Volumes/Preboot/Cryptexes/OS/System/Library/dyld; do
        mkdir -p "$root$dir"
    done
    for source in "$cache" "$cache".[0-9]*; do
        [[ -f "$source" ]] || continue
        target="$root/System/Library/dyld/${source##*/}"
        cat "$source" > "$target"
        ln "$target" "$root/System/Volumes/Preboot/Cryptexes/OS/System/Library/dyld/${source##*/}"
    done
fi
# Prove these executables are physically absent before the candidate is introduced.
test -z "$(find "$root" \( -iname 'python*' -o -iname 'libpython*' -o -name node \) -print)"
in_root /bin/bash -c '! command -v python && ! command -v python3 && ! command -v node && [[ ! -e /opt/homebrew && ! -e /usr/local/bin ]]'
echo 'PASS: fresh macOS root, zero preinstalled Python/Node files'
# Apple signature validation runs outside the chroot. Give that daemon a path
# to the identical inode; the guest receives no path to host developer tools.
outer=$(mktemp -d "$RUNNER_TEMP/ptds-amfi.XXXXXX")
destination="$outer/下载 测试"
mkdir -p "$root$destination"
ditto -x -k "$zip" "$root$destination"
ln -s "$root$destination" "$destination"
app="$destination/PTDS-Workbench-Mac-arm64-sJIA-1.0.3"
/usr/bin/codesign --verify --strict --verbose=2 "$root$app/runtime/node/bin/node"
# Supply stock OS metadata used by the system frameworks.
mkdir -p "$root/System/Library/CoreServices" "$root/System/Library/Keychains"
cp /System/Library/CoreServices/SystemVersion.plist "$root/System/Library/CoreServices/"
cp /System/Library/Keychains/SystemRootCertificates.keychain "$root/System/Library/Keychains/"
in_root "$app/runtime/python/bin/python3.13" -I -c 'import sys, sqlite3, ssl; print(sys.executable,sys.version,sqlite3.sqlite_version,ssl.OPENSSL_VERSION)'
if ! in_root "$app/runtime/node/bin/node" -p 'process.execPath+" "+process.version'; then
    /usr/bin/log show --last 1m --info --style compact --predicate '((process == "amfid" OR process == "kernel" OR process == "syspolicyd" OR process == "taskgated-helper") AND (eventMessage CONTAINS[c] "node" OR eventMessage CONTAINS[c] "signature" OR eventMessage CONTAINS[c] "validat"))' | tail -45 || true
    exit 1
fi
in_root /bin/bash -c 'cd "$1"; exec ./bin/ptds normalize < examples/reviewed-ferritin.json' _ "$app" > "$logs/cli.json"
in_root "$app/启动测试台.command" --port 0 > "$logs/service.log" 2>&1 &
launcher=$!
cleanup() {
    # chroot has already dropped to the runner UID. Terminate only this test's server.
    if [[ -f "$logs/port" ]]; then
        local pid
        pid=$(lsof -nP -t -iTCP:"$(cat "$logs/port")" -sTCP:LISTEN || true)
        [[ -z "$pid" ]] || kill "$pid" 2>/dev/null || true
    fi
    wait "$launcher" 2>/dev/null || true
}
for i in {1..40}; do
    if grep -Eq '^http://127\.0\.0\.1:[0-9]+/ptds/normalization$' "$logs/service.log"; then break; fi
    if ! kill -0 "$launcher" 2>/dev/null; then cat "$logs/service.log"; exit 1; fi
    sleep 1
done
url=$(grep -E '^http://127\.0\.0\.1:[0-9]+/ptds/normalization$' "$logs/service.log" | head -1)
base=${url%/ptds/normalization}
echo "${base##*:}" > "$logs/port"
trap cleanup EXIT
python3 portable/qa/api_cases.py "$base" "$root$app"
python3 - "$base" "$root$app" "$logs/cli.json" <<'PY'
import json,sys,urllib.request
from pathlib import Path
u,p,cli=sys.argv[1:]
req=urllib.request.Request(u+'/api/ptds/v1/report-preview',data=(Path(p)/'examples/reviewed-ferritin.json').read_bytes(),headers={'Content-Type':'application/json'})
with urllib.request.urlopen(req) as r: assert json.load(r)==json.loads(Path(cli).read_bytes())
print('PASS: complete browser API payload equals native CLI')
PY
shasum -a 256 "$zip"
