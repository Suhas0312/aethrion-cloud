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

MOODS = ["kids learning", "leadership", "work and career", "business wisdom", "learning every day",
         "opportunities", "kindness and social service", "love", "life", "motivation", "funny", "friendship", "emotional", "family", "self-respect",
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

STYLE["kids learning"] = (MAJOR, 0.4, 1.2, 0.2)
STYLE["leadership"] = (MINOR, 0.45, 1.4, 0.2)
STYLE["work and career"] = (MAJOR, 0.38, 1.1, 0.2)
STYLE["business wisdom"] = (MINOR, 0.42, 1.3, 0.2)
STYLE["learning every day"] = (MAJOR, 0.45, 1.3, 0.2)
STYLE["opportunities"] = (MAJOR, 0.34, 1.0, 0.2)
STYLE["kindness and social service"] = (MAJOR, 0.5, 1.6, 0.2)


def make_music(mood, seconds, out):
    """Original soft piano-like arpeggio + pad, made from scratch with ffmpeg (no copyright)."""
    chords, step, length, vol = STYLE.get(mood, STYLE["life"])
    ins, parts, t, k = [], [], 0.0, 0
    pattern = [0, 1, 2, 3, 2, 1]
    while t < seconds:
        chord = chords[int(t // (step * 6)) % len(chords)]
        n = chord[pattern[k % len(pattern)]]
        f0 = NOTE[n]                                   # soft piano-like tone: harmonics + natural decay
        ins += ["-f", "lavfi", "-i", f"aevalsrc='(sin(2*PI*{f0}*t)+0.45*sin(4*PI*{f0}*t)+0.18*sin(6*PI*{f0}*t)"
                                      f"+0.08*sin(8*PI*{f0}*t))*exp(-2.6*t)*0.6':s=44100:d={length + 0.6:.2f}"]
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
            fl.append(f"[{i}:a]afade=t=in:d=0.005,adelay={d}|{d}[a{i}]")
    fl.append("".join(f"[a{p[0]}]" for p in parts) + f"amix=inputs={len(parts)}:normalize=0,volume={vol},"
              f"aecho=0.8:0.7:60|180:0.35|0.2,lowpass=f=4500,afade=t=out:st={max(1, seconds - 2):.2f}:d=2,"
              f"atrim=0:{seconds:.2f},aformat=channel_layouts=stereo:sample_rates=44100[m]")
    subprocess.run(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", ";".join(fl), "-map", "[m]",
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    return out


CHARACTERS = {   # who says the quote -> fits the mood (the voice matches the character)
    "kids learning": ["a cheerful school teacher", "a friendly science teacher", "a wise grandfather"],
    "leadership": ["an experienced team leader", "a respected school principal", "a calm army veteran"],
    "work and career": ["a senior engineer mentoring a junior", "a hard-working father", "a supportive manager"],
    "business wisdom": ["a small shop owner", "a successful self-made businesswoman", "an old village trader"],
    "learning every day": ["a curious grandmother", "a college lecturer", "an older sister"],
    "opportunities": ["a career mentor", "an older brother", "a young woman who started from zero"],
    "kindness and social service": ["a village volunteer", "a nurse", "a grandmother who helps neighbours"],
    "love": ["a young man to his love", "a young woman to her love", "a husband after 30 years of marriage"],
    "life": ["a wise grandfather", "a grandmother", "an old teacher"],
    "motivation": ["a strict but loving father", "a coach", "an older brother"],
    "funny": ["a naughty little boy", "a cheeky little girl", "a funny grandmother", "a lazy best friend"],
    "friendship": ["a best friend (boy)", "a best friend (girl)"],
    "emotional": ["a mother", "a father", "a daughter who moved to the city"],
    "family": ["a mother", "a grandmother", "a father"],
    "hope": ["a little girl", "a grandmother", "a young man"],
    "self-respect": ["a strong young woman", "a calm father"],
    "childhood memories": ["a 90s kid now grown up", "a little boy", "a grandfather"]}

# Gemini voices: (female?, age) -> voice name
VOICES = {("f", "child"): "Leda", ("m", "child"): "Fenrir", ("f", "young"): "Aoede", ("m", "young"): "Achird",
          ("f", "adult"): "Sulafat", ("m", "adult"): "Orus", ("f", "old"): "Gacrux", ("m", "old"): "Algenib"}
EDGE = {"kannada": {"f": "kn-IN-SapnaNeural", "m": "kn-IN-GaganNeural"},
        "english": {"f": "en-US-AvaNeural", "m": "en-US-AndrewNeural"},
        "hindi": {"f": "hi-IN-SwaraNeural", "m": "hi-IN-MadhurNeural"}}


MOOD_RULES = {
    "kids learning": "This one is a KIDS EDUCATION post: ONE true, simple, surprising fact or lesson a child can learn "
                     "in 10 seconds (science, nature, space, the body, maths trick, good habits, Indian/Karnataka "
                     "or world general knowledge). It must be 100% correct. The hook can be 'Did you know?' style.",
    "leadership": "Practical leadership wisdom (how good leaders listen, take blame, give credit, stay calm).",
    "work and career": "Practical work and career advice people can use tomorrow (skills, discipline, interviews, "
                       "respect at work). No fake job offers, no salaries, no company names.",
    "business wisdom": "Simple, true business and money-management wisdom for small business owners and beginners "
                       "(customers, saving, patience, honesty). No get-rich-quick claims, no investment advice.",
    "learning every day": "Why learning never stops - one small learning habit people can start today.",
    "opportunities": "How to spot and grab opportunities (skills, courage, networking, free learning). Never "
                     "invent schemes, links, government programmes or job openings.",
    "kindness and social service": "Kindness, helping others and serving society - one small act anyone can do.",
}


def quote_prompt(lang_label, mood, avoid, audience, who="", avoid_bg="(none)"):
    return f"""Write ONE original short quote post for Instagram/YouTube Shorts about: {mood}.
It is SPOKEN by a character: {who or 'a character that fits the mood'} - write it in that character's own voice
(first person, natural, how that person really talks; it will be read aloud by a matching voice actor).
Audience: {audience}. Language: {lang_label} only (natural, simple, how people really talk - native script).
Rules: ORIGINAL words (never copy a famous quote, never name or attribute it to a real person), 8-22 words,
2-4 short lines that hit the heart or make people smile, something people want to SHARE with a friend or
partner and SAVE. Funny ones must be gently funny and relatable. No hashtags inside the quote.
{MOOD_RULES.get(mood, "")}
Do not repeat these earlier quotes: {avoid}
Return JSON only:
{{"hook": "very short scroll-stopping top line in {lang_label}, max 6 words, NO emoji, using a proven hook formula: tag someone ('Send this to your best friend'), relatable ('Only 90s kids will understand'), challenge ('Read this twice'), question ('Who is your person?'), POV ('POV: your best friend at 2 AM')",
 "lines": ["line 1", "line 2", "..."],
 "speaker": {{"name": "short label shown on screen in {lang_label}, e.g. the relation like grandmother / best friend",
             "gender": "f or m", "age": "child, young, adult or old",
             "tone": "how to say it in English, e.g. 'softly, with a smile, like remembering old days'"}},
 "title": "{lang_label} title, max 45 chars, 1 emoji",
 "title_en": "English title", "bg_query": "3-5 English words for a breathtaking NATURE video background that fits THIS quote's feeling:
 hills, forest, sea, river, waterfall, mountains, lake, beach, fields, clouds, rain, flowers - e.g. 'misty green hills
 sunrise', 'river flowing through forest', 'calm sea waves sunset', 'tea plantation hills fog'. Different from: {avoid_bg}",
 "comment_question": "short question in {lang_label} that makes people comment",
 "hashtags": ["8 hashtags chosen for REACH and matched to THIS quote: 3 small niche tags about its exact topic
              (e.g. #motherslove #bestfriendgoals #90skids), 3 medium community tags (e.g. #lifequotes
              #lovequotes #friendshipquotes), 1 broad (#quotes), 1 {lang_label}/region tag (e.g. #kannadaquotes
              or #quotesdaily). Never #fyp #viral #trending."]}}"""


ACCENT = {"love": ((255, 107, 154), "0x3a0f2e", "0xff6b9a"), "life": ((255, 200, 87), "0x1b2433", "0xc9873a"),
          "motivation": ((255, 140, 66), "0x1a1030", "0xff8c42"), "funny": ((255, 224, 102), "0x123a5c", "0xffb347"),
          "friendship": ((78, 205, 196), "0x0f2b3a", "0x4ecdc4"), "emotional": ((184, 169, 255), "0x1a1636", "0x6a5acd"),
          "family": ((255, 182, 119), "0x2b1a10", "0xff9a5a"), "hope": ((127, 216, 255), "0x0c1f3a", "0x3a8fd6"),
          "self-respect": ((255, 196, 0), "0x161616", "0x8a6d1c"),
          "childhood memories": ((155, 225, 93), "0x1f2a12", "0xd9a441")}


NATURE = ["misty green hills sunrise", "forest sunlight through trees", "calm sea waves sunset", "river flowing through forest",
          "waterfall in green forest", "mountain lake reflection", "ocean waves on beach drone", "tea plantation hills fog",
          "coconut trees beach sunset", "paddy fields green wind", "snow mountains clouds", "river at golden hour",
          "rain falling on forest leaves", "clouds moving over mountains", "sunflower field sunset", "starry night sky mountains",
          "lotus pond morning", "western ghats monsoon clouds", "autumn forest path", "lighthouse sea waves"]
NATURE_WORDS = re.compile(r"hill|forest|sea|ocean|river|mountain|lake|waterfall|beach|field|cloud|sky|tree|rain|valley|"
                          r"meadow|sunset|sunrise|wave|pond|garden|flower|snow|plantation|island|nature", re.I)
STYLES = {"minimal": 35, "cream": 18, "bold": 15, "goldframe": 15, "glass": 17}   # % of posts
PAPER = {"cream": [(245, 239, 224), (238, 232, 216), (234, 240, 236), (243, 230, 230), (231, 236, 245)],
         "goldframe": [(250, 249, 246)], "bold": [(10, 10, 12), (18, 14, 26), (12, 20, 24)]}


def _font(g, lang_key, kind):
    """kind: serif / italic / bold. Kannada/Hindi always use their own script font."""
    if lang_key != "english":
        return g.find_font_file(lang_key) or g.find_font_file("english")
    want = {"serif": ["NotoSerif-Regular", "Georgia", "Times New Roman", "DejaVuSerif"],
            "italic": ["NotoSerif-Italic", "Georgia Italic", "Times New Roman Italic", "DejaVuSerif-Italic"],
            "bold": ["NotoSans-Black", "NotoSans-ExtraBold", "Impact", "NotoSans-Bold", "DejaVuSans-Bold"]}[kind]
    files = []
    for d in ("/usr/share/fonts", "/System/Library/Fonts", "/System/Library/Fonts/Supplemental", "/Library/Fonts"):
        if Path(d).is_dir():
            files += [f for f in Path(d).rglob("*") if f.suffix.lower() in (".ttf", ".otf", ".ttc")]
    for w in want:
        for f in files:
            if f.stem.replace(" ", "").lower() == w.replace(" ", "").lower():
                return f
    return g.find_font_file("english")


def render_style_png(g, lines, lang_key, W, H, out, brand, mood, style, speaker="", paper=None):
    """Aesthetic quote looks like popular Instagram quote posts (no heavy card):
    minimal = small elegant italic text on a real photo; cream = dark serif on a soft paper colour;
    bold = big white uppercase on black; goldframe = serif on white between two gold lines."""
    g._preload_text_libs()
    from PIL import Image, ImageDraw, ImageFont, ImageFilter, features
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    acc = ACCENT.get(mood, ACCENT["life"])[0]
    kind = {"minimal": "italic", "cream": "serif", "bold": "bold", "goldframe": "serif"}[style]
    ff = _font(g, lang_key, kind)
    latin = _font(g, "english", "serif")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    text_col = {"minimal": (255, 255, 255, 255), "cream": (40, 36, 34, 255), "bold": (255, 255, 255, 255),
                "goldframe": (255, 255, 255, 255)}[style]
    size = int(W * {"minimal": 0.064, "cream": 0.07, "bold": 0.095, "goldframe": 0.075}[style])
    maxw = int(W * (0.80 if style == "minimal" else 0.78))
    up = style == "bold" and lang_key == "english"
    lines = [x.upper() if up else x for x in lines]
    while True:
        f = ImageFont.truetype(str(ff), size, layout_engine=layout)
        rows = []
        for li, line in enumerate(lines):
            cur = ""
            for w in line.split():
                t = (cur + " " + w).strip()
                if d.textlength(t, font=f) <= maxw or not cur:
                    cur = t
                else:
                    rows.append((cur, li == len(lines) - 1))
                    cur = w
            rows.append((cur, li == len(lines) - 1))
        lh = int(size * (1.25 if style == "bold" else 1.45))
        if lh * len(rows) < H * 0.45 or size < 34:
            break
        size -= 3
    block = lh * len(rows)
    top = int(H * (0.36 if style == "minimal" else 0.5)) - block // 2
    if style == "goldframe":
        gold = (201, 162, 39, 255)
        for yy in (top - int(H * 0.11), top + block + int(H * 0.09)):
            d.rectangle((int(W * 0.12), yy, int(W * 0.88), yy + 10), fill=gold)
    if style == "cream":         # frosted paper card floating over the nature video
        pc = paper or random.choice(PAPER["cream"])
        card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        box = (int(W * 0.08), top - int(H * 0.08), int(W * 0.92), top + block + int(H * 0.11))
        cd.rounded_rectangle((box[0] + 8, box[1] + 14, box[2] + 8, box[3] + 14), radius=36, fill=(0, 0, 0, 90))
        card = card.filter(ImageFilter.GaussianBlur(12))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(box, radius=36, fill=pc + (228,))
        img = Image.alpha_composite(img, card)
        d = ImageDraw.Draw(img)
    row_files = []
    y = top
    for k, (r, last) in enumerate(rows):
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        x = (W - ld.textlength(r, font=f)) // 2
        if style in ("minimal", "bold", "goldframe"):   # soft shadow so text reads on any photo
            ld.text((x + 3, y + 4), r, font=f, fill=(0, 0, 0, 220))
            layer = layer.filter(ImageFilter.GaussianBlur(3))
            ld = ImageDraw.Draw(layer)
        col = text_col
        if style == "bold" and last:
            col = acc + (255,)
        ld.text((x, y), r, font=f, fill=col)
        rf = Path(out).with_name(f"row{k}.png")
        layer.save(rf)
        row_files.append(rf)
        y += lh
    small = (255, 255, 255, 215) if style != "cream" else (90, 84, 78, 230)
    if speaker:
        sf = ImageFont.truetype(str(_font(g, lang_key, "italic")), int(W * 0.038), layout_engine=layout)
        t = "\u2014 " + speaker
        d.text(((W - d.textlength(t, font=sf)) // 2, top + block + int(H * (0.035 if style != "goldframe" else 0.025))),
               t, font=sf, fill=small)
    bf = ImageFont.truetype(str(latin), int(W * 0.027), layout_engine=layout)
    d.text(((W - d.textlength(brand, font=bf)) // 2 + 2, H - int(H * 0.12) + 2), brand, font=bf, fill=(0, 0, 0, 150))
    d.text(((W - d.textlength(brand, font=bf)) // 2, H - int(H * 0.12)), brand, font=bf, fill=(255, 255, 255, 225))
    img.save(out)
    return out, row_files


def commons_still_video(g, query, tmp, seconds):
    """Free-licensed nature photo from Wikimedia Commons -> slow-zoom video clip (only free licences are used;
    random Google images are copyrighted and can get the channel a strike, so they are never used)."""
    try:
        import documentary
        img, credit = documentary.commons_image(query, tmp / "bg.jpg", set())
        if not img:
            return None
        n = int(seconds * g.FPS)
        g.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(g.FPS), "-i", str(img), "-vf",
               f"scale={g.W * 2}:{g.H * 2}:force_original_aspect_ratio=increase,crop={g.W * 2}:{g.H * 2},"
               f"zoompan=z='1+0.12*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s={g.W}x{g.H}:fps={g.FPS}",
               "-t", str(seconds), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
               str(tmp / "bg_still.mp4")])
        g.log(f"   background photo: {credit}")
        return tmp / "bg_still.mp4"
    except Exception as e:
        g.log(f"   Commons background failed: {str(e)[:80]}")
        return None


def make_particles(W, H, acc, out, n=70):
    """Soft glowing bokeh dots (transparent) that float upward over the video."""
    from PIL import Image, ImageDraw, ImageFilter
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rnd = random.Random(7)
    for _ in range(n):
        x, y, r = rnd.randint(0, W), rnd.randint(0, H), rnd.choice([3, 4, 5, 7, 10, 14])
        col = acc if rnd.random() < 0.6 else (255, 255, 255)
        d.ellipse((x - r, y - r, x + r, y + r), fill=col + (rnd.randint(90, 200),))
    img.filter(ImageFilter.GaussianBlur(2.2)).save(out)
    return out

ACCENT.update({"kids learning": ((120, 200, 255), "0x0c2a44", "0x3aa0ff"), "leadership": ((230, 180, 80), "0x1a1a2a", "0xb8862b"),
               "work and career": ((110, 220, 170), "0x0f2a22", "0x2fae7c"), "business wisdom": ((240, 200, 90), "0x2a2210", "0xc99a2e"),
               "learning every day": ((170, 150, 255), "0x1c1636", "0x7a5cff"), "opportunities": ((255, 150, 80), "0x2a1408", "0xff7a2e"),
               "kindness and social service": ((255, 140, 170), "0x2e0f1c", "0xff6f9a")})


def render_text_png(g, lines, lang_key, W, H, out, brand, mood="life", hook="", speaker=""):
    """Attractive quote card: glass panel, big quote marks, accent colour on the last line, thin ornaments."""
    g._preload_text_libs()
    from PIL import Image, ImageDraw, ImageFont, ImageFilter, features
    font_file = g.find_font_file(lang_key) or g.find_font_file("english")
    latin = g.find_font_file("english") or font_file
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    if layout == ImageFont.Layout.BASIC and lang_key != "english":
        raise RuntimeError("text shaping (raqm) missing - cannot draw this script nicely")
    acc = ACCENT.get(mood, ACCENT["life"])[0]
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    maxw = int(W * 0.74)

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

    size = int(W * 0.078)
    while True:
        f = ImageFont.truetype(str(font_file), size, layout_engine=layout)
        rows = []
        for li, line in enumerate(lines):
            rows += [(r, li == len(lines) - 1) for r in wrap(f, line)]
        lh = int(size * 1.5)
        if lh * len(rows) < H * 0.42 or size < 40:
            break
        size -= 4
    block = lh * len(rows)
    top = (H - block) // 2 - int(H * 0.03)
    # glass panel
    pad_x, pad_y = int(W * 0.08), int(H * 0.075)
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    box = (pad_x, top - pad_y, W - pad_x, top + block + pad_y)
    pd.rounded_rectangle(box, radius=int(W * 0.05), fill=(10, 10, 20, 120), outline=acc + (200,), width=4)
    img = Image.alpha_composite(img, panel)
    d = ImageDraw.Draw(img)
    # big quote marks
    qf = ImageFont.truetype(str(latin), int(W * 0.2), layout_engine=layout)
    d.text((pad_x + int(W * 0.03), box[1] - int(W * 0.12)), "\u201c", font=qf, fill=acc + (235,))
    d.text((W - pad_x - int(W * 0.13), box[3] - int(W * 0.09)), "\u201d", font=qf, fill=acc + (235,))
    # ornament lines
    mid = W // 2
    for yy in (box[1] + int(pad_y * 0.45), box[3] - int(pad_y * 0.45)):
        d.line((mid - int(W * 0.12), yy, mid - int(W * 0.03), yy), fill=acc + (220,), width=3)
        d.ellipse((mid - 7, yy - 7, mid + 7, yy + 7), fill=acc + (230,))
        d.line((mid + int(W * 0.03), yy, mid + int(W * 0.12), yy), fill=acc + (220,), width=3)
    # hook line above the card (scroll stopper)
    hook = re.sub(r"[^\w\s.,!?'\-\u0C80-\u0CFF\u0900-\u097F]", "", str(hook or "")).strip()
    if hook:
        hfont_file = font_file if re.search(r"[\u0C80-\u0CFF\u0900-\u097F]", hook) else latin
        hs = int(W * 0.05)
        while hs > 30:
            hf = ImageFont.truetype(str(hfont_file), hs, layout_engine=layout)
            if d.textlength(hook, font=hf) <= W * 0.86:
                break
            hs -= 3
        hw = d.textlength(hook, font=hf)
        hy = box[1] - int(H * 0.11)
        d.rounded_rectangle(((W - hw) // 2 - 34, hy - 18, (W + hw) // 2 + 34, hy + hs + 26), radius=60,
                            fill=acc + (235,))
        d.text(((W - hw) // 2, hy), hook, font=hf, fill=(20, 20, 30, 255))
    # who is speaking (small name tag under the card, e.g. "- Ajji")
    speaker = re.sub(r"[^\w\s.'\-\u0C80-\u0CFF\u0900-\u097F]", "", speaker).strip()[:28]
    if speaker:
        sfont = font_file if re.search(r"[\u0C80-\u0CFF\u0900-\u097F]", speaker) else latin
        sf = ImageFont.truetype(str(sfont), int(W * 0.042), layout_engine=layout)
        label = "\u2014 " + speaker
        sw = d.textlength(label, font=sf)
        sy = box[3] + int(H * 0.025)
        d.rounded_rectangle(((W - sw) // 2 - 30, sy - 12, (W + sw) // 2 + 30, sy + int(W * 0.042) + 24),
                            radius=50, fill=(0, 0, 0, 150), outline=acc + (230,), width=3)
        d.text(((W - sw) // 2, sy), label, font=sf, fill=acc + (255,))
    # each text row is its own transparent layer, so the lines can appear one by one
    row_files = []
    y = top
    for k, (r, last) in enumerate(rows):
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        x = (W - ld.textlength(r, font=f)) // 2
        ld.text((x + 4, y + 5), r, font=f, fill=(0, 0, 0, 210))
        layer = layer.filter(ImageFilter.GaussianBlur(5))
        ld = ImageDraw.Draw(layer)
        ld.text((x, y), r, font=f, fill=(acc + (255,)) if last else (255, 255, 255, 255))
        rf = Path(out).with_name(f"row{k}.png")
        layer.save(rf)
        row_files.append(rf)
        y += lh
    # brand pill
    bf = ImageFont.truetype(str(latin), int(W * 0.034), layout_engine=layout)
    bw = d.textlength(brand, font=bf)
    by = H - int(H * 0.17)
    d.rounded_rectangle(((W - bw) // 2 - 28, by - 14, (W + bw) // 2 + 28, by + int(W * 0.034) + 22),
                        radius=40, fill=(0, 0, 0, 120), outline=acc + (180,), width=2)
    d.text(((W - bw) // 2, by), brand, font=bf, fill=(255, 255, 255, 230))
    img.save(out)
    return out, row_files


def bank_quote(state, region, lang_key):
    """Backup when Gemini is down: an original quote from Engine/quote_bank.json (not one used recently)."""
    try:
        bank = json.loads((Path(__file__).parent / "quote_bank.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    pool = [b for b in bank if b.get("region") == region and b.get("lang") == lang_key] or \
           [b for b in bank if b.get("region") == region]
    used = set(str(x).strip() for x in (state.get("quote_titles") or []))
    fresh = [b for b in pool if b["title"] not in used]           # all used -> skip today (never a repeat)
    if not fresh:
        return None
    b = json.loads(json.dumps(random.choice(fresh)))
    b.pop("region", None); b.pop("lang", None)
    return b


def make_quote_video(g, cfg, state, lang_key):
    cycle = [l for l in (cfg.get("quote_langs") or []) if l in g.LANGS]
    if cycle:                                    # e.g. one post Kannada, the next English
        j = state.get("next_quote_lang", 0) % len(cycle)
        lang_key = cycle[j]
        state["next_quote_lang"] = j + 1
    if "USA" in str(cfg.get("_ch") or ""):            # USA channel: English only, always
        lang_key = "english"
    lang = g.LANGS[lang_key]
    g.log(f"[quote] language this time: {lang['label']}")
    W, H = g.W, g.H
    moods = cfg.get("quote_moods") or MOODS
    i = state.get("next_quote_mood", 0) % len(moods)
    mood = moods[i]
    state["next_quote_mood"] = i + 1
    w = state.get("quote_mood_weights") or {}          # learned every Sunday by the growth loop
    if w and random.random() < 0.6:                    # 60%: favour what worked, 40%: keep the rotation
        pool = [(m, float(w.get(m, w.get(m.split()[0], 1.0)))) for m in moods]
        mood = random.choices([m for m, _ in pool], weights=[x for _, x in pool])[0]
    india = "India" in str(cfg.get("_ch") or "")
    audience = ("Indian (Kannada-speaking) families and young people" if india else
                "American young adults and families")
    avoid = "; ".join((state.get("quotes") or [])[-30:]) or "(none)"
    who = random.choice(CHARACTERS.get(mood, CHARACTERS["life"]))
    q = None
    for attempt in range(4):
        if attempt:                                 # Gemini is often "busy" (503) for a minute - wait, then retry
            import time
            time.sleep(40 * attempt)
        try:
            t = g.gemini_text(cfg, quote_prompt(lang["label"], mood, avoid, audience, who,
                                                   ", ".join((state.get("quote_bgs") or [])[-12:]) or "(none)"))
            if t is None:                     # every Gemini model busy/down (or no AI at all) -> ready-made quote
                break
            t = re.sub(r"^```(?:json)?|```$", "", (t or "").strip()).strip()
            q = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
            recent = [str(x).strip() for x in (state.get("quote_titles") or [])[-40:]]
            if q.get("title") and str(q["title"]).strip() in recent:      # same title as a recent post -> again
                avoid += "; " + str(q["title"])
                q = None
                continue
            if q.get("lines") and not any(g.wrong_script(x, lang_key) for x in q["lines"]):
                break
            q = None
        except Exception as e:
            g.log(f"   quote writing retry: {str(e)[:80]}")
    if not q:                                 # NO-AI BACKUP: an original quote from Engine/quote_bank.json
        q = bank_quote(state, "india" if india else "usa", lang_key)
        if q:
            mood = q.pop("mood", mood)
            who = q.get("speaker", {}).get("name") or who
            g.log("   Gemini not available - using a ready-made quote from the backup bank")
    if not q:
        raise RuntimeError("could not write a quote today")
    g.log(f"[quote] {mood}: {' / '.join(q['lines'])}")
    state.setdefault("quotes", []).append(" ".join(q["lines"]))
    state.setdefault("quote_titles", []).append(str(q.get("title") or ""))
    brand = cfg.get("brand_hashtag", "#Aethrion").lstrip("#")
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    for d in out_dirs:
        d.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="quote_") as tmp:
        tmp = Path(tmp)
        sp = q.get("speaker") or {}
        sex = "f" if str(sp.get("gender", "")).lower().startswith("f") else "m"
        age = str(sp.get("age", "adult")).lower()
        age = next((a for a in ("child", "young", "old") if a in age), "adult")
        # 1) the character SAYS the quote (Gemini voice that matches the character, else a free neural voice)
        said = tmp / "said.mp3"
        spoken = " ... ".join(x.strip() for x in q["lines"])
        style = (f"Say this in {lang['label']} as {who}, {sp.get('tone') or 'with real feeling'}. "
                 f"Natural, emotional, unhurried, small pauses between lines: ")
        ok = False
        try:
            ok = g.gemini_tts(cfg, spoken, lang_key, said, voice=VOICES[(sex, age)], style=style)
        except Exception:
            ok = False
        if not ok:
            ev = EDGE.get(lang_key, EDGE["english"])[sex]
            g.make_voice(spoken, ev, said)
        g.log(f"[quote] voice: {who} ({'Gemini ' + VOICES[(sex, age)] if ok else 'neural'})")
        say_s = g.media_duration(said)
        lead = 1.2                                   # music + card first, then the character speaks
        read = max(8.0, lead + say_s + 1.6)
        # 2) spoken follow line at the end (voice only)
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
        make_particles(W, H, ACCENT.get(mood, ACCENT["life"])[0], tmp / "sparkle.png")
        bg = None
        try:
            bq = str(q.get("bg_query") or "")
            used_bg = state.get("quote_bgs") or []
            if not NATURE_WORDS.search(bq) or bq in used_bg[-12:]:
                bq = random.choice([n for n in NATURE if n not in used_bg[-12:]] or NATURE)
            q["bg_query"] = bq
            g.log(f"[quote] background: {bq}")
            bg = g.pexels_clip(cfg, bq, tmp / "bg.mp4")
            if not bg:
                bq = random.choice(NATURE)
                bg = g.pexels_clip(cfg, bq, tmp / "bg.mp4")
            if not bg:                    # 2nd free source: real nature PHOTO from Wikimedia Commons (free licence)
                bg = commons_still_video(g, bq, tmp, 30)
        except Exception as e:
            g.log(f"   background search failed: {str(e)[:80]}")
        style = cfg.get("quote_style") or random.choices(list(STYLES), weights=list(STYLES.values()))[0]
        if style == state.get("last_quote_style") and not cfg.get("quote_style"):
            style = random.choice([x for x in STYLES if x != style])
        state["last_quote_style"] = style
        state.setdefault("quote_bgs", []).append(q.get("bg_query") or mood)
        g.log(f"[quote] look: {style}")
        if style in ("cream", "goldframe"):          # clean paper looks: no sparkles
            make_particles(W, H, ACCENT.get(mood, ACCENT["life"])[0], tmp / "sparkle.png", n=0)
        if style == "glass":
            _, rows = render_text_png(g, q["lines"], lang_key, W, H, tmp / "text.png", f"@{brand}", mood,
                                      q.get("hook", ""), speaker=str(sp.get("name") or "").strip())
        else:
            _, rows = render_style_png(g, q["lines"], lang_key, W, H, tmp / "text.png", f"@{brand}", mood, style,
                                       speaker=str(sp.get("name") or "").strip())
        c1, c2 = ACCENT.get(mood, ACCENT["life"])[1:]
        if bg:      # every look sits on a real nature video (hills, forest, sea, river...), slow gentle zoom
            bright = {"minimal": -0.05, "cream": -0.02, "bold": -0.16, "goldframe": -0.12, "glass": -0.12}[style]
            vin = ["-stream_loop", "-1", "-i", str(bg)]
            vbg = (f"[0:v]scale={int(W * 1.1)}:{int(H * 1.1)}:force_original_aspect_ratio=increase,"
                   f"crop={W}:{H}:x='(iw-{W})/2+(iw-{W})/2*sin(t/7)':y='(ih-{H})/2',"
                   f"eq=brightness={bright}:saturation=1.12:contrast=1.04,vignette=PI/5,fps={g.FPS},setsar=1[bg]")
        else:       # no stock video found: slowly moving colour gradient in the mood's colours
            vin = ["-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0={c1}:c1={c2}:x0=0:y0=0:x1={W}:y1={H}:speed=0.008:r={g.FPS}"]
            vbg = "[0:v]vignette=PI/4,format=yuv420p[bg]"
        # lines appear in step with the voice; sparkles float up; a voice wave pulses while the character talks
        gap = say_s / max(1, len(rows))
        n0 = 6 + len(rows)
        acc_hex = "0x%02x%02x%02x" % ACCENT.get(mood, ACCENT["life"])[0]
        chain = (f"{vbg};[1:v]format=rgba,fade=t=in:st=0.1:d=0.6:alpha=1"
                 f"[card];[bg][card]overlay=0:0[b0]")
        last = "b0"
        for k in range(len(rows)):
            chain += (f";[{6 + k}:v]format=rgba,fade=t=in:st={lead + k * gap:.2f}:d=0.45:alpha=1[r{k}];"
                      f"[{last}][r{k}]overlay=0:0[b{k + 1}]")
            last = f"b{k + 1}"
        chain += (f";[{n0}:v]format=rgba,colorchannelmixer=aa=0.55[sp];"
                  f"[{last}][sp]overlay=x=0:y='-mod(t*38\\,{H})'[bs0];"
                  f"[{n0 + 1}:v]format=rgba,colorchannelmixer=aa=0.55[sp2];"
                  f"[bs0][sp2]overlay=x=0:y='{H}-mod(t*38\\,{H})'[bs]")
        chain += (f";[4:a]adelay={int(lead * 1000)}|{int(lead * 1000)},apad,atrim=0:{total:.2f},asplit=2[sayA][sayW];"
                  f"[sayW]showwaves=s={int(W * 0.42)}x{int(H * 0.035)}:mode=cline:colors={acc_hex}:rate={g.FPS},"
                  f"format=rgba,colorkey=black:0.1:0.1[wave];"
                  f"[bs][wave]overlay=x=(W-w)/2:y={int(H * 0.785)}:shortest=1[v0]")
        graph = (f"{chain};[v0]fade=t=out:st={total - 0.5:.2f}:d=0.5[v];"
                 f"[3:a]adelay={int(read * 1000)}|{int(read * 1000)},volume=1.5,apad[c];"
                 f"[sayA]volume=1.35[s];"
                 f"[2:a]volume='if(between(t,{lead - 0.2:.2f},{lead + say_s + 0.3:.2f})+gte(t,{read:.2f}),0.32,1.0)'"
                 f":eval=frame[m];[m][s][c]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5[a]")
        g.run(["ffmpeg", "-y", "-v", "error"] + vin + ["-loop", "1", "-i", str(tmp / "text.png"),
              "-i", str(tmp / "music.mp3"), "-i", str(cta), "-i", str(said),
              "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
              + sum([["-loop", "1", "-i", str(r)] for r in rows], [])
              + ["-loop", "1", "-i", str(tmp / "sparkle.png"), "-loop", "1", "-i", str(tmp / "sparkle.png")] + [
              "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
              "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-maxrate", "10M",
              "-bufsize", "24M", "-pix_fmt", "yuv420p", "-r", str(g.FPS), "-c:a", "aac", "-b:a", "192k",
              "-movflags", "+faststart", str(tmp / "final.mp4")])
        tags = " ".join(["#shorts"] + [t for t in (q.get("hashtags") or []) if t.lower() != "#shorts"][:2])
        # searchable keyword in the title (people search "kannada quotes", "life quotes") -> more reach
        kw = cfg.get("quote_title_keyword") or ("Kannada Quotes" if lang_key == "kannada" else "Life Quotes")
        base_t = str(q.get("title") or mood)
        if kw.lower() not in base_t.lower():
            base_t = f"{base_t} | {kw}"
        name = g.safe_filename(f"{base_t} {tags}"[:95])
        script = {"title": q.get("title", ""), "description": "\n".join(q["lines"]), "mood": mood,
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
