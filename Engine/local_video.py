#!/usr/bin/env python3
"""
Free AI video on your own Mac (Apple Silicon) - image -> short moving clip.

Runs inside its own Python environment (Engine/localai/.venv) created by setup_mac.sh.
generate.py calls it once per video with a list of jobs, so the AI model is loaded only once.

  python local_video.py jobs.json

Engine order:
  1. LTX-Video 0.9.5 (newer, much less melting)  - LTXConditionPipeline
     re-uses the big text encoder you already downloaded, so the upgrade is only ~5-8 GB.
  2. LTX-Video original (fallback)                - LTXImageToVideoPipeline

jobs.json:
{
  "model": "Lightricks/LTX-Video-0.9.5", "fallback_model": "Lightricks/LTX-Video",
  "width": 512, "height": 768, "frames": 65, "steps": 40, "fps": 24,
  "jobs": [{"image": "/path/s0.png", "prompt": "...", "out": "/path/v0.mp4"}, ...]
}
Writes  <jobs.json>.result.json  with {"<out>": "ok" | "error: ..."}.
"""
import json
import os
import sys
import time
from pathlib import Path

NEGATIVE = ("worst quality, inconsistent motion, blurry, jittery, distorted, morphing, melting, "
            "warping, face deformation, changing face, extra limbs, extra fingers, sudden zoom, "
            "camera shake, flicker, low detail, text, watermark, logo, bright colors, symbols")

BASE_FILES = ["model_index.json", "transformer/*", "vae/*", "scheduler/*"]


def log(msg):
    print(f"   [local AI] {msg}", flush=True)


def load_engine(spec, device, dtype):
    """Returns (pipe, kind). kind = 'condition' (new) or 'i2v' (old)."""
    import torch  # noqa: F401
    token = os.environ.get("HF_TOKEN") or None
    new = spec.get("model", "Lightricks/LTX-Video-0.9.5")
    old = spec.get("fallback_model", "Lightricks/LTX-Video")
    if new != old:
        try:
            from diffusers import LTXConditionPipeline
            from huggingface_hub import snapshot_download
            from transformers import T5EncoderModel, T5TokenizerFast
            log(f"loading NEW engine {new} (first time downloads ~5-8 GB)...")
            path = snapshot_download(new, allow_patterns=BASE_FILES, token=token)
            # the text encoder is identical across LTX versions -> reuse the one already on the Mac
            old_path = snapshot_download(old, allow_patterns=["text_encoder/*", "tokenizer/*"], token=token)
            te = T5EncoderModel.from_pretrained(old_path, subfolder="text_encoder", torch_dtype=dtype)
            tok = T5TokenizerFast.from_pretrained(old_path, subfolder="tokenizer")
            pipe = LTXConditionPipeline.from_pretrained(path, text_encoder=te, tokenizer=tok, torch_dtype=dtype)
            return pipe, "condition"
        except Exception as e:
            log(f"new engine not available ({str(e)[:160]}) - using the original engine")
    from diffusers import LTXImageToVideoPipeline
    log(f"loading engine {old}...")
    pipe = LTXImageToVideoPipeline.from_pretrained(old, torch_dtype=dtype, token=token)
    return pipe, "i2v"


_UP = {}


def upscale_frames(frames, weights, device, out_w=1080, out_h=1920):
    """AI sharpening: Real-ESRGAN (free) makes every frame 4x bigger with clean edges,
    then it is shrunk to full HD 1080x1920 -> much clearer than a plain resize."""
    import numpy as np
    import torch
    from PIL import Image
    if "m" not in _UP:
        from spandrel import ModelLoader
        m = ModelLoader().load_from_file(weights)
        m.model.eval().to(device)
        _UP["m"] = m
    model = _UP["m"].model
    scale = int(getattr(_UP["m"], "scale", 4) or 4)

    def run_tile(x):
        with torch.no_grad():
            return model(x).clamp(0, 1)

    def upscale(x, tile=256, pad=16):
        """Big models are run in small tiles so the Mac never runs out of memory."""
        _, _, h, w = x.shape
        if h * w <= 300_000:
            return run_tile(x)
        out = torch.zeros((1, 3, h * scale, w * scale), device=x.device)
        for y0 in range(0, h, tile):
            for x0 in range(0, w, tile):
                ya, xa = max(0, y0 - pad), max(0, x0 - pad)
                yb, xb = min(h, y0 + tile + pad), min(w, x0 + tile + pad)
                t = run_tile(x[:, :, ya:yb, xa:xb])
                cy, cx = (y0 - ya) * scale, (x0 - xa) * scale
                th, tw = (min(h, y0 + tile) - y0) * scale, (min(w, x0 + tile) - x0) * scale
                out[:, :, y0 * scale:y0 * scale + th, x0 * scale:x0 * scale + tw] = t[:, :, cy:cy + th, cx:cx + tw]
        return out

    out = []
    for f in frames:
        x = torch.from_numpy(np.array(f.convert("RGB"))).permute(2, 0, 1).float().div(255).unsqueeze(0).to(device)
        y = upscale(x)
        img = Image.fromarray((y[0].permute(1, 2, 0).float().cpu().numpy() * 255).round().astype("uint8"))
        out.append(img.resize((out_w, out_h), Image.LANCZOS))
    return out


