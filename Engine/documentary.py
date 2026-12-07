#!/usr/bin/env python3
"""Cinematic documentary Shorts (about 60-80 s), built with the method of the open-source
"cinematic-film" Claude skill (github.com/moh4696/cinematic-skill, MIT): a hook cold open, one bridge
line back in time, then story time only moves forward; one hero image per line; big readable labels that
land on the line; real archive photos from Wikimedia Commons with their free licence and credit; nothing
invented that looks real. Deep narrator voice, low cinematic score, film finish, spoken CTA at the end.

India = Kannada (Karnataka history, places, people, legends). USA = English (American history & science).
Called from generate.py:  make_documentary(g, cfg, state, lang_key)
"""
import json
import random
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

UA = "AethrionDocumentary/1.0 (personal YouTube channel; contact via channel)"
API = "https://commons.wikimedia.org/w/api.php"
FREE = re.compile(r"public domain|\bpd\b|cc0|cc[- ]by(?:[- ]sa)?|attribution", re.I)
LOOKS = {"bw": "hue=s=0,eq=contrast=1.12:brightness=-0.03",
         "sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131,eq=contrast=1.08",
         "natural": "eq=contrast=1.06:saturation=1.05:brightness=-0.02"}
TOPICS = {
    "india": ["Hampi - the richest city of its time that fell in one day", "Kittur Rani Chennamma - the queen who fought first",
              "Sir M. Visvesvaraya and the KRS dam", "The Mysore Palace fire of 1897 and the new palace",
              "Belur and Halebidu - stone that looks like lace", "Shravanabelagola - the giant statue on the hill",
              "Tipu Sultan's rockets", "Jog Falls and the Linganamakki dam", "Badami cave temples",
              "The story of Mysore Pak", "Hoysala architecture", "Kannada script - 1500 years old",
              "Gol Gumbaz - the whispering dome", "Onake Obavva - the woman with a pestle at Chitradurga fort"],
    "usa": ["The Wright brothers' first flight", "The Golden Gate Bridge - built in the fog",
            "Apollo 13 - the 3 days that saved 3 men", "The Hoover Dam", "The Transcontinental Railroad",
            "Mount Rushmore - how they carved it", "The Statue of Liberty arrives in 214 crates",
            "The Brooklyn Bridge and Emily Roebling", "The Dust Bowl", "The first Thanksgiving - what we know",
            "Yellowstone - the first national park", "The Erie Canal"]}


def http_json(url, timeout=40):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
        return json.loads(r.read().decode())


def commons_image(query, out, used):
    """Best free-licensed photo on Wikimedia Commons for the query -> (file, credit) or (None, None)."""
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
              "gsrsearch": f"{query} filetype:bitmap", "prop": "imageinfo", "iiurlwidth": 1800,
              "iiprop": "url|size|extmetadata"}
    try:
        pages = (http_json(API + "?" + urllib.parse.urlencode(params)).get("query") or {}).get("pages") or {}
    except Exception:
        return None, None
    cands = []
    for p in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        ii = (p.get("imageinfo") or [{}])[0]
        md = ii.get("extmetadata") or {}
        lic = re.sub("<[^>]+>", "", (md.get("LicenseShortName") or {}).get("value", ""))
        if not FREE.search(lic) or ii.get("width", 0) < 900 or ii.get("thumburl") in used:
            continue
        if re.search(r"\.(svg|gif)$", p.get("title", ""), re.I) or re.search(r"logo|map of|flag|coat of arms|icon",
                                                                               p.get("title", ""), re.I):
            continue
        artist = re.sub("<[^>]+>", "", (md.get("Artist") or {}).get("value", "")).strip()[:60] or "Unknown"
        cands.append((ii["thumburl"], f"{artist} / Wikimedia Commons, {lic}"))
    for url, credit in cands[:3]:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                Path(out).write_bytes(r.read())
            used.add(url)
            return out, credit
        except Exception:
            continue
    return None, None


