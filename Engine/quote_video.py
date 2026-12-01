#!/usr/bin/env python3
"""Text-quote Shorts: an original short quote (love, life, motivation, funny, friendship, emotions...)
over a calm moving background with soft original background music, plus the spoken follow line at the end.
Called from generate.py:  make_quote_video(g, cfg, state, lang_key)   (g = the generate module)."""
import json
import random
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

MOODS = ["love", "life", "motivation", "funny", "friendship", "emotional", "family", "self-respect",
         "hope", "childhood memories"]

NOTE = {"C3": 130.81, "D3": 146.83, "E3": 164.81, "F3": 174.61, "G3": 196.0, "A3": 220.0, "B3": 246.94,
        "C4": 261.63, "D4": 293.66, "E4": 329.63, "F4": 349.23, "G4": 392.0, "A4": 440.0, "B4": 493.88,
        "C5": 523.25, "D5": 587.33, "E5": 659.25, "G5": 783.99, "A5": 880.0}
MAJOR = [["C3", "E4", "G4", "C5"], ["A3", "C4", "E4", "A4"], ["F3", "A4", "C5", "E5"], ["G3", "B4", "D5", "G5"]]
MINOR = [["A3", "C4", "E4", "A4"], ["F3", "A4", "C5", "E5"], ["C3", "E4", "G4", "C5"], ["G3", "B4", "D5", "G5"]]
STYLE = {   # mood -> (chords, seconds per note, note length, volume)
    "love": (MAJOR, 0.55, 1.8, 0.22), "life": (MINOR, 0.6, 2.0, 0.22), "motivation": (MAJOR, 0.32, 1.0, 0.2),
    "funny": (MAJOR, 0.25, 0.22, 0.24), "friendship": (MAJOR, 0.42, 1.3, 0.2), "emotional": (MINOR, 0.7, 2.2, 0.22),
    "family": (MAJOR, 0.5, 1.6, 0.2), "self-respect": (MINOR, 0.45, 1.4, 0.2), "hope": (MAJOR, 0.5, 1.6, 0.2),
    "childhood memories": (MAJOR, 0.5, 1.5, 0.2)}


