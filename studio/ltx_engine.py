"""WAI Motion • low-memory inference with LTX-Video 2B distilled 0.9.8."""

import gc
import json
import os
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
ASSETS = json.loads((DATA / "assets.json").read_text())
LTX, T5, SP = [x["file"] for x in ASSETS[:3]]
SIGMAS = [1.0, 0.9937, 0.9875, 0.9812, 0.975, 0.9094, 0.725, 0.4219]
os.environ.update(
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    TOKENIZERS_PARALLELISM="false",
    USE_TF="0",
    USE_FLAX="0",
)


def config(name):
    return json.loads((DATA / (name + ".json")).read_text())


def text_model():
    import torch
    from transformers import T5Config, T5EncoderModel

    with torch.device("meta"):
        return (
            T5EncoderModel(T5Config.from_dict(config("txt")))
            .to(torch.bfloat16)
            .eval()
            .requires_grad_(False)
        )


def encode(root, text, device, report):
    """Stage one T5 layer at a time. FP8 is storage only, never a required GPU instruction."""
    import sentencepiece as spm
    import torch
    from safetensors import safe_open

    tok = spm.SentencePieceProcessor(model_proto=(root / SP).read_bytes())
    ids = tok.encode(text, out_type=int) + [tok.eos_id()]
    if len(ids) > 128:
        raise ValueError("Shorten the motion prompt to 127 T5 tokens or fewer.")
    tokens = torch.tensor([ids + [0] * (128 - len(ids))], device=device, dtype=torch.long)
    mask = tokens.ne(0)
    encoder = text_model()
    with safe_open(str(root / T5), framework="pt", device="cpu") as source:
        stages = [("encoder.embed_tokens", encoder.encoder.embed_tokens)]
        stages.extend(
            (f"encoder.block.{i}", block) for i, block in enumerate(encoder.encoder.block)
        )
        stages.append(("encoder.final_layer_norm", encoder.encoder.final_layer_norm))

        def bind(prefix, module, number):
            def load(mod, args):
                report(f"Encoding motion · {number}/{len(stages)}")
                state = {
                    k: source.get_tensor(prefix + "." + k).to(torch.bfloat16).to(device)
                    for k in mod.state_dict()
                }
                mod.load_state_dict(state, strict=True, assign=True)

            def release(mod, args, output):
                mod.to_empty(device="meta")

            module.register_forward_pre_hook(load)
            module.register_forward_hook(release)

        for num, (name, module) in enumerate(stages, 1):
            bind(name, module, num)
        with torch.no_grad():
            # Match LTXImageToVideoPipeline._get_t5_prompt_embeds.
            result = encoder(input_ids=tokens).last_hidden_state.to(torch.bfloat16)
    if not torch.isfinite(result).all().item():
        raise RuntimeError("Text encoder returned invalid values.")
    return result, mask


def make_models(state):
    from accelerate import init_empty_weights
    from diffusers import AutoencoderKLLTXVideo, LTXVideoTransformer3DModel
    from diffusers.loaders.single_file_utils import (
        convert_ltx_transformer_checkpoint_to_diffusers as transform,
    )
    from diffusers.loaders.single_file_utils import (
        convert_ltx_vae_checkpoint_to_diffusers as decode,
    )

    with init_empty_weights():
        tr = LTXVideoTransformer3DModel.from_config(config("tr"))
        vae = AutoencoderKLLTXVideo.from_config(config("vae"))
    for model, convert in ((tr, transform), (vae, decode)):
        mapped = convert(state)
        model.load_state_dict(mapped, strict=True, assign=True)
        model.eval().requires_grad_(False)
        del mapped
    return tr, vae


def load_pipe(root, device):
    import torch
    from diffusers import FlowMatchEulerDiscreteScheduler, LTXImageToVideoPipeline
    from safetensors.torch import load_file

    class DistilledFlow(FlowMatchEulerDiscreteScheduler):
        def set_timesteps(self, num_inference_steps=None, device=None, sigmas=None, **kwargs):
            return super().set_timesteps(sigmas=SIGMAS, device=device)

    tr, vae = make_models(load_file(str(root / LTX), device="cpu"))
    if any(p.is_meta for m in [tr, vae] for p in m.parameters()):
        raise RuntimeError("The downloaded checkpoint has missing parameters.")
    vae.use_framewise_decoding = True
    vae.enable_tiling(tile_sample_min_num_frames=16, tile_sample_stride_num_frames=8)
    pipe = LTXImageToVideoPipeline(
        scheduler=DistilledFlow(shift=1.0, use_dynamic_shifting=False),
        vae=vae,
        text_encoder=None,
        tokenizer=None,
        transformer=tr,
    )
    pipe.set_progress_bar_config(disable=True)
    if torch.device(device).type == "cuda":
        pipe.enable_sequential_cpu_offload(device=device)
    else:
        from accelerate import cpu_offload

        for model in (tr, vae):
            cpu_offload(model, torch.device("cpu"))
    return pipe


def clear():
    import torch

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


class Motion:
    def __init__(self, root, text, report, device="cuda:0"):
        self.device = device
        report("Loading the motion encoder")
        self.hidden, self.mask = encode(root, text, device, report)
        clear()
        report("Loading LTX-Video 2B")
        self.pipe = load_pipe(root, device)
        if self.pipe._execution_device.type != device.split(":")[0]:
            raise RuntimeError("Unexpected offload device.")

    def generate(self, frame, seed, report, nframes=73):
        import torch

        def step(pipe, index, t, kwargs):
            report(f"Denoising · {index + 1}/8" if index < 7 else "Decoding frames", index + 1)
            return kwargs

        with torch.no_grad():
            frames = self.pipe(
                image=frame,
                prompt_embeds=self.hidden,
                prompt_attention_mask=self.mask,
                width=frame.width,
                height=frame.height,
                num_frames=nframes,
                frame_rate=24,
                num_inference_steps=8,
                guidance_scale=1.0,
                decode_timestep=0.05,
                decode_noise_scale=0.025,
                generator=torch.Generator(device=self.device).manual_seed(seed),
                callback_on_step_end=step,
                output_type="pil",
            ).frames[0]
        if len(frames) != nframes or any(f.size != frame.size for f in frames):
            raise RuntimeError("Unexpected frame count or dimensions from LTX.")
        return frames