def script_prompt(lang_label, topic, avoid, audience):
    return f"""You are the writer of a cinematic YouTube Shorts documentary series (like a 70-second mini
Netflix documentary). Topic: {topic}. Audience: {audience}. Narration language: {lang_label} (native script,
simple spoken style). TRUE FACTS ONLY - every claim must be widely documented; if unsure, leave it out or say
"it is said". Never invent quotes. Not one of these recent films: {avoid}

Story shape: COLD OPEN (2 lines, the most dramatic moment, out of order) -> BRIDGE (1 line back in time,
e.g. "It all began in ...") -> 2-3 SECTIONS moving strictly forward in time -> TURN (the price, the twist,
short punchy lines) -> CLOSE (2 lines: pay off the cold open, then one line that lands the meaning).
12-15 lines total, about 160-200 words. One idea per line, 5-18 words, key word LAST. Write numbers as
words in "spoken". No hashtags, no emojis in lines.

Return JSON only:
{{"title": "{lang_label} title, max 50 chars, curiosity, 1 emoji",
 "title_en": "English title",
 "look": "bw for old history, sepia for royal/legend, natural for nature/science",
 "lines": [{{"spoken": "the narration line in {lang_label}",
            "label": "optional on-screen label in {lang_label}, max 4 words: a year (digits 0-9), place, name or big number - or empty",
            "image_query": "3-6 English words to find a REAL photo of exactly this line's hero on Wikimedia Commons, e.g. 'Hampi Vittala temple stone chariot'"}}],
 "fact_notes": ["one line per claim with its source type"],
 "description": "2-3 line YouTube description in {lang_label}",
 "comment_question": "short question in {lang_label} that makes people comment",
 "hashtags": ["6 topic hashtags incl. #documentary #history"]}}"""


def drone(seconds, out):
    """Original low cinematic bed: two detuned low tones + slow swell (no copyright)."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                    f"aevalsrc='0.22*sin(2*PI*55*t)+0.18*sin(2*PI*55.4*t)+0.12*sin(2*PI*82.4*t)"
                    f"+0.06*sin(2*PI*110*t)*(0.5+0.5*sin(2*PI*0.08*t))':s=44100:d={seconds:.2f}",
                    "-af", f"lowpass=f=900,aecho=0.8:0.6:120|260:0.3|0.2,afade=t=in:d=2,"
                           f"afade=t=out:st={max(1, seconds - 2.5):.2f}:d=2.5,aformat=channel_layouts=stereo",
                    "-c:a", "libmp3lame", "-b:a", "160k", str(out)], check=True)
    return out


def label_png(g, text, credit, lang_key, W, H, out, title=False):
    g._preload_text_libs()
    from PIL import Image, ImageDraw, ImageFont, features
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    font_file = g.find_font_file(lang_key) or g.find_font_file("english")
    latin = g.find_font_file("english") or font_file
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    text = (text or "").strip()
    if text:
        ff = font_file if re.search(r"[ಀ-೿ऀ-ॿ]", text) else latin
        size = int(W * (0.11 if title else 0.09))
        while size > 40:
            f = ImageFont.truetype(str(ff), size, layout_engine=layout)
            if d.textlength(text if re.search(r"[ಀ-೿]", text) else text.upper(), font=f) <= W * 0.84:
                break
            size -= 4
        t = text if re.search(r"[ಀ-೿ऀ-ॿ]", text) else text.upper()
        tw = d.textlength(t, font=f)
        y = int(H * (0.42 if title else 0.66))
        if not title:          # amber bar + dark block behind the label (readable on any photo)
            d.rectangle(((W - tw) // 2 - 36, y - 22, (W + tw) // 2 + 36, y + int(size * 1.35)), fill=(10, 10, 10, 190))
            d.rectangle(((W - tw) // 2 - 36, y - 22, (W - tw) // 2 - 24, y + int(size * 1.35)), fill=(255, 176, 0, 255))
        d.text(((W - tw) // 2 + 3, y + 4), t, font=f, fill=(0, 0, 0, 200))
        d.text(((W - tw) // 2, y), t, font=f, fill=(255, 255, 255, 255))
    if credit:                 # every real photo keeps its credit on screen (small, bottom)
        cf = ImageFont.truetype(str(latin), int(W * 0.022), layout_engine=layout)
        d.text((int(W * 0.05) + 2, H - int(H * 0.115) + 2), f"Photo: {credit}"[:90], font=cf, fill=(0, 0, 0, 200))
        d.text((int(W * 0.05), H - int(H * 0.115)), f"Photo: {credit}"[:90], font=cf, fill=(235, 235, 235, 220))
    img.save(out)
    return out


def beat_clip(g, src, is_video, dur, k, look, lab, out):
    """One shot: slow push-in or pan over the photo, graded to the film's look, label on, film grain."""
    W, H, FPS = g.W, g.H, g.FPS
    n = max(1, int(dur * FPS))
    grade = LOOKS.get(look, LOOKS["natural"])
    if is_video:
        vin = ["-stream_loop", "-1", "-i", str(src)]
        v = f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1"
    else:
        vin = ["-loop", "1", "-framerate", str(FPS), "-i", str(src)]
        mode = k % 3
        big = f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2}"
        if mode == 0:     # push in
            z = f"zoompan=z='1+0.16*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        elif mode == 1:   # pan left->right, slightly zoomed
            z = f"zoompan=z=1.18:x='(iw-iw/zoom)*on/{n}':y='ih/2-(ih/zoom/2)'"
        else:             # pull back
            z = f"zoompan=z='1.2-0.16*on/{n}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*0.4'"
        v = f"[0:v]{big},{z}:d={n}:s={W}x{H}:fps={FPS},setsar=1"
    v += (f",{grade},vignette=PI/4.2,noise=alls=3:allf=t,format=yuv420p[bg];"
          f"[1:v]format=rgba,fade=t=in:st=0.25:d=0.35:alpha=1[lb];[bg][lb]overlay=0:0,"
          f"fade=t=in:st=0:d=0.18[v]")
    g.run(["ffmpeg", "-y", "-v", "error"] + vin + ["-loop", "1", "-i", str(lab), "-filter_complex", v,
          "-map", "[v]", "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
          "-pix_fmt", "yuv420p", "-an", str(out)])
    return out


