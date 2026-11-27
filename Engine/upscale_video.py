#!/usr/bin/env python3
"""
AI-sharpen a whole video to 2K (or any size) with Real-ESRGAN, keeping its sound.
Runs in the Engine/localai/.venv environment (needs torch + spandrel).

  python upscale_video.py in.mp4 out.mp4 weights.pth 1440 2560 [fps]
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import local_video  # noqa: E402  (re-uses its tiled upscaler)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    w, h = out.strip().splitlines()[0].split(",")[:2]
    return int(w), int(h)


def main():
    src, dst, weights, W, H = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
    fps = sys.argv[6] if len(sys.argv) > 6 else "30"
    import torch
    from PIL import Image
    device = "mps" if torch.backends.mps.is_available() else ("cuda" if torch.cuda.is_available() else "cpu")
    # 1) crop the clip to the 9:16 shape at its own resolution (no upscaling yet)
    w, h = probe(src)
    if w / h > W / H:
        cw, ch = int(h * W / H) // 2 * 2, h // 2 * 2
    else:
        cw, ch = w // 2 * 2, int(w * H / W) // 2 * 2
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-vf", f"crop={cw}:{ch},fps={fps}",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", fps, "-i", "-", "-i", src, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264",
                            "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", dst],
                           stdin=subprocess.PIPE)
    size = cw * ch * 3
    n = 0
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        img = Image.frombytes("RGB", (cw, ch), buf)
        out = local_video.upscale_frames([img], weights, device, W, H)[0]
        enc.stdin.write(out.tobytes())
        n += 1
        if n % 60 == 0:
            print(f"   [2K sharpen] {n} frames", flush=True)
    enc.stdin.close()
    enc.wait()
    dec.wait()
    print(f"   [2K sharpen] done: {n} frames -> {W}x{H}", flush=True)
    sys.exit(0 if enc.returncode == 0 and n > 0 else 1)


if __name__ == "__main__":
    main()
