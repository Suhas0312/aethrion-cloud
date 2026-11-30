#!/usr/bin/env python3
"""
Posts finished videos as REELS to your Facebook Page and Instagram account with Meta's free official API.
Used by the cloud (GitHub Actions) after a video is made.

  python3 meta_post.py <india|usa> <folder with .mp4 files>

Needs env META_JSON = {"pages": {"<page_id>": {"name": "...", "token": "<page token>", "ig_id": "<ig id or empty>"}}}
(written by META_SETUP.command on your Mac into a private GitHub secret).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
V = os.environ.get("META_API_VERSION", "v23.0")
G = f"https://graph.facebook.com/{V}"
PAGES = {"india": "1489339687590141", "usa": "1512822025240957"}
PROFILE = {"india": "India_AethrionInfinity888", "usa": "USA_AethrionFrontier"}


def call(url, data=None, headers=None, method=None, timeout=600):
    body = None
    if isinstance(data, dict):
        body = urllib.parse.urlencode(data).encode()
    elif isinstance(data, (bytes, bytearray)):
        body = data
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method or ("POST" if body is not None else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:400]}")


def caption_for(ch, video):
    kit = HERE.parent / PROFILE[ch] / "post_captions" / f"{video.stem}.txt"
    if kit.exists():
        return kit.read_text(encoding="utf-8")[:2100]
    return video.stem


def fb_reel(page_id, token, video, caption):
    video = ig_copy(video)              # Facebook also re-compresses big 2K files badly - send a clean 1080p copy
    start = call(f"{G}/{page_id}/video_reels", {"upload_phase": "start", "access_token": token})
    vid, up = start["video_id"], start.get("upload_url") or f"https://rupload.facebook.com/video-upload/{V}/{start['video_id']}"
    data = video.read_bytes()
    call(up, data, {"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data)),
                    "Content-Type": "application/octet-stream"})
    call(f"{G}/{page_id}/video_reels", {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                       "description": caption, "access_token": token})
    return vid


def ig_copy(video):
    """Instagram-safe copy: 1080x1920, 30 fps, H.264 high, AAC 48 kHz, <= 8 Mbit/s."""
    import subprocess
    out = video.with_name(video.stem + "_ig.mp4.tmp")
    if not out.exists():
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", "scale=1080:1920:flags=lanczos,fps=30",
                        "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-preset", "medium",
                        "-crf", "18", "-maxrate", "10M", "-bufsize", "20M", "-tune", "film", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                        "-b:a", "128k", "-movflags", "+faststart", "-f", "mp4", str(out)], check=True)
    return out


def fb_source(vid, token, wait=420):
    """Public file URL of a Facebook video we just posted (Instagram can fetch it from there)."""
    for _ in range(wait // 15):
        try:
            d = call(f"{G}/{vid}?fields=source,status&access_token={urllib.parse.quote(token)}")
            if d.get("source"):
                return d["source"]
        except Exception as e:
            print(f"[meta]   waiting for Facebook copy: {str(e)[:120]}")
        time.sleep(15)
    return ""


def ig_wait_publish(ig_id, token, cid):
    for _ in range(60):                                   # Instagram processes the video (up to ~10 min)
        st = call(f"{G}/{cid}?fields=status_code,status&access_token={urllib.parse.quote(token)}")
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"processing step: Instagram could not process the video: {st.get('status')}")
        time.sleep(10)
    return call(f"{G}/{ig_id}/media_publish", {"creation_id": cid, "access_token": token})["id"]


def ig_reel_url(ig_id, token, url, caption):
    c = call(f"{G}/{ig_id}/media", {"media_type": "REELS", "video_url": url, "caption": caption,
                                    "share_to_feed": "true", "access_token": token})
    return ig_wait_publish(ig_id, token, c["id"])


def ig_reel(ig_id, token, video, caption):
    video = ig_copy(video)
    c = call(f"{G}/{ig_id}/media", {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
                                    "share_to_feed": "true", "access_token": token})
    cid = c["id"]
    up = c.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{V}/{cid}"
    data = video.read_bytes()
    try:
        call(up, data, {"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(data)),
                        "Content-Type": "application/octet-stream"})
    except Exception as e:
        raise RuntimeError(f"upload step: {e}")
    return ig_wait_publish(ig_id, token, cid)


def main():
    ch, folder = sys.argv[1], Path(sys.argv[2])
    cfg = json.loads(os.environ.get("META_JSON") or "{}").get("pages", {})
    page = cfg.get(PAGES[ch])
    if not page:
        print(f"[meta] {ch}: page not connected yet - skipping Facebook/Instagram (Zapier still posts there)")
        return
    vids = sorted(folder.glob("*.mp4"))
    fails, errors = 0, []
    if not page.get("ig_id"):
        errors.append("Instagram account is not linked to the page in META_JSON - re-run META_SETUP.command")
    for v in vids:
        cap = caption_for(ch, v)
        fb_vid = None
        for name, fn, target in (("Facebook", fb_reel, PAGES[ch]), ("Instagram", ig_reel, page.get("ig_id"))):
            if not target:
                continue
            ok = False
            for attempt in range(2):
                try:
                    pid = fn(target, page["token"], v, cap)
                    print(f"[meta] {name} reel posted: {v.name[:60]} (id {pid})")
                    ok = True
                    if name == "Facebook":
                        fb_vid = pid
                    break
                except Exception as e:
                    print(f"[meta] {name} try {attempt + 1} failed: {str(e)[:400]}")
                    errors.append(f"{name}: {str(e)[:200]}")
                    time.sleep(20)
            if not ok and name == "Instagram" and fb_vid:       # plan B: Instagram fetches the Facebook copy
                try:
                    url = fb_source(fb_vid, page["token"])
                    if url:
                        pid = ig_reel_url(target, page["token"], url, cap)
                        print(f"[meta] Instagram reel posted (via the Facebook copy): {v.name[:60]} (id {pid})")
                        ok = True
                except Exception as e:
                    print(f"[meta] Instagram plan B failed: {str(e)[:400]}")
                    errors.append(f"Instagram plan B: {str(e)[:200]}")
            if not ok:
                fails += 1
    if errors and fails:
        Path(os.environ.get("RUNNER_TEMP", "/tmp"), "meta_errors.txt").write_text("\n".join(errors[-6:]), encoding="utf-8")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