def make_music(mood, seconds, out):
    """Original soft piano-like arpeggio + pad, made from scratch with ffmpeg (no copyright)."""
    chords, step, length, vol = STYLE.get(mood, STYLE["life"])
    ins, parts, t, k = [], [], 0.0, 0
    pattern = [0, 1, 2, 3, 2, 1]
    while t < seconds:
        chord = chords[int(t // (step * 6)) % len(chords)]
        n = chord[pattern[k % len(pattern)]]
        ins += ["-f", "lavfi", "-i", f"sine=f={NOTE[n]}:d={length:.2f}"]
        parts.append((len(parts), t))
        t += step
        k += 1
    for ci, chord in enumerate(chords * 4):                       # soft pad under the notes
        start = ci * step * 6
        if start >= seconds:
            break
        ins += ["-f", "lavfi", "-i", f"sine=f={NOTE[chord[0]] / 2:.2f}:d={step * 6 + 1:.2f}"]
        parts.append((len(parts), start, "pad"))
    fl = []
    for p in parts:
        i, start = p[0], p[1]
        d = int(start * 1000)
        if len(p) == 3:
            fl.append(f"[{i}:a]afade=t=in:d=0.8,afade=t=out:st={step * 6 - 0.2:.2f}:d=1.2,volume=0.5,adelay={d}|{d}[a{i}]")
        else:
            fl.append(f"[{i}:a]afade=t=in:d=0.01,afade=t=out:st=0.05:d={length - 0.05:.2f},adelay={d}|{d}[a{i}]")
    fl.append("".join(f"[a{p[0]}]" for p in parts) + f"amix=inputs={len(parts)}:normalize=0,volume={vol},"
              f"aecho=0.8:0.7:60|180:0.35|0.2,lowpass=f=4500,afade=t=out:st={max(1, seconds - 2):.2f}:d=2,"
              f"atrim=0:{seconds:.2f},aformat=channel_layouts=stereo:sample_rates=44100[m]")
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", ";".join(fl), "-map", "[m]",
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    return out


def quote_prompt(lang_label, mood, avoid, audience):
    return f"""Write ONE original short quote post for Instagram/YouTube Shorts about: {mood}.
Audience: {audience}. Language: {lang_label} only (natural, simple, how people really talk - native script).
Rules: ORIGINAL words (never copy a famous quote, never name or attribute it to a real person), 8-22 words,
2-4 short lines that hit the heart or make people smile, something people want to SHARE with a friend or
partner and SAVE. Funny ones must be gently funny and relatable. No hashtags inside the quote.
Do not repeat these earlier quotes: {avoid}
Return JSON only:
{{"lines": ["line 1", "line 2", "..."], "title": "{lang_label} title, max 45 chars, 1 emoji",
 "title_en": "English title", "bg_query": "2-4 English words for a calm, beautiful vertical stock video background
 that matches the mood (e.g. 'sunset ocean waves', 'rain window night', 'friends walking beach')",
 "comment_question": "short question in {lang_label} that makes people comment",
 "hashtags": ["5-7 hashtags that fit this mood and language, plus #quotes"]}}"""


def render_text_png(g, lines, lang_key, W, H, out, brand):
    g._preload_text_libs()
    from PIL import Image, ImageDraw, ImageFont, features
    font_file = g.find_font_file(lang_key) or g.find_font_file("english")
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    if layout == ImageFont.Layout.BASIC and lang_key != "english":
        raise RuntimeError("text shaping (raqm) missing - cannot draw this script nicely")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    size = int(W * 0.075)
    maxw = int(W * 0.84)

    def wrap(f, text):
        words, rows, cur = text.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= maxw or not cur:
                cur = t
            else:
                rows.append(cur)
                cur = w
        return rows + ([cur] if cur else [])

    while True:
        f = ImageFont.truetype(str(font_file), size, layout_engine=layout)
        rows = [r for line in lines for r in wrap(f, line)]
        lh = int(size * 1.45)
        if lh * len(rows) < H * 0.55 or size < 40:
            break
        size -= 4
    y = (H - lh * len(rows)) // 2 - int(H * 0.04)
    for r in rows:
        w = d.textlength(r, font=f)
        x = (W - w) // 2
        for dx, dy in ((3, 3), (2, 2)):
            d.text((x + dx, y + dy), r, font=f, fill=(0, 0, 0, 170))
        d.text((x, y), r, font=f, fill=(255, 255, 255, 255))
        y += lh
    bf = ImageFont.truetype(str(g.find_font_file("english") or font_file), int(W * 0.032), layout_engine=layout)
    bw = d.textlength(brand, font=bf)
    d.text(((W - bw) // 2, H - int(H * 0.16)), brand, font=bf, fill=(255, 255, 255, 190))
    img.save(out)
    return out


def make_quote_video(g, cfg, state, lang_key):
    cycle = [l for l in (cfg.get("quote_langs") or []) if l in g.LANGS]
    if cycle:                                    # e.g. one post Kannada, the next English
        j = state.get("next_quote_lang", 0) % len(cycle)
        lang_key = cycle[j]
        state["next_quote_lang"] = j + 1
    lang = g.LANGS[lang_key]
    g.log(f"[quote] language this time: {lang['label']}")
    W, H = g.W, g.H
    moods = cfg.get("quote_moods") or MOODS
    i = state.get("next_quote_mood", 0) % len(moods)
    mood = moods[i]
    state["next_quote_mood"] = i + 1
    india = "India" in str(cfg.get("_ch") or "")
    audience = ("Indian (Kannada-speaking) families and young people" if india else
                "American young adults and families")
    avoid = "; ".join((state.get("quotes") or [])[-30:]) or "(none)"
    q = None
    for _ in range(3):
        try:
            t = g.gemini_text(cfg, quote_prompt(lang["label"], mood, avoid, audience))
            t = re.sub(r"^```(?:json)?|```$", "", (t or "").strip()).strip()
            q = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
            if q.get("lines") and not any(g.wrong_script(x, lang_key) for x in q["lines"]):
                break
            q = None
        except Exception as e:
            g.log(f"   quote writing retry: {str(e)[:80]}")
    if not q:
        raise RuntimeError("could not write a quote today")
    g.log(f"[quote] {mood}: {' / '.join(q['lines'])}")
    state.setdefault("quotes", []).append(" ".join(q["lines"]))
    brand = cfg.get("brand_hashtag", "#Aethrion").lstrip("#")
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    for d in out_dirs:
        d.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="quote_") as tmp:
        tmp = Path(tmp)
        words = sum(len(x.split()) for x in q["lines"])
        read = max(8.0, min(14.0, 3.5 + words * 0.5))
        # spoken follow line at the end (voice only)
        cta = tmp / "cta.mp3"
        o_text = g.OUTRO.get(lang_key, g.OUTRO["english"])
        try:
            ok = g.gemini_tts(cfg, o_text, lang_key, cta)
        except Exception:
            ok = False
        if not ok:
            g.make_voice(o_text, cfg.get("voices", {}).get(lang_key, lang["voice"]), cta)
        cta_s = g.media_duration(cta)
        total = read + cta_s + 0.6
        make_music(mood, total, tmp / "music.mp3")
        bg = None
        try:
            bg = g.pexels_clip(cfg, q.get("bg_query") or mood, tmp / "bg.mp4")
        except Exception as e:
            g.log(f"   background search failed: {str(e)[:80]}")
        render_text_png(g, q["lines"], lang_key, W, H, tmp / "text.png", f"@{brand}")
        if bg:
            vin = ["-stream_loop", "-1", "-i", str(bg)]
            vbg = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                   f"eq=brightness=-0.18:saturation=0.9,boxblur=2:1,fps={g.FPS},setsar=1[bg]")
        else:
            vin = ["-f", "lavfi", "-i", f"color=c=0x1d2340:s={W}x{H}:r={g.FPS}"]
            vbg = "[0:v]format=yuv420p[bg]"
        graph = (f"{vbg};[1:v]format=rgba,fade=t=in:st=0.3:d=1.2:alpha=1[tx];[bg][tx]overlay=0:0[v];"
                 f"[3:a]adelay={int(read * 1000)}|{int(read * 1000)},volume=1.5,apad[c];"
                 f"[2:a]volume='if(lt(t,{read:.2f}),1.0,0.45)':eval=frame[m];[m][c]amix=inputs=2:duration=first:normalize=0,"
                 f"loudnorm=I=-14:TP=-1.5[a]")
        g.run(["ffmpeg", "-y", "-v", "error"] + vin + ["-loop", "1", "-i", str(tmp / "text.png"),
              "-i", str(tmp / "music.mp3"), "-i", str(cta), "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
              "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-maxrate", "12M",
              "-bufsize", "24M", "-pix_fmt", "yuv420p", "-r", str(g.FPS), "-c:a", "aac", "-b:a", "192k",
              "-movflags", "+faststart", str(tmp / "final.mp4")])
        tags = " ".join(["#shorts"] + [t for t in (q.get("hashtags") or []) if t.lower() != "#shorts"][:2])
        name = g.safe_filename(f"{q.get('title') or mood} {tags}"[:95])
        script = {"title": q.get("title", ""), "description": "\n".join(q["lines"]),
                  "hashtags": q.get("hashtags", []), "comment_question": q.get("comment_question", "")}
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang_key)
        finals = []
        for od in out_dirs:
            dst = od / f"{name}.mp4"
            n = 2
            while dst.exists():
                dst = od / f"{name} ({n}).mp4"
                n += 1
            part = Path(tempfile.gettempdir()) / f"quote_partial_{random.randint(1, 10**9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part)
            shutil.move(str(part), str(dst))
            finals.append(dst)
        g.log(f"Quote video ready ({total:.0f}s): {finals[0].name if finals else '(no output folder)'}")
        return (finals[0] if finals else None), total
