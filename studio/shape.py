"""Image to a colored, static TripoSR GLB. No CUDA extensions."""

import gc
import os

import numpy as np
from PIL import Image, ImageOps


def session(root, file):
    import onnxruntime as ort

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = max(1, min(6, (os.cpu_count() or 4) - 1))
    opt.inter_op_num_threads = 1
    opt.enable_cpu_mem_arena = False
    opt.log_severity_level = 3
    return ort.InferenceSession(
        str(root / file), sess_options=opt, providers=["CPUExecutionProvider"]
    )


def cutout(image, root, use_auto):
    orig = image.convert("RGBA")
    alpha = orig.getchannel("A")
    if use_auto and alpha.getextrema()[0] > 247:
        iso = session(root, "isnetis.onnx")
        size = iso.get_inputs()[0].shape[-1]
        small = ImageOps.contain(orig.convert("RGB"), (size, size), Image.Resampling.LANCZOS)
        x, y = (size - small.width) // 2, (size - small.height) // 2
        pixels = np.zeros((1, 3, size, size), np.float32)
        pixels[0, :, y : y + small.height, x : x + small.width] = (
            np.array(small, dtype=np.float32).transpose(2, 0, 1) / 255
        )
        pred = iso.run(None, {"img": pixels})[0][0, 0, y : y + small.height, x : x + small.width]
        alpha = Image.fromarray((np.clip(pred, 0, 1) * 255).astype("uint8")).resize(
            orig.size, Image.Resampling.BILINEAR
        )
        orig.putalpha(alpha)
        del iso
    bb = alpha.point(lambda v: 255 if v > 45 else 0).getbbox()
    if not bb:
        raise ValueError(
            "No subject detected. Use a transparent PNG cutout or switch Auto cutout off."
        )
    cut = ImageOps.contain(orig.crop(bb), (435, 435), Image.Resampling.LANCZOS)
    img = Image.new("RGB", (512, 512), (128, 128, 128))
    img.paste(cut, ((512 - cut.width) // 2, (512 - cut.height) // 2), cut.getchannel("A"))
    return img


def mesh(root, image, options, out, report):
    import mcubes
    import torch
    import trimesh
    from scipy.ndimage import generate_binary_structure, label

    torch.set_num_threads(min(4, os.cpu_count() or 2))
    report("Preparing a centered cutout", 3)
    prep = cutout(image, root, options["cutout"])
    prep.save(out.with_suffix(".input.png"))
    report("Inferring the 3D shape on CPU", 12)
    net = session(root, "triplane_q8.onnx")
    pix = np.asarray(prep, dtype=np.float32) / 255
    planes = torch.from_numpy(
        net.run(None, {net.get_inputs()[0].name: pix.transpose(2, 0, 1)[None].copy()})[0][0]
    )
    if tuple(planes.shape) != (3, 40, 64, 64):
        raise RuntimeError("The TripoSR encoder returned an unexpected shape.")
    del net
    gc.collect()
    decoder = session(root, "decoder.onnx")

    def evaluate(points):
        coords = torch.from_numpy(points.astype("float32", copy=False))
        grid = torch.stack([coords[:, [0, 1]], coords[:, [0, 2]], coords[:, [1, 2]]]).unsqueeze(1)
        feat = torch.nn.functional.grid_sample(
            planes, grid, mode="bilinear", padding_mode="zeros", align_corners=False
        )
        arr = feat.permute(2, 3, 0, 1).reshape(-1, 120).contiguous().numpy()
        return decoder.run(["density", "color"], {"features": arr})

    n = options["resolution"]
    flat = np.empty(n**3, "float32")
    for start in range(0, len(flat), 32768):
        ids = np.arange(start, min(start + 32768, len(flat)))
        pts = (
            np.stack(np.unravel_index(ids, (n, n, n)), axis=1).astype("float32") * (2 / (n - 1)) - 1
        )
        flat[start : start + len(ids)] = evaluate(pts)[0].ravel()
        report("Sampling the surface", 23 + int(54 * (start + len(ids)) / len(flat)))
    volume = flat.reshape(n, n, n)
    # The official TripoSR density threshold is 25. Retain the largest connected object.
    for axis in range(3):
        np.swapaxes(volume, axis, 0)[[0, -1], :, :] = 0
    groups, count = label(volume > 25, structure=generate_binary_structure(3, 2))
    if not count:
        raise ValueError(
            "No solid mesh. Try a centered, full-length image with a clean background."
        )
    if count > 1:
        counts = np.bincount(groups.ravel())
        keep = np.argmax(counts[1:]) + 1
        volume[(groups > 0) & (groups != keep)] = 0
    report("Extracting triangles", 80)
    verts, faces = mcubes.marching_cubes(volume, 25)
    if len(faces) < 4:
        raise ValueError("The shape was too small. Try a larger subject.")
    verts = (verts * (2 / (n - 1)) - 1).astype("float32")
    colors = []
    for start in range(0, len(verts), 32768):
        colors.append(evaluate(verts[start : start + 32768])[1])
        report("Coloring vertices", 84 + int(10 * start / len(verts)))
    # glTF vertex attributes store linear RGB. The preview shader displays sRGB.
    srgb = np.clip(np.concatenate(colors), 0, 1)
    linear = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    rgb = (linear * 255).round().astype("uint8")
    # Map TripoSR's +X front, +Z up to glTF's +Z front, +Y up.
    xyz = verts[:, [1, 2, 0]].copy()
    item = trimesh.Trimesh(vertices=xyz, faces=faces, vertex_colors=rgb, process=False)
    if item.volume < 0:
        item.invert()
    # Smooth high-frequency marching cubes artifacts without a uniform shrink.
    trimesh.smoothing.filter_taubin(item, lamb=0.5, nu=0.52, iterations=6)
    report("Writing GLB and orbit preview", 96)
    result = item.export(file_type="glb", include_normals=True)
    tmp = out.with_suffix(".glb.tmp")
    tmp.write_bytes(result)
    tmp.replace(out)
    # A compact, local-only data buffer for the interactive WebGL preview.
    with out.with_suffix(".orbit").open("wb") as f:
        f.write(np.array([len(verts), len(faces)], dtype="<u4").tobytes())
        f.write(item.vertices.astype("<f4").tobytes())
        f.write(item.vertex_normals.astype("<f4").tobytes())
        rgba = np.full((len(verts), 4), 255, dtype="uint8")
        rgba[:, :3] = (srgb * 255).round().astype("uint8")
        f.write(rgba.tobytes())
        f.write(item.faces.astype("<u4").tobytes())
    return f"{len(verts):,} vertices · {len(faces):,} triangles"
