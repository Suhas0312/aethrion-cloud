#!/usr/bin/env python3
"""
Posts finished videos as REELS to your Facebook Page and Instagram account with Meta's free official API.
Used by the cloud (GitHub Actions) after a video is made.

  python3 meta_post.py <india|usa> <folder with .mp4 files>

Needs env META_JSON = {"pages": {"<page_id>": {"name": "...", "token": "<page token>", "ig_id": "<ig id or empty>"}}}
(written by META_SETUP.command on your Mac into a private GitHub secret).
"""
import json
import re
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


def ig_copy(video, safe=False):
    """Instagram-safe copy: 1080x1920 (or 720x1280 'safe'), constant 30 fps, H.264, AAC 48 kHz stereo,
    capped bitrate, clean timestamps, no edit lists / extra tracks (big stitched Gemini videos failed before)."""
    import subprocess
    W, H, rate, buf = (720, 1280, "3500k", "7M") if safe else (1080, 1920, "6M", "12M")
    try:        # keep the file small: uploads over ~25 MB fail with "ProcessingFailedError" (seen in the logs)
        import subprocess as _sp
        dur = float(_sp.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                            capture_output=True, text=True).stdout.strip() or 0)
        if dur > 1:
            target_mb = 15 if safe else 22
            kbps = int(max(900, min(int(rate.rstrip("k").replace("M", "000")), (target_mb * 8000) / dur - 140)))
            rate, buf = f"{kbps}k", f"{kbps * 2}k"
    except Exception:
        pass
    import hashlib
    import tempfile
    tag = hashlib.md5(str(video).encode()).hexdigest()[:10]   # never write next to the source (Drive folders!)
    out = Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir()) / f"ig_{tag}{'_safe' if safe else ''}.mp4"
    if not out.exists():
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,"
              f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps=30,format=yuv420p")
        has_audio = bool(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                                         "stream=index", "-of", "csv=p=0", str(video)],
                                        capture_output=True, text=True).stdout.strip())
        cmd = ["ffmpeg", "-y", "-v", "error", "-fflags", "+genpts", "-i", str(video)]
        if not has_audio:
            cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        cmd += ["-map", "0:v:0", "-map", "0:a:0" if has_audio else "1:a:0", "-dn", "-sn", "-map_metadata", "-1",
                "-vf", vf, "-c:v", "libx264", "-profile:v", "high", "-level", "4.1", "-preset", "veryfast",
                "-crf", "23" if safe else "21", "-maxrate", rate, "-bufsize", buf, "-g", "60", "-keyint_min", "30", "-sc_threshold", "0",
                "-r", "30", "-vsync", "cfr", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k",
                "-af", "aresample=async=1:first_pts=0", "-shortest", "-avoid_negative_ts", "make_zero",
                "-use_editlist", "0", "-movflags", "+faststart", "-f", "mp4", str(out)]
        subprocess.run(cmd, check=True)
        mb = out.stat().st_size / 1e6
        print(f"[meta]   Instagram copy {'(safe 720p)' if safe else '(1080p)'}: {mb:.1f} MB")
    return out


def fb_source(vid, token, wait=240):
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
    for _ in range(36):                                   # Instagram processes the video (up to ~6 min)
        st = call(f"{G}/{cid}?fields=status_code,status&access_token={urllib.parse.quote(token)}")
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"processing step: Instagram could not process the video: {st.get('status')}")
        time.sleep(10)
    return call(f"{G}/{ig_id}/media_publish", {"creation_id": cid, "access_token": token})["id"]


def ig_reel_url(ig_id, token, url, caption):
    caption = ig_caption(caption)
    c = call(f"{G}/{ig_id}/media", {"media_type": "REELS", "video_url": url, "caption": caption,
                                    "share_to_feed": "true", "access_token": token})
    return ig_wait_publish(ig_id, token, c["id"])


def ig_caption(caption, keep=5):
    """Instagram allows max 5 hashtags per post (since Dec 2025): keep the first 5 (the best ones come first)."""
    import re as _re
    n = [0]

    def keep_tag(m):
        n[0] += 1
        return m.group(0) if n[0] <= keep else ""
    return _re.sub(r"[ \t]*#[\w]+", keep_tag, caption).rstrip()


def ig_reel(ig_id, token, video, caption, safe=False):
    caption = ig_caption(caption)
    video = ig_copy(video, safe)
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


def retry_dir(ch):
    """Drive folder where Instagram posts that failed wait for the next run (AethrionVeoClips/_ig_retry/<ch>)."""
    base = os.environ.get("AETHRION_VEO") or str(Path.home() / "gdrive" / "AethrionVeoClips")
    d = Path(base) / "_ig_retry" / ch
    try:
        d.mkdir(parents=True, exist_ok=True)
        return d
    except Exception:
        return None


def park_for_retry(ch, video, caption):
    import shutil
    d = retry_dir(ch)
    if not d:
        return
    try:
        src = ig_copy(video, safe=True)
        shutil.copyfile(src, d / f"{video.stem}.mp4")
        (d / f"{video.stem}.txt").write_text(caption, encoding="utf-8")
        print(f"[meta] Instagram: saved '{video.stem[:50]}' to retry in the next run")
    except Exception as e:
        print(f"[meta] could not save for retry: {str(e)[:150]}")


