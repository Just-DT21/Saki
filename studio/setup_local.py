"""Windows setup and resumable, integrity-checked downloads. Standard library only."""

from __future__ import annotations

import ctypes
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE_ROOT = Path(os.environ.get("SAKI_CACHE", ROOT)).resolve()
ENGINE = CACHE_ROOT / ".engine"
MODEL = CACHE_ROOT / "models" / "WAI-v15"
MANIFEST = json.loads((HERE / "model.json").read_text(encoding="utf-8"))
LOCK = HERE / "windows.lock.txt"
WHEEL_SIZE = 2584508946
GIB = 1024**3


def checksum(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url, path, size, digest, progress, attempts=6):
    """Only publish verified bytes. A server ignoring Range gets a fresh write."""
    path.parent.mkdir(exist_ok=True, parents=True)
    part = path.with_name(path.name + ".part")
    if path.is_file() and path.stat().st_size == size and checksum(path) == digest:
        progress(size, "Verified")
        return
    for attempt in range(attempts):
        try:
            start = part.stat().st_size if part.exists() else 0
            if start > size:
                part.unlink()
                start = 0
            if start < size:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "Saki/1.0", "Accept-Encoding": "identity"}
                )
                if start:
                    req.add_header("Range", f"bytes={start}-")
                with urllib.request.urlopen(req, timeout=90) as response:
                    if response.status == 200:
                        start = 0
                    elif response.status != 206 or not response.headers.get(
                        "Content-Range", ""
                    ).startswith(f"bytes {start}-"):
                        raise OSError("Download server returned an unexpected byte range")
                    with part.open("ab" if start else "wb") as f:
                        while True:
                            block = response.read(1024 * 1024)
                            if not block:
                                break
                            if f.tell() + len(block) > size:
                                raise OSError("Unexpected download size")
                            f.write(block)
                            progress(f.tell(), "Downloading")
            if part.stat().st_size != size:
                raise OSError("Transfer interrupted")
            progress(size, "Verifying")
            if checksum(part) != digest:
                part.unlink()
                raise OSError("Checksum mismatch. Download will restart")
            part.replace(path)
            return
        except (OSError, http.client.HTTPException, TimeoutError) as exc:
            if getattr(exc, "code", 0) == 416 and part.exists():
                part.unlink()
            if getattr(exc, "errno", 0) in (13, 28) or attempt + 1 >= attempts:
                raise RuntimeError(
                    f"{path.name} could not be saved ({exc}). Check free space, internet and write access, then restart."
                ) from exc
            delay = min(2 ** (attempt + 1), 20)
            progress(part.stat().st_size if part.exists() else 0, f"Retry in {delay}s")
            time.sleep(delay)


def ensure_model(report, full_check=False, dest=MODEL, manifest=MANIFEST):
    # Tags allow a fast offline launch if the verified files are unchanged.
    dest.mkdir(parents=True, exist_ok=True)
    marker = dest / ".verified.json"
    try:
        tags = json.loads(marker.read_text(encoding="utf-8"))
        if not isinstance(tags, dict):
            tags = {}
    except (ValueError, OSError):
        tags = {}
    files = manifest["files"]
    total = sum(x["size"] for x in files)
    done = 0
    base = "https://huggingface.co/{repo}/resolve/{revision}/".format(**manifest)
    for x in files:
        name, size, digest = x["path"], x["size"], x["sha256"]
        path = dest / name
        if not path.resolve().is_relative_to(dest.resolve()):
            raise RuntimeError("Model file outside the model folder")
        tag = tags.get(name)
        current = (
            path.is_file()
            and path.stat().st_size == size
            and tag == [digest, path.stat().st_mtime_ns]
        )
        if full_check or not current:

            def update(n, action):
                report(done + n, total, f"{action} / {name.split('/')[0]}")

            if not path.is_file():
                part = path.with_name(path.name + ".part")
                copied = part.stat().st_size if part.exists() else 0
                if shutil.disk_usage(dest).free < size - copied + 256 * 1024**2:
                    raise RuntimeError(
                        "Not enough free space for the model. Clear space on the app drive and retry."
                    )
            update(0, "Checking")
            fetch(base + name, path, size, digest, update)
            tags[name] = [digest, path.stat().st_mtime_ns]
            tmp = marker.with_suffix(".tmp")
            tmp.write_text(json.dumps(tags), encoding="utf-8")
            tmp.replace(marker)
        done += size
    report(total, total, "Model verified")


