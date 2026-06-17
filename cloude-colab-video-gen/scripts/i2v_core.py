"""
Colab-side image-to-video core for the `cloude-colab-video-gen` skill.

This file is NOT run directly. `run_video.sh` prepends four data globals and ships
the combined script to a Colab T4 via `colab run`:

    KF_B64S      = [ "<base64 png>", ... ]   # one per shot, in order
    PROMPTS      = [ "<camera motion>", ... ] # one per shot (last reused if fewer)
    SHARED_SCENE = "<constant scene description appended to every shot>"
    CFG          = {"W":672,"H":384,"FRAMES":16,"STEPS":25,"FPS":8,"SEED":1405}

It generates one I2VGen-XL clip per keyframe, crossfade-stitches them with ffmpeg,
and prints the final mp4 as base64 between <<<MP4_B64_START>>> / <<<MP4_B64_END>>>.
"""
import os, sys, time, base64, traceback, subprocess

# Colab ships a bleeding-edge transformers (5.x) that breaks diffusers' CLIP path;
# pin a coherent stack. (Re-run is cheap: wheels cache on the VM for the session.)
subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                "diffusers==0.32.2", "transformers==4.49.0", "huggingface_hub==0.26.5",
                "imageio-ffmpeg"], check=False)
import transformers, diffusers
print("pinned transformers", transformers.__version__, "diffusers", diffusers.__version__, flush=True)
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
import torch
from diffusers.utils import load_image, export_to_video

W = CFG["W"]; H = CFG["H"]; FRAMES = CFG["FRAMES"]; STEPS = CFG["STEPS"]; FPS = CFG["FPS"]; SEED = CFG["SEED"]
NEG = CFG.get("NEG", "static, still, frozen, no motion, illustration, cartoon, painting, "
                     "low quality, blurry, distorted, warped, watermark, text, deformed")

kfpaths = []
for i, b in enumerate(KF_B64S, 1):
    p = f"/content/kf{i}.png"
    with open(p, "wb") as f:
        f.write(base64.b64decode("".join(b.split())))
    kfpaths.append(p)
print(f"keyframes={len(kfpaths)} torch={torch.__version__} cuda={torch.cuda.is_available()}", flush=True)

from diffusers import I2VGenXLPipeline
t = time.time()
try:
    pipe = I2VGenXLPipeline.from_pretrained("ali-vilab/i2vgen-xl", torch_dtype=torch.float16, variant="fp16")
except Exception as e:
    print("fp16 variant n/a ->", repr(e)[:80], flush=True)
    pipe = I2VGenXLPipeline.from_pretrained("ali-vilab/i2vgen-xl", torch_dtype=torch.float16)
pipe.enable_model_cpu_offload()          # T4: 16GB VRAM but only ~13GB RAM -> never .to('cuda') whole pipe
try:
    pipe.enable_vae_slicing()
except Exception:
    pass
print(f"pipeline ready {time.time()-t:.0f}s (cpu offload)", flush=True)

clips = []
for i, kf in enumerate(kfpaths, 1):
    motion = PROMPTS[i - 1] if (i - 1) < len(PROMPTS) else (PROMPTS[-1] if PROMPTS else "")
    prompt = "; ".join(x for x in (motion, SHARED_SCENE) if x).strip()
    t = time.time()
    frames = pipe(prompt=prompt, image=load_image(kf), negative_prompt=NEG,
                  height=H, width=W, num_frames=FRAMES, target_fps=16,
                  num_inference_steps=STEPS, guidance_scale=9.0,
                  generator=torch.manual_seed(SEED + i)).frames[0]
    out = f"/content/clip{i}.mp4"
    export_to_video(frames, out, fps=FPS)
    clips.append(out)
    print(f"shot{i} done {time.time()-t:.0f}s {os.path.getsize(out)}b", flush=True)

final = "/content/final.mp4"
if len(clips) == 1:
    subprocess.run(["ffmpeg", "-y", "-i", clips[0], "-r", "24", "-pix_fmt", "yuv420p", final],
                   capture_output=True, text=True)
else:
    dur = FRAMES / float(FPS); xf = min(0.5, dur / 2.0)
    inputs = []
    for c in clips:
        inputs += ["-i", c]
    parts, prev, off = [], "0", dur - xf
    for k in range(1, len(clips)):
        lbl = "v" if k == len(clips) - 1 else f"x{k}"
        parts.append(f"[{prev}][{k}]xfade=transition=fade:duration={xf}:offset={off:.2f}[{lbl}]")
        prev = lbl
        off += dur - xf
    cmd = ["ffmpeg", "-y"] + inputs + ["-filter_complex", ";".join(parts),
                                       "-map", "[v]", "-r", "24", "-pix_fmt", "yuv420p", final]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if not os.path.exists(final):
        print("XFADE_FAIL ->", r.stderr[-400:], flush=True)
        with open("/content/list.txt", "w") as f:
            for c in clips:
                f.write(f"file '{c}'\n")
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "/content/list.txt",
                        "-r", "24", "-pix_fmt", "yuv420p", final], capture_output=True, text=True)

if os.path.exists(final):
    data = open(final, "rb").read()
    print("RESULT_OK FILE_BYTES", len(data), flush=True)
    print("<<<MP4_B64_START>>>", flush=True)
    print(base64.b64encode(data).decode(), flush=True)
    print("<<<MP4_B64_END>>>", flush=True)
else:
    print("RESULT_FAIL", flush=True)
