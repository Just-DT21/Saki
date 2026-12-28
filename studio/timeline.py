"""Render contiguous, independently recoverable three-second video segments."""

import shutil
import subprocess

from PIL import Image, ImageOps

FPS = 24
SECONDS = 3
COUNT = FPS * SECONDS


def fit(image, edge):
    wide = image.width >= image.height
    short = max(160, 32 * round(edge * min(image.size) / max(image.size) / 32))
    size = (edge, short) if wide else (short, edge)
    rgba = image.convert("RGBA")
    rgb = Image.new("RGB", rgba.size, (128, 128, 128))
    rgb.paste(rgba, mask=rgba.getchannel("A"))
    return ImageOps.pad(rgb, size, method=Image.Resampling.LANCZOS, color=(59, 61, 63))


def checked(cmd, **kw):
    result = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **kw)
    if result.returncode:
        raise RuntimeError("FFmpeg failed. " + result.stderr.decode("utf-8", "replace")[-380:])


def segment(ffmpeg, frames, dest):
    if len(frames) != COUNT:
        raise RuntimeError("Incorrect number of frames in this shot.")
    w, h = frames[0].size
    temp = dest.with_suffix(".new.mp4")
    checked(
        [
            str(ffmpeg),
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-s",
            f"{w}x{h}",
            "-pix_fmt",
            "rgb24",
            "-framerate",
            str(FPS),
            "-i",
            "pipe:0",
            "-an",
            "-threads",
            "3",
            "-c:v",
            "libx264",
            "-bf",
            "0",
            "-crf",
            "15",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(temp),
        ],
        input=b"".join(im.convert("RGB").tobytes() for im in frames),
    )
    temp.replace(dest)


def combine(ffmpeg, folder, parts, out):
    listing = folder / "join.txt"
    listing.write_text("".join(f"file 's{i:02}.mp4'\n" for i in range(parts)), encoding="ascii")
    temp = out.with_suffix(".building.mp4")
    checked(
        [
            str(ffmpeg),
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "1",
            "-i",
            str(listing),
            "-c:v",
            "copy",
            "-an",
            "-movflags",
            "+faststart",
            str(temp),
        ]
    )
    temp.replace(out)


def render(image, settings, out, work, ffmpeg, engine_factory, report, keep=False):
    first = fit(image, settings["size"])
    seed = settings["seed"]
    total = settings["seconds"] // SECONDS
    work.mkdir(parents=True, exist_ok=True)
    last = first
    impl = None
    for i in range(total):
        target = work / f"s{i:02}.mp4"
        tail = work / f"e{i:02}.png"
        title = f"Shot {i + 1}/{total}"
        if target.exists() and tail.exists() and target.stat().st_size > 0:
            with Image.open(tail) as f:
                last = f.convert("RGB")
            report(title + " · restored", int(i / total * 100))
            continue

        def step(text, n=0):
            report(f"{title} · {text}", int(99 * (i + n / 10) / total))

        if impl is None:
            impl = engine_factory(step)
        if settings["style"] == "shots":
            last = first
        step("Preparing image")
        batch = impl.generate(last, (seed + i) % 2**32, step, COUNT + 1)
        if len(batch) != COUNT + 1:
            raise RuntimeError("The video model returned an incomplete shot.")
        step("Saving the shot", 9)
        # Keep the exact conditioning image as the first frame. The new final
        # frame becomes the next shot's opening frame and is never duplicated.
        segment(ffmpeg, [last] + batch[1:-1], target)
        last = batch[-1].convert("RGB")
        partial = tail.with_suffix(".tmp")
        last.save(partial, format="PNG")
        partial.replace(tail)
        del batch
    del impl
    report("Joining all shots · MP4", 99)
    combine(ffmpeg, work, total, out)
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    return (
        f"{first.width} × {first.height} · {total * COUNT} frames · {settings['seconds']}s · 24 fps"
    )
