# Saki

A private, local character and illustration studio for Windows x64. Create a fictional adult character, talk on your own computer, request an illustrated picture and send it to the same site's video or 3D workspace.

**0.1.0 · Preview**   |   [Windows installer](https://github.com/Just-DT21/Saki/raw/refs/heads/main/downloads/Saki-Setup.exe)   |   [Portable ZIP](https://github.com/Just-DT21/Saki/raw/refs/heads/main/downloads/Saki-Portable.zip)   |   [Model index](MODELS.md)

## Start in three steps

1. Run the per-user installer, or extract the portable ZIP and double-click **START.cmd**. If you already have this project's WAI Local Studio, close it and extract the portable Saki folder directly inside WAI. You should see `WAI\Saki\START.cmd`. That arrangement reuses its Python installation and model cache without replacing the original studio.
2. A console opens your local site at a random 127.0.0.1 address. Keep the console open. The first launch downloads a private Python 3.12 installation and Pillow. No global Python, paid inference service or API key is required.
3. Pick a chat model in the top right, then send a message. Start with MiniFantasy 4B for character writing. Try Qwen3.5 4B for Hinglish or Qwen3.5 2B for the smallest download. You can choose **Download & load** in advance. Press Ctrl+C in the console to exit.

The installer is unsigned. Check files against the checksums distributed with the release and only run software from a source you trust. The portable edition contains the application source. This build targets desktop Windows. A narrow browser layout is included, but the server is loopback-only.

## Make your character

- **Edit character → Appearance** sets her name, adult age, picture description, hairstyle and colors. The animated vector avatar has blinking eyes and subtle movement. Describe the same colors in the picture field to guide the separate AI image model.
- **Personality** sets background, voice, preferred language, reply length, boundaries, your nickname and the opening message. Adult roleplay is opt-in for consenting adults with fictional adult characters only. Individual models differ in tone and what they will answer.
- **Import style** accepts UTF-8 plain text, WhatsApp-style TXT or a messages array in JSON. Choose one speaker and review the sample before analysis. Use your own text or messages you have permission to use. Remove sensitive details first. Saki analyzes up to 3,600 characters locally and saves only the style notes you review and apply. The analysis is a prompt guide, not a trained copy of someone. Never impersonate another person.
- **Memory** stores pinned details. Recent context and matching past messages are added to the prompt. Old details can be missed. If a reply closely repeats an earlier message, Saki retries once. **New reply** replaces the last answer. Each character has a separate conversation.
- **+** creates another character. Use the character dropdown to switch. Clear a chat or delete its character from **Memory**.

## Pictures, motion and meshes

In chat, type `/pic at a cafe in the rain, purple umbrella, soft light` or ask for a selfie. Use the slash command for reliable detection. The appearance description and seed carry across requests. A first generated picture becomes your saved portrait if there is none. You may upload an authorized reference of a fictional adult. A saved still replaces the animated drawing. Use a short generated video as a looping portrait for movement.

| Picture method | Behavior |
| --- | --- |
| Reference + fixed seed | Uses the saved portrait as an initial image. Lower the change slider for a closer result. A high setting permits bigger changes and more drift. |
| Face adapter | Experimental IP-Adapter Plus Face for SDXL. Use a centered head-and-shoulders reference. This adds about 3.38 GB. The scene can change independently of the reference pose. |
| Description + seed | Uses text alone. Identity can drift, particularly when you change camera angle or pose. |

**Images** offers a standalone prompt, negative prompt, reference upload, dimensions, steps, guidance and seed. Choose **Set portrait** on a result to attach it to the active character. **Animate / 3D** opens that picture in the media workspace. No method guarantees the exact same face.

**Motion & 3D** accepts generated files and uploaded stills. Start at 320 px and 3 seconds for video on a 4 GB GPU. A 30-second render joins 10 generated shots. A 60-second render joins 20. Each shot contributes 72 frames to a silent H.264 MP4 at 24 fps. Continue uses the prior ending frame. New takes restarts from the original with visible cuts. Longer runs can take a long time and change character details. Pause and resume keeps completed shots. Use **Use as avatar** on a finished video to loop it in chat. Remove a loop under Appearance.

For a colored 3D GLB, use a single, full-length front or three-quarter view with clear limbs and a plain or transparent background. Drag to rotate and scroll to zoom. TripoSR estimates unseen geometry. Editing and rigging are separate steps. Keep the optional anime cutout off for transparent product images.

## Hardware and download sizes

| Feature | Compute | Approximate additional download |
| --- | --- | ---: |
| Chat | x64 CPU with llama.cpp | 28 MB runtime plus 1.28–5.34 GB per selected model |
| Shared media tools | PyTorch 2.9.1 with CUDA 12.6 and dependencies | About 2.7 GB once |
| WAI v15 images | NVIDIA CUDA | 6.94 GB |
| Optional face adapter | NVIDIA CUDA | 3.38 GB |
| LTX-Video 2B | NVIDIA Ampere or newer | 11.27 GB |
| TripoSR INT8 | CPU | About 730 MB |

Start with 16 GB RAM, a system-managed page file and a recent NVIDIA driver for media. Keep at least 20 GB free for a first media mode, or about 40 GB for all features with one chat model. Larger models, caches, saved clips and all nine downloads need extra room. A 4 GB GPU is experimental. Stop games or other GPU workloads and use the lowest sizes first. The chat engine is stopped before media work to release memory. Inference runs locally after the relevant files are downloaded. The app makes download requests to Python package hosts, model hosts and the llama.cpp release host. It does not upload prompts, imports or generated media to those services.

## Data and troubleshooting

- The installer uses `%LOCALAPPDATA%\Saki`. The portable build uses its own folder. Profiles and chat history are plain text under `.personal`, with portrait copies alongside them. Images, prompts, media settings and source copies are in `outputs`. Downloads are in `models` and `.engine`. Keep these private. Other users with access to your Windows account can read the files.
- Use only authorized material. Never use a real person's likeness to make intimate content. The interface and model prompts do not guarantee output safety. Review results before sharing.
- A failed download can be retried by resubmitting the task. Verified files are kept. If C++ runtime DLLs are missing, install Microsoft's [Visual C++ x64 runtime](https://aka.ms/vs/17/release/vc_redist.x64.exe). The media repair script is `studio\REPAIR.cmd`. It can download PyTorch again.
- Closing the tab leaves the local engine running. Use Ctrl+C in its console. Uninstall removes app files and shortcuts and keeps your personal data, generated media and model downloads. Back them up before manually removing any remaining files. In shared-cache mode, leave the parent WAI cache intact.
- The CPU chat path was exercised with the real MiniFantasy 4B model on Linux. A short low-resolution video and a colored GLB were exercised separately. Tests for longer exports use synthetic frame fixtures. A small SDXL test pipeline exercised text and reference generation. Full Windows and NVIDIA testing, all alternate models and the optional face adapter remain unverified.

## Source and model credits

The launcher checks pinned downloads. Source manifests with sizes and hashes are in `studio/data` and `studio/model.json`. Models and inference runtimes are downloaded separately. Consult each model card and its base license before using it. Some models restrict commercial use.

[llama.cpp](https://github.com/ggml-org/llama.cpp) · [chat models](MODELS.md) · [WAI Illustrious v15](https://huggingface.co/John6666/wai-nsfw-illustrious-sdxl-v150-sdxl) · [IP-Adapter](https://huggingface.co/h94/IP-Adapter) · [LTX-Video](https://huggingface.co/Lightricks/LTX-Video) and [terms](LTXV-LICENSE.txt) · [T5](https://huggingface.co/comfyanonymous/flux_text_encoders) · [TripoSR](https://huggingface.co/stabilityai/TripoSR) · [ONNX export](https://huggingface.co/cgb/triposr-onnx-webgpu) · [anime segmentation](https://huggingface.co/skytnt/anime-seg).

For development, run `python -B -m unittest discover -s tests -v` with Python 3.12, Pillow, FFmpeg and ffprobe. To build both downloads from source, install NSIS 3 and run `python packaging/build.py`. Only the listed application paths are packaged. Never publish a working data folder.
