---
name: cloude-colab-video-gen
description: "Generate short photorealistic AI video on a Colab GPU (T4) from Claude Code: image-to-video from one keyframe, or a multi-shot 'drone' sequence stitched from several keyframes. Drives the `colab` CLI end-to-end (provision -> generate -> retrieve mp4 locally) in a single auto-stopping run. Use when the user wants to animate a still image or make a short cinematic clip and a cloud GPU is needed."
trigger: cloude-colab-video-gen
---

# Skill: Cloud Colab Video Generation (image-to-video)

Turn one or more still **keyframe images** into a short photorealistic **video clip**, rendered on a rented **Colab T4 GPU** and pulled back to the local machine — all from Claude Code. Built on top of the `colab` CLI (see the `colab` skill for session/auth basics).

## When to use
- "Animate this image / make it move", "turn this still into a video clip".
- "Make a short cinematic / drone shot of X" when you can produce keyframe stills first.
- Any image-to-video task that needs a cloud GPU (no local CUDA).

## Prerequisites
- `colab` CLI working with ADC: `colab --auth=adc whoami` shows 4 scopes. (See the `colab` skill; this host is ADC-ready.)
- One or more **keyframe PNG/JPG** stills on the local machine (from any text-to-image tool, e.g. Nano Banana Pro). For a multi-shot sequence, generate each keyframe from the same scene — use shot 1 as an Identity-Lock/style anchor — so the stitched clips stay continuous.
- Local `ffmpeg`/`ffprobe` for the QA montage (optional; the mp4 is produced regardless).

## Quick start
Single clip (animate one keyframe):
```bash
scripts/run_video.sh -o out.mp4 \
  -s "a tall ship on the open sea, photorealistic, cinematic" \
  keyframe.png "aerial drone slowly pushing in, waves rolling, sails billowing"
```
Multi-shot drone sequence (N keyframes -> N animated shots -> crossfade-stitched into one mp4):
```bash
scripts/run_video.sh -o voyage.mp4 -s "<shared scene description>" \
  kf1.png "aerial drone flying forward, pushing in" \
  kf2.png "aerial drone ascending and tilting down" \
  kf3.png "high overhead, slowly rotating" \
  kf4.png "low orbit circling the subject near mast height"
```
Output: `out.mp4` (+ `out_montage.png` for quick visual QA). The Colab VM is **auto-stopped** (single `colab run`), so no compute leaks.

## How it works — and the traps it already solves
The driver base64-embeds each keyframe into a self-contained Python script, runs it in **one `colab run --gpu T4`** invocation, and pulls the finished mp4 back as base64 over stdout. It is built this way for three hard-won reasons:

1. **Use `colab run`, never `colab new` + later `colab exec`.** A standalone `colab new` keep-alive daemon does not survive Claude Code's per-command process cleanup -> the VM is pruned and the next command 404s ("Session lost"). `colab run` holds one long-lived process for the whole job.
2. **Every Bash command is capped at ~10 minutes.** The whole job must finish inside that window. I2VGen-XL (fp16) loads in ~1 min and a 16-frame 672x384 clip renders in ~100 s on a T4, so a 4-shot job is ~8 min. (LTX-Video's T5-XXL download alone blows the budget on a T4 — avoid it there.)
3. **Colab's preinstalled `transformers` (5.x) breaks diffusers' CLIP pipelines** (`'CLIPTextModel' object has no attribute 'text_model'`). The script pins `diffusers==0.32.2 transformers==4.49.0 huggingface_hub==0.26.5`.

Plus T4 memory management: `enable_model_cpu_offload()` + VAE slicing + `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, rendering at **672x384** by default (T4 has 16 GB VRAM but only ~13 GB system RAM).

## Tuning knobs (flags)
- `-o OUT.mp4` (required)
- `-s "shared scene"` — appended to every shot's motion prompt (the constant scene description)
- `-W 672 -H 384` — resolution (multiples of 16; higher = more VRAM/time, risk OOM)
- `-F 16` frames/shot, `--fps 8` export fps, `--steps 25` denoise steps, `--seed 1405`
- Trailing args = `KEYFRAME PROMPT` pairs, 1..N (each PROMPT is that shot's camera motion)

## Behavior notes
- Model: `ali-vilab/i2vgen-xl` — open, light, photoreal image-to-video. Motion is **gentle**; a "camera move" across a sequence comes from cutting between differently-framed keyframes + crossfades, not one continuous take.
- I2VGen occasionally emits a washed-out/grey frame on some seeds — re-run with a different `--seed` or higher `--steps` if a shot glitches.
- Want a different model (SVD with an HF token, LTX on a bigger GPU, etc.)? Edit `scripts/i2v_core.py` — the driver/retrieval contract stays the same.

## Make it invocable as a `/skill`
This folder lives inside the repo. To let Claude Code discover it as a skill, symlink it into a skills dir:
```bash
ln -s "$(pwd)/cloude-colab-video-gen" ~/.claude/skills/cloude-colab-video-gen
```

## Troubleshooting
- `Connection was lost` / job killed ~10 min -> job too big for one command; lower `-F`/`-W`/`-H`/`--steps`, or fewer shots.
- `Session lost (404)` -> don't split `colab new` + `exec` across calls; this skill uses `colab run` precisely to avoid it.
- `CLIPTextModel has no attribute 'text_model'` -> version pins missing/overridden (see pins above).
- `CUDA out of memory` -> lower resolution/frames; confirm cpu offload is on.
- 401/403 from colab -> ADC scope problem; re-mint per the `colab` skill.
