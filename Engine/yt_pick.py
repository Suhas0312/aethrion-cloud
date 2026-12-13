#!/usr/bin/env python3
"""AETHRION - choose which of this run's videos go to YouTube.

YouTube (through Zapier) accepts only about 5 uploads a day for BOTH channels together; extra uploads
are "throttled" and sit "On hold" in Zapier. So each run sends only its best few videos to YouTube.
Instagram + Facebook still get EVERY video (meta_post.py posts from the whole output folder).

Order of importance: Gemini story > documentary > quote > quiz.
How many: "youtube_max_per_run" in the channel's settings.json (default 2).

Usage: python3 Engine/yt_pick.py <india|usa> <output folder>   -> prints one chosen file name per line
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = {"india": "India_AethrionInfinity888/settings.json", "usa": "USA_AethrionFrontier/settings.json"}


def kind(name, quote_kw):
    n = name.lower()
    if "#quiz" in n:
        return 3
    if quote_kw.lower() in n or " quotes #shorts" in n:
        return 2
    if "#documentary" in n:
        return 1
    return 0                                   # Gemini story (or anything else special)


def main():
    ch, out = sys.argv[1].lower(), Path(sys.argv[2])
    try:
        cfg = json.loads((ROOT / SETTINGS.get(ch, "")).read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    limit = int(cfg.get("youtube_max_per_run", 2))
    quote_kw = cfg.get("quote_title_keyword") or "Quotes"
    vids = sorted(out.glob("*.mp4"), key=lambda p: (kind(p.name, quote_kw), p.stat().st_mtime))
    for p in vids[:max(0, limit)]:
        print(p.name)


if __name__ == "__main__":
    main()