def preflight():
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or sys.maxsize <= 2**32:
        raise RuntimeError(
            "For picture and video modes, use START.cmd with 64-bit Windows 10 or 11 and an NVIDIA GPU."
        )
    if Path(sys.prefix).resolve() != (ENGINE / "env").resolve():
        raise RuntimeError("Please open START.cmd so the private Python environment is used.")
    try:
        cuda = ctypes.WinDLL("nvcuda.dll")
        count = ctypes.c_int()
        if cuda.cuInit(0) or cuda.cuDeviceGetCount(ctypes.byref(count)) or count.value < 1:
            raise OSError("No CUDA device")
    except OSError as exc:
        raise RuntimeError(
            "NVIDIA CUDA device unavailable. Enable the dedicated GPU, install the current NVIDIA driver and restart Windows."
        ) from exc
    try:
        for dll in ("vcruntime140.dll", "msvcp140.dll", "vcruntime140_1.dll"):
            ctypes.WinDLL(dll)
    except OSError as exc:
        raise RuntimeError(
            "Install Microsoft Visual C++ Redistributable x64, then retry. https://aka.ms/vs/17/release/vc_redist.x64.exe"
        ) from exc
    print("      NVIDIA GPU detected.")
    if len(str(ROOT)) > 65:
        print("      Long path. If setup fails, extract to a short path such as D:\\AI\\Saki.")


def install(force=False, notify=None):
    stamp = ENGINE / "installed.txt"
    version = checksum(LOCK)
    if not force and stamp.is_file() and stamp.read_text().strip() == version:
        return
    if shutil.disk_usage(ROOT).free < 11 * GIB and not stamp.exists():
        raise RuntimeError("Insufficient space for setup. Use a local drive with 20 GB free.")
    print("Installing PyTorch + CUDA and the local image tools.")
    lock = LOCK.read_text(encoding="utf-8")
    entry = re.search(
        r"torch @ (https://download\.pytorch\.org/[^#\s]+)#sha256=([a-f0-9]{64})", lock
    )
    url, digest = entry.groups()
    wheel = ENGINE / url.rsplit("/", 1)[1].replace("%2B", "+")
    last = -1

    def show(n, action):
        nonlocal last
        if notify:
            notify(action + " PyTorch", int(100 * n / WHEEL_SIZE))
        pct = n * 100 // WHEEL_SIZE
        if pct != last or action != "Downloading":
            print(
                f"\r      {action} PyTorch  {pct:3d}%  {n / 1e9:.2f} / {WHEEL_SIZE / 1e9:.2f} GB      ",
                end="",
                flush=True,
            )
            last = pct

    fetch(url, wheel, WHEEL_SIZE, digest, show)
    print("\n      Installing packages in .engine. This can take several minutes.")
    if notify:
        notify("Installing media packages", 99)
    local = ENGINE / "install.txt"
    local.write_text(lock.replace(url, wheel.as_uri()), encoding="utf-8")
    uv = ENGINE / "uv.exe"
    extra = ["--reinstall"] if force else []
    subprocess.run(
        [
            str(uv),
            "--no-config",
            "pip",
            "sync",
            *extra,
            "--only-binary",
            ":all:",
            "--require-hashes",
            "--python",
            sys.executable,
            str(local),
        ],
        check=True,
        cwd=ROOT,
    )
    stamp.write_text(version, encoding="ascii")
    local.unlink(missing_ok=True)
    wheel.unlink(missing_ok=True)


@contextmanager
def single_instance():
    import msvcrt

    lock = (ENGINE / "session.lock").open("a+b")
    try:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError(
                "Saki or the shared image studio is already running. Use the tab or URL shown in the first window."
            ) from exc
        yield
    finally:
        lock.close()
