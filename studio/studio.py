"""Windows companion to WAI Local Studio. Binds only to a loopback port."""

import base64
import gc
import io
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import resources as res
from PIL import Image, ImageOps
from resources import CACHE, HERE, HOME, OUTPUT
from timeline import render

ID = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}")
WAI_NAME = re.compile(r"(?:saki|wai)-[0-9]{8}-[0-9]{6}-[0-9a-f]{8}\.png")
SOURCES = HOME / "outputs"
MAX = 15 * 1024**2


class Paused(Exception):
    pass


def read_image(raw):
    if len(raw) > MAX:
        raise ValueError("Use a file under 15 MB.")
    with Image.open(io.BytesIO(raw)) as im:
        if (
            im.format not in ("JPEG", "PNG", "WEBP")
            or im.width * im.height > 16000000
            or min(im.size) < 64
        ):
            raise ValueError("Choose a PNG, JPG or WebP between 64 pixels and 16 megapixels.")
        im = ImageOps.exif_transpose(im)
        return im.convert("RGBA")


def image_path(name):
    if not isinstance(name, str) or not WAI_NAME.fullmatch(name):
        raise ValueError("Please select a Saki image.")
    path = SOURCES / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX:
        raise ValueError("Cannot open the selected Saki image.")
    return path


def job_dir(name):
    if not isinstance(name, str) or not ID.fullmatch(name):
        raise ValueError("Invalid project.")
    path = OUTPUT / name
    if not path.is_dir() or path.resolve().parent != OUTPUT.resolve():
        raise ValueError("Missing project.")
    return path


def parameters(opts):
    if not isinstance(opts, dict):
        raise ValueError("Choose a mode.")
    if opts.get("kind") == "mesh":
        r = opts.get("resolution")
        if type(r) != int or r not in (80, 128, 192):
            raise ValueError("Invalid mesh resolution.")
        return dict(kind="mesh", resolution=r, cutout=bool(opts.get("cutout", True)))
    if opts.get("kind") != "video":
        raise ValueError("Invalid mode.")
    n, size, desc, seed, style = (opts.get(k) for k in ["seconds", "size", "text", "seed", "style"])
    if (
        type(n) != int
        or n not in (3, 15, 30, 60)
        or type(size) != int
        or size not in (320, 448, 512)
    ):
        raise ValueError("Choose an available size and length.")
    if style not in ("continue", "shots"):
        raise ValueError("Choose an available sequence.")
    if not isinstance(desc, str) or not desc.strip() or len(desc) > 450:
        raise ValueError("Describe the motion in up to 450 characters.")
    if seed is None:
        seed = secrets.randbits(32)
    if type(seed) != int or not 0 <= seed < 2**32:
        raise ValueError("Use a whole seed between 0 and 4294967295, or leave blank.")
    return dict(kind="video", seconds=n, size=size, text=desc.strip(), seed=seed, style=style)


def save_meta(path, data):
    tmp = path / "settings.tmp"
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf8")
    tmp.replace(path / "settings.json")


def history():
    items = []
    for path in sorted(OUTPUT.iterdir(), reverse=True):
        if not ID.fullmatch(path.name) or path.is_symlink():
            continue
        try:
            rec = json.loads((path / "settings.json").read_text(encoding="utf8"))
            opt = parameters(rec["options"])
            ext = "glb" if opt["kind"] == "mesh" else "mp4"
            complete = (path / ("result." + ext)).is_file() and (
                ext != "glb" or (path / "result.orbit").is_file()
            )
            count = len(list((path / "parts").glob("e??.png")))
            items.append(
                dict(
                    id=path.name,
                    ext=ext,
                    done=complete,
                    detail=rec.get("detail") or "",
                    shots=count,
                    options=opt,
                )
            )
        except (OSError, TypeError, ValueError, KeyError):
            continue
        if len(items) >= 20:
            break
    return items