def say(g, cfg, text, lang_key, out):
    style = ("Narrate this like a deep, calm, gripping documentary narrator (Netflix style) - measured pace, "
             f"small dramatic pauses, in {g.LANGS[lang_key]['label']}: ")
    try:
        if g.gemini_tts(cfg, text, lang_key, out, voice=cfg.get("doc_voice", "Charon"), style=style):
            return out
    except Exception:
        pass
    g.make_voice(text, cfg.get("voices", {}).get(lang_key, g.LANGS[lang_key]["voice"]), out)
    return out


def make_documentary(g, cfg, state, lang_key):
    india = "India" in str(cfg.get("_ch") or "")
    lang_key = "kannada" if india else "english"
    lang = g.LANGS[lang_key]
    W, H = g.W, g.H
    pool = cfg.get("documentary_topics") or TOPICS["india" if india else "usa"]
    done = state.setdefault("doc_done", [])
    left = [t for t in pool if t not in done] or pool
    topic = left[0]
    audience = ("Kannada-speaking families and young people, proud of Karnataka" if india else
                "American families and young adults who love history")
    s = None
    for _ in range(3):
        try:
            t = g.gemini_text(cfg, script_prompt(lang["label"], topic, "; ".join(done[-10:]) or "(none)", audience))
            t = re.sub(r"^```(?:json)?|```$", "", (t or "").strip()).strip()
            s = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
            lines = [x for x in s.get("lines", []) if isinstance(x, dict) and x.get("spoken")]
            if len(lines) >= 8 and not any(g.wrong_script(x["spoken"], lang_key) for x in lines):
                s["lines"] = lines[:16]
                break
            s = None
        except Exception as e:
            g.log(f"   documentary script retry: {str(e)[:80]}")
    if not s:
        raise RuntimeError("could not write the documentary script")
    g.log(f"[doc] {topic}: {s.get('title_en') or s.get('title')} ({len(s['lines'])} lines)")
    look = s.get("look") if s.get("look") in LOOKS else "sepia"
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    with tempfile.TemporaryDirectory(prefix="doc_") as tmp:
        tmp = Path(tmp)
        used, credits, clips, auds, t_total = set(), [], [], [], 0.0
        last_img = None
        for k, ln in enumerate(s["lines"]):
            a = say(g, cfg, ln["spoken"], lang_key, tmp / f"v{k}.mp3")
            gap = 0.9 if k in (1, len(s["lines"]) - 2) else 0.4
            dur = g.media_duration(a) + gap
            img, credit = commons_image(ln.get("image_query") or topic, tmp / f"i{k}.jpg", used)
            is_video = False
            if not img:
                try:
                    vid = g.pexels_clip(cfg, ln.get("image_query") or topic, tmp / f"p{k}.mp4")
                    if vid:
                        img, credit, is_video = vid, "Pexels", True
                except Exception:
                    pass
            if not img and last_img:
                img, credit, is_video = last_img
            if not img:
                raise RuntimeError("no images found for this documentary")
            last_img = (img, credit, is_video)
            if credit and credit not in credits and credit != "Pexels":
                credits.append(credit)
            lab = label_png(g, ln.get("label", ""), credit if credit != "Pexels" else "", lang_key, W, H,
                            tmp / f"l{k}.png")
            clips.append(beat_clip(g, img, is_video, dur, k, look, lab, tmp / f"c{k}.mp4"))
            auds.append((a, t_total))
            t_total += dur
            if k == 1:    # title card after the cold open
                tl = label_png(g, s.get("title", "").replace("#", ""), "", lang_key, W, H, tmp / "title.png", title=True)
                clips.append(beat_clip(g, img, is_video, 2.0, 7, "bw", tl, tmp / "c_title.mp4"))
                t_total += 2.0
        # spoken CTA over the last shot
        cta = tmp / "cta.mp3"
        o_text = g.OUTRO.get(lang_key, g.OUTRO["english"])
        if not g.gemini_tts(cfg, o_text, lang_key, cta):
            g.make_voice(o_text, cfg.get("voices", {}).get(lang_key, lang["voice"]), cta)
        cta_s = g.media_duration(cta) + 0.6
        blank = label_png(g, "", "", lang_key, W, H, tmp / "blank.png")
        clips.append(beat_clip(g, last_img[0], last_img[2], cta_s, 2, look, blank, tmp / "c_end.mp4"))
        auds.append((cta, t_total))
        t_total += cta_s
        (tmp / "list.txt").write_text("".join(f"file '{c}'\n" for c in clips))
        g.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
               "-c", "copy", str(tmp / "video.mp4")])
        drone(t_total, tmp / "bed.mp3")
        ins, mix = [], []
        for i, (a, at) in enumerate(auds):
            ins += ["-i", str(a)]
            ms = int(at * 1000)
            mix.append(f"[{i + 2}:a]adelay={ms}|{ms},volume=1.6[n{i}]")
        graph = (";".join(mix) + ";[1:a]volume=0.55[b];[b]" + "".join(f"[n{i}]" for i in range(len(auds)))
                 + f"amix=inputs={len(auds) + 1}:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5[a]")
        g.run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp / "video.mp4"), "-i", str(tmp / "bed.mp3")] + ins + [
               "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
               "-t", f"{t_total:.2f}", "-movflags", "+faststart", str(tmp / "final.mp4")])
        tags = " ".join(["#shorts", "#documentary"] + [t for t in (s.get("hashtags") or [])
                                                       if t.lower() not in ("#shorts", "#documentary")][:1])
        name = g.safe_filename(f"{s.get('title') or topic} {tags}"[:95])
        desc = (s.get("description") or "") + "\n\nPhotos: " + "; ".join(credits[:8])
        script = {"title": s.get("title", ""), "description": desc, "hashtags": s.get("hashtags", []),
                  "comment_question": s.get("comment_question", "")}
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang_key)
        finals = []
        for od in out_dirs:
            od.mkdir(parents=True, exist_ok=True)
            part = Path(tempfile.gettempdir()) / f"doc_partial_{random.randint(1, 10**9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part)
            dst = od / f"{name}.mp4"
            shutil.move(str(part), str(dst))
            finals.append(dst)
        done.append(topic)
        state["last_documentary"] = datetime.now().strftime("%Y-%m-%d")
        try:
            g.tracker_row(cfg, {"Edition": "India" if india else "USA", "Type": "Documentary",
                                "Title": s.get("title_en") or topic, "Language": lang["label"]})
        except Exception:
            pass
        g.log(f"Documentary ready ({t_total:.0f}s): {finals[0].name if finals else '(no output folder)'}")
        return (finals[0] if finals else None), t_total
