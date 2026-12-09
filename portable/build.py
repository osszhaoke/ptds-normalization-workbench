"""Repackage the verified public 1.0.2 ZIP with pinned Darwin arm64 interpreters."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tarfile
import tempfile
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
NAME = "PTDS-Workbench-Mac-arm64-sJIA-1.0.3"
PREVIOUS = "PTDS-Workbench-Mac-arm64-sJIA-1.0.2"
PBS = "https://github.com/astral-sh/python-build-standalone/releases/download/20261208/"
CPYTHON = "cpython-3.13.18%2B20261208-aarch64-apple-darwin-"
INPUTS = {
    "workbench102.zip": (
        "https://github.com/osszhaoke/ptds-normalization-workbench/releases/download/v1.0.2/" + PREVIOUS + ".zip",
        "1298bf9b01dc07418137cfa28138d69d560f57f4ddc7bf10f559be7932a43a1c"),
    "python.tgz": (PBS + CPYTHON + "install_only_stripped.tar.gz",
                   "84822e190b61355cb221ae0f376a29e386f0017e908876914c6bc0a15886b45a"),
    "python-full.tar.zst": (PBS + CPYTHON + "pgo%2Blto-full.tar.zst",
                            "82a3e0477907b2c98f00e3e02c969e473632cacdcd67de16b68c3749167abc46"),
    "node.tgz": ("https://nodejs.org/dist/v24.23.0/node-v24.23.0-darwin-arm64.tar.gz",
                 "fceeebf57c1f4f18aa6aa92114e60e3a55fa8a31210fffac52a2886b24a957c6"),
}

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def check_inputs(inputs):
    inputs.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in INPUTS.items():
        path = inputs / name
        if not path.exists():
            with tempfile.NamedTemporaryFile(dir=inputs) as temp:
                with urllib.request.urlopen(url, timeout=180) as src:
                    shutil.copyfileobj(src, temp)
                temp.flush()
                if sha(Path(temp.name)) != digest:
                    raise ValueError("Download digest mismatch: " + name)
                os.link(temp.name, path)
        if sha(path) != digest:
            raise ValueError("Input digest mismatch: " + name)

def copy_member(stream, dest, executable=False):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as out:
        shutil.copyfileobj(stream, out)
    dest.chmod(0o755 if executable else 0o644)

def copy_base(path, root):
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            rel = PurePosixPath(member.filename).relative_to(PREVIOUS)
            if rel.is_absolute() or ".." in rel.parts or not stat.S_ISREG(member.external_attr >> 16):
                raise ValueError("Unexpected base entry: " + str(rel))
            with archive.open(member) as src:
                copy_member(src, root / rel, bool(member.external_attr >> 16 & 0o111))
    for name, expected in json.loads((root / "SHA256SUMS.json").read_bytes()).items():
        if sha(root / name) != expected:
            raise ValueError("Base manifest mismatch: " + name)

def needed_python(path):
    if path in ("bin/python3.13", "lib/libpython3.13.dylib"):
        return True
    prefix = "lib/python3.13/"
    if not path.startswith(prefix):
        return False
    parts = PurePosixPath(path[len(prefix):]).parts
    excluded = {"site-packages", "ensurepip", "idlelib", "tkinter", "turtledemo",
                "venv", "test", "tests", "__pycache__"}
    if any(p in excluded or p.startswith("config-3.13") for p in parts):
        return False
    if parts[-1].startswith(("_tkinter.", "_dbm.", "_xxtestfuzz.", "xxsubtype.")):
        return False
    return not path.endswith((".pyc", ".a"))

def add_runtimes(root, inputs, temp):
    with tarfile.open(inputs / "python.tgz", "r:gz") as archive:
        for m in archive:
            rel = PurePosixPath(m.name).relative_to("python")
            if not m.isfile() or not needed_python(str(rel)):
                continue
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError("Invalid interpreter member")
            with archive.extractfile(m) as src:
                copy_member(src, root / "runtime/python" / rel, bool(m.mode & 0o111))
    with tarfile.open(inputs / "node.tgz", "r:gz") as archive:
        for source, target in (("bin/node", "runtime/node/bin/node"), ("LICENSE", "licenses/node/LICENSE")):
            member = archive.getmember("node-v24.23.0-darwin-arm64/" + source)
            with archive.extractfile(member) as src:
                copy_member(src, root / target, source == "bin/node")
    # The exact full build carries notices for the compiled standard library extensions.
    subprocess.run(["tar", "-xf", str(inputs / "python-full.tar.zst"), "-C", str(temp),
                    "python/licenses", "python/PYTHON.json"], check=True)
    metadata = json.loads((temp / "python/PYTHON.json").read_bytes())
    if metadata["python_version"] != "3.13.18" or metadata["target_triple"] != "aarch64-apple-darwin":
        raise ValueError("Invalid Python build metadata")
    shutil.copytree(temp / "python/licenses", root / "licenses/python")
    required = [root / p for p in ("runtime/python/bin/python3.13", "runtime/python/lib/libpython3.13.dylib",
                                    "runtime/node/bin/node")]
    runtime_info = {
        "architecture": "aarch64-apple-darwin", "python": "3.13.18", "node": "24.23.0",
        "inputs": {k: {"url": u, "sha256": h} for k, (u, h) in INPUTS.items()},
        "binaries": {str(p.relative_to(root)): sha(p) for p in required},
        "contents": "App-local CPython interpreter and stdlib for the workbench; Node executable. No npm or pip installation."
    }
    (root / "RUNTIMES.json").write_text(json.dumps(runtime_info, indent=2) + "\n")

def replace_once(path, old, new):
    data = path.read_text()
    if data.count(old) != 1:
        raise ValueError("Unexpected baseline: " + str(path))
    path.write_text(data.replace(old, new))

def package(inputs, out):
    check_inputs(inputs)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as d:
        temp = Path(d)
        root = temp / NAME
        copy_base(inputs / "workbench102.zip", root)
        add_runtimes(root, inputs, temp)
        shutil.copyfile(HERE / "launcher.command", root / "启动测试台.command")
        shutil.copyfile(HERE / "开始测试.txt", root / "开始测试.txt")
        replace_once(root / "server.py", "VERSION='1.0.2-sjia-research'", "VERSION='1.0.3-sjia-portable'")
        replace_once(root / "workbench/engines.py", "node=shutil.which('node') or '/opt/homebrew/bin/node'",
                     "node=ROOT/'runtime/node/bin/node'\n    if not node.is_file():\n        raise ValueError('测试包缺少 Node.js 运行时')")
        files = sorted(p for p in root.rglob("*") if p.is_file())
        sums = root / "SHA256SUMS.json"
        sums.write_text(json.dumps({str(p.relative_to(root)): sha(p) for p in files if p != sums},
                                   ensure_ascii=False, indent=2) + "\n")
        path = temp / (NAME + ".zip")
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for f in files:
                entry = zipfile.ZipInfo(str(f.relative_to(temp)), (2026, 12, 9, 0, 0, 0))
                entry.create_system = 3
                executable = bool(f.stat().st_mode & 0o111)
                entry.external_attr = (0o100755 if executable else 0o100644) << 16
                archive.writestr(entry, f.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
        dest = out / path.name
        if dest.exists():
            if sha(dest) != sha(path):
                raise ValueError("An existing output has a different digest")
        else:
            path.replace(dest)
        print(dest, dest.stat().st_size, sha(dest), flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    package(args.inputs.resolve(), args.out.resolve())