def crop_to(image, W, H):
    iw, ih = image.size
    target = W / H
    if iw / ih > target:
        nw = int(ih * target)
        image = image.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
    else:
        nh = int(iw / target)
        image = image.crop((0, (ih - nh) // 2, iw, (ih - nh) // 2 + nh))
    return image.resize((W, H))


def run_job(pipe, kind, image, prompt, W, H, frames, steps, seed):
    import torch
    gen = torch.Generator().manual_seed(seed)
    common = dict(prompt=prompt[:900], negative_prompt=NEGATIVE, width=W, height=H,
                  num_frames=frames, num_inference_steps=steps, generator=gen)
    extras = dict(decode_timestep=0.05, decode_noise_scale=0.025)
    if kind == "condition":
        from diffusers.pipelines.ltx.pipeline_ltx_condition import LTXVideoCondition
        cond = LTXVideoCondition(image=image, frame_index=0)
        common.update(conditions=[cond], guidance_scale=3.5)
        extras.update(image_cond_noise_scale=0.025, guidance_rescale=0.7)
    else:
        common.update(image=image, guidance_scale=3.0)
    for attempt in (extras, {}):            # older diffusers may not know the extra settings
        try:
            return pipe(**common, **attempt).frames[0]
        except TypeError:
            continue
    return pipe(**common).frames[0]


def main():
    job_file = Path(sys.argv[1])
    spec = json.loads(job_file.read_text(encoding="utf-8"))
    results = {}
    result_file = job_file.with_suffix(".result.json")

    def save():
        result_file.write_text(json.dumps(results, indent=2), encoding="utf-8")

    try:
        import torch
        from diffusers.utils import export_to_video, load_image
    except Exception as e:  # environment not installed
        for j in spec["jobs"]:
            results[j["out"]] = f"error: local AI not installed ({e})"
        save()
        return

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    dtype = torch.bfloat16
    t0 = time.time()
    try:
        pipe, kind = load_engine(spec, device, dtype)
        pipe.to(device)
        try:
            pipe.vae.enable_tiling()
        except Exception:
            pass
    except Exception as e:
        for j in spec["jobs"]:
            results[j["out"]] = f"error: model load failed ({str(e)[:200]})"
        save()
        return
    log(f"engine ready ({'LTX 0.9.5' if kind == 'condition' else 'LTX original'}) in {time.time() - t0:.0f}s")

    W, H = int(spec.get("width", 512)), int(spec.get("height", 768))
    W, H = W // 32 * 32, H // 32 * 32
    frames = int(spec.get("frames", 65))
    frames = (frames - 1) // 8 * 8 + 1             # model needs 8k+1 frames
    steps = int(spec.get("steps", 40))
    fps = int(spec.get("fps", 24))
    deadline = time.time() + float(spec.get("max_minutes", 150)) * 60

    for n, job in enumerate(spec["jobs"], 1):
        if time.time() > deadline:
            results[job["out"]] = "error: time limit reached"
            continue
        t1 = time.time()
        try:
            image = crop_to(load_image(job["image"]).convert("RGB"), W, H)
            try:
                video = run_job(pipe, kind, image, job["prompt"], W, H, frames, steps, int(job.get("seed", 1000 + n)))
            except Exception as e:
                if kind != "condition":
                    raise
                log(f"new engine failed on this clip ({str(e)[:120]}) - switching to the original engine")
                from diffusers import LTXImageToVideoPipeline
                del pipe
                if device == "mps":
                    torch.mps.empty_cache()
                pipe = LTXImageToVideoPipeline.from_pretrained(spec.get("fallback_model", "Lightricks/LTX-Video"),
                                                               torch_dtype=dtype,
                                                               token=os.environ.get("HF_TOKEN") or None)
                pipe.to(device)
                kind = "i2v"
                video = run_job(pipe, kind, image, job["prompt"], W, H, frames, steps, int(job.get("seed", 1000 + n)))
            up = spec.get("upscale")
            if up and os.path.exists(up):
                t2 = time.time()
                try:
                    ow, oh = int(spec.get("out_w", 1080)), int(spec.get("out_h", 1920))
                    video = upscale_frames(video, up, device, ow, oh)
                    log(f"clip {n}: AI-sharpened to {ow}x{oh} in {time.time() - t2:.0f}s")
                except Exception as e:
                    log(f"clip {n}: sharpening skipped ({str(e)[:100]})")
            try:
                export_to_video(video, job["out"], fps=fps, quality=10, macro_block_size=8)
            except TypeError:
                export_to_video(video, job["out"], fps=fps)
            results[job["out"]] = "ok"
            log(f"clip {n}/{len(spec['jobs'])} done in {time.time() - t1:.0f}s")
        except Exception as e:
            results[job["out"]] = f"error: {str(e)[:200]}"
            log(f"clip {n} failed: {str(e)[:150]}")
        save()
        if device == "mps":
            torch.mps.empty_cache()
    save()
    log(f"all clips finished in {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
