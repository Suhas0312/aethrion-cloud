#!/usr/bin/env python3
"""
Code-drawn animation renderer (the "Antigravity / Inner Works" style): AI writes an animated SVG
scene, this script plays it in an invisible Chrome browser and records it frame by frame.
Always razor-sharp at any size, no AI-video glitches.

  python draw_render.py jobs.json

jobs.json: {"width": 1440, "height": 2560, "fps": 30,
            "jobs": [{"svg": "<svg ...>...</svg>", "seconds": 5.5, "out": "/x/d0.mp4"}]}
Writes <jobs.json>.result.json with {"<out>": "ok" | "error: ..."}.
"""
import json
import subprocess
import sys
from pathlib import Path

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;padding:0;background:#000;overflow:hidden;width:%dpx;height:%dpx}
#s{width:%dpx;height:%dpx} #s>svg{width:100%%;height:100%%;display:block}
</style></head><body><div id="s">%s</div></body></html>"""

SEEK = """t => {
  const ms = t * 1000;
  for (const a of document.getAnimations()) { a.pause(); a.currentTime = ms; }
  for (const svg of document.querySelectorAll('svg')) {          // SMIL <animate> support
    if (svg.pauseAnimations) { svg.pauseAnimations(); svg.setCurrentTime(t); }
  }
}"""


def main():
    jf = Path(sys.argv[1])
    spec = json.loads(jf.read_text(encoding="utf-8"))
    W, H, fps = int(spec["width"]), int(spec["height"]), int(spec.get("fps", 30))
    res = {}
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        for j in spec["jobs"]:
            res[j["out"]] = f"error: playwright missing ({e})"
        jf.with_suffix(".result.json").write_text(json.dumps(res), encoding="utf-8")
        return
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for j in spec["jobs"]:
            out = j["out"]
            try:
                page.set_content(PAGE % (W, H, W, H, j["svg"]), wait_until="load")
                page.wait_for_timeout(150)
                n = max(2, int(round(float(j["seconds"]) * fps)))
                enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-framerate", str(fps),
                                        "-c:v", "png", "-i", "-", "-vf", f"scale={W}:{H},format=yuv420p",
                                        "-c:v", "libx264", "-preset", "fast", "-crf", "12", out],
                                       stdin=subprocess.PIPE)
                for k in range(n):
                    page.evaluate(SEEK, k / fps)
                    enc.stdin.write(page.screenshot(type="png"))
                enc.stdin.close()
                enc.wait(timeout=600)
                res[out] = "ok" if enc.returncode == 0 and Path(out).exists() else "error: encode failed"
            except Exception as e:
                res[out] = f"error: {str(e)[:200]}"
            jf.with_suffix(".result.json").write_text(json.dumps(res), encoding="utf-8")
        browser.close()
    jf.with_suffix(".result.json").write_text(json.dumps(res), encoding="utf-8")


if __name__ == "__main__":
    main()
