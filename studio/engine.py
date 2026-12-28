"""The inference path uses only the local, pinned SDXL files."""

import gc
import os
from pathlib import Path

from setup_local import ENGINE, MODEL


class Cancelled(Exception):
    pass


class Generator:
    def __init__(self, model=MODEL):
        self.path = Path(model)
        self.pipe = None
        self.mode = None
        self.device = "cuda"
        os.environ.update(
            HF_HOME=str(ENGINE / "hf"),
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            DO_NOT_TRACK="1",
            TOKENIZERS_PARALLELISM="false",
            USE_TF="0",
            USE_FLAX="0",
            DIFFUSERS_VERBOSITY="error",
        )

    def check(self):
        import torch

        if not torch.cuda.is_available():
            raise RuntimeError(
                "CUDA is unavailable. Install the latest NVIDIA laptop driver and restart Windows."
            )
        device = torch.cuda.get_device_properties(0)
        # Launch a real CUDA kernel before pulling the larger model.
        a = torch.ones((16, 16), device="cuda", dtype=torch.float16)
        if (a @ a)[0, 0].item() != 16:
            raise RuntimeError(
                "The CUDA self-test failed. Update your NVIDIA driver and restart Windows."
            )
        from accelerate import cpu_offload
        from diffusers import StableDiffusionXLPipeline
        from transformers import CLIPTextModel

        if not all(
            callable(obj) for obj in (StableDiffusionXLPipeline, cpu_offload, CLIPTextModel)
        ):
            raise RuntimeError("Incomplete package installation. Run studio/REPAIR.cmd.")
        return {
            "gpu": device.name,
            "memory": round(device.total_memory / 1024**3, 1),
            "cuda": torch.version.cuda,
        }

    def load(self, device="cuda", mode="text", face_folder=None):
        import torch
        from diffusers import (
            StableDiffusionXLImg2ImgPipeline,
            StableDiffusionXLPipeline,
        )

        klass = (
            StableDiffusionXLImg2ImgPipeline if mode == "reference" else StableDiffusionXLPipeline
        )
        pipe = klass.from_pretrained(
            str(self.path),
            torch_dtype=torch.float16,
            use_safetensors=True,
            add_watermarker=False,
            local_files_only=True,
            low_cpu_mem_usage=True,
        )
        if face_folder:
            pipe.load_ip_adapter(
                str(face_folder),
                subfolder="",
                weight_name="ip-adapter-plus-face_sdxl_vit-h.safetensors",
                image_encoder_folder=None,
                local_files_only=True,
            )
            pipe.set_ip_adapter_scale(0.72)
        pipe.set_progress_bar_config(disable=True)
        # The original VAE requires FP32. Set this before Accelerate captures
        # its weights and decode explicitly, keeping the UNet in FP16.
        pipe.vae.to(dtype=torch.float32)
        pipe.vae.enable_tiling()
        if pipe.vae.tile_sample_min_size > 512:
            pipe.vae.tile_sample_min_size = 512
            pipe.vae.tile_latent_min_size = 512 // pipe.vae_scale_factor
        if device == "cpu":  # Tiny offline integration tests on CPU-only hosts.
            from accelerate import cpu_offload

            for model in pipe.components.values():
                if isinstance(model, torch.nn.Module):
                    cpu_offload(model, torch.device("cpu"))
        else:
            pipe.enable_sequential_cpu_offload(device=device)
        self.pipe = pipe
        self.mode = mode
        self.device = device

    def unload(self):
        import torch

        self.pipe = None
        self.mode = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    def generate(self, options, progress, cancelled):
        import torch

        def check():
            if cancelled.is_set():
                raise Cancelled()

        reference = options.get("reference_image")
        mode = (
            "reference"
            if reference is not None
            else "face"
            if options.get("face_folder")
            else "text"
        )
        if self.pipe is None or self.mode != mode:
            if self.pipe is not None:
                self.unload()
            progress("Loading WAI into memory", 0)
            self.load(device=self.device, mode=mode, face_folder=options.get("face_folder"))
        check()
        pipe = self.pipe
        steps = options["steps"]
        progress("Encoding prompt", 1)
        for tok, text in [
            (pipe.tokenizer, options["prompt"]),
            (pipe.tokenizer_2, options["prompt"]),
            (pipe.tokenizer, options["negative"]),
            (pipe.tokenizer_2, options["negative"]),
        ]:
            if len(tok(text, truncation=False, verbose=False).input_ids) > tok.model_max_length:
                raise ValueError(
                    "One prompt exceeds the 77-token CLIP limit. Shorten it and retry."
                )

        active_steps = max(1, int(steps * options["strength"])) if reference is not None else steps

        def update(_pipe, index, timestep, inputs):
            check()
            progress(
                f"Sampling {index + 1} / {active_steps}",
                min(92, 3 + int(89 * (index + 1) / active_steps)),
            )
            return inputs

        with torch.no_grad():
            extra = {"width": options["width"], "height": options["height"]}
            if reference is not None:
                progress("Encoding reference image", 2)
                # The existing offload hooks hold the VAE in FP32. Encode
                # explicitly and pass 4-channel latents so the img2img
                # pipeline does not recast the VAE and its offloaded weights.
                pixels = pipe.image_processor.preprocess(reference).to(
                    self.device, dtype=torch.float32
                )
                initial = (
                    pipe.vae.encode(pixels).latent_dist.mode() * pipe.vae.config.scaling_factor
                )
                if not torch.isfinite(initial).all().item():
                    raise RuntimeError("Reference encoding failed. Try a smaller image size.")
                del pixels
                check()
                extra = {
                    "image": initial,
                    "strength": options["strength"],
                    "original_size": (options["height"], options["width"]),
                    "target_size": (options["height"], options["width"]),
                }
            if mode == "face":
                extra["ip_adapter_image_embeds"] = [options["face_embeds"]]
            latents = pipe(
                prompt=options["prompt"],
                negative_prompt=options["negative"],
                generator=torch.Generator(device="cpu").manual_seed(options["seed"]),
                guidance_scale=options["cfg"],
                num_inference_steps=steps,
                callback_on_step_end=update,
                output_type="latent",
                **extra,
            ).images
            check()
            progress("Decoding image", 94)
            if latents.is_cuda:
                torch.cuda.empty_cache()
            decoded = pipe.vae.decode(
                latents.float() / pipe.vae.config.scaling_factor, return_dict=False
            )[0]
            check()
            if not torch.isfinite(decoded).all().item():
                raise RuntimeError(
                    "The decoder produced invalid pixels. Retry at a smaller size or change seed."
                )
            return pipe.image_processor.postprocess(decoded, output_type="pil")[0]


def identity(folder, image):
    """Encode a cropped, illustrated character independently of SDXL to limit peak memory."""
    import torch
    from accelerate import cpu_offload
    from transformers import CLIPImageProcessor, CLIPVisionModelWithProjection

    vision = CLIPVisionModelWithProjection.from_pretrained(
        str(folder), local_files_only=True, use_safetensors=True, dtype=torch.float16
    ).eval()
    cpu_offload(vision, torch.device("cuda:0"))
    pixels = CLIPImageProcessor()(images=image, return_tensors="pt").pixel_values.to(
        "cuda:0", dtype=torch.float16
    )
    with torch.no_grad():
        features = (
            vision(torch.cat([torch.zeros_like(pixels), pixels]), output_hidden_states=True)
            .hidden_states[-2]
            .unsqueeze(1)
            .cpu()
        )
    del vision, pixels
    gc.collect()
    torch.cuda.empty_cache()
    return features
