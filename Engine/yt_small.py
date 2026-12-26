#!/usr/bin/env python3
"""AETHRION - make a small YouTube copy (under 5 MB, 1080x1920) for Make.com's free plan (5 MB file limit).

Usage: python3 Engine/yt_small.py <in.mp4> <out.mp4>      exit 0 = ok (file under the limit)
"""
import subprocess
import sys
from pathlib import Path

LIMIT = 4.85 * 1024 * 1024          # a little under Make.com's 5 MB


def duration(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    if src.stat().st_size <= LIMIT and src.suffix.lower() == ".mp4":
        dst.write_bytes(src.read_bytes())
        return 0
    dur = max(1.0, duration(src))
    audio_k = 96
    for factor in (0.92, 0.78, 0.62):
        vk = int(max(250, LIMIT * 8 / 1024 / dur * factor - audio_k))
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src),
               "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2",
               "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{vk}k", "-maxrate", f"{int(vk * 1.15)}k",
               "-bufsize", f"{vk * 2}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", f"{audio_k}k", "-ar", "48000",
               "-movflags", "+faststart", str(dst)]
        if subprocess.run(cmd).returncode == 0 and dst.exists() and dst.stat().st_size <= LIMIT:
            print(f"small copy: {dst.stat().st_size / 1048576:.1f} MB ({vk} kbps)")
            return 0
    print("could not make a copy under 5 MB")
    return 1


if __name__ == "__main__":
    sys.exit(main())