class Studio:
    def __init__(self):
        OUTPUT.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.data = dict(
            busy=False, label="Ready", percent=0, error="", job="", stage="idle", elapsed=0
        )
        self.started = time.monotonic()
        self.refresh()

    def refresh(self):
        with self.lock:
            self.data.update(
                jobs=history(),
                wai=[
                    p.name
                    for p in sorted(
                        list(SOURCES.glob("saki-*.png")) + list(SOURCES.glob("wai-*.png")),
                        reverse=True,
                    )
                    if WAI_NAME.fullmatch(p.name) and not p.is_symlink()
                ][:18],
                installed={k: res.ready(k) for k in ("video", "mesh")},
            )

    def snapshot(self):
        with self.lock:
            d = dict(self.data)
            if d["busy"]:
                d["elapsed"] = int(time.monotonic() - self.started)
            return d

    def report(self, label, percent, stage="render"):
        if self.stop.is_set():
            raise Paused()
        with self.lock:
            if self.data["label"] != label and (
                stage != "download" or self.data["percent"] != percent
            ):
                print(f"   {int(percent):3}%   {label}", flush=True)
            self.data.update(label=label, percent=int(percent), stage=stage)

    def action(self, action, d):
        if not isinstance(d, dict):
            raise ValueError("Unexpected request.")
        with self.lock:
            if action == "/pause":
                if self.data["busy"]:
                    self.stop.set()
                    self.data.update(label="Stopping at the next safe point")
            elif action == "/folder":
                path = job_dir(d["id"]) if d.get("id") else OUTPUT
                if os.name == "nt":
                    os.startfile(str(path))
            elif action == "/refresh":
                self.refresh()
            elif action in ("/start", "/resume"):
                if self.data["busy"]:
                    raise ValueError("One render is already in progress.")
                if action == "/start":
                    opts = parameters(d.get("options"))
                    if d.get("previous"):
                        source = job_dir(d["previous"]) / "source.png"
                        if source.is_symlink():
                            raise ValueError("Invalid source file.")
                        with Image.open(source) as im:
                            image = im.convert("RGBA")
                    elif d.get("wai"):
                        image = read_image(image_path(d["wai"]).read_bytes())
                    else:
                        src = d.get("image")
                        if not isinstance(src, str):
                            raise ValueError("Pick an image.")
                        image = read_image(base64.b64decode(src, validate=True))
                    path = OUTPUT / (
                        datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4)
                    )
                    path.mkdir()
                    image.save(path / "source.png")
                    save_meta(path, dict(options=opts))
                else:
                    path = job_dir(d.get("id"))
                    opts = parameters(
                        json.loads((path / "settings.json").read_text(encoding="utf8"))["options"]
                    )
                    if (path / "result.mp4").exists() or (
                        (path / "result.glb").exists() and (path / "result.orbit").exists()
                    ):
                        raise ValueError("This render is complete.")
                self.stop.clear()
                self.started = time.monotonic()
                self.data.update(
                    busy=True,
                    job=path.name,
                    stage="download",
                    label="Checking local files",
                    percent=0,
                    error="",
                )
                self.refresh()
                threading.Thread(target=self.worker, args=(path, opts), daemon=True).start()
            else:
                raise ValueError("Unknown control.")
        return self.snapshot()

    def before_media(self, opts):
        pass

    def worker(self, path, opts):
        final = "Saved"
        err = ""
        try:
            self.before_media(opts)
            with Image.open(path / "source.png") as im:
                image = im.convert("RGBA")
            if opts["kind"] == "video":
                import torch

                if not torch.cuda.is_available() or torch.cuda.get_device_capability()[0] < 8:
                    raise RuntimeError(
                        "Video mode needs an NVIDIA Ampere or newer GPU with a working CUDA driver."
                    )
                torch.zeros(1, dtype=torch.bfloat16, device="cuda")
            res.load(opts["kind"], lambda msg, pct: self.report(msg, pct, "download"))
            if opts["kind"] == "video":
                from ltx_engine import Motion

                detail = render(
                    image,
                    opts,
                    path / "result.mp4",
                    path / "parts",
                    res.FFMPEG,
                    lambda report: Motion(CACHE, opts["text"], report),
                    self.report,
                )
            else:
                from shape import mesh

                detail = mesh(CACHE, image, opts, path / "result.glb", self.report)
            save_meta(
                path,
                dict(
                    options=opts,
                    detail=detail,
                    compute_seconds=round(time.monotonic() - self.started, 1),
                ),
            )
        except Paused:
            final = "Paused"
        except Exception as e:
            logging.exception("Render interrupted")
            final = "Stopped"
            err = str(e)[:470] or type(e).__name__
            if isinstance(e, MemoryError) or any(
                t in err.lower()
                for t in ["out of memory", "paging file", "allocat", "insufficient memory"]
            ):
                err = "Memory ran low. Close games and other GPU apps, leave the Windows page file system-managed, and start a new 320 px preview."
        finally:
            gc.collect()
            if "torch" in sys.modules and sys.modules["torch"].cuda.is_available():
                sys.modules["torch"].cuda.empty_cache()
            with self.lock:
                self.refresh()
                self.data.update(
                    busy=False,
                    label=final,
                    percent=100 if final == "Saved" else 0,
                    error=err,
                    stage="idle",
                    elapsed=int(time.monotonic() - self.started),
                )


