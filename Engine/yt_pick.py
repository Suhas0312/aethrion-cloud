#!/usr/bin/env python3
"""AETHRION - decide which videos go to YouTube in this run, and which wait for the next day.

YouTube (through Zapier) accepts only about 5 uploads a day for BOTH channels together; extra uploads
get "throttled" and sit "On hold". So each run sends only a few videos to YouTube and the rest wait in a
queue (Drive > AethrionVeoClips/_yt_queue/<channel>) and go up on the following days.
Instagram + Facebook still get EVERY new video straight away (meta_post.py) - the queue is YouTube only.

Order:  1. today's NEW Gemini story / documentary / cartoon (fresh, best videos)
        2. videos waiting in the queue (oldest first; stories/documentaries before quotes before quizzes)
        3. today's other new videos
How many per run: "youtube_max_per_run" (default 2). Queue size: "youtube_queue_max" (default 8) - when the
queue is full, the oldest quizzes/quotes leave it (they are already on Instagram + Facebook).

Usage: python3 Engine/yt_pick.py <india|usa> <new videos folder> <queue folder>
Prints lines:  SEND<TAB>path | QUEUE<TAB>path | DROP<TAB>path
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
    if "#documentary" in n or "#cartoon" in n or "#comedy" in n or "#learnkannada" in n or "#devotional" in n:
        return 1
    return 0                                   # Gemini story (or anything else special)


def main():
    ch, new_dir = sys.argv[1].lower(), Path(sys.argv[2])
    q_dir = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    try:
        cfg = json.loads((ROOT / SETTINGS.get(ch, "")).read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    limit = max(0, int(cfg.get("youtube_max_per_run", 2)))
    # Zapier FREE plan = 100 uploads a month for both channels. From the day the trial ends, send only
    # "youtube_max_per_run_free" (1) per run: 2 channels x 1 x 31 days = 62, safely under 100.
    import datetime as _d
    free_from = str(cfg.get("zapier_free_from", "2027-01-11"))
    today = (_d.datetime.now(_d.timezone.utc) + _d.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")
    if free_from and today >= free_from:
        limit = min(limit, max(0, int(cfg.get("youtube_max_per_run_free", 1))))
    q_max = max(0, int(cfg.get("youtube_queue_max", 8)))
    kw = cfg.get("quote_title_keyword") or "Quotes"

    new = [p for p in sorted(new_dir.glob("*.mp4"))]
    queued = [p for p in sorted(q_dir.glob("*.mp4"))] if q_dir and q_dir.is_dir() else []
    new_names = {p.name for p in new}
    queued = [p for p in queued if p.name not in new_names]          # never the same video twice

    def rank(p, is_new):
        k = kind(p.name, kw)
        if is_new and k <= 1:
            grp = 0
        elif not is_new:
            grp = 1
        else:
            grp = 2
        return (grp, k, p.stat().st_mtime)

    cands = sorted([(rank(p, True), p, True) for p in new] + [(rank(p, False), p, False) for p in queued],
                   key=lambda x: x[0])
    send, rest = cands[:limit], cands[limit:]
    for _, p, _ in send:
        print(f"SEND\t{p}")
    # Make.com (free plan): uploads a small (<5 MB) copy of the next few videos straight to YouTube
    mk = max(0, int(cfg.get("make_max_per_run", 0))) if cfg.get("make_enabled") else 0
    mk_send, rest = rest[:mk], rest[mk:]
    for _, p, _ in mk_send:
        print(f"MAKE\t{p}")
    # what is left waits in the queue - keep the most valuable (stories > docs > quotes > quizzes), newest first
    rest.sort(key=lambda x: (kind(x[1].name, kw), -x[1].stat().st_mtime))
    for i, (_, p, is_new) in enumerate(rest):
        if i < q_max:
            if is_new:
                print(f"QUEUE\t{p}")
        elif not is_new:
            print(f"DROP\t{p}")
        # (a NEW video beyond the queue size simply is not queued - it is on Instagram + Facebook already)


if __name__ == "__main__":
    main()
