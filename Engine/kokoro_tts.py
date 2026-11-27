#!/usr/bin/env python3
"""
Free, offline, very natural English voices (Kokoro TTS) - runs on this Mac, no internet needed.
Called by generate.py inside the Engine/localai/.venv environment:

  python kokoro_tts.py jobs.json

jobs.json: {"model": ".../kokoro-v1.0.onnx", "voices": ".../voices-v1.0.bin",
            "jobs": [{"text": "...", "voice": "am_michael", "speed": 1.0, "lang": "en-us", "out": "/x/line0.wav"}]}
Writes <jobs.json>.result.json with {"<out>": "ok" | "error: ..."}.
"""
import json
import sys
from pathlib import Path


def main():
    jf = Path(sys.argv[1])
    spec = json.loads(jf.read_text(encoding="utf-8"))
    res = {}
    try:
        import soundfile as sf
        from kokoro_onnx import Kokoro
        k = Kokoro(spec["model"], spec["voices"])
    except Exception as e:
        for j in spec["jobs"]:
            res[j["out"]] = f"error: {str(e)[:200]}"
        jf.with_suffix(".result.json").write_text(json.dumps(res), encoding="utf-8")
        return
    for j in spec["jobs"]:
        try:
            samples, sr = k.create(j["text"], voice=j.get("voice", "am_michael"),
                                   speed=float(j.get("speed", 1.0)), lang=j.get("lang", "en-us"))
            sf.write(j["out"], samples, sr)
            res[j["out"]] = "ok"
        except Exception as e:
            res[j["out"]] = f"error: {str(e)[:200]}"
    jf.with_suffix(".result.json").write_text(json.dumps(res), encoding="utf-8")


if __name__ == "__main__":
    main()
