"""Isolated add-on files. The base WAI installation stays intact."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
import setup_local

HOME = setup_local.ROOT

if setup_local.ROOT != HOME:
    raise RuntimeError("The WAI installation path is inconsistent.")
CACHE = setup_local.CACHE_ROOT / "models" / "motion-v1"
TOOLS = CACHE / "tools"
PACKAGES = CACHE / "mesh-packages"
OUTPUT = HOME / "outputs" / "motion"
MANIFEST = {
    k: json.loads((DATA / name).read_text())
    for k, name in [("video", "assets.json"), ("mesh", "mesh.json")]
}
FFMPEG = TOOLS / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v7.1.exe"
sys.path.extend([str(TOOLS), str(PACKAGES)])


def mesh_install(report):
    lock = DATA / "mesh.lock.txt"
    digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    marker = PACKAGES / "installed.txt"
    if (
        marker.exists()
        and marker.read_text() == digest
        and all((PACKAGES / n).exists() for n in ["onnxruntime", "scipy", "mcubes", "trimesh"])
    ):
        return
    report("Installing the local 3D tools", 1)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UV_", "PIP_"))}
    env.update(UV_HTTP_TIMEOUT="200", UV_HTTP_RETRIES="4", UV_CACHE_DIR=str(CACHE / "uv-cache"))
    subprocess.run(
        [
            str(setup_local.ENGINE / "uv.exe"),
            "--no-config",
            "pip",
            "install",
            "--python",
            sys.executable,
            "--target",
            str(PACKAGES),
            "--require-hashes",
            "--no-deps",
            "--only-binary",
            ":all:",
            "--default-index",
            "https://pypi.org/simple",
            "-r",
            str(lock),
        ],
        env=env,
        check=True,
        cwd=HOME,
    )
    marker.write_text(digest)


def load(kind, report):
    CACHE.mkdir(exist_ok=True, parents=True)
    if kind == "mesh":
        mesh_install(report)
    entries = MANIFEST[kind]
    required = sum(x["size"] for x in entries)
    needed = 0
    for x in entries:
        target = CACHE / x["file"]
        partial = target.with_name(target.name + ".part")
        if target.exists() and target.stat().st_size == x["size"]:
            continue
        needed += max(x["size"] - (partial.stat().st_size if partial.exists() else 0), 0)
    if shutil.disk_usage(CACHE).free < needed + 450 * 1024**2:
        raise ValueError(
            f"Free up at least {needed / 1e9 + 0.5:.1f} GB on the drive containing WAI."
        )
    done = 0
    for info in entries:
        size = info["size"]
        path = CACHE / info["file"]
        tag = CACHE / (path.name + ".verified")

        def current():
            return info["sha256"] + " " + str(path.stat().st_mtime_ns)

        if not (
            path.is_file()
            and path.stat().st_size == size
            and tag.is_file()
            and tag.read_text() == current()
        ):

            def progress(n, stage):
                report(
                    f"{stage} · {(done + n) / 1e9:.2f} / {required / 1e9:.2f} GB",
                    int((done + n) * 100 / required),
                )

            progress(0, "Checking files")
            setup_local.fetch(info["url"], path, size, info["sha256"], progress)
            tag.write_text(current())
        if path.suffix == ".whl":
            marker = TOOLS / (path.name + ".ready")
            expected = FFMPEG if "ffmpeg" in path.name else TOOLS / "sentencepiece" / "__init__.py"
            if not (expected.exists() and marker.exists() and marker.read_text() == current()):
                if setup_local.checksum(path) != info["sha256"]:
                    raise RuntimeError("Package integrity check failed.")
                TOOLS.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(path) as z:
                    for member in z.infolist():
                        if not (TOOLS / member.filename).resolve().is_relative_to(TOOLS.resolve()):
                            raise ValueError("Unexpected package path.")
                        z.extract(member, TOOLS)
                marker.write_text(current())
        done += size
    import importlib

    importlib.invalidate_caches()
    report("Files ready", 100)


def ready(kind):
    return all(
        (CACHE / x["file"]).is_file()
        and (CACHE / x["file"]).stat().st_size == x["size"]
        and (CACHE / (x["file"] + ".verified")).exists()
        for x in MANIFEST[kind]
    )
