#!/usr/bin/env python3
"""Print the file names in the YouTube Drive folder that belong to the old 'On hold' backlog (yt_backlog.json).
Usage: rclone lsf gdrive:<folder> | python3 Engine/yt_backlog.py <india|usa>"""
import json, sys, unicodedata
from pathlib import Path
n = lambda t: unicodedata.normalize("NFC", t).strip().lower()
keys = [n(k) for k in json.loads((Path(__file__).parent / "yt_backlog.json").read_text(encoding="utf-8")).get(sys.argv[1].lower(), [])]
for line in sys.stdin:
    f = line.rstrip("\n")
    if f.lower().endswith(".mp4") and any(n(f).startswith(k) for k in keys):
        print(f)