def retry_parked(ch, ig_id, token):
    """Earlier Instagram failures get another chance (up to 2 per run, max 3 runs each)."""
    d = retry_dir(ch)
    if not d or not ig_id:
        return
    for v in sorted(d.glob("*.mp4"))[:2]:
        cap_f, cnt_f = v.with_suffix(".txt"), v.with_suffix(".tries")
        tries = int(cnt_f.read_text()) if cnt_f.exists() else 0
        cap = cap_f.read_text(encoding="utf-8") if cap_f.exists() else v.stem
        try:
            pid = ig_reel(ig_id, token, v, cap, safe=True)
            print(f"[meta] Instagram reel posted (retry from earlier run): {v.stem[:60]} (id {pid})")
            for f in (v, cap_f, cnt_f):
                f.unlink(missing_ok=True)
        except Exception as e:
            print(f"[meta] Instagram retry {tries + 1}/3 failed for {v.stem[:40]}: {str(e)[:300]}")
            if tries + 1 >= 3:
                for f in (v, cap_f, cnt_f):
                    f.unlink(missing_ok=True)
            else:
                cnt_f.write_text(str(tries + 1))


def backfill(ch, ig_id, token):
    """Posts to Instagram older story videos that only reached YouTube/Facebook (list in ig_backfill.json)."""
    d, posting = retry_dir(ch), os.environ.get("AETHRION_POSTING")
    if not d or not ig_id or not posting:
        return
    try:
        wanted = json.loads((HERE / "ig_backfill.json").read_text(encoding="utf-8")).get(ch) or []
    except Exception:
        return
    done_f = d / "backfilled.txt"
    done = set(done_f.read_text(encoding="utf-8").splitlines()) if done_f.exists() else set()
    for w in wanted:
        if w in done:
            continue
        hits = sorted(Path(posting).glob(f"{w}*.mp4"))
        if not hits:
            print(f"[meta] backfill: '{w}' not found in the posting folder")
            continue
        v = hits[0]
        cap = v.stem
        for cf in (Path(posting).parent / "Aethrion_post_captions" / f"{v.stem}.txt",):
            if cf.exists():
                cap = cf.read_text(encoding="utf-8")[:2100]
        try:
            pid = ig_reel(ig_id, token, v, cap, safe=False)
        except Exception as e:
            print(f"[meta] backfill 1080p failed ({str(e)[:200]}) - trying 720p")
            try:
                pid = ig_reel(ig_id, token, v, cap, safe=True)
            except Exception as e2:
                print(f"[meta] backfill failed for {w}: {str(e2)[:300]}")
                return
        print(f"[meta] Instagram reel posted (older story): {v.stem[:60]} (id {pid})")
        with open(done_f, "a", encoding="utf-8") as f:
            f.write(w + "\n")
        return                                     # one older story per run


def first_comment(name, post_id, token, cap):
    """Post the video's question as the first comment, so people reply (more comments = more reach).
    Needs the page token's comment permission; if it is missing we just skip quietly."""
    q = next((l[1:].strip() for l in cap.splitlines() if l.startswith("💬")), "")
    if not q or not post_id:
        return
    try:
        call(f"{G}/{post_id}/comments", {"message": f"💬 {q} 👇", "access_token": token}, timeout=60)
        print(f"[meta] {name}: first comment added")
    except Exception as e:
        print(f"[meta] {name}: first comment skipped ({str(e)[:120]})")


def main():
    ch, folder = sys.argv[1], Path(sys.argv[2])
    cfg = json.loads(os.environ.get("META_JSON") or "{}").get("pages", {})
    page = cfg.get(PAGES[ch])
    if not page:
        print(f"[meta] {ch}: page not connected yet - skipping Facebook/Instagram (Zapier still posts there)")
        return
    vids = sorted(folder.glob("*.mp4"))
    if ch == "usa":                                       # never post Kannada/Hindi videos on the USA pages
        bad = [v for v in vids if re.search(r"[\u0900-\u0DFF]", v.name)]
        for v in bad:
            print(f"[meta] USA: skipped non-English video {v.name[:50]}")
        vids = [v for v in vids if v not in bad]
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
                    if name == "Instagram":               # 2nd try: smaller 720p copy (fixes ProcessingFailedError)
                        pid = fn(target, page["token"], v, cap, safe=attempt == 1)
                    else:
                        pid = fn(target, page["token"], v, cap)
                    print(f"[meta] {name} reel posted: {v.name[:60]} (id {pid})")
                    ok = True
                    first_comment(name, pid, page["token"], cap)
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
            if not ok and name == "Instagram":
                park_for_retry(ch, v, cap)
            if not ok:
                fails += 1
    try:                                   # older failures AFTER today's new posts
        retry_parked(ch, page.get("ig_id"), page["token"])
        backfill(ch, page.get("ig_id"), page["token"])
    except Exception as e:
        print(f"[meta] retry queue: {str(e)[:150]}")
    if errors and fails:
        Path(os.environ.get("RUNNER_TEMP", "/tmp"), "meta_errors.txt").write_text("\n".join(errors[-6:]), encoding="utf-8")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