TYPES = {
    "css": "text/css",
    "js": "text/javascript",
    "html": "text/html",
    "svg": "image/svg+xml",
    "png": "image/png",
    "mp4": "video/mp4",
    "glb": "model/gltf-binary",
    "orbit": "application/octet-stream",
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def good(self):
        return self.headers.get("Host") == self.server.address and self.headers.get(
            "Sec-Fetch-Site", "none"
        ) in ("none", "same-origin")

    def send(self, data, code=200, mime="application/json"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        headers = {}
        if mime == "video/mp4":
            headers["Accept-Ranges"] = "bytes"
            m = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m:
                start = int(m[1])
                end = min(len(data) - 1, int(m[2]) if m[2] else len(data) - 1)
                if start > end:
                    return self.send({}, 416)
                headers["Content-Range"] = f"bytes {start}-{end}/{len(data)}"
                data = data[start : end + 1]
                code = 206
        self.send_response(code)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Type", mime)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' blob: data:; media-src 'self'; object-src 'none'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        self.end_headers()
        try:
            self.wfile.write(data)
        except (OSError, ConnectionError):
            pass

    def do_GET(self):
        if not self.good():
            return self.send({}, 403)
        p = urlsplit(self.path).path
        if p == "/state":
            return self.send(self.server.app.snapshot())
        try:
            if p in ("/", "/media"):
                return self.send(
                    (HERE / ("index.html" if p == "/" else "media.html"))
                    .read_bytes()
                    .replace(b"__KEY__", self.server.key.encode()),
                    mime="text/html; charset=utf-8",
                )
            elif p in (
                "/ui.js",
                "/orbit.js",
                "/ui.css",
                "/mark.svg",
                "/app.js",
                "/saki.css",
                "/avatar.js",
                "/common.css",
            ):
                path = HERE / p[1:]
            elif p.startswith("/wai/"):
                path = image_path(p[5:])
            elif p.startswith("/item/"):
                _, _, jid, name = p.split("/")
                if name not in (
                    "result.mp4",
                    "result.orbit",
                    "result.glb",
                    "source.png",
                    "result.input.png",
                ):
                    return self.send({}, 404)
                path = job_dir(jid) / name
            else:
                return self.send({}, 404)
            if path.is_symlink() or not path.is_file():
                return self.send({}, 404)
            return self.send(path.read_bytes(), mime=TYPES[path.suffix[1:]])
        except (ValueError, OSError):
            return self.send({}, 404)

    def do_POST(self):
        if (
            not self.good()
            or self.headers.get("Origin") != "http://" + self.server.address
            or self.headers.get("X-Session") != self.server.key
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send({}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 21 * 1024**2:
                return self.send({"error": "Use a file under 15 MB."}, 413)
            return self.send(self.server.app.action(self.path, json.loads(self.rfile.read(length))))
        except Exception as exc:
            return self.send({"error": str(exc)[:300]}, 400)


def serve(app):
    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    http.app = app
    http.address = f"127.0.0.1:{http.server_port}"
    http.key = secrets.token_urlsafe(24)
    return http
