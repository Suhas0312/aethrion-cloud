#!/usr/bin/env python3
"""Clean YouTube title from a video file name: no '.mp4', max 3 hashtags, max 100 characters."""
import re
import sys

n = re.sub(r"\.mp4$", "", sys.argv[1].rsplit("/", 1)[-1])
n = re.sub(r" \(\d+\)$", "", n)
base = n.split("#")[0].strip()
tags = [t for t in re.findall(r"#\w+", n) if t == "#shorts" or not re.search(re.escape(t) + r" [a-z]", n)]
tags = list(dict.fromkeys(["#shorts"] + tags))[:3]
print((base + " " + " ".join(tags)).strip()[:100])
