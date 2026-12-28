import base64
import binascii
import io
import json
import logging
import math
import re
import secrets
from datetime import datetime

import setup_local as setup

SIZES = {(512, 512), (640, 640), (768, 768), (576, 768), (768, 576), (640, 896), (896, 640)}
NAME = re.compile(r"(?:saki|wai)-\d{8}-\d{6}-[a-f0-9]{8}\.png")
LOG = logging.getLogger("saki")
OUTPUT = setup.ROOT / "outputs"


MAX_REFERENCE = 12 * 1024 * 1024
MAX_BODY = 4 * 1024 * 1024


def decode_reference(encoded, width, height):
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not isinstance(encoded, str) or len(encoded) > (MAX_REFERENCE * 4 // 3 + 4):
        raise ValueError("Reference image is too large.")
    try:
        raw = base64.b64decode(encoded, validate=True)
        if not raw or len(raw) > MAX_REFERENCE:
            raise ValueError("Reference image is empty or too large.")
        with Image.open(io.BytesIO(raw)) as image:
            if (
                image.format not in ("PNG", "JPEG", "WEBP")
                or image.width * image.height > 16_000_000
            ):
                raise ValueError("Choose a PNG, JPEG or WebP image under 16 megapixels.")
            image = ImageOps.exif_transpose(image).convert("RGB")
            return ImageOps.fit(image, (width, height), method=Image.Resampling.LANCZOS)
    except (binascii.Error, OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ValueError("Could not read the reference image.") from exc


def validate(o, *, incoming=False):
    if not isinstance(o, dict):
        raise ValueError("Invalid settings.")
    p, n = o.get("prompt"), o.get("negative", "")
    if not isinstance(p, str) or not p.strip() or not isinstance(n, str):
        raise ValueError("Enter a prompt.")
    if max(len(p), len(n)) > 800:
        raise ValueError("Keep each prompt under 800 characters.")
    w, h, steps, cfg, seed = (o.get(k) for k in ["width", "height", "steps", "cfg", "seed"])
    if type(w) != int or type(h) != int or (w, h) not in SIZES:
        raise ValueError("Choose one of the listed sizes.")
    if type(steps) != int or not 4 <= steps <= 40:
        raise ValueError("Choose 4 to 40 steps.")
    if type(cfg) not in (int, float) or not 1 <= cfg <= 10 or not math.isfinite(cfg):
        raise ValueError("Choose guidance from 1 to 10.")
    if seed is None:
        seed = secrets.randbits(32)
    if type(seed) != int or not 0 <= seed < 2**32:
        raise ValueError("Seed must be blank or a whole number from 0 to 4294967295.")
    options = dict(
        prompt=p.strip(),
        negative=n.strip(),
        width=w,
        height=h,
        steps=steps,
        cfg=float(cfg),
        seed=seed,
    )
    encoded = o.get("reference")
    reference_used = encoded is not None or (not incoming and o.get("reference_used") is True)
    if reference_used:
        strength = o.get("strength", 0.6)
        if (
            type(strength) not in (int, float)
            or not math.isfinite(strength)
            or not 0.25 <= strength <= 1
        ):
            raise ValueError("Choose reference change strength from 0.25 to 1.")
        options.update(reference_used=True, strength=float(strength))
        if incoming:
            if not encoded:
                raise ValueError("Select a reference image.")
            options["reference_image"] = decode_reference(encoded, w, h)
    return options


def recent(folder):
    items = []
    for path in sorted(
        list(folder.glob("saki-*.png")) + list(folder.glob("wai-*.png")), reverse=True
    ):
        if not NAME.fullmatch(path.name) or path.is_symlink():
            continue
        try:
            info = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
            items.append(
                dict(
                    name=path.name,
                    options=validate(info["options"]),
                    seconds=round(float(info["seconds"]), 1),
                )
            )
        except (KeyError, ValueError, OSError, TypeError, OverflowError):
            continue
        if len(items) >= 12:
            break
    return items


def store(folder, image, options, elapsed):
    name = datetime.now().strftime("saki-%Y%m%d-%H%M%S-") + secrets.token_hex(4) + ".png"
    out = folder / name
    tmp = out.with_suffix(".tmp")
    options = {k: v for k, v in options.items() if k != "reference_image"}
    meta = {
        "model": setup.MANIFEST["repo"],
        "revision": setup.MANIFEST["revision"],
        "options": options,
        "seconds": round(elapsed, 1),
    }
    try:
        image.save(tmp, format="PNG")
        out.with_suffix(".json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return {"name": name, "options": options, "seconds": meta["seconds"]}


def friendly(exc):
    msg = str(exc)
    if isinstance(exc, MemoryError) or any(
        x in msg.lower()
        for x in ["out of memory", "allocation", "paging file", "not enough memory"]
    ):
        return "Memory ran low. Close games and extra tabs, keep the Windows page file system-managed and try 512 × 512."
    if isinstance(exc, (ValueError, RuntimeError, OSError)) and msg:
        return msg[:450]
    return "Generation failed. See the console and saki.log for details."
