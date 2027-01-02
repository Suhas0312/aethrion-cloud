#!/usr/bin/env python3
"""
AETHRION INFINITY - animated Shorts generator (free AI only).

Every run (or every N days when scheduled) it:
  1. picks the next language (Kannada -> English -> Hindi -> Tamil -> Telugu -> ...)
  2. asks AI for a brand-new topic, narration and scene prompts - tries every Gemini key and
     every Gemini model, then Groq / OpenRouter (if keys added), then keyless Pollinations
  3. makes the voice-over with Microsoft Edge neural voices (free, edge-tts)
  4. makes pictures for every scene (Pollinations AI -> NASA free photos -> Hugging Face -> fallback)
  5. animates them (zoom / pan / fades), adds subtitles + logo text + optional music
  6. saves a 40-50 second vertical MP4 into your Google Drive "AethrionYouTube" folder
     -> your Zapier Zaps then post it to YouTube, Instagram and Facebook.

Usage (from the Engine folder):
  python3 generate.py india            # India channel, respects the daily schedule
  python3 generate.py india --force    # make an India video right now
  python3 generate.py usa --force      # USA channel (Aethrion Frontier)
  python3 generate.py ads --force      # local-shop ad (saved in Business_Ads/ads)
  python3 generate.py india --force --lang tamil
  python3 generate.py --add-key gemini      # add another API key (also: groq, openrouter, huggingface)
  python3 generate.py --list-keys
  python3 generate.py --config config_usa.json --force   # USA character-story channel
"""
import argparse
import base64
import html
import os
import asyncio
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent          # .../Aethrion_Channels/Engine
ROOT = HERE.parent                              # .../Aethrion_Channels
KEYS_FILE = HERE / "api_keys.json"              # all API keys, shared by every channel
CHANNELS = {                                    # short names -> channel folders
    "india": "India_AethrionInfinity888",
    "usa": "USA_AethrionFrontier",
    "ads": "Business_Ads",
}
CONFIG_FILE = KEYS_FILE
PROFILE_DIR = HERE
STATE_FILE = HERE / "state.json"
HISTORY_DIR = HERE / "history"
MUSIC_DIR = HERE / "music"

W, H, FPS = 1080, 1920, 30
MIN_SEC, MAX_SEC = 40.0, 50.0

# Voices are free Microsoft Edge neural voices. Fonts are built into macOS.
LANGS = {
    "kannada": {"label": "Kannada", "voice": "kn-IN-GaganNeural", "font": "Kannada Sangam MN"},
    "english": {"label": "English", "voice": "en-US-AndrewNeural", "font": "Avenir Next Condensed"},
    "hindi": {"label": "Hindi", "voice": "hi-IN-MadhurNeural", "font": "Kohinoor Devanagari"},
    "tamil": {"label": "Tamil", "voice": "ta-IN-ValluvarNeural", "font": "Tamil Sangam MN"},
    "telugu": {"label": "Telugu", "voice": "te-IN-MohanNeural", "font": "Telugu Sangam MN"},
}


WARNINGS = []


def notify(title, message, click=None):
    """Pop-up on this Mac + push notification to your phone (free ntfy app).
    click = web address opened when you tap the phone notification."""
    try:
        if shutil.which("osascript"):
            t = title.replace('"', "'")
            m = message.replace('"', "'")[:200]
            subprocess.run(["osascript", "-e", f'display notification "{m}" with title "{t}" sound name "Glass"'],
                           capture_output=True, timeout=15)
    except Exception:
        pass
    try:
        topic = load_json(KEYS_FILE, {}).get("ntfy_topic")
        if topic:
            hdr = {"Title": title.encode("ascii", "ignore").decode() or "Aethrion", "Tags": "movie_camera"}
            if click:
                hdr["Click"] = click
            req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=message.encode("utf-8"), headers=hdr)
            urllib.request.urlopen(req, timeout=20, context=SSL_CTX)
    except Exception:
        pass


def ensure_ntfy_topic():
    """Create a private notification channel name once and remember it."""
    keys = load_json(KEYS_FILE, {})
    if not keys.get("ntfy_topic"):
        import secrets
        keys["ntfy_topic"] = "aethrion-" + secrets.token_hex(6)
        save_json(KEYS_FILE, keys)
    return keys["ntfy_topic"]


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run(cmd, cwd=None):
    res = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed: {' '.join(map(str, cmd))}\n{res.stderr[-2000:]}")
    return res.stdout


def media_duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=nw=1:nk=1", str(path)])
    return float(out.strip())


# ---------------------------------------------------------------- network helpers
def _ssl_context():
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


SSL_CTX = _ssl_context()


def http_json(url, body=None, headers=None, timeout=120):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json", "User-Agent": "AethrionShorts/2.0"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        return json.loads(r.read())


def parse_script(text):
    text = re.sub(r"^```(?:json)?|```$", "", (text or "").strip()).strip()
    m = re.search(r"\{.*\}", text, re.S)
    s = json.loads(m.group(0) if m else text)
    if not s.get("narration") and s.get("lines"):
        s["narration"] = " ".join(l.get("text", "") for l in s["lines"] if l.get("text"))
    assert s["narration"].strip() and len(s["scenes"]) >= 4 and s.get("title")
    return s


def key_list(cfg, name):
    """Accepts "name": "key" or "names": ["key1", "key2"]; ignores placeholders."""
    vals = []
    for v in [cfg.get(name)] + list(cfg.get(name + "s", []) or []):
        if isinstance(v, str) and v.strip() and not v.strip().upper().startswith("PASTE"):
            if v.strip() not in vals:
                vals.append(v.strip())
    return vals


# ---------------------------------------------------------------- 1. script (Gemini + free fallbacks)
def build_prompt(cfg, lang, past_topics, length_hint):
    avoid = "\n".join(f"- {t}" for t in past_topics[-80:]) or "- (none yet)"
    if cfg.get("style") == "character":
        return build_character_prompt(cfg, lang, avoid, length_hint)
    if cfg.get("style") == "story":
        return build_story_prompt(cfg, lang, avoid, length_hint)
    if cfg.get("style") == "series":
        return build_series_prompt(cfg, lang, avoid, length_hint)
    if cfg.get("style") == "moral":
        return build_moral_prompt(cfg, lang, avoid, length_hint)
    if cfg.get("style") == "ad":
        return build_ad_prompt(cfg, lang, avoid, length_hint)
    return f"""You write viral 45-second YouTube Shorts for the channel AETHRION INFINITY
(tagline "Beyond Time. Beyond Imagination."). Theme: {cfg.get('_theme_now') or cfg.get('theme')}.

Make ONE brand-new video in {lang['label']}. Pick a fascinating topic that is NOT on this list
and not a near-duplicate of it:
{avoid}

Rules:
- narration: natural spoken {lang['label']} (native script), {length_hint}. Start with a strong hook
  question, give 3-4 surprising, accurate facts, end with a short line asking viewers to follow.
  No emojis, hashtags or stage directions inside the narration.
- title: in {lang['label']}, max 70 characters, curiosity-driven, may end with one emoji.
- description: 1-2 sentences in {lang['label']}.
- hashtags: 5-7 hashtags (mix English and {lang['label']}), always include #shorts.
- scenes: exactly 7 scenes in story order. Each image_prompt is in ENGLISH, cinematic,
  highly detailed digital art, vertical 9:16, vivid cosmic colours, no text, no letters, no logos.
  Each scene also has "keywords": 2-3 simple English words to search NASA's photo library
  (e.g. "saturn rings", "black hole", "nebula").

Reply with JSON only:
{{"topic_en": "...", "title": "...", "description": "...", "hashtags": ["#..."],
  "narration": "...", "scenes": [{{"image_prompt": "...", "keywords": "..."}}]}}"""


def build_character_prompt(cfg, lang, avoid, length_hint):
    name = cfg.get("character_name", "Leo")
    look = cfg.get("character_description", "")
    return f"""You write 45-second animated story Shorts for a faceless YouTube channel aimed at a
US audience. Every episode stars the same character, {name}: {look}
Theme of THIS episode: {cfg.get('_theme_now') or cfg.get('theme')}.

Make ONE brand-new episode in {lang['label']} (American English if English). The adventure must NOT
repeat or closely copy any of these earlier episodes:
{avoid}

Rules:
- narration: warm, exciting storyteller voice, {length_hint}. Open with a hook in the first
  sentence, tell a mini adventure where {name} discovers 2-3 REAL, accurate science facts, and end
  with a question or "follow for {name}'s next adventure". No emojis or stage directions.
- title: max 70 characters, curiosity-driven, may end with one emoji.
- description: 1-2 sentences.
- hashtags: 5-7 relevant hashtags, always include #shorts.
- scenes: exactly 6 scenes in story order, each one moment of the story. For each scene give:
  "image_prompt": ENGLISH, describes {name} (repeat the full appearance every time) doing the action
     in the setting, 3D Pixar-style animation, cinematic lighting, vertical 9:16, no text, no logos.
  "motion": one short sentence of what moves (e.g. "{name} waves and smiles as the camera pushes in").
  "veo_prompt": a complete 8-second video prompt = image_prompt + motion + camera move, vertical 9:16.
  "keywords": 2-3 simple English words for a NASA photo search.

Reply with JSON only:
{{"topic_en": "...", "title": "...", "description": "...", "hashtags": ["#..."],
  "narration": "...", "scenes": [{{"image_prompt": "...", "motion": "...", "veo_prompt": "...",
  "keywords": "..."}}]}}"""


def cast_text(cfg):
    cast = cfg.get("cast") or []
    if not cast:
        return ""
    rows = "\n".join(f"- {c['name']} (voice: {c.get('voice', 'man')}): {c['look']}" for c in cast)
    return ("RECURRING CHARACTERS - fans follow the channel for them. Use 1-2 of them as the main "
            "characters (you may add one new side character):\n" + rows + "\n\n")


def build_series_prompt(cfg, lang, avoid, length_hint):
    """Story SERIES: Part 1 -> Part 2 -> Part 3, same characters, cliffhanger endings."""
    ser = cfg.get("_series")
    total = int(cfg.get("series_parts", 3))
    style = cfg.get("visual_style", "beautiful detailed Indian illustrated storybook art, cinematic lighting")
    L = lang["label"]
    common = f"""Write ALL spoken words in {L} (native script, simple everyday spoken {L}, the way families
really talk). Characters speak in short emotional dialogue lines; a narrator connects the scenes.
Visual style for every scene: {style}, vertical 9:16, no text, no logos.

Return JSON only:
{{
 "series_title": "short catchy series name in {L}",
 "series_synopsis": "2-3 sentence English plan of the WHOLE {total}-part story (twists, ending)",
 "part": <number>,
 "topic_en": "English one-line summary of THIS part",
 "title": "catchy {L} title with the part number, e.g. '<series title> | Part 2 😱', max 70 characters",
 "description": "1-2 sentences in {L}",
 "hashtags": ["#...", 6-8 tags incl. #shorts and #{L.lower()} and a series tag],
 "characters": [{{"name": "...", "voice": "narrator|baby|kid_boy|kid_girl|man|woman|grandpa|grandma|small_animal|big_animal",
                 "look": "English visual description - SAME in every part (age, face, hair, clothes, colours)"}}],
 "lines": [{{"speaker": "Narrator or a character name", "text": "spoken {L} line"}}],
 "part_summary": "English 1-2 sentence summary of what happened in THIS part",
 "scenes": [{{"image_prompt": "ENGLISH. {style}. Describe the characters with their full 'look' + setting + action
             + emotion + camera angle. No text.", "motion": "what moves", "veo_prompt": "complete 8-second
             video prompt", "keywords": "2-3 English words"}}]
}}
Use 7-9 SHORT lines, about 50-65 words in total (max 45 seconds spoken; Indian languages are slower, so keep it SHORT), and exactly 10 scenes (quick shots).
The FIRST line must hook viewers in 2 seconds (a shock, a question, an emotional moment).
Do NOT add any like/follow/subscribe line - it is added automatically."""
    if ser and int(ser.get("part", 0)) < int(ser.get("total", total)):
        n = int(ser["part"]) + 1
        last = n >= int(ser.get("total", total))
        story_so_far = "\n".join(f"Part {i + 1}: {t}" for i, t in enumerate(ser.get("summaries", [])))
        chars = json.dumps(ser.get("characters", []), ensure_ascii=False)
        return f"""You write a VIRAL short-video story SERIES for Instagram Reels / YouTube Shorts / Facebook.
Series: "{ser.get('series_title')}". Plan: {ser.get('series_synopsis')}
Story so far:
{story_so_far}

Now write PART {n} of {ser.get('total', total)}. Start with a 1-line recap hook, continue the story with the SAME
characters (use exactly these names, voices and looks): {chars}
{"This is the FINAL part: give a strong satisfying (emotional or funny) ending with a twist." if last else
 "End on a CLIFFHANGER so viewers must follow to see the next part."}
Keep "series_title", "series_synopsis" and "characters" the same as given. Set "part": {n}.
{common}"""
    theme = cfg.get("_theme_now") or cfg.get("theme")
    return f"""You write VIRAL short-video story SERIES for Instagram Reels / YouTube Shorts / Facebook, like
"Appana jeevana paata - Part 1" (a father's life lesson), "Greedy brother - Part 1", village mysteries,
funny toddler and animal stories. They get millions of views because they are emotional or funny,
relatable to families, and end on a cliffhanger so people follow for the next part.

Genre for this new series: {theme}
It must NOT copy or closely resemble these earlier ideas:
{avoid}

Plan a brand-new {total}-part series and write PART 1 now (set "part": 1). End Part 1 on a strong CLIFFHANGER.
Create 2-4 memorable characters with distinct voices.
{common}"""


MORAL_INTRO = {   # spoken by the narrator just before the moral sentence
    "english": "The moral of the story:",
    "kannada": "ಈ ಕಥೆಯ ನೀತಿ:",
    "hindi": "इस कहानी की सीख:",
    "tamil": "இந்தக் கதையின் நீதி:",
    "telugu": "ఈ కథలోని నీతి:",
}


TAKEAWAY_INTRO = {   # spoken before the closing sentence, by content type
    "learn": {"english": "Remember:", "kannada": "ನೆನಪಿಡಿ:", "hindi": "याद रखिए:",
              "tamil": "நினைவில் வையுங்கள்:", "telugu": "గుర్తుంచుకోండి:"},
    "travel": {"english": "Save this place for your next trip:", "kannada": "ನಿಮ್ಮ ಮುಂದಿನ ಪ್ರವಾಸಕ್ಕೆ ಈ ಜಾಗ ಸೇವ್ ಮಾಡಿ:",
               "hindi": "अगली ट्रिप के लिए ये जगह सेव कर लीजिए:", "tamil": "அடுத்த பயணத்துக்கு இந்த இடத்தை சேவ் பண்ணுங்க:",
               "telugu": "మీ తదుపరి ట్రిప్ కోసం ఈ ప్రదేశాన్ని సేవ్ చేయండి:"},
    "explain": {"english": "Remember:", "kannada": "ನೆನಪಿಡಿ:", "hindi": "याद रखिए:",
                "tamil": "நினைவில் வையுங்கள்:", "telugu": "గుర్తుంచుకోండి:"},
    "motivation": {"english": "Remember:", "kannada": "ನೆನಪಿಡಿ:", "hindi": "याद रखिए:",
                   "tamil": "நினைவில் வையுங்கள்:", "telugu": "గుర్తుంచుకోండి:"},
}


def content_kind(theme):
    """Themes start with FUN: / MORAL: / LEARN: / MOTIVATION: - returns (kind, topic)."""
    t = str(theme or "")
    m = re.match(r"\s*(FUN|MORAL|LEARN|MOTIVATION|EXPLAIN|TRAVEL|SKIT|EMOTION|FAMILY|ENJOY|NOSTALGIA|MYSTERY)\s*:\s*(.*)", t, re.I | re.S)
    if m:
        return m.group(1).lower(), m.group(2).strip()
    return "moral", t


def takeaway_line(kind, lang_key, text):
    text = str(text or "").strip()
    if not text or kind == "fun":
        return text if kind == "fun" else ""
    intro = (MORAL_INTRO if kind == "moral" else TAKEAWAY_INTRO.get(kind, {})).get(lang_key) or \
        (MORAL_INTRO if kind == "moral" else TAKEAWAY_INTRO.get(kind, {})).get("english", "")
    return f"{intro} {text}".strip()


def build_fun_prompt(cfg, lang, avoid, topic):
    L = lang["label"]
    style = cfg.get("visual_style", "3D Pixar/Disney-style animation, adorable, expressive faces, cinematic lighting")
    return f"""You write VIRAL funny animated Shorts/Reels for families (like cute toddlers in grown-up jobs,
talking animals, grandma-and-grandchild comedy). Wholesome, kind, safe for all ages, no insults.

Idea area for THIS video: {topic}
It must NOT repeat these earlier ideas:
{avoid}

{cast_text(cfg)}RULES:
1. ONE complete funny story with a clear beginning, middle and a big funny twist at the end - no "Part 1".
2. HOOK in the first line (~3 s): a surprise, a funny question or a cute moment.
3. Build up 2-3 funny moments, then the TWIST (by ~40 s) and a sweet or funny last line.
4. 2-3 characters with clear names; quick back-and-forth dialogue; nothing confusing.
5. ALL spoken words in {L} (native script): simple, natural, everyday spoken {L} with correct grammar,
   short sentences, the way families really joke.
6. 7-9 SHORT lines, about 55-70 words (30-40 seconds spoken). Put the final punchline in "takeaway"
   (NOT inside "lines"). No like/follow/subscribe line - it is added automatically.
{_json_shape(L, style, "the final funny punchline line in " + L, "#funny")}"""


def build_learn_prompt(cfg, lang, avoid, topic):
    L = lang["label"]
    style = cfg.get("visual_style", "3D Pixar/Disney-style animation, adorable, expressive faces, cinematic lighting")
    return f"""You write fun EDUCATIONAL animated Shorts for kids and families: a cute character discovers
and explains something amazing in a story (like a curious child asking grandpa, or an animal guide).
Facts must be 100% correct, simple and surprising.

Topic area for THIS video: {topic}
It must NOT repeat these earlier topics:
{avoid}

{cast_text(cfg)}RULES:
1. HOOK first line (~3 s): an amazing question or fact ("Did you know...?").
2. A small story: a curious character asks, another character or the narrator shows the answer,
   with 3 surprising, TRUE facts explained so a 6-year-old understands (use comparisons kids know).
3. End with a happy "wow" moment. Put one short thing to remember in "takeaway" (NOT inside "lines").
4. ALL spoken words in {L} (native script): very simple, natural spoken {L}, correct grammar,
   short sentences; keep common science words people really use.
5. 7-9 SHORT lines, about 55-70 words (30-40 seconds spoken - short videos get re-watched). No like/follow/subscribe line.
{_json_shape(L, style, "one short fact to remember, in " + L, "#learning")}"""


def build_explain_prompt(cfg, lang, avoid, topic):
    """'What happens if...' / myth-busting explainer (the Inner Works / Zack D. Films format)."""
    L = lang["label"]
    style = ("bright 2D cartoon explainer illustration, Inside-Out style cutaway, cute characters and "
             "organs with friendly faces, bold flat colours, thick outlines, soft gradients")
    return f"""You write high-retention EXPLAINER Shorts for families (like Zack D. Films / Inner Works:
"What happens if you swallow chewing gum?", "Why do we yawn?", "What if you never slept?").
Facts must be 100% scientifically correct and kid-safe (nothing gross, scary or medical advice).

Topic area for THIS video: {topic}
It must NOT repeat these earlier topics:
{avoid}

RULES:
1. HOOK (first line, ~3 s): the big question, e.g. "What happens if you swallow your gum?"
2. Explain step by step what happens (3-4 clear steps, cause -> effect), using simple comparisons a
   7-year-old understands. If there is a popular MYTH, bust it ("Many people think... but actually...").
3. End with a surprising "wow" fact. Put one short thing to remember in "takeaway" (NOT inside "lines").
4. A Narrator explains; optionally one curious kid asks 1-2 short questions.
5. ALL spoken words in {L} (native script): very simple, natural spoken {L}, correct grammar,
   short sentences; keep common science words people really use.
6. 7-9 SHORT lines, about 55-70 words (30-40 seconds spoken). No like/follow/subscribe line.
7. For EVERY scene also write "draw_brief": an ENGLISH description of a simple animated 2D diagram
   for that moment (what objects/organs/characters are shown, what MOVES and how - e.g. "the gum ball
   slides down a pink tube into a round stomach that squeezes it; acid bubbles rise"). No words.
{_json_shape(L, style, "one short fact to remember, in " + L, "#explained")}
Each scene object must ALSO have "draw_brief"."""


def build_travel_prompt(cfg, lang, avoid, topic):
    """Travel Shorts: hidden places, hill stations, stunning places abroad - over real 4K footage."""
    L = lang["label"]
    style = "real cinematic 4K travel footage, drone shots, golden hour"
    return f"""You write viral TRAVEL Shorts (like the best travel reels on Instagram / YouTube Shorts) that make
people say "I must go there!" and SAVE and SHARE the video. Facts must be TRUE (real place names, real
features, realistic best season). Family-friendly.

Topic for THIS video: {topic}
It must NOT repeat these earlier places/topics:
{avoid}

RULES:
1. HOOK first line (~3 s): "This place looks unreal..." / "Only a few people know this place..." style curiosity.
2. Show 3-4 REAL places (or 3-4 highlights of one place). For each: name + where it is + one wow detail
   (waterfall, sunrise view, snow, crystal-clear water, ancient temple...).
3. Add 1 useful tip: best time to visit or how to reach.
4. Narrator only (warm, excited travel-vlog voice). Simple, natural spoken {L} (native script); keep place
   names as people normally say them.
5. 7-9 SHORT lines, about 55-70 words (30-40 seconds spoken - short videos get re-watched). Put one short line in "takeaway" (the place
   to save, e.g. "Coorg, Karnataka - go in October!"). No like/follow/subscribe line.
6. Each scene's "stock_query" must START WITH THE REAL PLACE NAME that line talks about, then the view,
   e.g. "Zion National Park canyon", "Coorg tea plantation", "Jog Falls waterfall", "Lake Tahoe aerial" -
   viewers complain when the footage does not show the place being named.
{_json_shape(L, style, "the place to save in one short " + L + " line", "#travel")}"""


def build_motivation_prompt(cfg, lang, avoid, topic):
    L = lang["label"]
    style = cfg.get("visual_style", "3D Pixar/Disney-style animation, adorable, expressive faces, cinematic lighting")
    return f"""You write short, emotional, MOTIVATIONAL animated stories for families and students
(never give up, believe in yourself, a parent's sacrifice, practice makes perfect).

Message for THIS video: {topic}
It must NOT repeat these earlier ideas:
{avoid}

{cast_text(cfg)}RULES:
1. HOOK first line: an emotional moment (failure, tears, a big dream).
2. The hero struggles, almost gives up, someone encourages them, they try again and WIN.
3. The message is SHOWN by the story. Put it as one short powerful sentence in "takeaway" (NOT in "lines").
4. ALL spoken words in {L} (native script): simple, natural, heartfelt everyday {L}, correct grammar.
5. 7-9 SHORT lines, about 55-70 words (30-40 seconds spoken - short videos get re-watched). No like/follow/subscribe line.
{_json_shape(L, style, "the message in ONE short " + L + " sentence", "#motivation")}"""


VIRAL_RULES = """
VIRAL RULES (the video must make people watch to the end, like, comment and FOLLOW):
- First line = pattern interrupt + open question the viewer NEEDS answered (curiosity gap). Never start
  with "Once upon a time" or "Hello friends".
- Every 5-8 seconds something new happens (a surprise, a reaction, a twist) - no slow parts.
- Keep the answer / twist until near the end so people do not swipe away.
- Strong emotion: laugh, "wow", or a warm heart moment. Characters are lovable and relatable.
- Title = curiosity or emotion hook in max 7 words + 1-2 emojis, never a spoiler.
- The LAST seconds connect back to the first seconds (loop feeling) so people watch it again.
- Give the viewer a reason to COMMENT (a question, "which one would you choose?") and to SHARE
  ("send this to someone who..."), and a reason to FOLLOW (more of this story / series feeling).
- Family friendly, positive, universal: humour, wonder, kindness, family love, courage, travel dreams.
- Every video has a PURPOSE: a comedy must really be funny, an emotional story must make people feel,
  an educational line must be TRUE, a travel video must inspire, a moral must leave a clear lesson.
- TRUTH: never invent facts, numbers, dates, records or quotes. Use only well-known, verifiable facts about
  real places, science and history. Bhagavad Gita / shlokas: only quote a famous verse you are sure of, give
  chapter:verse, and explain the meaning simply - never make up a verse. Fiction must feel like a story, not news.
- Never use illness, death or tragedy as cheap clickbait. The hook must never lie about what the video shows.
- Ask for engagement naturally ONCE at the end ("Would you have done the same?", "Which place next?",
  "Share this with someone who needs it") - no begging for likes in every line.
- HOOK (first 1-2 seconds) - use one of these proven formulas, adapted to the story, never a lie:
  1) curiosity gap ("Nobody tells you why ...") 2) shocking fact/number 3) bold statement 4) "Wait for the end"
  promise that IS paid off 5) relatable pain ("Every kid who ever ...") 6) direct question to the viewer
  7) "POV: you are ..." 8) mid-action start (something already happening) 9) contrast ("Then vs now")
  10) secret / "only 1% know" (only if true) 11) countdown / "3 things" 12) emotional first line
  13) mistake ("Don't make this mistake") 14) challenge ("Try not to smile") 15) story start at the climax.
- Structure: hook (0-2s) -> quick setup (2-8s) -> a new surprise every 5-8s -> payoff -> loop back to the hook.
- Hashtags: 5-8 that really match THIS video's subject, country, language and category, plus the brand tag.
  Do NOT use #viral #trending #fyp #explorepage.
"""


def _json_shape(L, style, takeaway_desc, tag):
    return f"""{VIRAL_RULES}
Return JSON only:
{{
 "topic_en": "English one-line summary",
 "title": "curiosity-hook {L} title with 1-2 emojis, max 55 characters, no spoiler",
 "description": "2 sentences in {L}",
 "comment_question": "one short fun question in {L} that makes viewers comment (e.g. 'What would YOU do?')",
 "takeaway": "{takeaway_desc}",
 "hashtags": ["#shorts", "{tag}", ... 6-8 total, mix of English and {L} tags],
 "characters": [{{"name": "...", "voice": "narrator|baby|kid_boy|kid_girl|man|woman|grandpa|grandma|small_animal|big_animal",
                 "look": "English visual description, SAME in every scene (age, face, clothes, colours, species)"}}],
 "lines": [{{"speaker": "Narrator or a character name", "text": "spoken {L} line"}}],
 "scenes": [{{"image_prompt": "ENGLISH. {style}, vertical 9:16. Characters with their full 'look' + setting +
             the action of this moment + emotion + camera angle. No text.",
             "motion": "the main action in this shot (who moves and how)",
             "veo_prompt": "complete 8-second video prompt in ENGLISH: {style}, vertical 9:16, full character
             description, setting, continuous action, camera move, lighting, mood; ambient sound only, no speech, no text",
             "keywords": "2-3 English words",
             "stock_query": "2-4 simple English words to find a matching REAL stock video (e.g. 'ocean waves sunset')"}}]
}}
Give exactly 8 scenes that follow the story in order."""


def build_moral_prompt(cfg, lang, avoid, length_hint):
    """Mixed channel: FUN / MORAL / LEARN / MOTIVATION by the theme's prefix. MORAL = complete moral story."""
    kind, value = content_kind(cfg.get("_theme_now") or cfg.get("theme"))
    if kind == "fun":
        return build_fun_prompt(cfg, lang, avoid, value)
    if kind == "learn":
        return build_learn_prompt(cfg, lang, avoid, value)
    if kind == "motivation":
        return build_motivation_prompt(cfg, lang, avoid, value)
    if kind == "explain":
        return build_explain_prompt(cfg, lang, avoid, value)
    if kind == "travel":
        return build_travel_prompt(cfg, lang, avoid, value)
    L = lang["label"]
    style = cfg.get("visual_style", "3D Pixar/Disney-style animation, adorable, expressive faces, cinematic lighting")
    return f"""You are an expert children's storyteller who writes short animated MORAL STORIES for families
(like the best Panchatantra, Jataka, Tenali Raman, Akbar-Birbal and Aesop-style stories, and modern
moral stories on Indian kids' YouTube channels). Your stories are simple, warm, easy for a 5-year-old
to understand, and every story teaches ONE clear lesson.

Lesson (value) for THIS story: {value}
You may retell a well-known traditional folk tale that teaches this lesson in a fresh, vivid way, OR
write a new original story. It must NOT be the same as these earlier stories:
{avoid}

{cast_text(cfg)}STORY RULES (very important):
1. ONE complete story with a beginning, middle and end - NOT a part of a series, no cliffhanger.
2. Structure, in this order:
   - HOOK (first line, ~3 s): a surprising or emotional moment that makes people stop scrolling.
   - SETUP (~7 s): who the hero is and where they are.
   - PROBLEM (by ~20 s): one simple problem or a wrong choice (greed, a lie, laziness, pride...).
   - TURNING POINT (by ~35 s): what happens because of that choice; the hero learns.
   - HAPPY / SATISFYING ENDING (~45 s): the problem is solved, kindness or honesty wins.
3. The lesson must be SHOWN by what happens in the story, so a child understands it without being told.
4. 2-3 characters only, with clear names. Simple story, no sub-plots, nothing scary or violent.
5. Language: ALL spoken words in {L} (native script). Use very simple, natural, everyday spoken {L}
   that families really speak - correct grammar, short sentences (max ~12 words each), no difficult
   or bookish words, no English words unless that is how people normally say it.
6. 7-9 SHORT lines in total, about 55-70 words (30-40 seconds when spoken). A Narrator tells the story
   and the characters speak short emotional lines.
7. Do NOT put the moral inside "lines" - give it separately in "moral". Do NOT add any
   like/follow/subscribe line - both are added automatically at the end.
{VIRAL_RULES}
Return JSON only:
{{
 "topic_en": "English one-line summary of the story and its lesson",
 "title": "catchy {L} title with 1-2 emojis, max 60 characters (say it is a moral story)",
 "description": "2 sentences in {L}: what happens + the lesson",
 "moral": "the lesson in ONE short, simple {L} sentence (max 12 words)",
 "comment_question": "one short fun question in {L} that makes viewers comment",
 "moral_en": "the same lesson in English",
 "hashtags": ["#shorts", "#moralstories", "#kidsstories", ... 6-8 total, mix of English and {L} tags],
 "characters": [{{"name": "...", "voice": "narrator|baby|kid_boy|kid_girl|man|woman|grandpa|grandma|small_animal|big_animal",
                 "look": "English visual description, SAME in every scene (age, face, clothes, colours, species)"}}],
 "lines": [{{"speaker": "Narrator or a character name", "text": "spoken {L} line"}}],
 "scenes": [{{"image_prompt": "ENGLISH. {style}, vertical 9:16. Describe the characters with their full
             'look' + setting + the action of this moment + emotion + camera angle. No text.",
             "motion": "the main action that happens in this shot (who moves and how)",
             "veo_prompt": "complete 8-second video prompt in ENGLISH: {style}, vertical 9:16, full character
             description, setting, continuous action, camera move, lighting, mood; ambient sound only, no
             speech, no text",
             "keywords": "2-3 English words"}}]
}}
Give exactly 8 scenes that follow the story in order (hook, setup, problem, turning point, ending)."""


def polish_language(cfg, script, lang_key, lang):
    """Second check by Gemini: make every spoken line natural, correct, simple spoken language."""
    if lang_key == "english" or not script.get("lines") or not key_list(cfg, "gemini_api_key"):
        return script
    L = lang["label"]
    items = [str(l.get("text", "")) for l in script["lines"]]
    prompt = f"""You are a native {L} speaker and a children's story editor.
Below are the spoken lines of a short animated story for families, plus its last line.
Fix them so that each line is natural, grammatically correct, simple everyday spoken {L} (native
script) that a 5-year-old understands. Keep the same meaning, the same number of lines and the same
order. Keep lines short. Do not add new lines, emojis or English words that people would not use.

Return JSON only: {{"lines": ["...", "..."], "moral": "the fixed MORAL / LAST LINE", "title": "...", "description": "...",
 "narration": "x", "scenes": [1,2,3,4]}}

TITLE: {script.get('title', '')}
DESCRIPTION: {script.get('description', '')}
MORAL / LAST LINE: {script.get('takeaway') or script.get('moral', '')}
LINES:
""" + "\n".join(f"{n + 1}. {t}" for n, t in enumerate(items))
    try:
        fixed = try_gemini(cfg, prompt)
        new = (fixed or {}).get("lines") or []
        if len(new) == len(items) and all(isinstance(t, str) and t.strip() for t in new):
            for l, t in zip(script["lines"], new):
                l["text"] = t.strip()
            for k in ("title", "description"):
                if isinstance(fixed.get(k), str) and fixed[k].strip():
                    script[k] = fixed[k].strip()
            if isinstance(fixed.get("moral"), str) and fixed["moral"].strip():
                script["takeaway" if script.get("takeaway") else "moral"] = fixed["moral"].strip()
            script["narration"] = " ".join(l.get("text", "") for l in script["lines"] if l.get("text"))
            log(f"   {L} language checked and polished by Gemini")
    except Exception as e:
        log(f"   (language polish skipped: {str(e)[:80]})")
    return script


def build_story_prompt(cfg, lang, avoid, length_hint):
    fmt = cfg.get("_theme_now") or cfg.get("theme")
    extra_tags = " ".join(cfg.get("language_hashtags", {}).get(lang["label"].lower(), []))
    return f"""You are a top creator of VIRAL funny animated Shorts/Reels (like "baby police officer",
"tiger cub and the mole", talking animals, cute toddlers in grown-up jobs). Audience: families in India
and worldwide. Everything must be wholesome, kind and safe for all ages.

Format for THIS video: {fmt}

Write ONE brand-new {cfg.get('min_seconds', 40)}-{cfg.get('max_seconds', 50)} second episode with ALL spoken words in {lang['label']} (native script;
simple, everyday, funny {lang['label']} that people really speak). It must NOT repeat these earlier ideas:
{avoid}

{cast_text(cfg)}Viral rules: the first line is a hook that makes people stop scrolling (a surprise, a funny question or
a cute moment); 2-3 characters; quick back-and-forth dialogue; one big funny twist near the end; a
sweet or funny last line. Do NOT add any like/follow/subscribe line - it is added automatically.

Return JSON only:
{{
 "topic_en": "short English summary of the idea",
 "title": "catchy title in {lang['label']} with 1-2 emojis, max 60 characters",
 "description": "1-2 sentences in {lang['label']}",
 "hashtags": ["#shorts", "#funny", ... 6-8 total, mix of English and {lang['label']} tags {extra_tags}],
 "characters": [{{"name": "...", "voice": "narrator|baby|kid_boy|kid_girl|man|woman|grandpa|grandma|small_animal|big_animal",
                 "look": "English visual description, same every scene (age, clothes, colours, species)"}}],
 "lines": [{{"speaker": "Narrator or a character name", "text": "spoken {lang['label']} line"}}],
 "scenes": [{{"image_prompt": "ENGLISH. 3D Pixar/Disney-style animation, adorable, expressive faces, vertical 9:16,
             cinematic lighting. Describe the characters with their full 'look' every time + setting + action. No text.",
             "motion": "what moves in this shot",
             "veo_prompt": "complete 8-second Veo video prompt in ENGLISH: cinematic 3D animated film quality,
             vertical 9:16, full description of the characters (same look every time), setting, action,
             camera move, lighting, mood; ambient sound effects only, no spoken dialogue, no text",
             "keywords": "2-3 English words"}}]
}}
Use 7-9 SHORT lines, about 50-65 words in total (max 45 seconds spoken; keep it SHORT), and exactly 10 scenes (quick shots, each a different camera angle or moment) that follow the story."""


def build_ad_prompt(cfg, lang, avoid, length_hint):
    b = cfg.get("business", {})
    facts = "\n".join(f"- {k}: {v}" for k, v in b.items() if str(v).strip())
    return f"""You create cute, funny 30-40 second animated advertisement Reels for small local businesses
in India. Make ONE ad in {lang['label']} (native script, simple everyday spoken {lang['label']}).

Business details (use ONLY these facts - never invent prices, discounts, awards or claims):
{facts}

Earlier ad ideas to avoid repeating:
{avoid}

Style: adorable 3D Pixar-style characters (a toddler, a family or talking animals) in a short funny
situation that naturally leads to this business; warm and positive; ends with the narrator clearly
saying the business name, what it offers, the area/address and the phone number (if given) and
inviting people to visit.

Return JSON only:
{{
 "topic_en": "short English summary",
 "title": "catchy title in {lang['label']} with 1-2 emojis, max 60 characters",
 "description": "1-2 sentences in {lang['label']}",
 "hashtags": ["#...", 5-7 local/business hashtags],
 "characters": [{{"name": "...", "voice": "narrator|baby|kid_boy|kid_girl|man|woman|grandpa|grandma|small_animal|big_animal",
                 "look": "English visual description, same every scene"}}],
 "lines": [{{"speaker": "Narrator or a character name", "text": "spoken {lang['label']} line"}}],
 "scenes": [{{"image_prompt": "ENGLISH. 3D Pixar-style animation, vertical 9:16, bright, cheerful. Show the
             characters (full look) and the kind of business (shop, food, clinic, school...). No text, no logos.",
             "motion": "what moves", "veo_prompt": "complete 8-second video prompt", "keywords": "2-3 English words"}}]
}}
Use 7-10 SHORT lines, about 55-75 words in total ({length_hint}), and exactly 10 scenes (quick shots)."""


_SKIP = ("image", "tts", "embedding", "live", "audio", "vision", "aqa", "learnlm", "imagen",
         "veo", "native", "computer-use", "robotics", "nano-banana")


def gemini_models(cfg, key):
    """Your preferred models first, then every text model this key can use (newest first)."""
    models = [m for m in cfg.get("gemini_models", []) if m]
    if cfg.get("gemini_model"):
        models.insert(0, cfg["gemini_model"])
    try:
        found, token = [], ""
        for _ in range(5):
            url = f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={key}"
            if token:
                url += f"&pageToken={token}"
            data = http_json(url, timeout=30)
            for m in data.get("models", []):
                name = m.get("name", "").replace("models/", "")
                if "generateContent" not in m.get("supportedGenerationMethods", []):
                    continue
                if not name.startswith("gemini") or any(w in name for w in _SKIP):
                    continue
                found.append(name)
            token = data.get("nextPageToken")
            if not token:
                break

        def rank(n):
            ver = re.findall(r"gemini-(\d+(?:\.\d+)?)", n)
            v = float(ver[0]) if ver else 0
            tier = 0 if "flash" in n and "lite" not in n else 1 if "lite" in n else 2
            preview = 1 if ("preview" in n or "exp" in n) else 0
            return (tier, preview, -v, n)

        models += sorted(set(found), key=rank)
    except Exception as e:
        log(f"Could not list Gemini models ({str(e)[:120]}); using defaults.")
    models += ["gemini-flash-latest", "gemini-flash-lite-latest", "gemini-pro-latest"]
    out = []
    for m in models:
        if m not in out:
            out.append(m)
    return out[:12]


_GEMINI_SKIP = set()   # models that were slow / busy / out of quota during THIS run


def try_gemini(cfg, prompt):
    """Try the model that worked last time FIRST, skip models that were slow or busy earlier in this
    run, and never wait more than ~60 s on one model."""
    keys = key_list(cfg, "gemini_api_key")
    remembered = load_json(KEYS_FILE, {}).get("gemini_last_good", {})
    for ki, key in enumerate(keys, 1):
        models = gemini_models(cfg, key)
        good = remembered.get(key[-6:])
        if good in models:
            models = [good] + [m for m in models if m != good]
        for model in models:
            if (key, model) in _GEMINI_SKIP:
                continue
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            body = {"contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0}}
            try:
                data = http_json(url, body, timeout=int(cfg.get("gemini_timeout_sec", 60)))
                text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
                s = parse_script(text)
                log(f"Script written by Gemini key #{ki} / {model}")
                try:   # remember the model that worked, so next time it is tried first
                    kd = load_json(KEYS_FILE, {})
                    kd.setdefault("gemini_last_good", {})[key[-6:]] = model
                    save_json(KEYS_FILE, kd)
                except Exception:
                    pass
                return s
            except urllib.error.HTTPError as e:
                _GEMINI_SKIP.add((key, model))
                why = {429: "busy/limit", 503: "busy", 500: "server hiccup", 404: "not available"}.get(e.code, f"HTTP {e.code}")
                log(f"   Gemini {model}: {why} - using next model")
                if e.code in (401, 403):
                    break  # this key is bad; next key
            except Exception as e:
                _GEMINI_SKIP.add((key, model))
                why = "too slow" if "timed out" in str(e) else str(e)[:80]
                log(f"   Gemini {model}: {why} - using next model")
    return None


def try_openai_style(name, url, key, models, prompt):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    for model in models:
        body = {"model": model, "temperature": 1.0,
                "messages": [{"role": "system", "content": "Reply with valid JSON only."},
                             {"role": "user", "content": prompt}]}
        try:
            data = http_json(url, body, headers, timeout=180)
            s = parse_script(data["choices"][0]["message"]["content"])
            log(f"Script written by {name} / {model}")
            return s
        except urllib.error.HTTPError as e:
            log(f"{name} / {model}: HTTP {e.code} - trying next")
        except Exception as e:
            log(f"{name} / {model}: {str(e)[:120]} - trying next")
    return None


def openrouter_free_models(key):
    try:
        data = http_json("https://openrouter.ai/api/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
        free = [m["id"] for m in data.get("data", []) if m.get("id", "").endswith(":free")]
        good = [m for m in free if any(w in m for w in ("gemini", "llama", "qwen", "deepseek", "mistral", "gpt"))]
        return (good or free)[:6]
    except Exception:
        return ["openrouter/auto"]


def groq_models(key):
    try:
        data = http_json("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
        ids = [m["id"] for m in data.get("data", [])
               if not any(w in m["id"] for w in ("whisper", "tts", "guard", "embed", "vision"))]
        ids.sort(key=lambda i: (0 if ("70b" in i or "120b" in i or "large" in i) else 1, i))
        return ids[:5]
    except Exception:
        return ["llama-3.3-70b-versatile"]


def _chat_text(url, key, model, prompt, timeout=150):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    body = {"model": model, "temperature": 0.9,
            "messages": [{"role": "system", "content": "Reply with valid JSON only."},
                         {"role": "user", "content": prompt}]}
    data = http_json(url, body, headers, timeout=timeout)
    return data["choices"][0]["message"]["content"]


def other_ai_text(cfg, prompt):
    """A second AI writer besides Gemini: ChatGPT (if you add an OpenAI key) -> Groq -> OpenRouter ->
    Pollinations (free, no key, GPT-based). Returns (name, text) or (None, None)."""
    tries = []
    for key in key_list(cfg, "openai_api_key"):
        tries += [("ChatGPT", "https://api.openai.com/v1/chat/completions", key, m)
                  for m in cfg.get("openai_models", ["gpt-4o-mini"])]
    for key in key_list(cfg, "groq_api_key"):
        tries += [("Groq", "https://api.groq.com/openai/v1/chat/completions", key, m) for m in groq_models(key)[:2]]
    for key in key_list(cfg, "openrouter_api_key"):
        tries += [("OpenRouter", "https://openrouter.ai/api/v1/chat/completions", key, m)
                  for m in openrouter_free_models(key)[:2]]
    tries += [("Pollinations-GPT (free)", "https://text.pollinations.ai/openai", None, m) for m in ("openai", "openai-large")]
    for name, url, key, model in tries:
        try:
            t = _chat_text(url, key, model, prompt, timeout=90)
            if t and "{" in t:
                return f"{name} / {model}", t
        except Exception as e:
            log(f"   {name} / {model}: {str(e)[:70]}")
    return None, None


def best_of_two(cfg, prompt, parse, what="script"):
    """Writes the script with Gemini AND a second AI, then Gemini picks the more viral one.
    parse(text) must return the parsed script or raise. Falls back to whichever works."""
    drafts = []
    try:
        drafts.append(("Gemini", parse(gemini_text(cfg, prompt))))
    except Exception as e:
        log(f"   Gemini {what}: {str(e)[:70]}")
    if cfg.get("second_ai_writer", True) or not drafts:
        name, t = other_ai_text(cfg, prompt)
        if t:
            try:
                drafts.append((name, parse(t)))
            except Exception as e:
                log(f"   {name} {what} not usable: {str(e)[:70]}")
    if not drafts:
        return None
    if len(drafts) == 1:
        log(f"   {what} written by {drafts[0][0]}")
        return drafts[0][1]
    judge = ("You judge YouTube Shorts scripts. Which of these two would get MORE views, watch-to-the-end and "
             "follows (stronger hook in the first second, clearer story, funnier or more emotional ending, "
             "natural language)? Reply with only the letter A or B.\n\nA:\n"
             + json.dumps(drafts[0][1], ensure_ascii=False)[:6000] + "\n\nB:\n"
             + json.dumps(drafts[1][1], ensure_ascii=False)[:6000])
    ans = (gemini_text(cfg, judge, timeout=60) or "")
    if not ans.strip():
        _, ans = other_ai_text(cfg, judge)
        ans = ans or "A"
    pick = 1 if re.search(r"\bB\b", ans.strip()[:20]) else 0
    log(f"   {what}: wrote 2 versions ({drafts[0][0]} vs {drafts[1][0]}) - picked {drafts[pick][0]}")
    return drafts[pick][1]


def write_script(cfg, lang, past_topics, length_hint):
    if not key_list(cfg, "gemini_api_key") and not key_list(cfg, "groq_api_key") \
            and not key_list(cfg, "openrouter_api_key"):
        log("No API keys in config.json - only the keyless free service will be tried.")
    prompt = build_prompt(cfg, lang, past_topics, length_hint)
    for round_no in range(3):
        s = try_gemini(cfg, prompt)
        if s:
            return s
        for key in key_list(cfg, "groq_api_key"):
            s = try_openai_style("Groq", "https://api.groq.com/openai/v1/chat/completions",
                                 key, groq_models(key), prompt)
            if s:
                return s
        for key in key_list(cfg, "openrouter_api_key"):
            s = try_openai_style("OpenRouter", "https://openrouter.ai/api/v1/chat/completions",
                                 key, openrouter_free_models(key), prompt)
            if s:
                return s
        # Keyless free service (always available as last resort)
        s = try_openai_style("Pollinations", "https://text.pollinations.ai/openai", None,
                             ["openai", "openai-large", "mistral"], prompt)
        if s:
            return s
        wait = 60 * (round_no + 1)
        log(f"All AI services busy. Waiting {wait}s, then trying everything again.")
        time.sleep(wait)
    raise RuntimeError("No AI service returned a usable script. Try again later.")


# ---------------------------------------------------------------- 2. voice (edge-tts)
VOICE_BACKUPS = {
    "en": ["en-US-AndrewMultilingualNeural", "en-US-GuyNeural", "en-US-ChristopherNeural",
           "en-US-AriaNeural", "en-US-JennyNeural", "en-GB-RyanNeural"],
    "kn": ["kn-IN-GaganNeural", "kn-IN-SapnaNeural"],
    "hi": ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"],
    "ta": ["ta-IN-ValluvarNeural", "ta-IN-PallaviNeural"],
    "te": ["te-IN-MohanNeural", "te-IN-ShrutiNeural"],
}
MAC_SAY = {"en": ["Samantha", "Alex", "Daniel"], "hi": ["Lekha"]}


def make_voice(text, voice, out_mp3):
    """Edge neural voice -> backup voices of the same language -> macOS built-in voice."""
    import edge_tts  # pip3 install edge-tts
    text = re.sub(r"[*_#`~<>\[\]{}|]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    prefix = voice.split("-")[0]
    voices = [voice] + [v for v in VOICE_BACKUPS.get(prefix, []) if v != voice]

    async def go(v):
        await edge_tts.Communicate(text, v).save(str(out_mp3))

    for v in voices:
        for attempt in range(2):
            try:
                asyncio.run(go(v))
                if Path(out_mp3).exists() and Path(out_mp3).stat().st_size > 5000:
                    if v != voice:
                        log(f"   voice: used backup voice {v}")
                    return
                raise RuntimeError("empty audio")
            except Exception as e:
                log(f"Voice {v} attempt {attempt + 1} failed: {str(e)[:90]}")
                time.sleep(6)
    if shutil.which("say"):
        for sv in MAC_SAY.get(prefix, []):
            try:
                aiff = Path(out_mp3).with_suffix(".aiff")
                run(["say", "-v", sv, "-o", str(aiff), text])
                run(["ffmpeg", "-y", "-v", "error", "-i", str(aiff), "-c:a", "libmp3lame", "-q:a", "3",
                     str(out_mp3)])
                log(f"   voice: used the Mac's built-in voice {sv}")
                return
            except Exception as e:
                log(f"Mac voice {sv} failed: {str(e)[:90]}")
    raise RuntimeError("Voice generation failed (all voices). Try again later or run: "
                       "python3 -m pip install --user --upgrade edge-tts")


VOICE_SETS = {  # free Edge voices: (male, female, child-ish)
    "en": ("en-US-GuyNeural", "en-US-JennyNeural", "en-US-AnaNeural"),
    "kn": ("kn-IN-GaganNeural", "kn-IN-SapnaNeural", "kn-IN-SapnaNeural"),
    "hi": ("hi-IN-MadhurNeural", "hi-IN-SwaraNeural", "hi-IN-SwaraNeural"),
    "ta": ("ta-IN-ValluvarNeural", "ta-IN-PallaviNeural", "ta-IN-PallaviNeural"),
    "te": ("te-IN-MohanNeural", "te-IN-ShrutiNeural", "te-IN-ShrutiNeural"),
}
ROLE_STYLE = {  # role -> (which voice, rate, pitch)
    "narrator": ("m", "+0%", "+0Hz"), "man": ("m", "+0%", "-2Hz"), "woman": ("f", "+0%", "+0Hz"),
    "baby": ("c", "+6%", "+45Hz"), "kid_boy": ("c", "+6%", "+25Hz"), "kid_girl": ("c", "+6%", "+35Hz"),
    "grandpa": ("m", "-10%", "-8Hz"), "grandma": ("f", "-10%", "-4Hz"),
    "small_animal": ("f", "+10%", "+30Hz"), "big_animal": ("m", "-8%", "-14Hz"),
}
SERIES_NEXT = {   # said before the subscribe line when another part follows
    "english": "Part {n} is coming tomorrow, follow so you don't miss it!",
    "kannada": "ಪಾರ್ಟ್ {n} ನಾಳೆ ಬರುತ್ತೆ, ಮಿಸ್ ಮಾಡ್ಕೋಬೇಡಿ!",
    "hindi": "पार्ट {n} कल आएगा, मिस मत करना!",
    "tamil": "பார்ட் {n} நாளைக்கு வருது, மிஸ் பண்ணாதீங்க!",
    "telugu": "పార్ట్ {n} రేపు వస్తుంది, మిస్ అవ్వకండి!",
}
FOLLOW_TEASER = {   # "Tomorrow: <topic>! Follow so you don't miss it."
    "english": "Tomorrow: {t}! Follow so you don't miss it.",
    "kannada": "ನಾಳೆ: {t}! ಮಿಸ್ ಮಾಡ್ಕೋಬೇಡಿ, ಫಾಲೋ ಮಾಡಿ.",
    "hindi": "कल: {t}! मिस न करें, फॉलो करें।",
    "tamil": "நாளை: {t}! மிஸ் பண்ணாதீங்க, ஃபாலோ பண்ணுங்க.",
    "telugu": "రేపు: {t}! మిస్ అవ్వకండి, ఫాలో చేయండి.",
}


def teaser_line(cfg, next_topic, lang_key, lang):
    """Short spoken teaser of tomorrow's video in the video's language (makes people follow)."""
    topic = re.sub(r"\(.*?\)", "", str(next_topic)).strip()
    if lang_key != "english" and key_list(cfg, "gemini_api_key"):
        t = gemini_text(cfg, f"Write a very short, exciting teaser (max 6 words) in natural spoken {lang['label']} "
                             f"(native script) for a kids' video about: {topic}. Make it a curiosity question if "
                             f"possible. Reply with the teaser only, no quotes.", timeout=40)
        if t:
            topic = t.strip().strip('"').splitlines()[0][:80]
        else:
            return ""
    elif lang_key != "english":
        return ""
    q = bool(re.match(r"(why|what|how|who|where|when|can|do|does|is)\b", topic, re.I)) or topic.endswith("?")
    line = FOLLOW_TEASER.get(lang_key, FOLLOW_TEASER["english"]).format(t=topic.rstrip("!?. "))
    return line.replace("!", "?", 1) if q else line


OUTRO = {
    "english": "Did you enjoy it? Like, comment, share with a friend, and follow and subscribe for a new story every day!",
    "kannada": "ಈ ವಿಡಿಯೋ ಇಷ್ಟ ಆಯ್ತಾ? ಲೈಕ್ ಮಾಡಿ, ಕಮೆಂಟ್ ಮಾಡಿ, ಫ್ರೆಂಡ್ಸ್‌ಗೆ ಶೇರ್ ಮಾಡಿ, ಹಾಗೂ ಪ್ರತಿದಿನ ಹೊಸ ಕಥೆಗಾಗಿ ಫಾಲೋ ಮತ್ತು ಸಬ್‌ಸ್ಕ್ರೈಬ್ ಮಾಡಿ!",
    "hindi": "वीडियो पसंद आया? लाइक, कमेंट और शेयर करें, और रोज़ नई कहानी के लिए फॉलो और सब्सक्राइब करें!",
    "tamil": "இந்த வீடியோ பிடிச்சிருந்தா லைக், ஃபாலோ, சப்ஸ்கிரைப் பண்ணுங்க!",
    "telugu": "ఈ వీడియో నచ్చితే దయచేసి లైక్, ఫాలో, సబ్‌స్క్రైబ్ చేయండి!",
}
LANG_CODE = {"english": "en", "kannada": "kn", "hindi": "hi", "tamil": "ta", "telugu": "te"}


KOKORO_ROLES = {   # role -> (Kokoro voice, pitch factor, speed)  - English only
    "narrator": ("am_michael", 1.0, 1.0), "man": ("am_adam", 1.0, 1.0), "woman": ("af_heart", 1.0, 1.0),
    "baby": ("af_sky", 1.32, 1.0), "kid_boy": ("am_puck", 1.22, 1.03), "kid_girl": ("af_bella", 1.22, 1.03),
    "grandpa": ("bm_george", 0.94, 0.92), "grandma": ("bf_emma", 0.97, 0.92),
    "small_animal": ("af_nova", 1.28, 1.05), "big_animal": ("am_onyx", 0.86, 0.95),
}
USE_KOKORO = [True]


def kokoro_ready():
    la = HERE / "localai"
    py = local_ai_python()
    return (USE_KOKORO[0] and py and (la / "kokoro" / "kokoro-v1.0.onnx").exists()
            and (la / "kokoro" / "voices-v1.0.bin").exists())


def kokoro_lines(items, tmp):
    """items: [(index, text, role)] -> {index: wav_path} made with Kokoro (very natural English)."""
    la = HERE / "localai" / "kokoro"
    jobs, outs = [], {}
    for i, text, role in items:
        v, pitch, speed = KOKORO_ROLES.get(role, KOKORO_ROLES["narrator"])
        raw = Path(tmp) / f"kok{i}.wav"
        jobs.append({"text": text, "voice": v, "speed": speed, "lang": "en-us", "out": str(raw)})
        outs[i] = (raw, pitch)
    jf = Path(tmp) / "kokoro_jobs.json"
    jf.write_text(json.dumps({"model": str(la / "kokoro-v1.0.onnx"), "voices": str(la / "voices-v1.0.bin"),
                              "jobs": jobs}, ensure_ascii=False), encoding="utf-8")
    try:
        subprocess.run([local_ai_python(), str(HERE / "kokoro_tts.py"), str(jf)], timeout=900,
                       capture_output=True)
    except Exception as e:
        log(f"   Kokoro voice skipped: {str(e)[:80]}")
        return {}
    res = load_json(jf.with_suffix(".result.json"), {})
    done = {}
    for i, (raw, pitch) in outs.items():
        if res.get(str(raw)) != "ok" or not raw.exists():
            continue
        out = Path(tmp) / f"line{i}.mp3"
        af = "anull" if abs(pitch - 1.0) < 0.01 else \
            f"asetrate={int(24000 * pitch)},aresample=24000,atempo={1 / pitch:.4f}"
        try:
            run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af", af, "-c:a", "libmp3lame", "-q:a", "2",
                 str(out)])
            done[i] = out
        except Exception:
            pass
    if done:
        log(f"   {len(done)}/{len(items)} lines voiced with Kokoro (natural English voices)")
    return done


def make_dialogue(script, lang_key, out_mp3, tmp):
    """One voice per character. Returns [(text, start, end)] for perfectly timed captions."""
    import edge_tts
    code = LANG_CODE[lang_key]
    male, female, child = VOICE_SETS[code]
    roles = {"narrator": "narrator"}
    for c in script.get("characters", []):
        roles[str(c.get("name", "")).strip().lower()] = str(c.get("voice", "man")).lower()
    segs, timeline, t = [], [], 0.0
    gap = 0.22
    kok = {}
    if code == "en" and kokoro_ready():
        items = []
        for i, line in enumerate(script.get("lines", [])):
            text = re.sub(r"[*_#`~<>\[\]{}|]", " ", str(line.get("text", ""))).strip()
            if text:
                items.append((i, text, roles.get(str(line.get("speaker", "narrator")).strip().lower(), "narrator")))
        kok = kokoro_lines(items, tmp)
    for i, line in enumerate(script.get("lines", [])):
        text = re.sub(r"[*_#`~<>\[\]{}|]", " ", str(line.get("text", ""))).strip()
        if not text:
            continue
        role = roles.get(str(line.get("speaker", "narrator")).strip().lower(), "narrator")
        which, rate, pitch = ROLE_STYLE.get(role, ROLE_STYLE["narrator"])
        voice = {"m": male, "f": female, "c": child}[which]
        seg = Path(tmp) / f"line{i}.mp3"
        ok = i in kok
        for v, r, p in ([] if ok else ((voice, rate, pitch), (voice, "+0%", "+0Hz"), (male, "+0%", "+0Hz"), (female, "+0%", "+0Hz"))):
            try:
                asyncio.run(edge_tts.Communicate(text, v, rate=r, pitch=p).save(str(seg)))
                if seg.exists() and seg.stat().st_size > 1500:
                    ok = True
                    break
            except Exception as e:
                log(f"   voice line {i + 1} ({v}): {str(e)[:70]}")
                time.sleep(3)
        if not ok:
            continue
        d = media_duration(seg)
        segs.append(seg)
        timeline.append((text, t, t + d))
        t += d + gap
    if not segs:
        raise RuntimeError("Voice generation failed for every line.")
    inputs, parts = [], []
    for k, seg in enumerate(segs):
        inputs += ["-i", str(seg)]
        parts.append(f"[{k}:a]aresample=24000,aformat=channel_layouts=mono,apad=pad_dur={gap}[a{k}]")
    graph = ";".join(parts) + ";" + "".join(f"[a{k}]" for k in range(len(segs))) + \
        f"concat=n={len(segs)}:v=0:a=1[out]"
    run(["ffmpeg", "-y", "-v", "error"] + inputs + ["-filter_complex", graph, "-map", "[out]",
         "-c:a", "libmp3lame", "-q:a", "3", str(out_mp3)])
    log(f"   {len(segs)} dialogue lines voiced ({len(set(roles.values()))} voices)")
    return timeline


# ---------------------------------------------------------------- 3. pictures (several free sources)
def _save_image(raw, out_png, tmp, tag, crop_bottom=0.0):
    if len(raw) < 10_000:
        raise ValueError("image too small")
    src = Path(tmp) / f"raw_{tag}.img"
    src.write_bytes(raw)
    vf = []
    if crop_bottom:   # cut off the free service's small watermark at the bottom, keep 9:16
        keep = 1.0 - crop_bottom
        vf = ["-vf", f"crop=iw*{keep:.3f}:ih*{keep:.3f}:(iw-iw*{keep:.3f})/2:0"]
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src)] + vf + ["-frames:v", "1", str(out_png)])


_POLL_LAST = [0.0]
_DISABLED = set()          # sources that cannot work this run (no free quota / endpoint gone)
_NASA_USED = set()
_POLL_FAILS = [0]


def _pollinations(prompt, seed, model, key=None):
    """Free tier: about 1 picture per 15 s without a key. We wait politely and retry."""
    q = urllib.parse.quote(prompt[:700])
    url = (f"https://image.pollinations.ai/prompt/{q}"
           f"?width={min(W, 1080)}&height={min(H, 1920)}&nologo=true&seed={seed}&model={model}")
    headers = {"User-Agent": "Mozilla/5.0 AethrionShorts", "Referer": "aethrioninfinity"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    last_err = None
    for attempt in range(4):
        gap = (6 if key else 17) - (time.time() - _POLL_LAST[0])
        if gap > 0:
            time.sleep(gap)
        _POLL_LAST[0] = time.time()
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=180, context=SSL_CTX) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code not in (402, 429, 500, 502, 503, 504):
                raise
            log(f"   Pollinations busy (HTTP {e.code}), waiting...")
            time.sleep(10 + 10 * attempt)
        except Exception as e:
            last_err = e
            time.sleep(5)
    raise last_err


def _nasa(keywords, seed):
    """NASA Image Library - free, no key, real space photos."""
    q = urllib.parse.quote(keywords)
    data = http_json(f"https://images-api.nasa.gov/search?q={q}&media_type=image", timeout=40)
    items = data.get("collection", {}).get("items", [])
    random.Random(seed).shuffle(items)
    for it in items[:15]:
        nasa_id = (it.get("data") or [{}])[0].get("nasa_id")
        if not nasa_id or nasa_id in _NASA_USED:
            continue
        try:
            assets = http_json(f"https://images-api.nasa.gov/asset/{urllib.parse.quote(nasa_id)}", timeout=40)
            hrefs = [a["href"] for a in assets.get("collection", {}).get("items", [])]
            pick = next((h for h in hrefs if "~large" in h and h.lower().endswith((".jpg", ".png"))), None) \
                or next((h for h in hrefs if "~medium" in h), None) \
                or next((h for h in hrefs if "~orig" in h and h.lower().endswith(".jpg")), None)
            if not pick:
                continue
            req = urllib.request.Request(pick.replace("http://", "https://"),
                                         headers={"User-Agent": "Mozilla/5.0 AethrionShorts"})
            with urllib.request.urlopen(req, timeout=90, context=SSL_CTX) as r:
                raw = r.read()
            if len(raw) > 30_000:
                _NASA_USED.add(nasa_id)
                return raw
        except Exception:
            continue
    raise ValueError(f"no NASA photo for '{keywords}'")


def _huggingface(prompt, key):
    body = json.dumps({"inputs": prompt[:500]}).encode()
    for url in ("https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
                "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-xl-base-1.0"):
        try:
            req = urllib.request.Request(url, data=body, headers={
                "Authorization": f"Bearer {key}", "Content-Type": "application/json", "Accept": "image/png"})
            with urllib.request.urlopen(req, timeout=180, context=SSL_CTX) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
    raise last


def _gemini_image(prompt, key):
    import base64
    data = http_json(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={key}", timeout=30)
    models = [m["name"].replace("models/", "") for m in data.get("models", [])
              if "image" in m.get("name", "") and "generateContent" in m.get("supportedGenerationMethods", [])]
    last = ValueError("no image models")
    for model in models[:3]:
        try:
            res = http_json(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                {"contents": [{"parts": [{"text": prompt + ". Vertical 9:16 image."}]}],
                 "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}, timeout=180)
            for part in res["candidates"][0]["content"]["parts"]:
                if "inlineData" in part:
                    return base64.b64decode(part["inlineData"]["data"])
        except urllib.error.HTTPError as e:
            last = e
    raise last


IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")


def _find_image(obj):
    if isinstance(obj, str):
        return obj if obj.lower().endswith(IMAGE_EXT) and Path(obj).exists() else None
    if isinstance(obj, dict):
        for k in ("path", "image", "name", "value", "url"):
            if k in obj:
                r = _find_image(obj[k])
                if r:
                    return r
        for v in obj.values():
            r = _find_image(v)
            if r:
                return r
    if isinstance(obj, (list, tuple)):
        for v in obj:
            r = _find_image(v)
            if r:
                return r
    return None


def _hf_space_image(space, prompt, token, timeout=180, size=(768, 1344)):
    """Free Hugging Face Space (e.g. FLUX.1-schnell) -> image bytes."""
    from gradio_client import Client
    try:
        client = Client(space, token=token) if token else Client(space)
    except TypeError:
        client = Client(space, hf_token=token) if token else Client(space)
    api = client.view_api(return_format="dict", print_info=False)
    for name, info in api.get("named_endpoints", {}).items():
        args, ok, used = [], True, False
        for prm in info.get("parameters", []):
            comp = str(prm.get("component", "")).lower()
            label = (str(prm.get("label", "")) + " " + str(prm.get("parameter_name", ""))).lower()
            if "negative" in label:
                args.append("text, watermark, ugly, deformed, scary, extra fingers")
            elif "prompt" in label and not used and comp in ("textbox", "text"):
                args.append(prompt[:700])
                used = True
            elif "width" in label:
                args.append(size[0])
            elif "height" in label:
                args.append(size[1])
            elif "randomize" in label:
                args.append(True)
            elif prm.get("parameter_has_default"):
                args.append(prm.get("parameter_default"))
            else:
                ok = False
                break
        if not ok or not used:
            continue
        job = client.submit(*args, api_name=name)
        res = job.result(timeout=timeout)
        img = _find_image(res)
        if img:
            return Path(img).read_bytes()
    raise ValueError("no usable image endpoint")


def _hf_space_image_best(space, prompt, token):
    """Try full-size 9:16 first; if the Space has a 1024 limit, use 576x1024."""
    try:
        return _hf_space_image(space, prompt, token, size=(768, 1344))
    except Exception as e:
        if "maximum" in str(e).lower() or "greater than" in str(e).lower():
            return _hf_space_image(space, prompt, token, size=(576, 1024))
        raise


def make_image(cfg, scene, out_png, seed, tmp, previous=None, topic=""):
    prompt = scene.get("image_prompt", topic)
    keywords = (scene.get("keywords") or topic or "galaxy").strip()
    full = prompt + ", cinematic lighting, ultra detailed, no text"
    sources = []
    for k in key_list(cfg, "pollinations_api_key"):
        sources.append(("Pollinations (key)", lambda k=k: _pollinations(full, seed, "flux", k)))
    sources.append(("Pollinations", lambda: _pollinations(full, seed, "flux")))
    use_nasa = cfg.get("nasa_fallback", cfg.get("style") != "story")
    if cfg.get("hf_image_spaces"):
        try:
            import gradio_client  # noqa: F401
            tok = (key_list(cfg, "huggingface_api_key") or [None])[0]
            for sp in cfg["hf_image_spaces"]:
                sources.append((f"HF Space {sp}", lambda sp=sp: _hf_space_image_best(sp, full, tok)))
        except ImportError:
            pass
    if use_nasa:
        sources.append(("NASA photo", lambda: _nasa(keywords, seed)))
        sources.append(("NASA photo (wider search)",
                        lambda: _nasa(keywords.split()[-1] if keywords else "nebula", seed + 1)))
    for k in key_list(cfg, "huggingface_api_key"):
        sources.append((f"Hugging Face ...{k[-4:]}", lambda k=k: _huggingface(full, k)))
    if cfg.get("try_gemini_images", False):
        for k in key_list(cfg, "gemini_api_key"):
            sources.append((f"Gemini image ...{k[-4:]}", lambda k=k: _gemini_image(full, k)))
    if use_nasa:
        sources.append(("NASA photo (general)", lambda: _nasa(random.choice(
            ["nebula", "galaxy", "planet", "hubble", "earth from space", "milky way"]), seed + 2)))
    for name, fn in sources:
        if name in _DISABLED:
            continue
        try:
            _save_image(fn(), out_png, tmp, f"{seed}_{abs(hash(name)) % 999}",
                        crop_bottom=0.06 if name.startswith("Pollinations") else 0.0)
            log(f"   picture from {name}")
            return True
        except urllib.error.HTTPError as e:
            log(f"   {name}: HTTP {e.code}")
            if name.startswith("Pollinations"):
                _POLL_FAILS[0] += 1
                if _POLL_FAILS[0] >= 2:  # still blocked after 2 scenes -> use NASA for the rest
                    _DISABLED.add(name)
                    log("   Pollinations is out of free quota right now - using the other free sources")
            if e.code in (401, 403, 404, 410) or (e.code == 429 and "Gemini" in name):
                _DISABLED.add(name)  # no free access - don't waste time on it again this run
        except Exception as e:
            msg = str(e)[:120]
            log(f"   {name}: {msg}")
            if name.startswith("HF Space") and any(w in msg.lower() for w in (
                    "quota", "exceeded", "not exist", "not found", "paused", "no usable", "runtime error")):
                _DISABLED.add(name)
    if previous and Path(previous).exists():
        shutil.copyfile(previous, out_png)  # reuse earlier scene (different motion is applied)
        log("   re-using previous picture")
        return False
    c0, c1 = random.choice([("0x0b0033", "0x000000"), ("0x1a0040", "0x02101f"), ("0x001a33", "0x200030")])
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"gradients=s={W}x{H}:c0={c0}:c1={c1}:x0=0:y0=0:x1={W}:y1={H}",
         "-frames:v", "1", str(out_png)])
    return False


# ---------------------------------------------------------------- 3b. real moving clips
VIDEO_EXT = (".mp4", ".mov", ".webm", ".m4v")
_HF_STATE = {"fails": 0, "spent": 0.0, "dead": set()}


def _find_video(obj):
    """Gradio results differ per Space; dig out the first video file path."""
    if isinstance(obj, str):
        return obj if obj.lower().endswith(VIDEO_EXT) and Path(obj).exists() else None
    if isinstance(obj, dict):
        for k in ("video", "path", "name", "value"):
            if k in obj:
                v = _find_video(obj[k])
                if v:
                    return v
        for v in obj.values():
            r = _find_video(v)
            if r:
                return r
    if isinstance(obj, (list, tuple)):
        for v in obj:
            r = _find_video(v)
            if r:
                return r
    return None


def _space_call(space, image_path, prompt, token, timeout):
    from gradio_client import Client, handle_file
    try:
        client = Client(space, token=token) if token else Client(space)
    except TypeError:
        client = Client(space, hf_token=token) if token else Client(space)
    api = client.view_api(return_format="dict", print_info=False)
    endpoints = api.get("named_endpoints", {})

    def score(item):
        name, info = item
        comps = [str(p.get("component", "")).lower() for p in info.get("parameters", [])]
        s = 0
        if "image" in comps:
            s += 2
        if any(w in name.lower() for w in ("generate", "video", "i2v", "run", "predict")):
            s += 1
        return -s

    for name, info in sorted(endpoints.items(), key=score):
        args, ok, used_prompt = [], True, False
        for prm in info.get("parameters", []):
            comp = str(prm.get("component", "")).lower()
            label = (str(prm.get("label", "")) + " " + str(prm.get("parameter_name", ""))).lower()
            if comp == "image":
                args.append(handle_file(str(image_path)))
            elif "negative" in label:
                args.append("text, watermark, blurry, distorted face, extra limbs, low quality, "
                            "morphing, flickering, jittery motion")
            elif ("duration" in label or "seconds" in label) and comp in ("slider", "number"):
                args.append(3)     # short clips use less of the free daily GPU quota = more clips
            elif "width" in label and comp in ("slider", "number"):
                args.append(480)   # vertical 9:16-ish output instead of landscape
            elif "height" in label and comp in ("slider", "number"):
                args.append(832)
            elif ("prompt" in label or "text" in label) and not used_prompt and comp in ("textbox", "text"):
                args.append(prompt)
                used_prompt = True
            elif prm.get("parameter_has_default"):
                args.append(prm.get("parameter_default"))
            elif comp in ("video", "state", "file"):
                args.append(None)
            else:
                ok = False
                break
        if not ok or not used_prompt:
            continue
        job = client.submit(*args, api_name=name)
        try:
            res = job.result(timeout=timeout)
        except Exception:
            try:
                job.cancel()
            except Exception:
                pass
            raise
        vid = _find_video(res)
        if vid:
            return vid
    raise ValueError("no usable endpoint/video in this Space")


def free_ai_video(cfg, image_path, prompt):
    """Try free Hugging Face Spaces (image -> short video). Returns a file path or None."""
    if not cfg.get("free_video_ai", False):
        return None
    try:
        import gradio_client  # noqa: F401
    except ImportError:
        log("   (free video AI skipped: run  python3 -m pip install --user gradio_client)")
        cfg["free_video_ai"] = False
        return None
    budget = float(cfg.get("free_video_max_minutes", 20)) * 60
    if _HF_STATE["fails"] >= 3 or _HF_STATE["spent"] > budget:
        return None
    tokens = key_list(cfg, "huggingface_api_key") or [None]
    per_try = float(cfg.get("free_video_timeout_sec", 300))
    for space in cfg.get("hf_video_spaces", []):
        if space in _HF_STATE["dead"]:
            continue
        for tok in tokens:
            t0 = time.time()
            try:
                log(f"   asking free video AI: {space}")
                vid = _space_call(space, image_path, prompt, tok, per_try)
                _HF_STATE["spent"] += time.time() - t0
                _HF_STATE["fails"] = 0
                log(f"   moving clip from {space}")
                return vid
            except Exception as e:
                _HF_STATE["spent"] += time.time() - t0
                msg = str(e)[:140]
                log(f"   {space}: {msg}")
                if any(w in msg.lower() for w in ("quota", "exceeded", "not found", "doesn't exist",
                                                  "does not exist", "paused", "runtime error", "no usable")):
                    _HF_STATE["dead"].add(space)
                    break
    _HF_STATE["fails"] += 1
    return None


QUALITY = {            # 9:16 sizes the Mac AI makes before upscaling to 1080x1920 (multiples of 32)
    "fast": (448, 800),     # quickest
    "high": (544, 960),     # exact 9:16, close to the model's training size (default) - then AI-sharpened to 1080x1920
    "best": (576, 1024),    # a little sharper, slower
}


# ---------------------------------------------------------------- Google Gemini video (Omni Flash, best quality)
_GVIDEO = {"off": None, "made": 0}


def _gvideo_find(obj):
    """Find the video (base64 data or uri) anywhere in the Interactions API reply."""
    if isinstance(obj, dict):
        if obj.get("type") == "video" and (obj.get("data") or obj.get("uri")):
            return obj
        for k in ("steps", "content", "output_video", "outputs", "output"):
            if k in obj:
                r = _gvideo_find(obj[k])
                if r:
                    return r
        for v in obj.values():
            if isinstance(v, (dict, list)):
                r = _gvideo_find(v)
                if r:
                    return r
    elif isinstance(obj, list):
        for v in obj:
            r = _gvideo_find(v)
            if r:
                return r
    return None


def gemini_video(cfg, image_path, prompt, out_mp4):
    """Image -> high quality 1080p 9:16 clip with Google's Gemini Omni Flash video model.
    Uses your Gemini API key. Needs Cloud Billing on the key's Google Cloud project
    (Google AI Pro gives monthly Google Developer Program credits that can pay for it)."""
    if _GVIDEO["off"]:
        return None
    cap = int(cfg.get("gemini_video_max_clips", 6))
    if _GVIDEO["made"] >= cap:
        return None
    # monthly money guard (shared by all channels): never make more clips than you allowed
    usage_file = HERE / "gemini_video_usage.json"
    month = datetime.now().strftime("%Y-%m")
    usage = load_json(usage_file, {})
    limit = int(cfg.get("gemini_video_monthly_limit", 40))
    if usage.get(month, 0) >= limit:
        _GVIDEO["off"] = f"monthly limit of {limit} Gemini clips reached"
        log(f"   Gemini video: this month's limit ({limit} clips) is used up - Mac AI only until next month")
        return None
    keys = key_list(cfg, "gemini_api_key")
    if not keys:
        _GVIDEO["off"] = "no Gemini key"
        return None
    model = cfg.get("gemini_video_model", "gemini-omni-1.1-flash")
    raw = Path(image_path).read_bytes()
    mime = "image/png" if raw[:4] == b"\x89PNG" else "image/jpeg"
    body = {
        "model": model,
        "input": [{"type": "image", "data": base64.b64encode(raw).decode(), "mime_type": mime},
                  {"type": "text", "text": prompt[:1800]}],
        "generation_config": {"video_config": {"task": "image_to_video"}},
        "response_format": {"type": "video", "aspect_ratio": "9:16",
                            "resolution": cfg.get("gemini_video_resolution", "1080p")},
        "store": False,
    }
    last = ""
    for key in keys:
        for attempt in range(2):
            try:
                log(f"   Gemini video ({model}) making a clip...")
                res = http_json("https://generativelanguage.googleapis.com/v1beta/interactions",
                                body, {"x-goog-api-key": key}, timeout=900)
                vid = _gvideo_find(res)
                if not vid:
                    last = f"no video in reply (status {res.get('status')})"
                    break
                if vid.get("data"):
                    Path(out_mp4).write_bytes(base64.b64decode(vid["data"]))
                else:
                    req = urllib.request.Request(vid["uri"], headers={"x-goog-api-key": key})
                    with urllib.request.urlopen(req, timeout=300, context=SSL_CTX) as r:
                        Path(out_mp4).write_bytes(r.read())
                if Path(out_mp4).stat().st_size > 20_000:
                    _GVIDEO["made"] += 1
                    usage = load_json(usage_file, {})
                    usage[month] = usage.get(month, 0) + 1
                    save_json(usage_file, usage)
                    log(f"   Gemini clips used this month: {usage[month]}/{limit}")
                    return Path(out_mp4)
                last = "empty video file"
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "ignore")[:300]
                last = f"HTTP {e.code}: {msg}"
                if e.code in (500, 502, 503, 504) and attempt == 0:
                    time.sleep(20)
                    continue
                break       # 400/403/404/429 -> try the next key
            except Exception as e:
                last = str(e)[:200]
                break
    log(f"   Gemini video not available: {last[:220]}")
    low = last.lower()
    if any(w in low for w in ("billing", "permission", "not found", "quota", "429", "403", "404", "free tier")):
        _GVIDEO["off"] = last
        WARNINGS.append("Gemini video did not work today (" + last[:120] + "). "
                        "Turn on Cloud Billing for your Gemini API key - see README. Used Mac AI instead.")
    return None


def _gray_frames(src, w=96):
    """Small grey frames of a clip, as lists of numbers (no extra libraries needed)."""
    h = int(w * 16 / 9) // 2 * 2
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vf",
                          f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, timeout=120).stdout
    n = w * h
    return [raw[k:k + n] for k in range(0, len(raw) - n + 1, n)]


def _sim(a, b):
    """Structural similarity of two grey frames (1.0 = identical)."""
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a) / n
    vb = sum((y - mb) ** 2 for y in b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / n
    return ((2 * ma * mb + 6.5) * (2 * cov + 58.5)) / ((ma * ma + mb * mb + 6.5) * (va + vb + 58.5))


def _sharpness(f, w):
    """How much fine detail a grey frame has (melting AI clips lose detail fast)."""
    t = 0
    for i in range(w + 1, len(f) - w - 1):
        t += abs(4 * f[i] - f[i - 1] - f[i + 1] - f[i - w] - f[i + w])
    return t / len(f) + 1e-6


def clip_quality(src, fps=None):
    """QUALITY GATE for AI clips. Returns how many seconds at the start are clean.
    Two checks, tuned on a real melting clip vs a clean one:
      - detail: a melting / morphing clip goes soft (detail falls below ~82% of frame 1)
      - jumps : sudden big changes between neighbouring frames
    The clip is cut just before the first problem. 0 = throw the clip away."""
    try:
        w = 144
        frames = _gray_frames(src, w)
        if len(frames) < 8:
            return 0.0
        fps = fps or (len(frames) / max(media_duration(src), 0.1))
        step = 2                                   # check every 2nd frame (fast enough)
        s0 = _sharpness(frames[0], w)
        good_until = len(frames)
        for k in range(step, len(frames), step):
            soft = _sharpness(frames[k], w) / s0
            jump = _sim(frames[k - step], frames[k])
            if soft < 0.82 or jump < 0.85:
                good_until = max(0, k - step)
                break
        return good_until / fps
    except Exception as e:
        log(f"   (quality check skipped: {str(e)[:60]})")
        return media_duration(src)


def use_ai_clip(src, clip, seconds, fill, tmp, tag, check=True):
    """Use an AI clip only if it is clean. Glitchy endings are cut off; a clip with
    less than ~1 s of clean motion is rejected (caller then animates the picture)."""
    dur = media_duration(src)
    ok_s = clip_quality(src) if check else dur
    if ok_s < min(1.0, dur * 0.6):
        log(f"   AI clip {tag} rejected by quality check (glitchy) - using smooth picture animation")
        return False
    if ok_s < dur - 0.1:
        cut = Path(tmp) / f"clean_{tag}.mp4"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-t", f"{ok_s:.2f}", "-an",
             "-c:v", "libx264", "-preset", "fast", "-crf", "12", str(cut)])
        log(f"   AI clip {tag}: kept the clean first {ok_s:.1f}s of {dur:.1f}s")
        src = cut
    fit_clip(src, clip, seconds, fill)
    return True


def best_upscaler(cfg):
    """'best' = Real-ESRGAN x4plus (sharpest, slower); 'fast' = realesr-general-x4v3."""
    la = HERE / "localai"
    order = ["RealESRGAN_x4plus.pth", "realesr-general-x4v3.pth"]
    if cfg.get("sharpener", "best") == "fast":
        order.reverse()
    for n in order:
        if (la / n).exists():
            return str(la / n)
    return str(la / order[-1])


def gemini_text(cfg, prompt, timeout=120):
    """Plain text answer from Gemini (any of your keys / models)."""
    remembered = load_json(KEYS_FILE, {}).get("gemini_last_good", {})
    for key in key_list(cfg, "gemini_api_key"):
        models = gemini_models(cfg, key)[:5]
        good = remembered.get(key[-6:])
        if good in models:                              # the model that worked last time goes first (faster)
            models = [good] + [m for m in models if m != good]
        for model in models:
            if (key, model) in _GEMINI_SKIP:
                continue
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.8}}
            t0 = time.time()
            try:
                data = http_json(url, body, timeout=min(timeout, 90))
                return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            except urllib.error.HTTPError as e:
                log(f"   Gemini {model}: HTTP {e.code} - trying next")
                if e.code in (404, 429, 503):
                    _GEMINI_SKIP.add((key, model))
                if e.code in (401, 403):
                    break
            except Exception as e:
                log(f"   Gemini {model}: {str(e)[:60]} after {time.time() - t0:.0f}s - trying next")
                _GEMINI_SKIP.add((key, model))
    return None


SVG_PROMPT = """Write ONE self-contained ANIMATED SVG for a vertical 9:16 YouTube Short explainer scene.
Recurring characters must look the SAME in every scene: a cute kid with a big round head, big shiny eyes,
black hair, rosy cheeks and an orange t-shirt; animals are round, cute and simple with big eyes.
Art style: polished 2D cartoon explainer (like Kurzgesagt / Inside-Out / Zack D. Films 2D): bold flat
shapes, soft radial gradients, thick dark outlines, bright friendly colours, cute simple characters or
organs with big friendly eyes where it fits, depth with layered shapes and soft shadows.

SCENE ({sec:.1f} seconds): {brief}

RULES (strict):
- Root: <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920"> ... </svg>
- Fill the WHOLE background (gradient), main subject large and centred, nothing cut off.
- Continuous, smooth, meaningful motion for the whole scene: things move along paths, squeeze,
  pulse, flow, bounce, rotate, fade in one after another. Use CSS @keyframes inside <style>
  (with transform-box: fill-box; transform-origin: center; animation-fill-mode: both) and/or SMIL.
- At least 4 animated elements. Timings must fit inside {sec:.1f} s (loops are fine).
- NO <text>, no letters, no numbers, no <script>, no external images, fonts or links.
- Max 18 KB. Return ONLY the SVG code, nothing else."""


def _clean_svg(t):
    if not t:
        return None
    m = re.search(r"<svg[\s\S]*</svg>", t)
    if not m:
        return None
    svg = m.group(0)
    svg = re.sub(r"<script[\s\S]*?</script>", "", svg, flags=re.I)
    svg = re.sub(r"<text[\s\S]*?</text>", "", svg, flags=re.I)          # no words on screen
    svg = re.sub(r"(?:xlink:)?href\s*=\s*[\"']https?://[^\"']*[\"']", "", svg, flags=re.I)
    if len(svg) > 80_000 or not re.search(r"@keyframes|<animate", svg):
        return None
    return svg


def drawn_scenes(cfg, scenes, seconds, tmp):
    """Code-drawn 2D animation for every scene (AI writes animated SVG, Chrome records it).
    Returns {scene_index: clip}. Scenes that fail are made the normal way."""
    py = local_ai_python()
    if not py or not key_list(cfg, "gemini_api_key"):
        return {}
    jobs = []
    for i, sc in enumerate(scenes):
        brief = sc.get("draw_brief") or f"{sc.get('motion', '')}. {sc.get('image_prompt', '')}"
        svg = None
        for attempt in range(2):
            svg = _clean_svg(gemini_text(cfg, SVG_PROMPT.format(sec=seconds, brief=brief[:900])))
            if svg:
                break
        if svg:
            jobs.append({"svg": svg, "seconds": seconds, "out": str(Path(tmp) / f"drawn{i}.mp4"), "i": i})
        time.sleep(2)
    if not jobs:
        log("   (drawn animation: no scene drawings - using pictures)")
        return {}
    jf = Path(tmp) / "draw_jobs.json"
    jf.write_text(json.dumps({"width": W, "height": H, "fps": FPS, "jobs": jobs}, ensure_ascii=False),
                  encoding="utf-8")
    log(f"Recording {len(jobs)} drawn animation scenes...")
    try:
        subprocess.run([py, str(HERE / "draw_render.py"), str(jf)], timeout=3600, capture_output=True)
    except Exception as e:
        log(f"   drawn animation skipped: {str(e)[:80]}")
        return {}
    res = load_json(jf.with_suffix(".result.json"), {})
    done = {}
    for j in jobs:
        out = Path(j["out"])
        if res.get(str(out)) != "ok" or not out.exists():
            continue
        try:                                       # reject blank or frozen drawings
            fr = _gray_frames(out, 64)
            a, b = fr[0], fr[len(fr) // 2]
            n = len(a)
            mean = sum(a) / n
            var = sum((x - mean) ** 2 for x in a) / n
            if var < 60 or _sim(a, b) > 0.999:
                log(f"   drawn scene {j['i'] + 1} looked empty / did not move - using a picture instead")
                continue
        except Exception:
            pass
        done[j["i"]] = out
    log(f"   {len(done)}/{len(scenes)} scenes drawn as 2D animation")
    return done


def pexels_clip(cfg, query, out, min_h=1920, used=None):
    """Free real stock footage (Pexels): a vertical HD/4K clip for the query. Returns path or None."""
    keys = key_list(cfg, "pexels_api_key")
    if not keys or not query:
        return None
    used = used if used is not None else set()
    for q in (query, " ".join(str(query).split()[:2]), str(query).split()[0]):
        try:
            url = ("https://api.pexels.com/videos/search?" +
                   urllib.parse.urlencode({"query": q, "orientation": "portrait", "size": "large", "per_page": 15}))
            data = http_json(url, None, {"Authorization": keys[0]}, timeout=40)
        except Exception as e:
            log(f"   Pexels: {str(e)[:80]}")
            return None
        for v in data.get("videos", []):
            if v.get("id") in used or float(v.get("duration", 0)) < 4:
                continue
            files = [f for f in v.get("video_files", []) if (f.get("height") or 0) >= (f.get("width") or 0)
                     and (f.get("height") or 0) >= min_h and str(f.get("file_type", "")).endswith("mp4")]
            if not files:
                files = [f for f in v.get("video_files", []) if (f.get("height") or 0) >= 1280
                         and (f.get("height") or 0) >= (f.get("width") or 0)]
            if not files:
                continue
            f = min(files, key=lambda f: abs((f.get("height") or 0) - 2560))      # closest to 2K
            try:
                req = urllib.request.Request(f["link"], headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=180, context=SSL_CTX) as r:
                    Path(out).write_bytes(r.read())
                if Path(out).stat().st_size > 100_000:
                    used.add(v.get("id"))
                    return Path(out)
            except Exception:
                continue
    return None


def pixabay_clip(cfg, query, out, used=None):
    """Free real stock footage (Pixabay): the biggest version (often 4K) of a matching clip."""
    keys = key_list(cfg, "pixabay_api_key")
    if not keys or not query:
        return None
    used = used if used is not None else set()
    for q in (query, " ".join(str(query).split()[:2]), str(query).split()[0]):
        try:
            url = ("https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
                {"key": keys[0], "q": q, "per_page": 20, "safesearch": "true", "video_type": "film"}))
            data = http_json(url, None, timeout=40)
        except Exception as e:
            log(f"   Pixabay: {str(e)[:80]}")
            return None
        hits = sorted(data.get("hits", []), key=lambda h: -int(h.get("likes", 0)))
        for h in hits:
            if h.get("id") in used or float(h.get("duration", 0)) < 4:
                continue
            vids = h.get("videos", {})
            best = None
            for size in ("large", "medium"):
                v = vids.get(size) or {}
                if v.get("url") and (v.get("height") or 0) >= 1080:
                    best = v
                    break
            if not best:
                continue
            try:
                req = urllib.request.Request(best["url"], headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=240, context=SSL_CTX) as r:
                    Path(out).write_bytes(r.read())
                if Path(out).stat().st_size > 100_000:
                    used.add(h.get("id"))
                    return Path(out)
            except Exception:
                continue
    return None


def local_ai_python():
    for cand in (HERE / "localai" / ".venv" / "bin" / "python", HERE / "localai" / ".venv" / "bin" / "python3"):
        if cand.exists():
            return str(cand)
    return None


def local_ai_videos(cfg, jobs, tmp):
    """Make moving clips with the free LTX-Video model on this Mac. Returns {scene_index: clip_path}."""
    py = local_ai_python()
    if not py:
        log("   (Mac AI video not installed yet - run setup_mac.sh)")
        return {}
    if not (HERE / "localai" / ".model_ready").exists():
        log("   (Mac AI video model is still downloading - run setup_mac.sh on good Wi-Fi; using animated shots today)")
        return {}
    spec = {
        "model": cfg.get("local_video_model", "Lightricks/LTX-Video-0.9.5"),
        "fallback_model": cfg.get("local_video_fallback_model", "Lightricks/LTX-Video"),
        "width": int(cfg.get("local_video_width") or QUALITY[cfg.get("local_video_quality", "high")][0]),
        "height": int(cfg.get("local_video_height") or QUALITY[cfg.get("local_video_quality", "high")][1]),
        "frames": int(cfg.get("local_video_frames", 97)),
        "steps": int(cfg.get("local_video_steps", 40)),
        "fps": 24,
        "upscale": best_upscaler(cfg),
        "out_w": W, "out_h": H,
        "max_minutes": float(cfg.get("local_video_max_minutes", 150)),
        "jobs": [{"image": str(img), "prompt": motion, "out": str(Path(tmp) / f"local{i}.mp4")}
                 for (i, img, motion) in jobs],
    }
    if not (HERE / "localai" / ".model095_ready").exists():
        spec["model"] = spec["fallback_model"]      # newer engine not downloaded yet -> run setup_mac.sh
        log("   (newer Mac AI engine not downloaded yet - run setup_mac.sh once; using the original engine)")
    env = dict(os.environ)
    hf = key_list(cfg, "huggingface_api_key")
    if hf:
        env["HF_TOKEN"] = hf[0]
    env["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
    t_end = time.time() + spec["max_minutes"] * 60

    def one_pass(todo, rnd):
        """Run the Mac AI once for the shots in `todo`; returns {i: clip_path} of the clips it made."""
        minutes = (t_end - time.time()) / 60
        if minutes < 3 or not todo:
            return {}
        sp = dict(spec, max_minutes=minutes,
                  jobs=[{"image": str(img), "prompt": motion, "seed": 1000 + 97 * rnd + i,
                         "out": str(Path(tmp) / f"local{i}_r{rnd}.mp4")} for (i, img, motion) in todo])
        jf = Path(tmp) / f"local_jobs_r{rnd}.json"
        jf.write_text(json.dumps(sp, ensure_ascii=False), encoding="utf-8")
        try:
            subprocess.run([py, str(HERE / "local_video.py"), str(jf)], env=env, timeout=minutes * 60 + 900)
        except subprocess.TimeoutExpired:
            log("   Mac AI video took too long - finishing with what is ready")
        res = load_json(jf.with_suffix(".result.json"), {})
        made = {}
        for (i, img, motion) in todo:
            out = str(Path(tmp) / f"local{i}_r{rnd}.mp4")
            if res.get(out) == "ok" and Path(out).exists() and Path(out).stat().st_size > 10_000:
                made[i] = Path(out)
        if res and not made:
            log(f"   first error: {next(iter(res.values()))[:160]}")
        return made

    log(f"Making {len(jobs)} moving clips with free AI on this Mac (this takes a while)...")
    best = {}          # i -> (clean_seconds, clip)
    todo = list(jobs)
    retries = int(cfg.get("local_video_retries", 2))
    for rnd in range(retries + 1):
        if rnd:
            log(f"   re-making {len(todo)} glitchy clip(s) with a new random start (try {rnd + 1})...")
        for i, clip in one_pass(todo, rnd).items():
            clean, dur = clip_quality(clip), media_duration(clip)
            log(f"   shot {i + 1}: clean {clean:.1f}s of {dur:.1f}s")
            if clean > best.get(i, (-1, None))[0]:
                best[i] = (clean, clip, dur)
        # retry shots that are missing or less than 85% clean
        todo = [j for j in jobs if j[0] not in best or best[j[0]][0] < best[j[0]][2] * 0.85]
        if not todo:
            break
    done = {i: v[1] for i, v in best.items()}
    log(f"   {len(done)}/{len(jobs)} moving clips made on this Mac "
        f"({sum(1 for v in best.values() if v[0] >= v[2] * 0.85)} fully clean)")
    return done


def fit_clip(src, out_mp4, seconds, fill="crop"):
    """Any clip (vertical or landscape, any length) -> smooth 1080x1920 clip of exactly `seconds`.
    Short AI clips are extended by playing them forward then backward (no stutter), not slowed down."""
    dur = max(media_duration(src), 0.5)
    try:
        src_h = int(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                         "stream=height", "-of", "csv=p=0", str(src)]).strip().splitlines()[0])
    except Exception:
        src_h = H
    k = min(1.12, max(1.0, seconds / dur))          # at most a tiny slow-down
    loops = 1
    if dur * k < seconds:
        loops = 2 if dur * k * 2 >= seconds else 3   # forward + backward (+ forward)
    fade_out = max(0.0, seconds - 0.35)
    if loops == 1:
        base = f"[0:v]setpts={k:.4f}*PTS,fps={FPS}[m];"
    else:
        base = (f"[0:v]setpts={k:.4f}*PTS,fps={FPS},split=2[f][r0];[r0]reverse[r];"
                + ("[f][r]concat=n=2:v=1:a=0[m];" if loops == 2 else
                   "[f]split=2[f1][f2];[f1][r][f2]concat=n=3:v=1:a=0[m];"))
    if fill == "blur":   # whole clip visible, blurred copy behind it
        frame = (f"[m]split[a][b];"
                 f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=24:2[bg];"
                 f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos[fg];"
                 f"[bg][fg]overlay=(W-w)/2:(H-h)/2,")
    else:                # full-screen 9:16: fill the whole frame (centre crop)
        frame = (f"[m]scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1,"
                 + ("unsharp=5:5:0.7:5:5:0.0," if src_h < H * 0.8 else ""))
    vf = (base + frame +
          f"tpad=stop_mode=clone:stop_duration=30,"
          f"format=yuv420p[v]")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-filter_complex", vf, "-map", "[v]", "-an",
         "-t", f"{seconds:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "fast",
         "-crf", "12", str(out_mp4)])


def veo_folder(cfg):
    f = cfg.get("veo_clips_folder")
    if not f:
        return None
    p = Path(f).expanduser()
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        return None
    repair_system_folders(p)
    return p


def take_veo_clips(cfg):
    """Your own Gemini/Veo clips (optional): oldest first, moved to 'used' after use."""
    p = veo_folder(cfg)
    if not p:
        return []
    loose = sorted([c for c in p.iterdir() if c.suffix.lower() in VIDEO_EXT and not c.name.startswith(".")],
                   key=lambda c: c.stat().st_mtime)
    if loose and not cfg.get("use_loose_clips", False):
        # Clips uploaded straight into AethrionVeoClips (not inside a G-folder) are NOT posted with a made-up
        # title any more - they wait until you move them into their story folder.
        log(f"   {len(loose)} clip(s) are loose in the main AethrionVeoClips folder - not used. "
            f"Move them into their G-folder (e.g. {loose[0].name}).")
        return []
    return loose


STORY_RE = re.compile(r"^(G\d+ - |\d{4}-\d\d-\d\d - )")
OLD_SCRIPTS = "_Old scripts (ignore)"


def is_story_dir(d):
    return d.is_dir() and bool(STORY_RE.match(d.name))


def story_key(name):
    """Story title without the order number / date / part / [GEMINI] tag."""
    n = re.sub(r"^G\d+ - make by [^-]+ - ", "", name)
    n = re.sub(r"^\d{4}-\d\d-\d\d - ", "", n)
    n = re.sub(r"\s*\[GEMINI\]\s*$", "", n)
    return re.sub(r" - Part \d+.*$", "", n).strip()


_REPAIRED = [False]


def repair_system_folders(base):
    """Self-repair: an old tidy-up bug renamed system folders like '_yt_queue' into
    'G03 - make by 21 Dec - _yt_queue [GEMINI]'. Put their name (and files) back."""
    if _REPAIRED[0] or not base or not base.is_dir():
        return
    _REPAIRED[0] = True
    for d in list(base.iterdir()):
        m = re.match(r"^G\d+ - make by [^-]+ - (_[A-Za-z0-9_]+)(?: \[GEMINI\])?$", d.name)
        if not (d.is_dir() and m):
            continue
        target = base / m.group(1)
        try:
            if target.exists():                       # a new one was made meanwhile -> merge everything into it
                shutil.copytree(str(d), str(target), dirs_exist_ok=True)
                shutil.rmtree(d, ignore_errors=True)
            else:
                d.rename(target)
            log(f"   repaired system folder: {d.name} -> {m.group(1)}")
        except Exception as e:
            log(f"   could not repair {d.name}: {str(e)[:80]}")


def organize_flow_folders(base, keep_words=("Balloon",), keep_since="2026-11-28"):
    """One-time tidy-up: old/unused scripts -> '_Old scripts (ignore)', the rest numbered in the order to make them:
    'G01 - make by 29 Nov - <title> [GEMINI]'."""
    if not base or not base.is_dir():
        return
    repair_system_folders(base)
    old = base / OLD_SCRIPTS
    old.mkdir(exist_ok=True)
    active = []
    for d in sorted(base.iterdir(), key=lambda x: x.name):
        if not d.is_dir() or d.name in ("used", OLD_SCRIPTS) or d.name.startswith("_") or (d / "POSTED.txt").exists():
            continue                                  # "_" folders = system folders (queues, logs) - never stories
        has_clips = any(c.suffix.lower() in VIDEO_EXT for c in d.iterdir())
        dated = re.match(r"(\d{4}-\d\d-\d\d)", d.name)
        keep = True      # never move a story that is not posted yet (it waits until you finish it)
        if keep:
            active.append(d)
        else:
            try:
                shutil.move(str(d), str(old / d.name))
                log(f"   moved to {OLD_SCRIPTS}: {d.name}")
            except Exception as e:
                log(f"   could not move {d.name}: {str(e)[:60]}")
    seen = set()                                      # fix duplicate numbers (e.g. two G01)
    for d in sorted([x for x in active if x.name.startswith("G")], key=lambda x: x.name):
        m = re.match(r"G(\d+) (.*)", d.name)
        n = int(m.group(1))
        while n in seen:
            n += 1
        seen.add(n)
        if n != int(m.group(1)):
            new = base / f"G{n:02d} {m.group(2)}"
            d.rename(new)
            active[active.index(d)] = new
            log(f"   renumbered: {d.name} -> {new.name}")
    # order: folders with clips / Balloon first, then by creation
    active.sort(key=lambda d: (0 if any(w.lower() in d.name.lower() for w in keep_words) else 1, d.name))
    today = (datetime.utcnow() + timedelta(hours=5, minutes=30)).date()      # India date
    for i, d in enumerate(active, 1):
        if d.name.startswith("G"):
            continue
        new = f"G{i:02d} - make by {(today + timedelta(days=i - 1)).strftime('%d %b')} - {story_key(d.name)} [GEMINI]"
        try:
            d.rename(base / safe_filename(new)[:120])
            log(f"   renamed: {d.name}  ->  {new}")
        except Exception as e:
            log(f"   could not rename {d.name}: {str(e)[:60]}")


def prepare_veo_folders(cfg):
    """Create one ready folder per planned Gemini video (name = video title) with SCRIPT.txt inside,
    inside your Veo clips folder in Google Drive. Folders already done (in 'used') are not re-created."""
    if not cfg.get("veo_static_scripts", False):      # the old fixed scripts are no longer used
        return
    base = veo_folder(cfg)
    src = HERE / "veo_scripts"
    if not base or not src.is_dir():
        return
    used = base / "used"
    done = {p.name for p in used.iterdir()} if used.is_dir() else set()
    ar = archive_root(cfg)
    if ar and (ar / "Gemini clips & scripts (used)").is_dir():
        done |= {p.name for p in (ar / "Gemini clips & scripts (used)").iterdir()}
    for f in sorted(src.glob("*.txt")):
        name = f.stem
        if name in done or (base / name).exists():
            continue
        try:
            (base / name).mkdir()
            shutil.copyfile(f, base / name / "SCRIPT - read me.txt")
            log(f"Ready folder for your Gemini clips: {base.name}/{name}")
        except Exception as e:
            log(f"   could not create {name}: {str(e)[:80]}")


def find_veo_job(cfg):
    """A video folder with enough clips (first by name), else loose clips in the main Veo folder."""
    base = veo_folder(cfg)
    if not base:
        return None, []
    need = int(cfg.get("veo_full_min_clips", 3))
    for d in sorted([d for d in base.iterdir() if d.is_dir() and d.name != "used" and not d.name.startswith("_")
                     and not (d / "POSTED.txt").exists() and not (d / f"DONE_{cfg.get('_ch')}.txt").exists()],
                    key=lambda d: d.name.lower()):
        m = re.search(r" - Part (\d+)", d.name)
        if m and int(m.group(1)) > 1:                 # never post Part 2 before Part 1 of the same story
            earlier = [x for x in base.iterdir() if x.is_dir() and story_key(x.name) == story_key(d.name)
                       and re.search(rf" - Part {int(m.group(1)) - 1}\b", x.name)
                       and not (x / "POSTED.txt").exists() and not (x / f"DONE_{cfg.get('_ch')}.txt").exists()]
            if earlier:
                continue
        clips = [c for c in d.iterdir() if c.suffix.lower() in VIDEO_EXT and not c.name.startswith(".")]
        # ready when the clips together are long enough (any number: 1 long Flow video, 3 x 8 s, 6 x 4 s...)
        try:
            total = sum(media_duration(c) for c in clips)
        except Exception:
            total = 0
        nj = load_json(d / "narration.json", {}) if (d / "narration.json").exists() else {}
        allowed = (cfg.get("flow_story_langs") or {}).get(cfg.get("_ch") or "")
        if not nj.get("language") and re.search(r"KANNADA|ಕನ್ನಡ", d.name, re.I):   # hand-made Kannada folder
            nj["language"] = "kannada"
        if allowed and nj.get("language") and nj["language"] not in allowed and not nj.get("wordless"):   # e.g. USA posts only English stories
            try:
                (d / f"DONE_{cfg.get('_ch')}.txt").write_text("skipped: story language not for this channel", encoding="utf-8")
            except Exception:
                pass
            log(f"   {d.name[:50]}: {nj['language']} story - not posted on this channel")
            continue
        want = len(nj.get("lines") or []) * float(nj.get("clip_seconds") or 8) * 0.9   # e.g. 6 clips x 8 s -> 43 s
        need = max(float(cfg.get("veo_full_min_seconds", 20)), want)
        idle_h = (time.time() - max(c.stat().st_mtime for c in clips)) / 3600 if clips else 0
        n_lines = len(nj.get("lines") or [])
        if not n_lines and (d / "SCRIPT - read me.txt").exists():    # older folders: count CLIP 1..N in the script
            try:
                nums = [int(x) for x in re.findall(r"(?mi)^\s*CLIP\s+(\d+)\s*[:.-]", (d / "SCRIPT - read me.txt").read_text(encoding="utf-8"))]
                n_lines = max(nums) if nums else 0
            except Exception:
                pass
        cs = float(nj.get("clip_seconds") or 8)
        try:
            merged = any(media_duration(c) > cs * 1.7 for c in clips)    # e.g. 40 s + 20 s uploads
        except Exception:
            merged = False
        # separate 8 s clips: wait for ALL of them (5 longer clips can add up to "enough seconds" while clip 6
        # is still being made -> a clip went missing in a posted video). Also wait 20 min after the last upload.
        enough = total >= need and (merged or not n_lines or len(clips) >= n_lines)
        settled = idle_h > 0.33
        if clips and settled and enough:      # ALL clips are in -> post. Never a half story, however long it waits.
            return d, clips
        if clips and not settled:
            log(f"   {d.name[:50]}: clips were uploaded just now - waiting 20 minutes so none is missed")
            continue
        if clips:
            log(f"   {d.name[:50]}: {len(clips)} of {n_lines or '?'} clip(s) uploaded - NOT posted, waiting for the rest "
                f"(it stays in AethrionVeoClips until it is complete)")
    return None, take_veo_clips(cfg)


FLOW_HOWTO = """HOW TO DO IT (about 15-20 minutes)
1. Open Google Flow (labs.google/flow) or the Gemini app > Video.  Best: Flow, Portrait 9:16, 1 output.
2. Paste the CLIP 1 prompt > generate > download.  Then CLIP 2, 3, 4 ... (each clip about 10 seconds).
   (Tip: in Flow use "Extend" / "Frames to video" from the last clip so the characters stay the same.)
3. Upload the videos into THIS folder in Google Drive. Any way is fine:
     - separate clips:  clip1, clip2, clip3 ...       or
     - joined videos:   1.mp4 (40 seconds) + 2.mp4 (20 seconds)
   They are joined in NAME order, so name them 1, 2, 3 ... (or clip1, clip2 ...).
4. 40 seconds (clips 1-4) is a complete video. 60 seconds (all 6 clips) is even better.
   Wide videos from the Gemini app are fine too (blurred background is added automatically).
5. Nothing else. At the next run the Mac joins everything, adds the voice-over + captions in each
   channel's language, 'like & follow' at the end, and posts to YouTube, Instagram and Facebook
   on BOTH channels (India and USA). This folder then moves to 'used'.
"""


ONEPASTE_MARK = "=== GEMINI ONE-PASTE"


def gemini_onepaste(title, prompts, sec=8, talk=True, lines=None, lang_label="Kannada"):
    """One block to paste into the Gemini app ONCE: it makes clip 1, then the next clip each time you type 'next'.
    Every clip carries its own spoken line in quotes (Veo only says what is written inside the clip text)."""
    n = len(prompts)
    if talk and lines:
        fixed = []
        for k, p in enumerate(prompts):
            line = str(lines[k]).strip() if k < len(lines) else ""
            if line and line not in p:
                p = re.sub(r"\s*No text on screen,? no subtitles\.?\s*$", "", p.strip())
                p += (f' The character on screen says this line in {lang_label}, clearly and loudly with lip sync: '
                      f'"{line}". No text on screen, no subtitles.')
            fixed.append(p)
        prompts = fixed
    head = (f"{ONEPASTE_MARK} (copy from the next line to the END line, paste into Gemini once) ===\n"
            f"You are my video maker for a {n}-clip animated story called \"{title}\".\n"
            f"Make the clips ONE AT A TIME with your video generator (Veo): vertical 9:16 portrait, about {sec} seconds each.\n"
            "RULES:\n"
            "1. Right now make ONLY CLIP 1. Do not make any other clip yet.\n"
            "2. After each clip, stop and wait. When I type \"next\" (or \"clip 2\", \"clip 3\" ...), make the next clip.\n"
            "   Each new clip must be a SEPARATE short video with ONLY the new scene - do not extend or repeat earlier clips.\n"
            "3. Use the clip text exactly as written. Keep the same characters with the same look, same art style and "
            "same colours in every clip, so the clips join into one smooth story.\n"
            + ("4. The characters MUST TALK: say the spoken line written in each clip, clearly and loudly, with lip sync.\n"
               "   Keep the music soft under the voices. No text, no subtitles and no logos on screen.\n" if talk else
               "4. No text, no subtitles, no logos and no talking in the videos (music and natural sounds are fine).\n") +
            "5. Do not ask me questions and do not change the story - just make the clip.\n"
            "6. This is a gentle, happy, family-friendly cartoon: every character is safe and cheerful, "
            "children are always with caring family members.\n\n")
    clips = "\n\n".join(f"CLIP {k}:\n{p.strip()}" for k, p in enumerate(prompts, 1))
    return head + clips + f"\n=== END (now make CLIP 1 only) ===\n"


VOICE_MARK = "VOICE-OVER (added automatically"


def flow_script_text(title, title_en, lang_label, prompts, sec=8, extra="", voices=None, talk=False):
    main = None
    if voices:
        main = voices.get(str(lang_label).lower()) or next((v for v in voices.values() if any(str(x).strip() for x in v)), None)
    one = gemini_onepaste(title_en or title, prompts, sec, talk, lines=main, lang_label=lang_label)
    if talk and main:                      # Flow single prompts get the same spoken lines
        prompts = [p if (k >= len(main) or not str(main[k]).strip() or str(main[k]) in p) else
                   re.sub(r"\s*No text on screen,? no subtitles\.?\s*$", "", p.strip()) +
                   f' The character on screen says in {lang_label}, with lip sync: "{main[k]}". No text on screen, no subtitles.'
                   for k, p in enumerate(prompts)]
    howto = (f"VIDEO: {title}   ({title_en})\nLanguage of the voice-over: {lang_label}\n{extra}\n"
             "EASIEST WAY - GEMINI APP (paste once):\n"
             "  1. Open gemini.google.com (or the Gemini app) -> new chat.\n"
             "  2. Copy the whole GEMINI ONE-PASTE block below (from its first line to the END line) and send it.\n"
             "     Gemini makes CLIP 1. Download it.\n"
             "  3. Type  next  and send -> Gemini makes CLIP 2. Download it. Repeat until the last clip.\n"
             "  4. Upload the clips into THIS folder named 1, 2, 3 ... (wide or tall videos are both fine).\n"
             "     No time to rename? Upload them ONE BY ONE in story order (clip 1 first) - the cloud then\n"
             "     uses the upload order. (Gemini cannot name the files itself.)\n"
             "     If Gemini gave a longer video that already contains earlier clips, just upload everything -\n"
             "     the cloud notices the repeats and uses each scene only once.\n"
             "     4 clips (about 32 seconds) is a complete video, all 6 clips (about 48 seconds) is best.\n"
             + ("  The characters talk inside the clips - if a clip comes out with NO voice, make it again.\n"
                "  The cloud then joins them and posts on both channels.\n\n" if talk else
                "  The cloud then joins them, adds the voice-over and posts on both channels.\n\n") +
             "(Using Google Flow instead? Paste the single CLIP prompts from the bottom of this file one by one.)\n\n")
    single = "\n".join(f"--- CLIP {k} ({sec} seconds) ---  copy everything below this line\n{p.strip()}\n"
                       for k, p in enumerate(prompts, 1))
    vo = ""
    if voices and any(str(x).strip() for v in voices.values() for x in v):
        vo = ("\n\n" + "=" * 70 + (f"\nSPOKEN LINES (the characters say these inside the clips):\n\n" if talk else
              f"\n{VOICE_MARK} by the cloud - you do NOT need to record anything):\nEach line is spoken over its own clip.\n\n"))
        names = {k: LANGS[k]["label"] for k in voices if k in LANGS}
        for k in range(len(prompts)):
            vo += f"CLIP {k + 1}:\n"
            for lk, lines in voices.items():
                if k < len(lines) and str(lines[k]).strip():
                    vo += f"   {names.get(lk, lk)}: {str(lines[k]).strip()}\n"
    return howto + one + vo + "\n\n" + "=" * 70 + "\nSINGLE CLIP PROMPTS (for Google Flow):\n\n" + single


def refresh_flow_scripts(base):
    """Rewrites waiting scripts (no clips yet) into the new one-paste format. Story stays the same."""
    done = 0
    for d in sorted(base.iterdir()) if base and base.is_dir() else []:
        f = d / "SCRIPT - read me.txt"
        if not d.is_dir() or not f.exists() or any(c.suffix.lower() in VIDEO_EXT for c in d.iterdir()):
            continue
        t = f.read_text(encoding="utf-8")
        nj = load_json(d / "narration.json", {}) or {}
        talk = bool(nj.get("dialogue"))
        if ONEPASTE_MARK in t and "SEPARATE short video" in t and (
                ("characters MUST TALK" in t) if talk else (VOICE_MARK in t)):
            continue
        voices = nj.get("voices") or None
        part = t.split("SINGLE CLIP PROMPTS", 1)[-1]
        prompts = [m.group(2).strip() for m in re.finditer(
            r"--- CLIP (\d+)[^\n]*\n(.*?)(?=\n--- CLIP |\Z)", part, re.S)]
        if not prompts:
            continue
        m = re.match(r"VIDEO:\s*(.*?)\s{2,}\((.*?)\)", t)
        title, title_en = (m.group(1), m.group(2)) if m else (d.name, d.name)
        lm = re.search(r"Language of the voice-over:\s*(\w+)", t)
        f.write_text(flow_script_text(title, title_en, lm.group(1) if lm else "English", prompts, voices=voices, talk=talk),
                     encoding="utf-8")
        log(f"   script updated to the one-paste format: {d.name}")
        done += 1
    return done


def flow_script_prompt(cfg, lang, topic, avoid, n, sec, parts=2):
    L = lang["label"]
    style = cfg.get("flow_visual_style") or cfg.get("visual_style", "Pixar-style 3D animated film, adorable expressive characters, cinematic lighting")
    part_rules = "" if parts < 2 else f"""
- The story is a {parts}-PART SERIES ({parts} Shorts, posted on {parts} days in a row), each part {n} clips.
  Part 1: clip 1 = shocking/curious HOOK with the main character in the first second, then the adventure starts,
  and the LAST clip of part 1 ends on a CLIFFHANGER (a mystery door opens, something unexpected appears...).
  Its last voice line asks the big question and says Part 2 comes tomorrow.
  Part 2: clip 1 starts exactly where part 1 ended (a 1-line recap in the voice), then the twist, and a happy,
  satisfying or funny ending with a lesson. Same characters with the same look in every clip of both parts."""
    one_rules = "" if parts >= 2 else (f"""
- One complete little story: clip 1 = shocking/curious HOOK, clip 2 = problem, clip 3 = twist, clip {n} = happy,
  satisfying or funny ending.""" if n <= 4 else f"""
- ONE story of {n} clips that works at TWO lengths: clips 1-4 are already a complete video (clip 1 = shocking/
  curious HOOK, clip 2 = problem or journey, clip 3 = twist, clip 4 = happy, satisfying or funny ending), and
  clips 5-{n} are a BONUS that makes it even better (an extra funny twist, a magical reveal, a heartwarming
  last moment). The voice line of clip 4 must work as an ending AND lead naturally into clip 5.""")
    show = cfg.get("_flow_show") or ""
    trends = cfg.get("_flow_trends") or ""
    txt = f"""You are the creative director of a family media brand. You plan an animated YouTube Short made from
AI video clips of {sec} seconds each (Google Veo / Flow / Gemini).
{"Recurring show: " + show + " (keep its style so people recognise the show). " if show else ""}{("Recurring main characters of this show - use them with EXACTLY this look in every clip prompt: " + (cfg.get("flow_characters") or {}).get(show, "") + ". ") if (cfg.get("flow_characters") or {}).get(show) else ""}Today's category / idea: {topic}
{("Today's real trending searches (Google Trends) - use one ONLY if it fits this category naturally and is family friendly; never invent facts about it: " + trends) if trends else ""}
{("Hooks that worked for this channel recently (reuse their STYLE, not their words): " + "; ".join((cfg.get("_best_hooks") or [])[:5]) + chr(10)) if cfg.get("_best_hooks") else ""}Clip 1's spoken line is the HOOK: think of 5 hook lines from different formulas, score them, and use the best one.
FIRST think of 10 different possible ideas for this category and score each 1-10 on originality, audience
relevance, hook strength, emotion/entertainment, share potential, comment potential and how easy it is to make
with AI clips (total out of 70). Then write ONLY the best one.
Do NOT repeat these earlier videos: {avoid}
{VIRAL_RULES}
RULES:{part_rules}{one_rules}
- Family friendly. The main character must be on screen from the very first second (no empty landscapes).
- STORY LOGIC: one clear story a child can follow - who wants what, what goes wrong, how it is solved, how it
  feels at the end. Every clip's ACTION must match its spoken line, said by a NAMED character on screen.
  Each line moves the story forward; never repeat a line (one short callback at the end is fine only if it
  adds meaning). The ending is an emotional payoff (laugh, warm tears or a smile), not a random new object.
- GEMINI SAFETY (or Gemini refuses the clip): children are ALWAYS safe, happy and close to a caring adult.
  Never: ghosts, horror, "spooky", "scary", fear, crying alone, darkness around a child, fire / matches /
  candles / stoves near a child, water, heights (terraces, roofs, trees), roads, animals attacking, fights,
  getting lost or hurt. Do not write a child's exact age - say "a cheerful little boy / girl". Mystery and
  surprise are fine when they are funny or magical (a sparkle, a shadow puppet, a talking parrot).
- CONSISTENCY: the same place and time of day in every clip unless the story moves on purpose. Lighting words
  must match the time (night = moonlight, lantern / oil-lamp glow, soft blue shadows - NEVER "golden hour" at
  night). Characters wear clothes that fit the scene (no school uniform at night at home).
- ERA: 1990s / old-days stories use only things from that time (kerosene lantern, chimney lamp, transistor radio,
  black-and-white TV, ink pen, slate, cycle) - no mobile phones, no LED or battery gadgets. Use simple
  character names: "young Raghu", "Amma", "Ajji", "Appa" - never words like "younger" or "today" in a name.
- Each clip prompt is in ENGLISH and FULLY self-contained (Veo does not remember other clips): start with
  "{style}, vertical 9:16 portrait, subjects centered." then describe EVERY character with the exact same look words
  each time (species/age, colours, clothes, special marks), the setting, ONE continuous action that fills
  {sec} seconds, camera move, lighting, mood, and RICH AUDIO: a specific music style and instruments, sound
  effects for every action (whoosh, splash, footsteps, wind...), soft background music under the voices, and the
  characters TALKING: write exactly who speaks and the exact line in quotes, e.g. 'Pari looks at the camera and
  says in {L}, in a happy excited girl's voice: "<the clip's voice line>"'. The spoken line is the clip's "voice"
  line. In animation EVERY character can talk - animals, birds, toys too - always give the line to the character
  on screen (a narrator only for a short hook or ending). Prefer relatable HUMAN characters (family, kids,
  grandparents, friends) as the heroes, with animals as funny sidekicks who also talk.
  Lips move in sync, voice clear and loud above the music. End with "No text on screen, no subtitles."
- "voice" = the line spoken in that clip (character dialogue or narrator), in natural simple spoken {L}
  (native script), max 12 words (about {sec - 2} seconds when spoken) - real conversation, not robotic.
- "voice_en" = the same narrator line in natural spoken American English (the clips are also posted on a USA channel).
- "voice_kn" = the same narrator line in natural, simple spoken Kannada (Kannada script) - always give it.
Return JSON only:
{{"topic_en": "English one-line summary",
 "ideas": [["idea 1 in English", total score 1-70], ... exactly 10 ideas you considered, best first],
 "hashtags": ["#shorts", ... 6-8 total, all really about THIS story: 2-3 subject tags, 1-2 category tags,
              1 country/location tag, 1 {L} language tag. No #viral #trending #fyp],
 "parts": [{{"title": "{L} curiosity title with 1-2 emojis, max 50 chars (Part 2 title says Part 2)",
   "title_en": "same title in English", "description": "2 sentences in {L}", "description_en": "same in English",
   "comment_question": "short fun question in {L}", "comment_question_en": "same in English",
   "clips": [{{"prompt": "...", "voice": "...", "voice_en": "...", "voice_kn": "..."}}]}}]}}
Give exactly {parts} part(s) with exactly {n} clips each."""
    if "Sing & Learn" in (cfg.get("_flow_show") or ""):   # kids dance + sing; each clip teaches ONE Kannada word
        txt = txt.replace("RULES:", """SONG SHOW RULES (most important):
- This is a happy children's SONG + DANCE video that teaches Kannada words. Each clip teaches exactly ONE simple
  everyday Kannada word (fruit, colour, animal, body part, nature, school, food...) linked by one fun theme.
- In every clip the two kids DANCE (simple fun moves, clapping, spinning, jumping in place) and SING the clip's
  line to a catchy, bouncy kids' song melody with a steady beat (same tune in every clip). The sung line uses
  the Kannada word twice and its English meaning once, e.g. "ಬಾಳೆಹಣ್ಣು ಬಾಳೆಹಣ್ಣು, banana banana!"
  Show the thing itself in the scene (a big banana bunch, a red flower...). Last clip: a cheerful chorus.
- In the clip prompt write: 'Chintu and Pari dance and sing together, happy children's song voices: "<line>"'.
- Every clip ALSO has "word": {"kn": "Kannada word", "roman": "simple pronunciation", "en": "English meaning"}.
RULES:""", 1)
        txt = txt.replace('"voice_kn": "..."}]}]}', '"voice_kn": "...", "word": {"kn": "...", "roman": "...", "en": "..."}}]}]}')
    if cfg.get("_flow_wordless"):                 # Wild Hearts: no words at all -> works in every country
        a = txt.index("soft background music under the voices")
        b = txt.index('- "voice_en"')
        txt = txt[:a] + """emotional cinematic film music, and expressive NON-VERBAL character sounds only (whimpers,
  sniffles, gasps, happy squeaks, growls, roars, giggles). NOBODY SPEAKS - no words, no narrator. Tell the story
  with big expressive eyes, tears, close-ups, body language and music, like a Pixar short without dialogue.
  Use cute baby animals and a clear danger (a predator, a storm, getting lost) and a brave parent / friend / hero
  rescue, then a warm, happy ending. Extreme close-ups of faces, fast cuts, dramatic camera moves.
  End with "No speech, no narration, no text on screen, no subtitles."
- "voice" = an EMPTY string "" (there is no speech in this film).
""" + txt[b:]
        txt = txt.replace('- "voice_en" = the same narrator line in natural spoken American English (the clips are also posted on a USA channel).',
                          '- "voice_en" = ""').replace('- "voice_kn" = the same narrator line in natural, simple spoken Kannada (Kannada script) - always give it.',
                          '- "voice_kn" = ""')
    return txt


SCRIPT_RANGES = {"kannada": (0x0C80, 0x0CFF), "hindi": (0x0900, 0x097F), "tamil": (0x0B80, 0x0BFF),
                 "telugu": (0x0C00, 0x0C7F)}


def wrong_script(text, lang_key):
    """True if an Indian-language line contains letters from another Indian/Asian script (AI typo like Sinhala)."""
    rng = SCRIPT_RANGES.get(lang_key)
    if not rng:
        return False
    return any(0x0900 <= ord(ch) <= 0x0DFF and not (rng[0] <= ord(ch) <= rng[1]) for ch in str(text))


def make_flow_script(cfg, state, lang_key, theme=None, force=False):
    """Writes the next Google Flow story (default: 2 parts x 4 clips x 10 s) as folders in your Flow clips folder.
    A new story is written only when the previous one is used up (one Flow video is posted per day)."""
    base = veo_folder(cfg)
    if not base or not key_list(cfg, "gemini_api_key"):
        return None
    parts = max(1, int(cfg.get("flow_parts", 2)))
    pending = [d for d in base.iterdir() if is_story_dir(d) and not (d / "POSTED.txt").exists()]
    if not force and len(pending) >= int(cfg.get("flow_scripts_waiting_max", 2)):
        log(f"   ({len(pending)} Flow videos still waiting to be made/posted - no new script today)")
        return None
    due0 = (datetime.utcnow() + timedelta(hours=5, minutes=30)).date() + timedelta(days=len(pending))
    plan = (cfg.get("flow_week_plan") or DEFAULT_WEEK_PLAN).get(str(due0.weekday())) if cfg.get("flow_use_week_plan", True) else None
    cfg["_flow_show"] = cfg["_flow_trends"] = ""
    cfg["_best_hooks"] = state.get("best_hooks") or []
    cfg["_flow_wordless"] = False
    if plan and not theme:                            # weekly calendar: edition -> language, show, category
        ed, cfg["_flow_show"], theme = plan
        cfg["_flow_wordless"] = ed == "both" or "wordless" in str(theme).lower()
        idea = (cfg.get("flow_calendar") or {}).get(due0.isoformat())
        if idea:                                      # the 30-day calendar's planned story for that date
            kind_, rest_ = (theme.split(":", 1) + [""])[:2]
            theme = f"{kind_}: {idea}. (Show guidance: {rest_.strip()})"
        else:                                         # open day: use an idea the weekly growth loop queued
            q = [x for x in (state.get("idea_queue") or []) if isinstance(x, dict) and x.get("ed") == ed]
            if q:
                state["idea_queue"] = [x for x in state.get("idea_queue", []) if x is not q[0]]
                pick = q[0]["idea"]
                kind_, rest_ = (theme.split(":", 1) + [""])[:2]
                theme = f"{pick}. (Show guidance: {rest_.strip()})"
                log(f"   using this week's learned idea: {pick[:80]}")
        lang_key = cfg.get("flow_edition_lang", {"india": "kannada", "usa": "english"}).get(ed, "english")
        cfg["_flow_trends"] = google_trends("US" if ed == "usa" else "IN")
        log(f"   calendar: {due0:%a %d %b} = {ed.upper()} edition, show '{cfg['_flow_show']}', {lang_key}")
    cycle = [l for l in cfg.get("flow_lang_cycle", []) if l in LANGS] if not plan else []
    if cycle:                                         # e.g. one story fully Kannada, the next fully English
        lang_key = cycle[state.get("flow_lang_index", 0) % len(cycle)]
        state["flow_lang_index"] = state.get("flow_lang_index", 0) + 1
    lang = LANGS[lang_key]
    n, sec = int(cfg.get("flow_clips", 4)), int(cfg.get("flow_clip_seconds", 10))
    themes = cfg.get("flow_themes") or [t for t in (cfg.get("themes") or []) if content_kind(t)[0] in ("fun", "moral")] \
        or ["FUN: a cute animal's funny adventure"]
    i = state.get("next_flow_index", 0) % len(themes)
    raw = theme or themes[i]
    sm = re.match(r"\s*SERIES(\d)?\s*:\s*(.*)", raw, re.S)       # "SERIES3: ..." = long story in 3 parts
    if sm:
        parts, raw = int(sm.group(1) or 3), sm.group(2)
    topic = content_kind(raw)[1]
    avoid = "; ".join((state.get("flow_topics") or [])[-25:]) or "(none yet)"
    def parse(t):
        t = re.sub(r"^```(?:json)?|```$", "", (t or "").strip()).strip()
        x = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
        if not x.get("parts") and x.get("clips"):
            x["parts"] = [x]
        x["parts"] = [p for p in x.get("parts", []) if p.get("title") and len(p.get("clips", [])) >= n - 1][:parts]
        assert x["parts"], "no usable parts"
        return x
    s = None
    for attempt in range(2):
        s = best_of_two(cfg, flow_script_prompt(cfg, lang, topic, avoid, n, sec, parts), parse, "Flow script")
        if s:
            break
        time.sleep(10)
    if not s:
        return None
    if lang_key != "english":                         # make the narrator lines natural, correct spoken language
        for p in s["parts"]:
            sc = {"title": p.get("title", ""), "description": p.get("description", ""),
                  "lines": [{"text": c.get("voice", "")} for c in p.get("clips", [])]}
            sc = polish_language(cfg, sc, lang_key, lang)
            for c, l in zip(p.get("clips", []), sc.get("lines", [])):
                c["voice"] = l.get("text", c.get("voice", ""))
            for c in p.get("clips", []):                # fix AI typos with letters from another script
                if wrong_script(c.get("voice", ""), lang_key):
                    alt = c.get("voice_kn") if lang_key == "kannada" else ""
                    c["voice"] = alt if alt and not wrong_script(alt, lang_key) else re.sub(
                        r"[\u0900-\u0DFF]+", lambda m: m.group(0) if not wrong_script(m.group(0), lang_key) else "", c["voice"])
                if wrong_script(c.get("prompt", ""), lang_key) or (c.get("voice") and c.get("prompt") and
                                                                   "says in" in c["prompt"]):
                    c["prompt"] = re.sub(r'(says in [^:]*:\s*)"[^"]*"', lambda m: m.group(1) + '"' + c.get("voice", "") + '"',
                                         c["prompt"])
            p["title"] = sc.get("title") or p.get("title")
    first = None
    day = datetime.now().strftime("%Y-%m-%d")
    for pn, p in enumerate(s["parts"], 1):
        tag = f" - Part {pn}" if len(s["parts"]) > 1 else ""
        p0 = s["parts"][0]                            # every part's folder uses the Part 1 story name
        title_en = re.sub(r"\s*\(?part\s*\d\)?", "", str(p0.get("title_en") or p0["title"]), flags=re.I).strip()
        nums = [int(m.group(1)) for f in [base, base / OLD_SCRIPTS] if f.is_dir() for x in f.iterdir()
                for m in [re.match(r"G(\d+) ", x.name)] if m]
        seq = max([int(state.get("flow_seq", 0))] + nums) + 1
        state["flow_seq"] = seq
        due = (datetime.utcnow() + timedelta(hours=5, minutes=30)).date() + timedelta(days=len(pending) + pn - 1)
        name = safe_filename(f"G{seq:02d} - make by {due.strftime('%d %b')} - {title_en}")[:100] + tag + " [GEMINI]"
        d, k = base / name, 2
        while d.exists() or (base / "used" / d.name).exists():
            d, k = base / f"{name} ({k})", k + 1
        d.mkdir()
        first = first or d
        extra = (f"PART {pn} of {len(s['parts'])} - Part 1 is posted first, Part 2 the next day.\n" if tag else "")
        (d / "SCRIPT - read me.txt").write_text(flow_script_text(
            p["title"], p.get("title_en", ""), lang["label"], [c.get("prompt", "") for c in p["clips"][:n]], sec, extra,
            voices={lang_key: [c.get("voice", "") for c in p["clips"][:n]],
                    **({"english": [c.get("voice_en", "") for c in p["clips"][:n]]} if lang_key != "english" else {})},
            talk=bool(cfg.get("flow_clip_dialogue", True)) and not cfg.get("_flow_wordless")),
            encoding="utf-8")
        (d / "TITLE.txt").write_text(p["title"], encoding="utf-8")
        cl = p["clips"][:n]
        save_json(d / "narration.json", {
            "language": lang_key, "lines": [c.get("voice", "") for c in cl],
            "voices": {k: v for k, v in {
                       "kannada": [c.get("voice_kn") or (c.get("voice", "") if lang_key == "kannada" else "") for c in cl],
                       "english": [c.get("voice_en") or (c.get("voice", "") if lang_key == "english" else "") for c in cl],
                       lang_key: [c.get("voice", "") for c in cl]}.items() if any(v)},
            "title_en": p.get("title_en", ""), "description_en": p.get("description_en", ""),
            "comment_question_en": p.get("comment_question_en", ""),
            "description": p.get("description", ""), "hashtags": s.get("hashtags", []),
            "comment_question": p.get("comment_question", ""), "part": pn, "parts": len(s["parts"]),
            "clip_seconds": sec, "dialogue": bool(cfg.get("flow_clip_dialogue", True)) or cfg.get("_flow_wordless", False),
            "wordless": bool(cfg.get("_flow_wordless")), "show": cfg.get("_flow_show", ""), "ideas": s.get("ideas", []),
            "words": [c.get("word") if isinstance(c.get("word"), dict) else None for c in cl]})
        try:
            tracker_row(cfg, {"Edition": "India" if lang_key != "english" else "USA", "Type": "Gemini story",
                              "Category": content_kind(raw)[0], "Show": cfg.get("_flow_show", ""), "Language": lang_key,
                              "Title": p["title"], "File": d.name, "Status": "Script completed - video generation pending"})
        except Exception as e:
            log(f"   (tracker skipped: {str(e)[:80]})")
        log(f"New Flow script ready in Google Drive: {base.name}/{d.name}")
        if lang_key == "english" and cfg.get("flow_kannada_twin", True) and not cfg.get("_flow_wordless"):
            try:                                      # same story, Kannada voices -> posts on the India channel
                write_kannada_twin(cfg, base, state, p, s, n, sec, len(pending) + pn, tag)
            except Exception as e:
                log(f"   (Kannada version skipped: {str(e)[:120]})")
    state["next_flow_index"] = (i + 1) % len(themes)
    state.setdefault("flow_topics", []).append(s.get("topic_en") or s["parts"][0]["title"])
    total = len(s["parts"]) * n
    link = "https://drive.google.com/drive/folders/180RSkPVop-uJ1uoZ7uUPr25SevEYP5co"
    try:                                     # direct link to the new folder (works where rclone is set up)
        out = subprocess.run(["rclone", "lsjson", "--dirs-only", f"gdrive:{base.name}"], capture_output=True,
                             text=True, timeout=60).stdout
        for it in json.loads(out or "[]"):
            if it.get("Name") == first.name and it.get("ID"):
                link = f"https://drive.google.com/drive/folders/{it['ID']}"
    except Exception:
        pass
    notify("New Flow story ready 🎬", f"{s['parts'][0]['title']} - tap to open the folder. "
                                      f"{len(s['parts'])} folder(s), {total} clips ({total * sec} s). Make the clips "
                                      f"and drop each part's clips in its folder.", click=link)
    return first


def write_kannada_twin(cfg, base, state, p, s, n, sec, due_offset, tag=""):
    """Every English (USA) Gemini story also gets a Kannada copy folder: same scenes, Kannada spoken lines.
    Make it in Gemini the same way - it posts on the India channel (Kannada only there)."""
    cl = p["clips"][:n]
    kn = [str(c.get("voice_kn") or "").strip() for c in cl]
    if not all(kn) or any(wrong_script(x, "kannada") for x in kn):
        raise RuntimeError("no clean Kannada lines in this script")
    meta = {"title": p.get("title_en") or p["title"], "description": p.get("description_en") or "",
            "comment_question": p.get("comment_question_en") or ""}
    try:
        t = gemini_text(cfg, "Translate these values into natural, simple spoken Kannada (Kannada script). Keep emojis. "
                             "Return the same JSON keys only:\n" + json.dumps(meta, ensure_ascii=False))
        km = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
        meta.update({k: v for k, v in km.items() if v and not wrong_script(v, "kannada")})
    except Exception:
        pass
    prompts = []
    for c, line in zip(cl, kn):
        pr = re.sub(r'says in (?:American )?English([^:"]*):\s*"[^"]*"', lambda m: f'says in Kannada{m.group(1)}: "{line}"',
                    c.get("prompt", ""))
        prompts.append(pr)
    nums = [int(m.group(1)) for x in base.iterdir() for m in [re.match(r"G(\d+) ", x.name)] if m]
    seq = max([int(state.get("flow_seq", 0))] + nums) + 1
    state["flow_seq"] = seq
    due = (datetime.utcnow() + timedelta(hours=5, minutes=30)).date() + timedelta(days=due_offset)
    title_en = re.sub(r"\s*\(?part\s*\d\)?", "", str(p.get("title_en") or p["title"]), flags=re.I).strip()
    name = safe_filename(f"G{seq:02d} - make by {due.strftime('%d %b')} - {title_en} KANNADA")[:100] + tag + " [GEMINI]"
    d = base / name
    d.mkdir(exist_ok=True)
    (d / "SCRIPT - read me.txt").write_text(flow_script_text(
        meta["title"], title_en, "Kannada", prompts, sec,
        "KANNADA VERSION of an English story - same scenes, the characters speak Kannada. Posts on the India channel.\n",
        voices={"kannada": kn, "english": [c.get("voice_en") or c.get("voice", "") for c in cl]}, talk=True),
        encoding="utf-8")
    (d / "TITLE.txt").write_text(meta["title"], encoding="utf-8")
    tags = [h for h in (s.get("hashtags") or []) if not re.search(r"usa|america", h, re.I)][:6] + ["#Kannada"]
    save_json(d / "narration.json", {
        "language": "kannada", "lines": kn, "voices": {"kannada": kn},
        "title_en": p.get("title_en", ""), "description_en": p.get("description_en", ""),
        "description": meta["description"], "hashtags": tags, "comment_question": meta["comment_question"],
        "part": 1, "parts": 1, "clip_seconds": sec, "dialogue": True, "wordless": False,
        "show": cfg.get("_flow_show", ""), "twin_of": title_en})
    log(f"Kannada version ready in Google Drive: {base.name}/{d.name}")
    return d


GEMINI_TTS_VOICE = {"kannada": "Kore", "hindi": "Kore", "tamil": "Kore", "telugu": "Kore", "english": "Puck"}
_TTS_OFF = [False]


def gemini_tts(cfg, text, lang_key, out_mp3, voice=None, style=None):
    """Natural, expressive storyteller voice from Gemini (free tier). Returns True if it worked.
    voice / style: optional character voice (e.g. 'Gacrux', 'Say this as a loving grandmother: ')."""
    if _TTS_OFF[0] or not cfg.get("gemini_tts", True):
        return False
    lab = LANGS.get(lang_key, {}).get("label", "English")
    style = style or (f"Read this in {lab} like a warm, lively storyteller for a kids' cartoon - clear, expressive, "
                      f"natural speed, a little excited: ")
    for key in key_list(cfg, "gemini_api_key"):
        models = []
        try:
            data = http_json(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=200&key={key}", timeout=30)
            models = sorted([m["name"].replace("models/", "") for m in data.get("models", [])
                             if "tts" in m.get("name", "")], key=lambda n: ("pro" in n, n), reverse=False)
        except Exception:
            pass
        for model in (models or ["gemini-2.5-flash-preview-tts"])[:3]:
            body = {"contents": [{"parts": [{"text": style + text}]}],
                    "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice or cfg.get("gemini_tts_voice", {}).get(lang_key)
                                                or GEMINI_TTS_VOICE.get(lang_key, "Kore")}}}}}
            try:
                d = http_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                              body, timeout=90)
                part = d["candidates"][0]["content"]["parts"][0]["inlineData"]
                pcm = Path(str(out_mp3) + ".pcm")
                pcm.write_bytes(base64.b64decode(part["data"]))
                rate = re.search(r"rate=(\d+)", part.get("mimeType", "")) or None
                run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", rate.group(1) if rate else "24000", "-ac", "1",
                     "-i", str(pcm), "-af", "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                     "silenceremove=start_periods=1:start_threshold=-45dB,areverse,loudnorm=I=-16:TP=-1.5",
                     "-c:a", "libmp3lame", "-q:a", "2", str(out_mp3)])
                pcm.unlink(missing_ok=True)
                return media_duration(out_mp3) > 0.5
            except urllib.error.HTTPError as e:
                log(f"   Gemini voice {model}: HTTP {e.code}")
                if e.code == 429:
                    _TTS_OFF[0] = True            # free daily limit reached -> normal voice for the rest
                    return False
            except Exception as e:
                log(f"   Gemini voice {model}: {str(e)[:60]}")
    return False


def add_flow_voiceover(cfg, final, starts, ends, job_dir, tmp, total, lang_key=None):
    """Narrator voice + word-by-word captions over the stitched Flow video (from narration.json)."""
    nj = load_json(job_dir / "narration.json", {}) if job_dir else {}
    lk = nj.get("language") if nj.get("language") in LANGS else None
    lines = nj.get("lines", [])
    voices = nj.get("voices") or {}
    if cfg.get("flow_voice_follow_script") and lk and voices.get(lk):   # whole story in the script's language
        lines = voices[lk]
    elif lang_key == "english" and voices.get("english"):      # USA channel: English voice-over
        lk, lines = "english", voices["english"]
    elif lang_key in voices:
        lk, lines = lang_key, voices[lang_key]
    lines = [str(x).strip() for x in lines]
    if not lines or not lk or not any(lines):
        return final
    cs = float(nj.get("clip_seconds") or 0)
    if starts and (len(starts) >= len(lines) or max(e - a for a, e in zip(starts, ends)) < 15):
        lines = lines[:len(starts)]                  # one uploaded file per clip: each line on its own clip
    elif cs and starts:                                # line k belongs to second k*10 .. (k+1)*10 of the video
        keep = [k for k in range(len(lines)) if k * cs + 2 < total - 4]
        lines = [lines[k] for k in keep]
        starts = [starts[0] + k * cs for k in keep]
        ends = [min(starts[0] + (k + 1) * cs, total - 4) for k in keep]
    elif len(lines) > len(starts) and starts:          # e.g. one 40 s video file for 4 voice lines
        a, b = starts[0], ends[-1]
        step = (b - a) / len(lines)
        starts = [a + k * step for k in range(len(lines))]
        ends = [a + (k + 1) * step for k in range(len(lines))]
    voice_name = cfg.get("voices", {}).get(lk, LANGS[lk]["voice"])
    parts, timeline = [], []
    for k, text in enumerate(lines[:len(starts)]):
        if not text:
            continue
        mp3 = tmp / f"nar{k}.mp3"
        try:
            if not gemini_tts(cfg, text, lk, mp3):           # best: Gemini storyteller voice; backup: Microsoft voice
                make_voice(text, voice_name, mp3)
            d = media_duration(mp3)
        except Exception as e:
            log(f"   voice-over line {k + 1} skipped: {str(e)[:60]}")
            continue
        room = max(1.0, ends[k] - starts[k] - 0.5)
        tempo = min(1.35, max(1.0, d / room))
        st = starts[k] + 0.4
        parts.append((mp3, st, tempo))
        timeline.append((text, st, st + d / tempo))
    if not parts:
        return final
    ins, fl = ["-i", str(final)], []
    for j, (mp3, st, tempo) in enumerate(parts, 1):
        ins += ["-i", str(mp3)]
        ms = int(st * 1000)
        fl.append(f"[{j}:a]atempo={tempo:.3f},aresample=44100,aformat=channel_layouts=stereo,adelay={ms}|{ms}[n{j}]")
    vol = float(cfg.get("flow_clip_sound_volume", 0.35))
    tail = float(ends[-1]) if ends else total               # after the last clip comes the spoken ending: keep it loud
    fl.append(f"[0:a]volume='if(lt(t,{tail:.2f}),{vol},1.0)':eval=frame[bg0]")
    fl.append("".join(f"[n{j}]" for j in range(1, len(parts) + 1)) +
              f"amix=inputs={len(parts)}:duration=longest:normalize=0,volume=1.6,asplit=2[vo][sc]")
    fl.append("[bg0][sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=400[bg]")
    fl.append("[bg][vo]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5[a]")
    vmap = "0:v"
    if cfg.get("text_on_video", True):
        try:
            kara = karaoke_captions(tmp, timeline, 1.0, lk, total, delay=0)
            ins += ["-i", str(kara)]
            fl.append(f"[0:v][{len(parts) + 1}:v]overlay=0:0:format=auto[v]")
            vmap = "[v]"
        except Exception as e:
            log(f"   captions skipped: {str(e)[:80]}")
    out = tmp / "final_vo.mp4"
    run(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", ";".join(fl), "-map", vmap, "-map", "[a]",
         "-c:v", "libx264" if vmap != "0:v" else "copy"] +
        (["-preset", "slow", "-crf", "16", "-maxrate", "12M", "-bufsize", "24M", "-tune", "film", "-pix_fmt", "yuv420p"]
         if vmap != "0:v" else []) + ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], cwd=tmp)
    log(f"   {LANGS[lk]['label']} voice-over added ({len(parts)} lines)")
    return out


def _frame_at(src, t=1.0, w=64):
    h = int(w * 16 / 9) // 2 * 2
    return subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1", "-vf",
                           f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True, timeout=60).stdout


def drop_extended_copies(clips):
    """Gemini 'extend' sometimes returns the WHOLE video so far (clip 3 = clips 2+3, clip 4 = clips 2+3+4).
    If a clip starts exactly like the one before it and is longer, the earlier one is already inside it -> skip it."""
    if len(clips) < 2:
        return clips
    keep = list(clips)
    try:
        info = [(c, media_duration(c)) for c in clips]
        drop = set()
        for i in range(1, len(info)):
            (pc, pd), (cc, cd) = info[i - 1], info[i]
            if cd < pd + 2:
                continue
            # the WHOLE earlier clip must be repeated at the start of this one (3 moments: start, middle, end) -
            # one similar first frame is not enough (same room / same characters look alike in every clip)
            times = [min(1.0, pd / 4), pd / 2, max(0.5, pd - 0.6)]
            ok = True
            for t in times:
                pf, cf = _frame_at(pc, t), _frame_at(cc, t)
                if not (pf and cf and len(pf) == len(cf) and _sim(pf, cf) > 0.95):
                    ok = False
                    break
            if ok:
                drop.add(pc)
        if drop:
            log(f"   {len(drop)} clip(s) are already inside a longer clip (Gemini 'extend') - not repeated: "
                + ", ".join(c.name for c in drop))
            keep = [c for c in clips if c not in drop]
    except Exception as e:
        log(f"   (extend check skipped: {str(e)[:80]})")
    return keep


def find_overlaps(clips):
    """Any mix of uploads (6 x 8 s, 40 s + 20 s, one long video...): if the start of the next file repeats the
    END of the previous file, cut that repeated tail from the previous file. Returns {clip: seconds to keep}.
    Matches 3 moments (not 1) and only trusts a clear, unique match, so similar-looking scenes are never cut."""
    keep = {}
    for a, b in zip(clips, clips[1:]):
        try:
            da, db = media_duration(a), media_duration(b)
            offs = [o for o in (0.4, 1.4, 2.4) if o < db - 0.2]
            fb = [_frame_at(b, o) for o in offs]
            if da < 3 or not fb or not all(fb):
                continue
            fa_cache = {}

            def fa(t):
                k = round(t, 1)
                if k not in fa_cache:
                    fa_cache[k] = _frame_at(a, t)
                return fa_cache[k]
            scores = []
            t = max(0.5, da - 25)
            while t < da - 0.3:
                vals = []
                for o, f2 in zip(offs, fb):
                    tt = t + (o - offs[0])
                    if tt >= da - 0.05:
                        break
                    f1 = fa(tt)
                    if f1 and len(f1) == len(f2):
                        vals.append(_sim(f1, f2))
                if vals:
                    scores.append((min(vals), t, len(vals)))
                t += 0.2
            if len(scores) < 3:
                continue
            scores.sort(reverse=True)

            def score_at(t0):
                vals = []
                for o, f2 in zip(offs, fb):
                    tt = t0 + (o - offs[0])
                    if tt >= da - 0.05:
                        break
                    f1 = _frame_at(a, tt)
                    if f1 and len(f1) == len(f2):
                        vals.append(_sim(f1, f2))
                return min(vals) if vals else 0.0
            for _, t0, _n in scores[:3]:                 # fine search around the 3 best coarse spots
                for dt in (-0.15, -0.1, -0.05, 0.05, 0.1, 0.15):
                    if 0 < t0 + dt < da - 0.3:
                        scores.append((score_at(t0 + dt), t0 + dt, 0))
            scores.sort(reverse=True)
            best, t_best, n = scores[0]
            median = sorted(x[0] for x in scores)[len(scores) // 2]
            if best > 0.95 and best - median > 0.04 and t_best < da - 1.0:
                keep[a] = round(max(0.5, t_best - 0.4), 2)
                log(f"   {b.name} starts with the last {da - t_best:.1f}s of {a.name} - that repeat is cut out")
        except Exception as e:
            log(f"   (overlap check skipped: {str(e)[:80]})")
    return keep


def stitch_veo_video(cfg, clips, lang_key, job_dir=None):
    """Your own Gemini/Veo clips (3 or more in the Veo folder) -> one finished Short:
    clips joined in name order with smooth cuts, their own sound kept, then a 'like, follow,
    subscribe' ending in the channel's language. Saved to the posting folder(s)."""
    lang = LANGS[lang_key]
    log(f"Making a full Gemini video from {len(clips)} of your clips (in file-name order)")
    def order(c):
        m = re.match(r"\s*(?:clip|part|video)?\s*[-_ ]?(\d+)", c.stem.lower())
        return (0, int(m.group(1)), "") if m else (1, c.stat().st_mtime, c.name)   # unnamed -> upload order
    clips = sorted(clips, key=order)
    log("   clip order: " + " -> ".join(c.name for c in clips))
    clips = drop_extended_copies(clips)
    keep_until = find_overlaps(clips) if cfg.get("flow_trim_overlaps", True) else {}
    try:
        log("   clip lengths: " + ", ".join(f"{c.name} {media_duration(c):.0f}s" for c in clips))
    except Exception:
        pass
    out_dirs = []
    for f in (cfg.get("output_folders") or [cfg.get("output_folder")]):
        d = Path(f).expanduser() if f else None
        if d and d.is_dir():
            out_dirs.append(d)
    if not out_dirs:
        sys.exit("No output folder found for the Gemini video.")
    with tempfile.TemporaryDirectory(prefix="aethrion_veo_") as tmp:
        tmp = Path(tmp)
        norm, durs = [], []
        py = local_ai_python()
        # Flow clips: the fast sharpener (about 10-30 min per video); "sharpen_flow_model": "best" = sharper, ~1-2 h
        up = best_upscaler(dict(cfg, sharpener=cfg.get("sharpen_flow_model", "fast"))) \
            if cfg.get("sharpen_flow_clips", True) else None
        for i, c in enumerate(clips):
            o = tmp / f"n{i}.mp4"
            try:
                cw, ch = [int(x) for x in run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                                "stream=width,height", "-of", "csv=p=0", str(c)]).strip().split(",")[:2]]
            except Exception:
                cw, ch = 9, 16
            wide = cw > ch * 0.9                       # landscape (e.g. Gemini app): fit it, blurred fill top/bottom
            if py and up and Path(up).exists() and not wide:   # AI-sharpen the Flow clip to 2K first
                sharp = tmp / f"sharp{i}.mp4"
                log(f"   AI-sharpening clip {i + 1}/{len(clips)} to {W}x{H} (takes a while)...")
                try:
                    r = subprocess.run([py, str(HERE / "upscale_video.py"), str(c), str(sharp), up,
                                        str(W), str(H), str(FPS)], timeout=7200)
                    if r.returncode == 0 and sharp.exists() and sharp.stat().st_size > 50_000:
                        c = sharp
                except Exception as e:
                    log(f"   sharpening skipped ({str(e)[:80]}) - using normal resize")
            has_audio = bool(run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                                  "-of", "csv=p=0", str(c)]).strip())
            cut = ["-t", f"{keep_until[clips[i]]:.2f}"] if clips[i] in keep_until else []
            src_a = (cut + ["-i", str(c)]) if has_audio else (cut + ["-i", str(c), "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"])
            amap = "0:a" if has_audio else "1:a"
            if wide:
                log(f"   clip {i + 1} is wide ({cw}x{ch}) - fitting it into the tall frame with a blurred background")
                vf = (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                      f"boxblur=30:3,eq=brightness=-0.08[bg];[b]scale={int(W * 1.18) // 2 * 2}:-2:flags=lanczos,"
                      f"crop={W}:ih,unsharp=5:5:0.55:5:5:0.0[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2-{H // 14},fps={FPS},setsar=1")
            else:
                vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
                      f"unsharp=5:5:0.55:5:5:0.0,fps={FPS},setsar=1")
            run(["ffmpeg", "-y", "-v", "error"] + src_a + [
                "-vf", vf,
                "-map", "0:v", "-map", amap, "-shortest", "-c:v", "libx264", "-preset", "fast", "-crf", "14",
                "-c:a", "aac", "-ar", "44100", "-ac", "2", str(o)])
            try:                                         # Sing & Learn Kannada: word card on top of this clip
                wl = (load_json(job_dir / "narration.json", {}) or {}).get("words") if job_dir else None
                wd = wl[i] if wl and i < len(wl) else None
                if isinstance(wd, dict) and wd.get("kn") and wd.get("en"):
                    import learn_kannada
                    card = tmp / f"card{i}.png"
                    learn_kannada.word_card_png(dict(kn=wd["kn"], roman=wd.get("roman", ""), en=wd["en"]),
                                                i + 1, len(clips), card, int(W * 0.94))
                    o2 = tmp / f"n{i}_card.mp4"
                    run(["ffmpeg", "-y", "-v", "error", "-i", str(o), "-loop", "1", "-i", str(card), "-filter_complex",
                         f"[1:v]format=rgba,fade=in:st=0.3:d=0.35:alpha=1[c];[0:v][c]overlay=(W-w)/2:{int(H * 0.12)}:shortest=1",
                         "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-c:a", "copy", str(o2)])
                    o = o2
                    log(f"   word card on clip {i + 1}: {wd['kn']} = {wd['en']}")
            except Exception as e:
                log(f"   word card skipped: {str(e)[:100]}")
            norm.append(o)
            durs.append(media_duration(o))
        # ending: last frame + spoken 'like, follow, subscribe'
        last = tmp / "last.png"
        run(["ffmpeg", "-y", "-v", "error", "-sseof", "-0.1", "-i", str(norm[-1]), "-frames:v", "1", str(last)])
        voice = tmp / "outro.mp3"
        o_text = OUTRO.get(lang_key, OUTRO["english"])
        try:
            ok = gemini_tts(cfg, o_text, lang_key, voice)        # same warm storyteller voice as the story
        except Exception:
            ok = False
        if not ok:
            make_voice(o_text, cfg.get("voices", {}).get(lang_key, lang["voice"]), voice)
        log("   ending: spoken like / comment / share / follow / subscribe line added")
        vd = media_duration(voice) + 0.8
        endc = tmp / "end.mp4"
        animate(last, tmp / "end_v.mp4", vd, 1)
        run(["ffmpeg", "-y", "-v", "error", "-i", str(tmp / "end_v.mp4"), "-i", str(voice), "-filter_complex",
             "[1:a]adelay=300|300,volume=1.6,apad,aresample=44100,aformat=channel_layouts=stereo[a]", "-map", "0:v", "-map", "[a]",
             "-t", f"{vd:.2f}", "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-c:a", "aac", str(endc)])
        norm.append(endc)
        durs.append(vd)
        ins, vg, ag, lastv, lasta, off, xf = [], [], [], "[0:v]", "[0:a]", 0.0, 0.3
        for c in norm:
            ins += ["-i", str(c)]
        for k in range(1, len(norm)):
            off += durs[k - 1] - xf
            vg.append(f"{lastv}[{k}:v]xfade=transition=fade:duration={xf}:offset={off:.3f}[v{k}]")
            ag.append(f"{lasta}[{k}:a]acrossfade=d={xf}[a{k}]")
            lastv, lasta = f"[v{k}]", f"[a{k}]"
        final = tmp / "final.mp4"
        run(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", ";".join(vg + ag), "-map", lastv, "-map", lasta,
             "-c:v", "libx264", "-preset", "slow", "-crf", "10",
             "-profile:v", "high", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)])
        starts, t0 = [], 0.0
        for k, dd in enumerate(durs):
            starts.append(t0)
            t0 += dd - xf
        ends = starts[1:] + [sum(durs)]
        stitched = final
        nj0 = load_json(job_dir / "narration.json", {}) if job_dir and (job_dir / "narration.json").exists() else {}
        talk_ok = nj0.get("dialogue") and (nj0.get("language") == lang_key or cfg.get("flow_voice_follow_script", True))
        try:
            if talk_ok:                             # characters already talk inside the Gemini clips
                log("   clips have their own spoken dialogue - keeping the clip voices (no extra narrator)")
            else:
                final = add_flow_voiceover(cfg, final, starts[:-1], ends[:-1], job_dir, tmp, media_duration(final), lang_key)
        except Exception as e:
            log(f"   voice-over skipped: {str(e)[:120]}")
        if final == stitched:                       # no voice-over -> still give it the normal upload size
            small = tmp / "final_small.mp4"
            run(["ffmpeg", "-y", "-v", "error", "-i", str(final), "-c:v", "libx264", "-preset", "slow", "-crf", "16",
                 "-maxrate", "12M", "-bufsize", "24M", "-tune", "film", "-profile:v", "high", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(small)])
            final = small
        nj = load_json(job_dir / "narration.json", {}) if job_dir else {}
        cfg["_flow_show_now"] = nj.get("show", "")
        tfile = (job_dir or veo_folder(cfg)) / "TITLE.txt"
        if lang_key == "english" and nj.get("title_en"):
            title = nj["title_en"].strip()
        elif tfile.exists():
            title = tfile.read_text(encoding="utf-8").strip()
        elif job_dir is not None:
            title = story_key(job_dir.name)
        else:
            title = cfg.get("veo_default_title", "Wait for the end... 😱")
        loc = cfg.get("location_hashtags", {}).get(lang_key, []) or LANG_LOC_TAGS.get(lang_key, [])
        extra = [t if str(t).startswith("#") else "#" + str(t) for t in (nj.get("hashtags") or [])
                 if str(t).lower().lstrip("#") not in ("shorts", "viral", "trending", "fyp", "explorepage")]
        tags = " ".join(["#shorts"] + extra[:2] + loc[:1])
        name = safe_filename(f"{title} {tags}"[:95])
        outs = []
        for od in out_dirs:
            dst = od / f"{name}.mp4"
            n = 2
            while dst.exists():
                dst = od / f"{name} ({n}).mp4"
                n += 1
            partial = Path(tempfile.gettempdir()) / f"aethrion_partial_{os.getpid()}.mp4"   # outside Drive: Zapier sees only the final file
            shutil.copyfile(final, partial)
            shutil.move(str(partial), str(dst))
            outs.append(dst)
        en = lang_key == "english" and nj.get("description_en")
        full = ""
        if job_dir is not None and (job_dir / "SCRIPT - read me.txt").exists():
            full = (job_dir / "SCRIPT - read me.txt").read_text(encoding="utf-8")
        write_post_kit(out_dirs[0], name, {"title": title,
                                           "description": nj.get("description_en" if en else "description", ""),
                                           "hashtags": nj.get("hashtags", []),
                                           "comment_question": nj.get("comment_question_en" if en else "comment_question", ""),
                                           "lines": [{"speaker": "Narrator", "text": t} for t in
                                                     ((nj.get("voices") or {}).get(lang_key) or nj.get("lines") or [])],
                                           "_full_script": full},
                       cfg, lang_key)
        share = cfg.get("flow_share_channels") or []
        if job_dir is not None and cfg.get("_ch") in share:   # same clips also go to the other channel
            try:
                (job_dir / f"DONE_{cfg['_ch']}.txt").write_text(f"{datetime.now():%Y-%m-%d %H:%M}", encoding="utf-8")
            except Exception:
                pass
            if not all((job_dir / f"DONE_{c}.txt").exists() for c in share):
                log(f"   clips kept for the other channel ({', '.join(c for c in share if c != cfg['_ch'])})")
                total = sum(durs)
                log(f"Gemini video ready ({total:.0f}s): {outs[0].name}")
                notify("Your Flow video is ready", f"{title} ({total:.0f}s)")
                return outs[0], total
        ar = archive_root(cfg)                   # finished Flow stories (script + clips) are kept in the archive
        used = (ar / "Gemini clips & scripts (used)") if ar else (veo_folder(cfg) / "used")
        used.mkdir(exist_ok=True)
        if job_dir is not None:              # the whole video folder moves to 'used'
            try:
                shutil.move(str(job_dir), str(used / job_dir.name))
                clips = []
            except Exception:
                pass
            if job_dir.exists():             # could not move (e.g. made by another account) -> mark as done
                try:
                    (job_dir / "POSTED.txt").write_text(f"Posted {datetime.now():%Y-%m-%d %H:%M}", encoding="utf-8")
                except Exception:
                    pass
                clips = []
        for c in clips:
            try:
                shutil.move(str(c), str(used / c.name))
            except Exception:
                pass
        if tfile.exists():
            try:
                tfile.rename(used / f"TITLE_{datetime.now():%Y%m%d}.txt")
            except Exception:
                pass
        total = sum(durs)
        log(f"Gemini video ready ({total:.0f}s): {outs[0].name}")
        notify("Your Gemini video is posted", f"{title} ({total:.0f}s) - it goes to all accounts of this channel.")
        return outs[0], total


# ---------------------------------------------------------------- COMIC SKIT (2D cartoon, talking mouths)
SKIT_TYPES = ("old_man", "grandma", "boy", "girl", "man", "woman", "teacher")
SKIT_VOICE = {"old_man": "grandpa", "grandma": "grandma", "boy": "kid_boy", "girl": "kid_girl",
              "man": "man", "woman": "woman", "teacher": "woman"}
SKIT_SETTINGS = ("courtroom", "classroom", "kitchen", "street", "office", "living_room")


def build_skit_prompt(cfg, lang, avoid, topic):
    L = lang["label"]
    return f"""You write viral 30-45 second 2D CARTOON COMEDY SKITS for YouTube Shorts / Reels, for families
(clean, kind humour, like the best Indian family-comedy cartoon shorts). Idea for THIS skit: {topic}
It must NOT repeat these earlier videos: {avoid}

RULES:
1. 2-3 characters only. Each character type must be one of: {", ".join(SKIT_TYPES)}.
2. 6-8 SHORT spoken lines (max ~12 words each), back-and-forth dialogue, NO narrator.
3. Line 1 = a funny, surprising hook. Build up, then a PUNCHLINE twist in the last line that makes people laugh
   and share. Nothing rude, scary or violent; no insults about looks, religion or caste.
4. ALL spoken words in natural, simple, everyday spoken {L} (native script), the way families really talk.
5. Character names short and easy (they are shown on screen), written in {L} script.
6. Setting must be one of: {", ".join(SKIT_SETTINGS)}.
7. emotion per line: happy | angry | shocked | sad | smug | normal.  action per line: none | point | hands_up | bang
   (bang = judge's gavel, only for old_man in a courtroom).
Return JSON only:
{{
 "topic_en": "English one-line summary",
 "title": "funny curiosity {L} title with 1-2 emojis, max 55 characters, no spoiler",
 "description": "2 sentences in {L}",
 "comment_question": "one short fun question in {L} that makes viewers comment",
 "hashtags": ["#shorts", "#comedy", ... 6-8 total, mix of English and {L} tags],
 "setting": "one of the settings",
 "characters": [{{"name": "...", "type": "one of the types", "shirt": "#hex colour"}}],
 "lines": [{{"speaker": "character name", "text": "spoken {L} line", "emotion": "...", "action": "..."}}]
}}"""


def _skit_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", (text or "").strip()).strip()
    m = re.search(r"\{.*\}", text, re.S)
    s = json.loads(m.group(0) if m else text)
    chars = [c for c in s.get("characters", []) if str(c.get("name", "")).strip()]
    lines = [l for l in s.get("lines", []) if str(l.get("text", "")).strip()]
    assert s.get("title") and 2 <= len(chars) <= 4 and len(lines) >= 4
    for c in chars:
        if c.get("type") not in SKIT_TYPES:
            c["type"] = "man"
        c["voice"] = SKIT_VOICE[c["type"]]
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(c.get("shirt", ""))):
            c.pop("shirt", None)
    s["characters"], s["lines"] = chars, lines[:9]
    if s.get("setting") not in SKIT_SETTINGS:
        s["setting"] = "living_room"
    s["narration"] = " ".join(l["text"] for l in s["lines"])
    return s


def mouth_track(audio, seconds, fps=15):
    """0 / 1 / 2 (closed / half / open) for each 1/15 s, following the loudness of the voice line."""
    import array
    n = max(1, int(round(seconds * fps)))
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                             capture_output=True, timeout=120).stdout
        a = array.array("h")
        a.frombytes(raw[:len(raw) // 2 * 2])
    except Exception:
        return [0] * n
    step = 8000 // fps
    rms = []
    for k in range(n):
        seg = a[k * step:(k + 1) * step]
        rms.append((sum(x * x for x in seg) / len(seg)) ** 0.5 if len(seg) else 0.0)
    top = max(rms) or 1.0
    return [2 if r > 0.45 * top else 1 if r > 0.15 * top else 0 for r in rms]


def make_auto_video(cfg, state, lang_key):
    """Today's automatic video. auto_style 'quote' = text quote post with soft music (default now)."""
    if cfg.get("auto_style", "quote") == "quote":
        import quote_video
        try:
            first = None
            for k in range(max(1, int(cfg.get("quotes_per_run", 2)))):   # separate posts, each its own mood/language
                try:
                    r = quote_video.make_quote_video(sys.modules[__name__], cfg, state, lang_key)
                    first = first or r
                except Exception as e:
                    log(f"   quote post {k + 1} skipped: {str(e)[:120]}")
            # QUIZ / riddle posts: the format that gets comments (people answer A / B / C) and re-watches
            q_langs = cfg.get("quiz_langs") or ["english"]
            for k in range(max(0, int(cfg.get("quizzes_per_run", 1)))):
                try:
                    import quiz_video
                    r = quiz_video.make_quiz_video(sys.modules[__name__], cfg, state, lang_key,
                                                   force_lang=q_langs[k % len(q_langs)])
                    first = first or r
                except Exception as e:
                    log(f"   quiz post {k + 1} skipped: {str(e)[:150]}")
            # "Nutty & Bruno" code-made cartoon episode (no Gemini needed, wordless, own characters)
            # Nutty & Bruno is always the same kind of story -> only on its weekday(s) (default Saturday), so it never feels repeated
            c_days = cfg.get("cartoon_days", ["Sat"])
            c_today = (datetime.utcnow() + timedelta(hours=5, minutes=30)).strftime("%a")
            for k in range(max(0, int(cfg.get("cartoons_per_run", 1))) if c_today in c_days else 0):
                try:
                    import cartoon
                    r = cartoon.make_cartoon_video(sys.modules[__name__], cfg, state, lang_key)
                    first = first or r
                except Exception as e:
                    log(f"   cartoon {k + 1} skipped: {str(e)[:150]}")
            # Devotional video of the weekday's deity (AI painting + motion + mantra) - India channel
            for k in range(max(0, int(cfg.get("divine_per_run", 0)))):
                try:
                    import divine
                    r = divine.make_divine_video(sys.modules[__name__], cfg, state, lang_key)
                    first = first or r
                except Exception as e:
                    log(f"   devotional video {k + 1} skipped: {str(e)[:150]}")
            # "Manganna" (India) / "Monty" (USA): numbered monkey comedy series, one episode a day
            for k in range(max(0, int(cfg.get("manganna_per_run", 1)))):
                try:
                    import manganna
                    r = manganna.make_manganna_video(sys.modules[__name__], cfg, state, lang_key)
                    first = first or r
                except Exception as e:
                    log(f"   Manganna episode {k + 1} skipped: {str(e)[:150]}")
            # "Learn Kannada with Ajji": a different type each day (story / theme / phrases / quiz)
            for k in range(max(0, int(cfg.get("learn_per_run", 1)))):
                try:
                    import learn_kannada
                    r = learn_kannada.make_learn_video(sys.modules[__name__], cfg, state, lang_key)
                    first = first or r
                except Exception as e:
                    log(f"   learn Kannada video {k + 1} skipped: {str(e)[:150]}")
            # "Reporter skit": talking cartoon comedy (Kannada India / English USA), jokes from Gemini or the bank
            for k in range(max(0, int(cfg.get("skits_per_run", 1)))):
                try:
                    import talk_skit
                    r = talk_skit.make_talk_skit(sys.modules[__name__], cfg, state, lang_key)
                    first = first or r
                except Exception as e:
                    log(f"   reporter skit {k + 1} skipped: {str(e)[:150]}")
            # cinematic documentary Short on the chosen weekdays (default Wed + Sun), Kannada India / English USA
            days = cfg.get("documentary_days", ["Wed", "Sun"])
            today = (datetime.utcnow() + timedelta(hours=5, minutes=30))
            if (today.strftime("%a") in days and state.get("last_documentary") != today.strftime("%Y-%m-%d")
                    and cfg.get("documentary", True)):
                try:
                    import documentary
                    r = documentary.make_documentary(sys.modules[__name__], cfg, state, lang_key)
                    first = first or r
                except Exception as e:
                    log(f"   documentary skipped: {str(e)[:150]}")
            if first:
                return first
            raise RuntimeError("no quote post could be made")
        except Exception as e:
            log(f"   quote video failed ({str(e)[:150]})")
            if not cfg.get("auto_fallback_stock", False):
                raise
    if content_kind(cfg.get("_theme_now") or "")[0] == "skit":
        return make_skit_video(cfg, state, lang_key)
    return make_video(cfg, state, lang_key)


def make_skit_video(cfg, state, lang_key):
    """Comic skit: Gemini writes the dialogue, each character speaks with its own voice, cartoon
    characters are drawn with mouths that move with the voice, word-by-word captions on top."""
    import skit_draw as sd
    lang = LANGS[lang_key]
    topic = content_kind(cfg.get("_theme_now") or "")[1] or "a funny family misunderstanding"
    avoid = "; ".join((state.get("topics") or [])[-25:]) or "(none yet)"
    py = local_ai_python()
    if not py:
        raise RuntimeError("Comic skits need the Mac AI tools - run setup_mac.sh again.")
    script = None
    for attempt in range(2):
        script = best_of_two(cfg, build_skit_prompt(cfg, lang, avoid, topic), _skit_json, "skit script")
        if script:
            break
        time.sleep(10)
    if not script:
        raise RuntimeError("Gemini could not write the skit script (check your Gemini key / internet).")
    log(f"Skit: {script['title']} ({len(script['lines'])} lines, {script['setting']})")
    script = polish_language(cfg, script, lang_key, lang)
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    out_dirs = [d for d in out_dirs if d.is_dir()]
    if not out_dirs:
        sys.exit("No output folder found for the skit video.")
    with tempfile.TemporaryDirectory(prefix="aethrion_skit_") as tmp:
        tmp = Path(tmp)
        # ending: teaser of tomorrow's video + like/follow (spoken by a narrator over the group shot)
        n_story = len(script["lines"])
        end_lines = []
        if cfg.get("teaser", True) and cfg.get("_theme_next"):
            t = teaser_line(cfg, content_kind(cfg["_theme_next"])[1], lang_key, lang)
            if t:
                end_lines.append(t)
        if cfg.get("outro", True):
            end_lines.append(OUTRO.get(lang_key, OUTRO["english"]))
        voiced = dict(script, lines=script["lines"] + [{"speaker": "Narrator", "text": t} for t in end_lines])
        timeline = make_dialogue(voiced, lang_key, tmp / "voice.mp3", tmp)
        voice_len = media_duration(tmp / "voice.mp3")
        # match the timeline back to the lines (a line whose voice failed is skipped)
        all_lines, k, shots = voiced["lines"], 0, []
        for i, line in enumerate(all_lines):
            txt = re.sub(r"[*_#`~<>\[\]{}|]", " ", str(line.get("text", ""))).strip()
            if k < len(timeline) and timeline[k][0] == txt:
                shots.append((i, timeline[k][1], timeline[k][2]))
                k += 1
        lead, tail = 0.35, 1.0
        timeline = [(txt, a + lead, b + lead) for txt, a, b in timeline]
        total = voice_len + lead + tail
        by_name = {str(c["name"]).strip().lower(): c for c in script["characters"]}
        jobs, durs = [], []
        for n, (i, a, b) in enumerate(shots):
            start = 0.0 if n == 0 else shots[n][1] + lead
            end = (shots[n + 1][1] + lead) if n + 1 < len(shots) else total
            sec = max(0.5, end - start)
            line = all_lines[i]
            seg = tmp / f"line{i}.mp3"
            pre = (a + lead) - start                     # silence before the voice in this shot
            track = [0] * int(round(pre * 15)) + mouth_track(seg, max(0.1, sec - pre))
            track = (track + [0] * int(sec * 15 + 2))[:max(1, int(round(sec * 15)))]
            if i >= n_story:                             # narrator ending -> everybody together
                svg = sd.group_svg(script["setting"], script["characters"], [0], sec)
            else:
                c = by_name.get(str(line.get("speaker", "")).strip().lower()) or script["characters"][0]
                act = str(line.get("action", "")).lower()
                if act == "bang" and not (c["type"] == "old_man" and "court" in script["setting"]):
                    act = "point"
                svg = sd.scene_svg(script["setting"], dict(c, robe="court" in script["setting"]), track, sec,
                                   str(line.get("emotion", "")), act, label=c["name"])
            jobs.append({"svg": svg, "seconds": round(sec, 3), "out": str(tmp / f"shot{n:02d}.mp4")})
            durs.append(sec)
        jf = tmp / "skit_jobs.json"
        jf.write_text(json.dumps({"width": W, "height": H, "fps": FPS, "jobs": jobs}, ensure_ascii=False),
                      encoding="utf-8")
        log(f"Drawing {len(jobs)} cartoon shots at {W}x{H} (a few minutes)...")
        subprocess.run([py, str(HERE / "draw_render.py"), str(jf)], timeout=5400, capture_output=True)
        res = load_json(jf.with_suffix(".result.json"), {})
        bad = [j["out"] for j in jobs if res.get(j["out"]) != "ok"]
        if bad:
            raise RuntimeError(f"Cartoon drawing failed for {len(bad)} shots: {res.get(bad[0], '')[:120]}")
        lst = tmp / "shots.txt"
        lst.write_text("".join(f"file '{Path(j['out']).name}'\n" for j in jobs), encoding="utf-8")
        run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst.name, "-c", "copy", "video.mp4"],
            cwd=tmp)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", "video.mp4", "-i", "voice.mp3"]
        music = sorted(MUSIC_DIR.glob("*.mp3")) if MUSIC_DIR.is_dir() else []
        ms = int(lead * 1000)
        a_voice = f"[1:a]adelay={ms}|{ms},apad[v]"
        if music:
            cmd += ["-stream_loop", "-1", "-i", str(random.choice(music))]
            vol = float(cfg.get("music_volume", 0.12)) * 0.8
            afilter = (f"{a_voice};[2:a]volume={vol},afade=t=out:st={total - 1.5:.2f}:d=1.5[m];"
                       f"[v][m]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            afilter = a_voice.replace("[v]", "[a]")
        n_in = 3 if music else 2
        graph = f"[0:v]null[vid];{afilter}"
        extra = []
        if cfg.get("text_on_video", True):
            try:
                kara = karaoke_captions(tmp, timeline, 1.0, lang_key, total, delay=0)
                extra = ["-i", str(kara)]
                graph = f"[0:v][{n_in}:v]overlay=0:0:format=auto[vid];{afilter}"
            except Exception as e:
                log(f"   captions skipped: {str(e)[:80]}")
        run(cmd + extra + ["-filter_complex", graph, "-map", "[vid]", "-map", "[a]", "-t", f"{total:.2f}",
                           "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-maxrate", "12M", "-bufsize", "24M", "-tune", "film",
                           "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
                           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "final.mp4"], cwd=tmp)
        title = script["title"]
        tags = []
        loc = cfg.get("location_hashtags", {}).get(lang_key, []) or LANG_LOC_TAGS.get(lang_key, [])
        for t in (cfg.get("always_hashtags", ["#shorts"]) + loc[:1] + ["#comedy"] + (script.get("hashtags") or [])):
            t = "#" + re.sub(r"[\s#.,!?;:'\"()\[\]{}/\\|*&@%^+=<>~`-]", "", str(t).lstrip("#"))
            if len(t) > 1 and t.lower() not in [x.lower() for x in tags] and t.lower() not in title.lower():
                tags.append(t)
        while tags and len(title) + 1 + len(" ".join(tags)) > 95:
            tags.pop()
        name = safe_filename(f"{title} {' '.join(tags)}".strip())
        write_post_kit(out_dirs[0], name, script, cfg, lang_key)
        finals = []
        for od in out_dirs:
            dst = od / f"{name}.mp4"
            n = 2
            while dst.exists():
                dst = od / f"{name} ({n}).mp4"
                n += 1
            partial = Path(tempfile.gettempdir()) / f"aethrion_partial_{os.getpid()}.mp4"
            shutil.copyfile(tmp / "final.mp4", partial)
            shutil.move(str(partial), str(dst))
            finals.append(dst)
    if HISTORY_DIR:
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        save_json(HISTORY_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{lang_key}.json",
                  dict(script, language=lang_key, file=str(finals[0]), seconds=round(total, 1), kind="skit"))
    state.setdefault("topics", []).append(script.get("topic_en") or script["title"])
    log(f"Comic skit ready ({total:.0f}s): {finals[0].name}")
    return finals[0], total


def plan_next_episode(cfg, state, lang_key, theme):
    """Write TOMORROW's episode now and give you its 3 Veo prompts (phone + Drive folder).
    Make the 3 clips in the Gemini app whenever your quota resets, drop them in the folder,
    and tomorrow's video uses them for the 3 most important shots."""
    p = veo_folder(cfg)
    if not p:
        return
    lang = LANGS[lang_key]
    if theme:
        cfg["_theme_now"] = theme
    lo, hi = cfg.get("min_seconds", MIN_SEC), cfg.get("max_seconds", MAX_SEC)
    try:
        script = write_script(cfg, lang, state.get("topics", []), f"{int(lo)}-{int(hi - 5)} seconds when spoken")
    except Exception as e:
        log(f"Could not plan tomorrow's episode: {str(e)[:100]}")
        return
    n = len(script.get("scenes", [])[:int(cfg.get("max_scenes", 10))])
    k = int(cfg.get("veo_clips_per_video", 3))
    idx = sorted({0, n // 2, n - 1})[:k] if n >= 3 else list(range(n))
    script["_veo_indices"] = idx
    save_json(PROFILE_DIR / "next_episode.json", {"language": lang_key, "theme": theme, "script": script,
                                                  "planned": datetime.now().isoformat(timespec="seconds")})
    lines = [f"TOMORROW'S EPISODE ({lang['label']}): {script.get('topic_en', '')}",
             "", "Make these clips in the Gemini app (Video / Veo), 9:16 vertical if it asks.",
             "Download them and drop them in THIS folder (any file names, in order 1, 2, 3).",
             "If you skip it, tomorrow's video is still made automatically.", ""]
    phone = [f"Tomorrow ({lang['label']}): {script.get('topic_en', '')[:90]}"]
    for n_, i in enumerate(idx, 1):
        vp = script["scenes"][i].get("veo_prompt") or script["scenes"][i].get("image_prompt", "")
        lines.append(f"--- CLIP {n_} ---\n{vp}\n")
        phone.append(f"CLIP {n_}: {vp}")
    (p / "VEO_PROMPTS_FOR_TOMORROW.txt").write_text("\n".join(lines), encoding="utf-8")
    old = p / "VEO_PROMPTS_FOR_NEXT_VIDEO.txt"
    if old.exists():
        old.unlink()
    # one phone message per clip: long-press -> Copy, tap -> opens Gemini
    notify(f"Tomorrow's video - {PROFILE_DIR.name}",
           phone[0] + f"\n{len(idx)} clip prompts follow. For each: tap to open Gemini > Video > paste > "
           "send. Save each clip to Google Drive > " + p.name + ". Do it any time before tomorrow.")
    for n_, i in enumerate(idx, 1):
        vp = script["scenes"][i].get("veo_prompt") or script["scenes"][i].get("image_prompt", "")
        notify(f"CLIP {n_} of {len(idx)} - {PROFILE_DIR.name}", vp[:3800], click="https://gemini.google.com/app")
        time.sleep(1)
    log(f"Planned tomorrow's episode + {len(idx)} Veo prompts -> {p.name}/VEO_PROMPTS_FOR_TOMORROW.txt")


# ---------------------------------------------------------------- 4. animation
def animate(img, out_mp4, seconds, style):
    """Lively, smooth camera moves on a picture (used when no AI video clip is available).
    The picture is scaled once to 4x and moved in sub-pixel steps, then shrunk - no jitter."""
    frames = max(2, int(round(seconds * FPS)))
    n = frames
    moves = [
        # 0 punch-in: quick zoom at the start, then slow push
        f"z='if(lt(on,12),1+0.18*on/12,1.18+0.14*(on-12)/{n})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
        # 1 zoom out from close-up
        f"z='1.40-0.38*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'",
        # 2 diagonal drift top-left -> bottom-right with zoom
        f"z='1.25+0.10*on/{n}':x='(iw-iw/zoom)*(0.15+0.7*on/{n})':y='(ih-ih/zoom)*(0.15+0.7*on/{n})'",
        # 3 pan right -> left
        f"z=1.30:x='(iw-iw/zoom)*(1-on/{n})':y='ih/2-(ih/zoom/2)'",
        # 4 bounce (happy/funny beat) with slow push
        f"z='1.20+0.08*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)+ih*0.012*sin(on/3.2)'",
        # 5 tilt up from bottom
        f"z=1.30:x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(1-on/{n})'",
    ]
    zp = moves[style % len(moves)]
    ss = 4 if W <= 1080 else 3          # supersampling = smooth sub-pixel camera moves
    vf = (f"scale={W*ss}:{H*ss}:force_original_aspect_ratio=increase:flags=lanczos,crop={W*ss}:{H*ss},"
          f"zoompan={zp}:d={frames}:s={W*2}x{H*2}:fps={FPS},"
          f"scale={W}:{H}:flags=lanczos,format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-i", str(img), "-vf", vf,
         "-frames:v", str(frames), "-r", str(FPS), "-c:v", "libx264", "-preset", "fast",
         "-crf", "12", str(out_mp4)])


TRANSITIONS = ["slideleft", "circleopen", "smoothup", "wipeleft", "zoomin", "slideright",
               "radial", "smoothleft", "fadeblack", "slideup"]


def join_with_transitions(clips, per, xf, tmp):
    """Join shots with animated transitions (slide / wipe / zoom). Falls back to simple fades
    or a plain join on older ffmpeg versions."""
    if len(clips) == 1:
        shutil.copyfile(clips[0], Path(tmp) / "video.mp4")
        return
    for pool in (TRANSITIONS, ["fade", "slideleft", "wipeleft", "slideright"], None):
        try:
            if pool is None:
                (Path(tmp) / "list.txt").write_text("".join(f"file '{c.name}'\\n" for c in clips))
                run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "list.txt",
                     "-c", "copy", "video.mp4"], cwd=tmp)
                return
            inputs, graph, last = [], [], "0:v"
            for c in clips:
                inputs += ["-i", c.name]
            for k in range(1, len(clips)):
                tr = pool[(k - 1) % len(pool)]
                out = f"x{k}"
                graph.append(f"[{last}][{k}:v]xfade=transition={tr}:duration={xf}:offset={k * per:.3f}[{out}]")
                last = out
            run(["ffmpeg", "-y", "-v", "error"] + inputs + ["-filter_complex", ";".join(graph),
                 "-map", f"[{last}]", "-c:v", "libx264", "-preset", "fast", "-crf", "12",
                 "-pix_fmt", "yuv420p", "video.mp4"], cwd=tmp)
            return
        except RuntimeError as e:
            log(f"   transitions ({'fancy' if pool is TRANSITIONS else 'simple'}) not available: "
                f"{str(e).splitlines()[-1][:80]}")


# ---------------------------------------------------------------- 5. subtitles
def ass_time(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def chunk_text(narration, max_chars=34):
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।|?])\s+", narration.strip()) if s.strip()]
    chunks = []
    for sent in sentences:
        cur = ""
        for word in sent.split():
            if cur and len(cur) + 1 + len(word) > max_chars:
                chunks.append(cur)
                cur = word
            else:
                cur = f"{cur} {word}".strip()
        if cur:
            chunks.append(cur)
    return chunks


def caption_items(narration, speech_sec, max_chars, timeline=None, tempo=1.0):
    """[(text, start, end)] - from exact dialogue timing if we have it, else proportional."""
    items = []
    if timeline:
        for text, a, b in timeline:
            parts = chunk_text(text, max_chars) or [text]
            a, b = 0.15 + a / tempo, 0.15 + b / tempo
            w = [max(len(x), 3) for x in parts]
            t = a
            for x, wx in zip(parts, w):
                d = (b - a) * wx / sum(w)
                items.append((x, t, t + d))
                t += d
        return items
    chunks = chunk_text(narration, max_chars)
    weights = [max(len(c), 4) for c in chunks]
    total_w = sum(weights) or 1
    t = 0.15
    for c, w in zip(chunks, weights):
        d = speech_sec * w / total_w
        items.append((c, t, t + d))
        t += d
    return items


def write_ass(path, narration, speech_sec, total_sec, font, brand="AETHRION INFINITY", timeline=None, tempo=1.0):
    events = []
    for c, a, b in caption_items(narration, speech_sec, 34, timeline, tempo):
        safe = c.replace("{", "(").replace("}", ")")
        events.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Sub,,0,0,0,,{safe}")
    events.append(f"Dialogue: 1,{ass_time(0)},{ass_time(total_sec)},Brand,,0,0,0,,{brand}")
    path.write_text(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},72,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,5,2,2,70,70,430,1
Style: Brand,Avenir Next Condensed,42,&H00F0E0FF,&H00FFFFFF,&H00301040,&H64000000,1,0,0,0,100,100,6,0,1,3,0,8,40,40,110,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n", encoding="utf-8")


def drawtext_filter(tmp, narration, speech_sec, total_sec, font, brand, timeline=None, tempo=1.0):
    """Fallback captions with ffmpeg drawtext (one text file per caption, no escaping problems)."""
    parts = []
    style = ("fontcolor=white:fontsize=60:borderw=5:bordercolor=black:"
             "x=(w-text_w)/2:y=h-480")
    for i, (c, a, b) in enumerate(caption_items(narration, speech_sec, 24, timeline, tempo)):
        (Path(tmp) / f"cap{i}.txt").write_text(c, encoding="utf-8")
        parts.append(f"drawtext=font='{font}':textfile=cap{i}.txt:{style}:"
                     f"enable='between(t,{a:.2f},{b:.2f})'")
    (Path(tmp) / "brand.txt").write_text(brand, encoding="utf-8")
    parts.append("drawtext=textfile=brand.txt:fontcolor=white@0.85:fontsize=40:borderw=3:"
                 "bordercolor=black:x=(w-text_w)/2:y=110")
    return ",".join(parts)


FONT_HINTS = {
    "kannada": ["Kannada Sangam MN", "NotoSansKannada", "Kannada MN", "Tunga"],
    "hindi": ["Kohinoor", "Devanagari Sangam MN", "NotoSansDevanagari", "DevanagariMT", "ITFDevanagari"],
    "tamil": ["Tamil Sangam MN", "NotoSansTamil", "Tamil MN", "InaiMathi"],
    "telugu": ["Telugu Sangam MN", "NotoSansTelugu", "Telugu MN", "Kohinoor Telugu"],
    "english": ["Avenir Next Condensed", "HelveticaNeue", "Helvetica", "Arial Bold", "DejaVuSans-Bold",
                "NotoSans-Bold"],
}


def find_font_file(lang_key):
    dirs = [Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"),
            Path("/Library/Fonts"), Path.home() / "Library/Fonts", Path("/usr/share/fonts")]
    files = []
    for d in dirs:
        if d.is_dir():
            files += [f for f in d.rglob("*") if f.suffix.lower() in (".ttf", ".ttc", ".otf")]
    norm = lambda x: re.sub(r"[\s_-]", "", x.lower())
    for hint in FONT_HINTS.get(lang_key, []) + FONT_HINTS["english"]:
        for f in files:
            if norm(hint) in norm(f.stem):
                return f
    return None


def _preload_text_libs():
    """Help Pillow find Homebrew's fribidi/raqm on Apple-Silicon Macs (/opt/homebrew)."""
    import ctypes
    for d in ("/opt/homebrew/lib", "/usr/local/lib", str(Path.home() / "lib")):
        for name in ("libfribidi.0.dylib", "libfribidi.dylib", "libharfbuzz.0.dylib", "libraqm.0.dylib", "libraqm.dylib"):
            p = Path(d) / name
            if p.exists():
                try:
                    ctypes.CDLL(str(p), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass


def pillow_captions(tmp, narration, speech_sec, total_sec, lang_key, brand, timeline=None, tempo=1.0):
    """Draw captions as transparent PNGs with Python (works with any ffmpeg). Returns
    (list of (png, start, end), brand_png)."""
    _preload_text_libs()
    from PIL import Image, ImageDraw, ImageFont, features
    font_file = find_font_file(lang_key)
    if not font_file:
        raise RuntimeError("no font file found")
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    if layout == ImageFont.Layout.BASIC and lang_key != "english":
        # Without text shaping, Kannada/Hindi/Tamil/Telugu letters come out broken - better none.
        raise RuntimeError("text shaping missing - run: brew install fribidi harfbuzz libraqm")

    latin_file = find_font_file("english") or font_file

    def font(size, ff=None):
        return ImageFont.truetype(str(ff or font_file), size, layout_engine=layout)

    def render(text, size, out, y_pad=20, ff=None):
        f = font(size, ff)
        probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        while size > 36:
            box = probe.textbbox((0, 0), text, font=f, stroke_width=5)
            if box[2] - box[0] <= W - 100:
                break
            size -= 4
            f = font(size, ff)
        box = probe.textbbox((0, 0), text, font=f, stroke_width=5)
        w, h = box[2] - box[0], box[3] - box[1]
        img = Image.new("RGBA", (w + 40, h + y_pad * 2), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.text((20 - box[0], y_pad - box[1]), text, font=f, fill=(255, 255, 255, 255),
               stroke_width=5, stroke_fill=(0, 0, 0, 255))
        img.save(out)

    caps = []
    for i, (c, a, b) in enumerate(caption_items(narration, speech_sec, 30, timeline, tempo)):
        png = Path(tmp) / f"capimg{i}.png"
        render(c, 70, png)
        caps.append((png, a, b))
    brand_png = Path(tmp) / "brandimg.png"
    render(brand, 42, brand_png, 10, latin_file)
    return caps, brand_png


def karaoke_captions(tmp, timeline, tempo, lang_key, total, delay=0.15):
    """Word-by-word captions (like top Shorts): 2-3 words on screen, the spoken word turns yellow.
    Returns a transparent overlay video the size of the frame."""
    _preload_text_libs()
    from PIL import Image, ImageDraw, ImageFont, features
    font_file = find_font_file(lang_key)
    if not font_file or not timeline:
        raise RuntimeError("no font / no timing")
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    if layout == ImageFont.Layout.BASIC and lang_key != "english":
        raise RuntimeError("text shaping missing - run: brew install fribidi harfbuzz libraqm")
    size = int(W * 0.085)
    f = ImageFont.truetype(str(font_file), size, layout_engine=layout)
    stroke = max(4, size // 12)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    events = []          # (start, end, words, active_index)
    for text, a, b in timeline:
        words = [w for w in str(text).split() if w.strip()]
        if not words:
            continue
        a, b = delay + a / tempo, delay + b / tempo
        weights = [max(2, len(w)) for w in words]
        tot = float(sum(weights))
        t = a
        chunks, cur = [], []
        for w in words:                              # 3 words per screen (2 if long)
            cur.append(w)
            if len(cur) == 3 or (len(cur) == 2 and sum(len(x) for x in cur) > 14):
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)
        k = 0
        for ch in chunks:
            for j in range(len(ch)):
                d = (b - a) * weights[k] / tot
                events.append((t, t + d, ch, j))
                t += d
                k += 1
    if not events:
        raise RuntimeError("no words")
    blank = Path(tmp) / "kara_blank.png"
    Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(blank)
    lines, now = [], 0.0
    for n, (a, b, ch, j) in enumerate(events):
        if a > now + 0.01:
            lines.append((blank, a - now))
        img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        space = probe.textlength(" ", font=f)
        widths = [probe.textlength(w, font=f) for w in ch]
        total_w = sum(widths) + space * (len(ch) - 1)
        scale_f = f
        if total_w > W * 0.9:                        # too wide -> smaller font for this screen
            ns = int(size * W * 0.9 / total_w)
            scale_f = ImageFont.truetype(str(font_file), ns, layout_engine=layout)
            space = probe.textlength(" ", font=scale_f)
            widths = [probe.textlength(w, font=scale_f) for w in ch]
            total_w = sum(widths) + space * (len(ch) - 1)
        x, y = (W - total_w) / 2, H * 0.64
        for i, w in enumerate(ch):
            d.text((x, y), w, font=scale_f, fill=(255, 214, 0, 255) if i == j else (255, 255, 255, 255),
                   stroke_width=stroke, stroke_fill=(0, 0, 0, 255), anchor="ls")
            x += widths[i] + space
        png = Path(tmp) / f"kara{n}.png"
        img.save(png)
        lines.append((png, b - max(a, now)))
        now = b
    if now < total:
        lines.append((blank, total - now))
    lst = Path(tmp) / "kara.txt"
    lst.write_text("".join(f"file '{pth.name}'\nduration {max(dur, 0.04):.3f}\n" for pth, dur in lines)
                   + f"file '{lines[-1][0].name}'\n", encoding="utf-8")
    out = Path(tmp) / "kara.mov"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst.name, "-vf",
         f"fps={FPS},format=rgba", "-c:v", "png", "-t", f"{total:.2f}", out.name], cwd=tmp)
    log(f"   word-by-word captions: {len(events)} words")
    return out


def add_end_card(tmp, lines, total, seconds=5.0):
    """Big readable card (business name, phone, address) over the last few seconds of an ad.
    Lines should be in English letters so they always display correctly."""
    from PIL import Image, ImageDraw, ImageFont
    font_file = find_font_file("english")
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((60, H - 900, W - 60, H - 300), radius=48, fill=(0, 0, 0, 170))
    y = H - 860
    for i, line in enumerate([l for l in lines if str(l).strip()][:5]):
        size = 86 if i == 0 else 60
        f = ImageFont.truetype(str(font_file), size) if font_file else ImageFont.load_default()
        while d.textlength(line, font=f) > W - 180 and size > 30:
            size -= 4
            f = ImageFont.truetype(str(font_file), size) if font_file else f
        w = d.textlength(line, font=f)
        d.text(((W - w) / 2, y), line, font=f, fill=(255, 255, 255, 255),
               stroke_width=3, stroke_fill=(0, 0, 0, 255))
        y += size + 34
    card = Path(tmp) / "endcard.png"
    img.save(card)
    start = max(0.0, total - seconds)
    run(["ffmpeg", "-y", "-v", "error", "-i", "final.mp4", "-i", str(card), "-filter_complex",
         f"[0:v][1:v]overlay=0:0:enable='gte(t,{start:.2f})'[v]", "-map", "[v]", "-map", "0:a",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-maxrate", "12M", "-bufsize", "24M", "-tune", "film", "-profile:v", "high", "-pix_fmt", "yuv420p", "-c:a", "copy",
         "-movflags", "+faststart", "final_card.mp4"], cwd=tmp)
    (Path(tmp) / "final_card.mp4").replace(Path(tmp) / "final.mp4")


# ---------------------------------------------------------------- helpers
LANG_LOC_TAGS = {   # language + region hashtags (India channel); USA settings override with US tags
    "kannada": ["#kannada", "#karnataka", "#bengaluru", "#mysuru", "#kannadastories"],
    "hindi": ["#hindi", "#hindikahani", "#india", "#bachonkikahani"],
    "tamil": ["#tamil", "#tamilnadu", "#chennai", "#tamilstories"],
    "telugu": ["#telugu", "#hyderabad", "#andhrapradesh", "#telugustories"],
    "english": ["#india", "#englishstories", "#kidsstories"],
}
KIND_TAGS = {
    "fun": ["#funny", "#comedy", "#cartoon", "#lol"],
    "moral": ["#moralstories", "#kidsstories", "#lifelessons"],
    "learn": ["#didyouknow", "#learning", "#facts"],
    "explain": ["#didyouknow", "#science", "#explained"],
    "motivation": ["#motivation", "#inspiration", "#neverGiveUp"],
    "travel": ["#travel", "#hiddenplaces", "#wanderlust", "#travelreels"],
    "skit": ["#comedy", "#funny", "#cartoon", "#skit"],
    "emotion": ["#emotional", "#heartwarming", "#touching", "#feelgood"],
    "family": ["#family", "#familyvalues", "#familylove", "#parenting"],
    "enjoy": ["#fun", "#happy", "#goodvibes", "#enjoy"],
    "nostalgia": ["#90skids", "#childhoodmemories", "#nostalgia", "#schooldays"],
    "mystery": ["#mystery", "#curiosity", "#storytime"],
}


REACH_TAGS = {   # BIG hashtags first (millions of posts) per topic, then a smaller local one.
    # Instagram uses only the first 5 tags of a caption: 2 big topic tags + 1 big region tag + 1 niche + 1 more.
    "india": {"_region": ["#kannada", "#karnataka", "#kannadareels", "#bengaluru", "#mysuru", "#namma_karnataka"],
              "quiz": ["#quiz", "#generalknowledge", "#kannadaquiz"], "kids": ["#kidslearning", "#education", "#kannadakids"],
              "learning": ["#motivation", "#education", "#kannadaquotes"], "leadership": ["#leadership", "#success", "#kannadaquotes"],
              "career": ["#motivation", "#success", "#careertips"], "business": ["#business", "#entrepreneur", "#kannadaquotes"],
              "opportunit": ["#motivation", "#success", "#kannadamotivation"], "kindness": ["#kindness", "#humanity", "#kannadaquotes"],
              "love": ["#love", "#lovequotes", "#kannadalovequotes"], "funny": ["#funny", "#comedy", "#kannadacomedy"],
              "friend": ["#friendship", "#friends", "#kannadaquotes"], "family": ["#family", "#love", "#amma"],
              "motivation": ["#motivation", "#inspiration", "#kannadamotivation"], "emotional": ["#quotes", "#feelings", "#kannadaquotes"],
              "childhood": ["#childhood", "#nostalgia", "#90skids"], "nostalgia": ["#nostalgia", "#childhood", "#90skids"],
              "story": ["#animation", "#story", "#kannadastory"], "life": ["#quotes", "#life", "#kannadaquotes"],
              "hope": ["#quotes", "#positivevibes", "#kannadaquotes"], "self": ["#quotes", "#selflove", "#selfrespect"],
              "documentary": ["#history", "#india", "#karnatakahistory"]},
    "usa": {"_region": ["#usa", "#reels", "#america"],
            "quiz": ["#quiz", "#trivia", "#generalknowledge"], "kids": ["#kidslearning", "#education", "#funfacts"],
            "learning": ["#motivation", "#selfimprovement", "#growthmindset"], "leadership": ["#leadership", "#success", "#mindset"],
            "career": ["#motivation", "#success", "#careeradvice"], "business": ["#business", "#entrepreneur", "#smallbusiness"],
            "opportunit": ["#motivation", "#success", "#opportunity"], "kindness": ["#kindness", "#bekind", "#humanity"],
            "love": ["#love", "#lovequotes", "#relationshipgoals"], "funny": ["#funny", "#comedy", "#relatable"],
            "friend": ["#friendship", "#friends", "#bestfriends"], "family": ["#family", "#love", "#parenting"],
            "motivation": ["#motivation", "#inspiration", "#motivationalquotes"], "emotional": ["#quotes", "#feelings", "#deepquotes"],
            "childhood": ["#childhood", "#nostalgia", "#90skids"], "nostalgia": ["#nostalgia", "#childhood", "#90skids"],
            "story": ["#animation", "#story", "#storytime"], "life": ["#quotes", "#life", "#lifequotes"],
            "hope": ["#quotes", "#positivevibes", "#hope"], "self": ["#quotes", "#selflove", "#mindset"],
            "documentary": ["#history", "#documentary", "#americanhistory"]},
}


def write_post_kit(out_dir, name, script, cfg, lang_key):
    """Full caption with all hashtags + a comment question, saved next to the video (for Instagram /
    Facebook / pinned comment). Zapier uses the file name as the YouTube title."""
    kind = content_kind(cfg.get("_theme_now") or "")[0]
    loc = cfg.get("location_hashtags", {}).get(lang_key, []) or LANG_LOC_TAGS.get(lang_key, [])
    usa = "USA" in str(cfg.get("_ch") or "")
    brand = cfg.get("brand_hashtag") or ("#AethrionFrontier" if usa else "#AethrionInfinity")
    banned = {"#viral", "#trending", "#fyp", "#explorepage", "#foryou", "#foryoupage", "#viralvideo", "#trendingreels"}
    norm = lambda t: "#" + re.sub(r"[^\w]", "", str(t).lstrip("#"))
    # REACH: big community tags (millions of posts) for this topic + region, then the niche tags Gemini picked.
    # Instagram allows only 5 hashtags per post (since Dec 2025) - meta_post keeps the first 5, so the best go first.
    mood = str(script.get("mood") or kind or "")
    big = REACH_TAGS["usa" if usa else "india"]
    topic_big = next((v for k, v in big.items() if k != "_region" and k in mood.lower()), big.get("life", []))
    niche = [norm(t) for t in (script.get("hashtags") or []) if norm(t).lower() not in banned]
    # first 5 (all Instagram shows): 2 BIG topic tags, 1 BIG region tag, 1 niche tag, 1 local tag
    order = topic_big[:2] + big["_region"][:1] + niche[:1] + topic_big[2:3] + [brand] + \
        ["#shorts"] + niche[1:4] + big["_region"][1:3] + KIND_TAGS.get(kind, [])[:1] + loc[:1]
    tags = []
    for t in order:
        t = norm(t)
        if len(t) > 1 and t.lower() not in banned and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
    tags = tags[:14]
    q = script.get("comment_question", "")
    handle = "@aethrion_frontier" if usa else "@aethrion_infinity_888"
    if usa or lang_key == "english":
        cta = (f"💬 {q}\n" if q else "") + "🔁 Share this with someone who needs it today.\n" + \
              f"➕ Follow {handle} for a new one every day.\n"
    else:
        cta = (f"💬 {q}\n" if q else "") + "🔁 ಇದನ್ನ ನಿಮ್ಮ ಪ್ರೀತಿಯವರಿಗೆ ಶೇರ್ ಮಾಡಿ.\n" + \
              f"➕ ದಿನಾ ಹೊಸ ಕನ್ನಡ ವಿಡಿಯೋಗಾಗಿ {handle} ಫಾಲೋ ಮಾಡಿ.\n"
    cap = (f"{script.get('title', '')}\n\n{script.get('description', '')}\n\n" + cta + "\n" + " ".join(tags))
    try:
        kit = (PROFILE_DIR if PROFILE_DIR else Path(out_dir).parent) / "post_captions"
        kit.mkdir(exist_ok=True)
        (kit / f"{name}.txt").write_text(cap, encoding="utf-8")
    except Exception:
        pass
    try:
        tracker_row(cfg, {"Edition": "USA" if "USA" in str(cfg.get("_ch") or PROFILE_DIR.name) else "India",
                          "Type": "Gemini story" if script.get("_full_script") is not None else "Automatic",
                          "Category": kind, "Show": cfg.get("_flow_show_now", ""), "Language": lang_key,
                          "Title": script.get("title", ""), "File": f"{name}.mp4",
                          "Status": "Ready to publish (posted by Zapier / Meta)"})
    except Exception as e:
        log(f"   (tracker skipped: {str(e)[:80]})")
    try:
        archive_script(cfg, name, cap, script)
    except Exception as e:
        log(f"   (archive script skipped: {str(e)[:80]})")
    return cap


# ---------------------------------------------------------------- ARCHIVE: one folder per video (script + video)
def posting_dirs(cfg):
    if os.environ.get("AETHRION_POSTING"):
        return [Path(os.environ["AETHRION_POSTING"])]
    return [Path(f).expanduser() for f in (cfg.get("_real_outputs") or cfg.get("output_folders")
                                           or [cfg.get("output_folder")]) if f]


TRACKER_COLS = ["Date", "Edition", "Type", "Category", "Show", "Language", "Title", "File", "Status",
                "Views", "Watch time (h)", "Avg % viewed", "Likes", "Comments", "Shares", "Followers gained", "Notes"]


def tracker_row(cfg, row):
    """Adds one line to 'Content tracker.csv' in the archive folder (opens in Google Sheets)."""
    import csv, io
    root = archive_root(cfg)
    if not root:
        return
    f = root / "Content tracker.csv"
    row = {"Date": (datetime.utcnow() + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d"), **row}
    old = f.read_text(encoding="utf-8-sig") if f.exists() else ""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=TRACKER_COLS, extrasaction="ignore")
    if not old.strip():
        w.writeheader()
    w.writerow(row)
    f.write_text((old if old.endswith("\n") or not old else old + "\n") + buf.getvalue(), encoding="utf-8")


def google_trends(geo, n=12):
    """Today's real trending searches (free Google Trends RSS). Empty string if unavailable."""
    try:
        req = urllib.request.Request(f"https://trends.google.com/trending/rss?geo={geo}",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            xml = r.read().decode("utf-8", "ignore")
        items = re.findall(r"<item>\s*<title>(.*?)</title>", xml, re.S)
        return ", ".join(html.unescape(t.strip()) for t in items[:n])
    except Exception as e:
        log(f"   (Google Trends not reachable: {str(e)[:60]})")
        return ""


DEFAULT_WEEK_PLAN = {   # weekday (Mon=0) of the day the video is due -> edition, show, category idea
    "0": ["india", "Stories That Touch the Heart", "EMOTION: a heart-touching family story (parents' sacrifice, kindness, gratitude) with a meaningful message"],
    "1": ["usa", "Laugh Every Day", "FUN: an everyday family / friends / animal comedy with a funny misunderstanding and an unexpected twist"],
    "2": ["india", "Karnataka Hidden Wonders", "TRAVEL: a cute character explores one REAL Karnataka place (Coorg, Hampi, Jog Falls, Gokarna, Chikkamagaluru, Mysuru, Badami, Udupi...) with 2-3 true, well-known facts"],
    "3": ["india", "Nagu Nagu Mane", "FUN: a Kannada family comedy at home in Mysuru - natural spoken Kannada jokes, a funny misunderstanding and a sweet twist"],
    "4": ["india", "One Minute of Wisdom", "MORAL: a short story that explains one famous Bhagavad Gita verse (with chapter:verse) or a Panchatantra-style lesson"],
    "5": ["usa", "Did You Know?", "LEARN: a fun story that teaches one TRUE science / space / animal / human-body fact"],
    "6": ["india", "Life Lessons", "MOTIVATION: a character overcomes failure with discipline and patience - a practical lesson viewers can use"],
}


def archive_root(cfg):
    if os.environ.get("AETHRION_ARCHIVE"):
        p = Path(os.environ["AETHRION_ARCHIVE"])
    elif cfg.get("archive_folder"):
        p = Path(cfg["archive_folder"]).expanduser()
    else:
        pd = [d for d in posting_dirs(cfg) if d.is_dir()]
        if not pd:
            return None
        p = pd[0].parent / "Aethrion_Archive"
    try:
        p.mkdir(parents=True, exist_ok=True)
        return p
    except Exception:
        return None


GEMINI_SUB, AUTO_SUB = "Gemini videos (made by you)", "Automatic videos (made by the cloud)"


def archive_channel_dir(cfg, kind=None):
    root = archive_root(cfg)
    if not root:
        return None
    sub = "USA" if "USA" in str(cfg.get("_ch") or PROFILE_DIR.name) else "India"
    d = root / sub
    d.mkdir(exist_ok=True)
    if kind:
        d = d / kind
        d.mkdir(exist_ok=True)
    return d


def archive_script(cfg, name, cap, script):
    """Saves the full script next to where the video will be archived: Archive/<India|USA>/<date - title>/script.txt"""
    d = archive_channel_dir(cfg, GEMINI_SUB if script.get("_full_script") is not None else AUTO_SUB)
    if not d:
        return
    item = d / f"{datetime.now():%Y-%m-%d} - {name}"[:150]
    item.mkdir(exist_ok=True)
    parts = [cap, "", "=" * 60, "SPOKEN LINES:"]
    for l in script.get("lines", []) or []:
        parts.append(f"- {l.get('speaker', 'Narrator')}: {l.get('text', '')}" if isinstance(l, dict) else f"- {l}")
    if script.get("narration") and not script.get("lines"):
        parts.append(script["narration"])
    for k, sc in enumerate(script.get("scenes", []) or [], 1):
        if isinstance(sc, dict):
            parts.append(f"\nSCENE {k}: {sc.get('image_prompt') or sc.get('veo_prompt') or sc.get('stock_query', '')}")
    if script.get("_full_script"):
        parts += ["", "=" * 60, "FLOW SCRIPT:", script["_full_script"]]
    (item / "script.txt").write_text("\n".join(parts), encoding="utf-8")


def archive_sweep(cfg):
    """Moves posted videos (older than 2 days) from the Zapier folder into their archive folder, and cleans up
    the archive: items older than archive_keep_days (default 180) or - when Drive is nearly full - the oldest
    items go to the Google Drive trash (recoverable there for 30 days)."""
    region = archive_channel_dir(cfg)
    if not region:
        return
    d = archive_channel_dir(cfg, AUTO_SUB)
    for p in list(region.iterdir()):                 # older items (before the split) -> automatic videos
        if p.is_dir() and p.name not in (GEMINI_SUB, AUTO_SUB):
            try:
                shutil.move(str(p), str(d / p.name))
            except Exception:
                pass
    now = time.time()
    min_age = float(cfg.get("archive_after_days", 2)) * 86400
    items = {}
    for folder in (region, region / GEMINI_SUB, d):
        if folder.is_dir():
            items.update({p.name: p for p in folder.iterdir() if p.is_dir() and p.name not in (GEMINI_SUB, AUTO_SUB)})
    moved = 0
    for pdir in posting_dirs(cfg):
        if not pdir.is_dir():
            continue
        for v in list(pdir.glob("*.mp4")):
            try:
                if now - v.stat().st_mtime < min_age:
                    continue
                stem = re.sub(r" \(\d+\)$", "", v.stem)
                match = next((p for n, p in items.items() if n.endswith(stem[:140]) or stem[:60] in n), None)
                if not match:
                    match = d / f"{datetime.fromtimestamp(v.stat().st_mtime):%Y-%m-%d} - {stem}"[:150]
                    match.mkdir(exist_ok=True)
                    items[match.name] = match
                shutil.move(str(v), str(match / "video.mp4" if not (match / "video.mp4").exists() else match / v.name))
                moved += 1
            except Exception as e:
                log(f"   archive: could not move {v.name[:40]}: {str(e)[:60]}")
    if moved:
        log(f"   archive: {moved} posted video(s) moved into {d.parent.name}/{d.name}")
    # clean-up (oldest first)
    keep_days = float(cfg.get("archive_keep_days", 180))
    olds = sorted([p for f in (region, region / GEMINI_SUB, d) if f.is_dir() for p in f.iterdir()
                   if p.is_dir() and p.name not in (GEMINI_SUB, AUTO_SUB)], key=lambda p: p.name)
    removed = 0
    for p in olds:
        m = re.match(r"(\d{4}-\d\d-\d\d)", p.name)
        if m and (datetime.now() - datetime.fromisoformat(m.group(1))).days > keep_days:
            shutil.rmtree(p, ignore_errors=True)
            removed += 1
    try:
        used, total = float(os.environ.get("AETHRION_DRIVE_USED", 0)), float(os.environ.get("AETHRION_DRIVE_TOTAL", 0))
    except Exception:
        used = total = 0
    if total and used / total > float(cfg.get("archive_full_pct", 0.9)):
        need = used - total * 0.8
        for p in olds:
            if not p.exists():
                continue
            if need <= 0:
                break
            size = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            shutil.rmtree(p, ignore_errors=True)
            need -= size
            removed += 1
        notify("Aethrion: Google Drive almost full", "Oldest archived videos were moved to the Drive trash to make space.")
    # Storage: the raw Gemini clips of POSTED stories are big and not needed once the video is out.
    # After "used_clips_keep_days" (default 14) the clip files go to the Drive trash; the script, title and
    # narration text files are kept. (Unfinished stories in AethrionVeoClips are never touched.)
    try:
        ar = archive_root(cfg)
        used_dir = (ar / "Gemini clips & scripts (used)") if ar else None
        days = float(cfg.get("used_clips_keep_days", 14))
        freed = 0
        if used_dir and used_dir.is_dir():
            for f in used_dir.rglob("*"):
                if f.is_file() and f.suffix.lower() in VIDEO_EXT and (now - f.stat().st_mtime) > days * 86400:
                    freed += f.stat().st_size
                    f.unlink()
        if freed:
            log(f"   storage: {freed / 1e6:.0f} MB of old Gemini clips (stories already posted) moved to the Drive trash")
    except Exception as e:
        log(f"   storage clean-up skipped: {str(e)[:80]}")
    if removed:
        log(f"   archive: {removed} old item(s) moved to the Drive trash")


def safe_filename(title):
    name = re.sub(r'[\\/:*?"<>|\n\r\t]', " ", title).strip()
    name = re.sub(r"\s+", " ", name)[:110].strip(" .")
    return name or f"AETHRION INFINITY {datetime.now():%Y-%m-%d}"


def is_due(cfg, state):
    last = state.get("last_success")
    if not last:
        return True
    every = float(cfg.get("every_days", 2))
    # small tolerance so a daily check at the same time still fires
    return datetime.now() - datetime.fromisoformat(last) >= timedelta(days=every) - timedelta(hours=3)


# ---------------------------------------------------------------- main
def make_video(cfg, state, lang_key):
    lang = LANGS[lang_key]
    out_dirs = []
    for f in (cfg.get("output_folders") or [cfg.get("output_folder")]):
        if not f:
            continue
        d = Path(f).expanduser()
        if not d.is_absolute():
            d = (PROFILE_DIR / d).resolve()
        if not d.is_dir() and d.parent.is_dir():
            d.mkdir()  # e.g. a new folder inside My Drive - Google Drive syncs it
            log(f"Created folder {d}")
        if d.is_dir():
            out_dirs.append(d)
        else:
            log(f"Output folder not found, skipped: {d}")
    if not out_dirs:
        sys.exit("No output folder found. Check output_folder(s) in your config (README step 3).")
    past = state.get("topics", [])

    with tempfile.TemporaryDirectory(prefix="aethrion_") as tmp:
        tmp = Path(tmp)
        voice = tmp / "voice.mp3"
        lo, hi = float(cfg.get("min_seconds", MIN_SEC)), float(cfg.get("max_seconds", MAX_SEC))
        hint = f"{int(lo)}-{int(hi - 5)} seconds when spoken"
        planned = load_json(PROFILE_DIR / "next_episode.json", None)
        if planned and planned.get("language") == lang_key and planned.get("script"):
            log("Using the episode planned yesterday (matches your Veo prompts)")
        else:
            planned = None
        script, speech, timeline = None, 0.0, None
        for attempt in range(3):
            if attempt == 0 and planned:
                script = planned["script"]
            else:
                log(f"Writing script in {lang['label']} (try {attempt + 1})")
                script = write_script(cfg, lang, past, hint)
            if not script.get("narration") and script.get("lines"):
                script["narration"] = " ".join(l.get("text", "") for l in script["lines"] if l.get("text"))
            if cfg.get("style") == "moral":
                script = polish_language(cfg, script, lang_key, lang)
            outro = OUTRO.get(lang_key, "") if cfg.get("outro", True) else ""
            if outro and cfg.get("_theme_next") and cfg.get("style") == "moral" and cfg.get("teaser", True):
                nxt = content_kind(cfg["_theme_next"])[1]
                teaser = script.get("_teaser") or teaser_line(cfg, nxt, lang_key, lang)
                if teaser:
                    script["_teaser"] = teaser
                    outro = f"{teaser} {outro}"
            if cfg.get("style") == "series" and outro:
                ser_part, ser_total = int(script.get("part", 1) or 1), int(cfg.get("series_parts", 3))
                if ser_part < ser_total:
                    outro = SERIES_NEXT.get(lang_key, SERIES_NEXT["english"]).format(n=ser_part + 1) + " " + outro
            if cfg.get("style") in ("story", "series", "moral") and script.get("lines"):
                if outro:
                    script["lines"] = [l for l in script["lines"]
                                       if not re.search(r"subscribe|ಸಬ್|सब्सक्राइब|சப்ஸ்|సబ్",
                                                        str(l.get("text", "")), re.I)]
                if cfg.get("style") == "moral":
                    kind = content_kind(cfg.get("_theme_now") or cfg.get("theme"))[0]
                    end = takeaway_line(kind, lang_key, script.get("takeaway") or script.get("moral"))
                    script["lines"] = [l for l in script["lines"] if not l.get("_moral")]
                    if end:
                        spk = "Narrator"
                        if kind == "fun":   # punchline is said by the last character who spoke
                            spk = next((l.get("speaker") for l in reversed(script["lines"])
                                        if l.get("speaker") and l.get("speaker") != "Narrator"), "Narrator")
                        script["lines"].append({"speaker": spk, "_moral": True, "text": end})
                if outro:
                    script["lines"].append({"speaker": "Narrator", "text": outro})
                timeline = make_dialogue(script, lang_key, voice, tmp)
            else:
                timeline = None
                if outro:
                    script["narration"] = script["narration"].rstrip() + " " + outro
                make_voice(script["narration"], cfg.get("voices", {}).get(lang_key, lang["voice"]), voice)
            speech = media_duration(voice)
            log(f"Topic: {script.get('topic_en')} | voice {speech:.1f}s")
            # Too long? Drop a few middle lines and re-voice (fast) instead of asking Gemini again.
            trims = 0
            keep_end = 3 if cfg.get("style") == "moral" else 1   # moral: keep ending + moral + outro
            max_trims = 1 if cfg.get("style") == "moral" else 4  # never cut a moral story to pieces
            while (speech > hi * 1.18 and timeline is not None and trims < max_trims
                   and len(script.get("lines", [])) > 5 + keep_end):
                body = script["lines"][1:-keep_end]          # keep the hook (first) and the ending
                longest = max(range(len(body) - 1), key=lambda k: len(str(body[k].get("text", ""))))
                del script["lines"][1 + longest]
                script["lines"] = [l for l in script["lines"]]
                script["narration"] = " ".join(l.get("text", "") for l in script["lines"] if l.get("text"))
                timeline = make_dialogue(script, lang_key, voice, tmp)
                speech = media_duration(voice)
                trims += 1
                log(f"   shortened the story -> voice {speech:.1f}s")
            if lo - 4 <= speech <= hi * 1.18:
                break
            hint = (f"SHORTER: max {int(hi - 8)} seconds spoken" if speech > hi * 1.18
                    else f"LONGER: at least {int(lo)} seconds spoken")

        # Fit the voice into 40-50 s total (speed up slightly if needed).
        tempo = 1.0
        if speech > hi - 1.5:
            tempo = min(1.2, speech / (hi - 1.5))
        speech_fit = speech / tempo
        total = min(hi, max(lo, speech_fit + 1.5))

        scenes = script["scenes"][:int(cfg.get("max_scenes", 10))]
        veo = take_veo_clips(cfg)
        if veo:
            log(f"Using {min(len(veo), len(scenes))} of your own Veo clip(s) first")
        per = total / len(scenes)
        XF = 0.4                      # transition length (s)
        seg = per + XF                # each shot overlaps the next one
        clips, good, used_veo = [], {}, []
        base_seed = int(cfg.get("character_seed", 0)) * 100 or random.randint(1, 10_000_000)
        # ---- Phase A0: code-drawn 2D animation for explainer videos (always sharp, no AI glitches)
        drawn = {}
        kind_now = content_kind(cfg.get("_theme_now") or cfg.get("theme"))[0]
        if cfg.get("own_video_style") == "stock" and (key_list(cfg, "pexels_api_key") or key_list(cfg, "pixabay_api_key")):
            used_ids = set()
            for i, sc in enumerate(scenes):
                q = sc.get("stock_query") or sc.get("keywords") or ""
                c = pexels_clip(cfg, q, tmp / f"stock{i}.mp4", used=used_ids) or \
                    pixabay_clip(cfg, q, tmp / f"stock{i}.mp4", used=used_ids)
                if c:
                    drawn[i] = c
            log(f"   {len(drawn)}/{len(scenes)} scenes with real 4K stock footage (Pexels/Pixabay)")
        if not drawn and cfg.get("style") == "moral" and kind_now in cfg.get("drawn_animation_kinds", ["explain"]):
            drawn = drawn_scenes(cfg, scenes, seg, tmp)

        # ---- Phase A: your own Veo clips + a picture for every other scene
        plan = []        # (index, clip_path, img_path or None, veo_src or None, motion_prompt)
        plan_motion = {}  # scene index -> action description for Gemini video
        for i, sc in enumerate(scenes):
            clip = tmp / f"c{i}.mp4"
            if i in drawn:
                log(f"Scene {i + 1}/{len(scenes)}: " + ("stock footage" if "stock" in drawn[i].name else "drawn 2D animation"))
                plan.append((i, clip, None, None, ""))
                continue
            targets = script.get("_veo_indices") or list(range(len(scenes)))
            if veo and i in targets:
                src = veo.pop(0)
                log(f"Scene {i + 1}/{len(scenes)}: your Veo clip {src.name}")
                plan.append((i, clip, None, src, ""))
                continue
            log(f"Scene {i + 1}/{len(scenes)}: picture")
            img = tmp / f"s{i}.png"
            prev = None
            for j in range(i - 1, -1, -1):
                if good.get(j):
                    prev = tmp / f"s{j}.png"
                    break
            prompt_sc = dict(sc)
            if cfg.get("style") in ("story", "series", "moral") and script.get("characters"):
                looks = "; ".join(f"{c.get('name')}: {c.get('look')}" for c in script["characters"]
                                  if c.get("look") and str(c.get("voice")) != "narrator")
                prompt_sc["image_prompt"] = (f"{sc.get('image_prompt', '')}. Characters: {looks}. "
                                             + cfg.get("visual_style", "3D Pixar-style animation, adorable, funny expressions"))
            if cfg.get("style") == "character" and cfg.get("character_description"):
                prompt_sc["image_prompt"] = (f"{cfg['character_description']}. {sc.get('image_prompt', '')}"
                                             ", 3D Pixar-style animation")
            good[i] = make_image(cfg, prompt_sc, img, base_seed + i, tmp, prev, script.get("topic_en", ""))
            plan_motion[i] = f"{sc.get('motion', '')}. {sc.get('image_prompt', '')}".strip(". ")
            motion = (f"{sc.get('motion', '')}. {prompt_sc['image_prompt']}. "
                      "Gentle, small natural movements, the characters keep exactly the same face, "
                      "body and colours in every frame, steady camera with a slow push-in, "
                      "consistent 3D animated cartoon, high detail").strip(". ")
            plan.append((i, clip, img if good[i] else None, None, motion))

        # ---- Phase B0: best quality - Google Gemini video (needs Cloud Billing / Developer credits)
        gem = {}
        if cfg.get("gemini_video"):
            for (i, clip, img, src, motion) in plan:
                if src is None and img is not None:
                    gp = (f"{plan_motion.get(i, '')}. Lively, continuous, natural character action from start "
                          "to end, expressive faces, the characters stay exactly as in the picture, Pixar-quality "
                          "3D animation, cinematic lighting, smooth camera. No text, no subtitles, no talking.")
                    g = gemini_video(cfg, img, gp, tmp / f"gem{i}.mp4")
                    if g:
                        gem[i] = g
                    elif _GVIDEO["off"] or _GVIDEO["made"] >= int(cfg.get("gemini_video_max_clips", 6)):
                        break
            if gem:
                log(f"   {len(gem)} clips made with Gemini video")

        # ---- Phase B: real moving clips made on THIS Mac (free, no limits)
        local = {}
        jobs = [(i, img, motion) for (i, clip, img, src, motion) in plan if img is not None and i not in gem]
        want = int(cfg.get("local_video_shots", 6))
        if want < len(jobs):   # spread the AI shots: opening, middle beats and the ending
            pick = sorted({round(k * (len(jobs) - 1) / max(want - 1, 1)) for k in range(want)})
            jobs = [jobs[k] for k in pick]
        if cfg.get("local_video_ai") and jobs:
            local = local_ai_videos(cfg, jobs, tmp)
            if not local:
                WARNINGS.append("Mac AI video made no clips today - used animated pictures instead.")

        # ---- Phase C: build each shot (Veo clip > Mac AI clip > free online AI > animated picture)
        for (i, clip, img, src, motion) in plan:
            try:
                if i in drawn:
                    fit_clip(drawn[i], clip, seg, cfg.get("fill_mode", "crop"))
                elif src is not None:
                    fit_clip(src, clip, seg, cfg.get("fill_mode", "crop"))
                    used_veo.append(src)
                else:
                    still = img if img is not None else tmp / f"s{i}.png"
                    fill = cfg.get("fill_mode", "crop")
                    done = False
                    if gem.get(i):
                        done = use_ai_clip(gem[i], clip, seg, fill, tmp, f"gemini{i}", check=False)
                    if not done and local.get(i):
                        done = use_ai_clip(local[i], clip, seg, fill, tmp, f"mac{i}")
                    if not done and img is not None and not local.get(i):
                        moving = free_ai_video(cfg, still, motion)
                        if moving:
                            done = use_ai_clip(moving, clip, seg, fill, tmp, f"web{i}")
                    if not done:
                        animate(still, clip, seg, i)
            except Exception as e:
                log(f"   shot {i + 1} failed ({str(e)[:80]}), using picture animation")
                if not (tmp / f"s{i}.png").exists() and img is None:
                    make_image(cfg, scenes[i], tmp / f"s{i}.png", base_seed + i, tmp, None,
                               script.get("topic_en", ""))
                animate(tmp / f"s{i}.png" if (tmp / f"s{i}.png").exists() else img, clip, seg, i)
            clips.append(clip)

        join_with_transitions(clips, per, XF, tmp)

        font = cfg.get("fonts", {}).get(lang_key, lang["font"])
        write_ass(tmp / "subs.ass", script["narration"], speech_fit, total, font,
                  cfg.get("brand_text", "AETHRION INFINITY"), timeline, tempo)

        cmd = ["ffmpeg", "-y", "-v", "error", "-i", "video.mp4", "-i", "voice.mp3"]
        music = sorted(MUSIC_DIR.glob("*.mp3")) if MUSIC_DIR.is_dir() else []
        a_voice = f"[1:a]atempo={tempo:.3f},adelay=150|150,apad[v]"
        if music:
            cmd += ["-stream_loop", "-1", "-i", str(random.choice(music))]
            vol = float(cfg.get("music_volume", 0.12))
            afilter = (f"{a_voice};[2:a]volume={vol},afade=t=out:st={total - 1.5:.2f}:d=1.5[m];"
                       f"[v][m]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            afilter = a_voice.replace("[v]", "[a]")
        tail = ["-map", "[vid]", "-map", "[a]", "-t", f"{total:.2f}",
                "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-maxrate", "12M", "-bufsize", "24M", "-tune", "film",
                "-profile:v", "high", "-pix_fmt", "yuv420p",
                "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "final.mp4"]
        dt = drawtext_filter(tmp, script["narration"], speech_fit, total, font,
                             cfg.get("brand_text", "AETHRION INFINITY"), timeline, tempo)
        # Different ffmpeg builds support different subtitle filters - try them in order.
        if not cfg.get("text_on_video", False):
            options = [("no text on video (as set in config)", "null")]
        else:
            options = ([("word-by-word captions", "KARAOKE")] if cfg.get("caption_style", "karaoke") == "karaoke"
                       and timeline else [])
            options += [("subtitles (ass, complex shaping)", "ass=subs.ass:shaping=complex"),
                       ("subtitles (ass)", "ass=subs.ass"),
                       ("subtitles (subtitles filter)", "subtitles=subs.ass"),
                       ("subtitles (Python captions)", "PILLOW"),
                       ("subtitles (drawtext)", dt if lang_key == "english" else "SKIP"),
                       ("NO subtitles", "null")]
        log("Rendering final video")
        n_inputs = 3 if music else 2
        for label, vf in options:
            if vf == "SKIP":
                continue
            try:
                extra = []
                if vf == "KARAOKE":
                    kara = karaoke_captions(tmp, timeline, tempo, lang_key, total)
                    extra = ["-i", str(kara)]
                    graph = f"[0:v][{n_inputs}:v]overlay=0:0:format=auto[vid];{afilter}"
                elif vf == "PILLOW":
                    caps, brand_png = pillow_captions(tmp, script["narration"], speech_fit, total, lang_key,
                                                      cfg.get("brand_text", "AETHRION INFINITY"),
                                                      timeline, tempo)
                    extra = ["-i", str(brand_png)]
                    chain = f"[0:v][{n_inputs}:v]overlay=(W-w)/2:95[b0]"
                    last = "b0"
                    for k, (png, a, b) in enumerate(caps):
                        extra += ["-i", str(png)]
                        chain += (f";[{last}][{n_inputs + 1 + k}:v]overlay=(W-w)/2:H-h-430:"
                                  f"enable='between(t,{a:.2f},{b:.2f})'[c{k}]")
                        last = f"c{k}"
                    graph = chain + f";[{last}]null[vid];{afilter}"
                else:
                    graph = f"[0:v]{vf}[vid];{afilter}"
                run(cmd + extra + ["-filter_complex", graph] + tail, cwd=tmp)
                log(f"   rendered with {label}")
                break
            except Exception as e:
                if vf == "null":
                    raise
                log(f"   {label} not available ({str(e).splitlines()[-1][:80]})")

        if cfg.get("end_card"):
            try:
                add_end_card(tmp, cfg["end_card"], total)
                log("   added end card (name / phone)")
            except Exception as e:
                log(f"   end card skipped: {str(e)[:100]}")

        title = script["title"]
        if cfg.get("hashtags_in_title", True):
            tags = []
            kind_tags = KIND_TAGS.get(content_kind(cfg.get("_theme_now") or "")[0], [])
            loc_tags = cfg.get("location_hashtags", {}).get(lang_key, []) or LANG_LOC_TAGS.get(lang_key, [])
            for t in (cfg.get("always_hashtags", ["#shorts"]) + loc_tags[:1] + kind_tags[:1]
                      + (script.get("hashtags") or [])):
                t = "#" + re.sub(r"[\s#.,!?;:'\"()\[\]{}/\\|*&@%^+=<>~`-]", "", str(t).lstrip("#"))
                if len(t) > 1 and t.lower() not in [x.lower() for x in tags] and t.lower() not in title.lower():
                    tags.append(t)
            while tags and len(title) + 1 + len(" ".join(tags)) > 95:
                tags.pop()
            title = f"{title} {' '.join(tags)}".strip()
        name = safe_filename(title)
        for od in out_dirs[:1]:
            write_post_kit(od, name, script, cfg, lang_key)
        finals = []
        for out_dir in out_dirs:
            final = out_dir / f"{name}.mp4"
            n = 2
            while final.exists():
                final = out_dir / f"{name} ({n}).mp4"
                n += 1
            partial = Path(tempfile.gettempdir()) / f"aethrion_partial_{os.getpid()}.mp4"   # outside Drive: Zapier sees only the final file
            shutil.copyfile(tmp / "final.mp4", partial)
            shutil.move(str(partial), str(final))
            finals.append(final)
        final = finals[0]

    for src in used_veo:
        used_dir = src.parent / "used"
        used_dir.mkdir(exist_ok=True)
        shutil.move(str(src), str(used_dir / src.name))
    if planned:
        try:
            (PROFILE_DIR / "next_episode.json").unlink()
        except Exception:
            pass
    if len(finals) > 1:
        log("Also saved to: " + ", ".join(str(f.parent) for f in finals[1:]))

    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    meta = dict(script, language=lang_key, file=str(final), seconds=round(total, 1),
                created=datetime.now().isoformat(timespec="seconds"))
    save_json(HISTORY_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{lang_key}.json", meta)
    if cfg.get("style") == "series":
        n = int(script.get("part", 1) or 1)
        tot = int(cfg.get("series_parts", 3))
        ser = state.get("series") if n > 1 else None
        ser = ser or {"series_title": script.get("series_title") or script["title"],
                      "series_synopsis": script.get("series_synopsis", ""),
                      "characters": script.get("characters", []), "total": tot,
                      "language": lang_key, "summaries": []}
        ser["part"] = n
        ser["summaries"] = (ser.get("summaries", []) + [script.get("part_summary") or script.get("topic_en", "")])[:tot]
        if n >= tot:
            state["series"] = None
            state.setdefault("topics", []).append(f"{ser['series_title']}: {ser['series_synopsis']}"[:200])
        else:
            state["series"] = ser
    else:
        state.setdefault("topics", []).append(script.get("topic_en") or script["title"])
    return final, total


KEY_FIELDS = {"gemini": "gemini_api_key", "groq": "groq_api_key",
              "openrouter": "openrouter_api_key", "huggingface": "huggingface_api_key",
              "pollinations": "pollinations_api_key", "pexels": "pexels_api_key", "pixabay": "pixabay_api_key",
              "openai": "openai_api_key"}


def add_key(cfg, kind):
    import getpass
    field = KEY_FIELDS[kind]
    key = getpass.getpass(f"Paste your {kind} API key (it stays hidden) and press Enter: ").strip()
    if len(key) < 10:
        sys.exit("That does not look like an API key. Nothing saved.")
    keys = key_list(cfg, field)
    if key in keys:
        print("This key is already saved.")
        return
    keys.append(key)
    cfg[field + "s"] = keys
    cfg.pop(field, None)
    save_json(KEYS_FILE, cfg)
    print(f"Saved. You now have {len(keys)} {kind} key(s).")


def list_keys(cfg):
    for kind, field in KEY_FIELDS.items():
        keys = key_list(cfg, field)
        shown = ", ".join(f"...{k[-4:]}" for k in keys) or "none"
        print(f"{kind:12s}: {len(keys)} key(s)  {shown}")


def load_config(path):
    cfg = load_json(path, None)
    if cfg is None:
        sys.exit(f"{path} missing or broken.")
    sources = [KEYS_FILE]
    if cfg.get("keys_from"):
        src = Path(cfg["keys_from"]).expanduser()
        sources.append(src if src.is_absolute() else (path.parent / src))
    for src in sources:  # merge API keys from the shared keys file
        other = load_json(src, {})
        for field in KEY_FIELDS.values():
            mine = key_list(cfg, field)
            cfg[field + "s"] = mine + [k for k in key_list(other, field) if k not in mine]
    return cfg


def resolve_settings(name):
    """'india' / 'usa' / 'ads', a channel folder, or a path to a settings .json file."""
    name = CHANNELS.get(str(name).lower(), name)
    p = Path(name).expanduser()
    for cand in ([p] if p.is_absolute() else [Path.cwd() / p, ROOT / p, HERE / p]):
        if cand.is_dir() and (cand / "settings.json").exists():
            return cand / "settings.json"
        if cand.is_file():
            return cand
    sys.exit(f"Can't find channel settings for '{name}'. Use: india, usa or ads.")


def doctor():
    """Health check of every part. Prints PASS / FAIL with a plain-English fix, and sends the summary
    to your phone."""
    res = []

    def check(name, ok, fix=""):
        res.append((name, bool(ok), fix))
        print(("  PASS  " if ok else "  FAIL  ") + name + ("" if ok else f"\n          -> {fix}"), flush=True)

    print("\nAETHRION HEALTH CHECK\n=====================")
    check("ffmpeg installed", shutil.which("ffmpeg"), "run setup_mac.sh")
    try:
        import edge_tts  # noqa: F401
        check("Indian-language voices (edge-tts)", True)
    except Exception:
        check("Indian-language voices (edge-tts)", False, "python3 -m pip install --user edge-tts")
    try:
        import certifi  # noqa: F401
        check("internet security certificates", True)
    except Exception:
        check("internet security certificates", False, "python3 -m pip install --user certifi")
    keys = load_json(KEYS_FILE, {})
    nk = len(key_list(keys, "gemini_api_key"))
    check(f"Gemini API keys saved ({nk})", nk > 0, "python3 generate.py --add-key gemini")
    gem_ok = False
    if nk:
        try:
            k = key_list(keys, "gemini_api_key")[0]
            http_json(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=5&key={k}", timeout=30)
            gem_ok = True
        except Exception as e:
            print(f"          ({str(e)[:120]})")
    check("Gemini answers (internet + key work)", gem_ok, "check Wi-Fi; make a new key at aistudio.google.com/apikey")
    py = local_ai_python()
    check("Mac AI environment", py, "run setup_mac.sh")
    check("Mac AI video model downloaded", (HERE / "localai" / ".model_ready").exists(), "run setup_mac.sh on good Wi-Fi")
    check("Kokoro natural English voice", (HERE / "localai" / "kokoro" / "kokoro-v1.0.onnx").exists(),
          "run setup_mac.sh (optional - Microsoft voice is used otherwise)")
    pw = False
    if py:
        r = subprocess.run([py, "-c", "from playwright.sync_api import sync_playwright as s\n"
                                       "with s() as p: b=p.chromium.launch(); b.close(); print('ok')"],
                           capture_output=True, text=True, timeout=120)
        pw = "ok" in r.stdout
    check("Drawn-animation recorder (Chromium)", pw, "run setup_mac.sh")
    for prof in ("India_AethrionInfinity888", "USA_AethrionFrontier"):
        cfg = load_json(HERE.parent / prof / "settings.json", {})
        for d in cfg.get("output_folders", []):
            pth = Path(d).expanduser()
            ok = pth.is_dir()
            wr = False
            if ok:
                try:
                    t = pth / ".aethrion_write_test"
                    t.write_text("ok")
                    t.unlink()
                    wr = True
                except Exception:
                    pass
            check(f"{prof}: Google Drive folder {pth.name} found", ok,
                  "open the Google Drive app on the Mac, sign in as rkenterprises2k26@gmail.com, "
                  "and make sure 'My Drive' shows this folder")
            if ok:
                check(f"{prof}: can save videos into {pth.name}", wr,
                      "System Settings > Privacy & Security > Full Disk Access > turn ON for Terminal (and python3)")
        st = load_json(HERE.parent / prof / "state.json", {})
        check(f"{prof}: last video {st.get('last_success', 'never')}", True)
    if shutil.which("launchctl"):
        out = subprocess.run(["launchctl", "list"], capture_output=True, text=True).stdout
        for nm in ("com.aethrion.india", "com.aethrion.usa"):
            check(f"daily timer {nm} active", nm in out, "run setup_mac.sh")
    bad = [n for n, ok, _ in res if not ok]
    print("\nRESULT: " + ("ALL GOOD" if not bad else f"{len(bad)} problem(s) - fixes are shown above"))
    notify("Aethrion health check", "ALL GOOD - videos will be made automatically." if not bad
           else "Problems: " + "; ".join(bad)[:300])


def post_ready(cfg):
    """Release the oldest prepared video into the Google Drive posting folder(s): Zapier then posts it to
    YouTube, Instagram and Facebook of this channel right away."""
    ready = PROFILE_DIR / "ready"
    vids = sorted([v for v in ready.glob("*.mp4")], key=lambda v: v.stat().st_mtime) if ready.is_dir() else []
    if not vids:
        log(f"[{PROFILE_DIR.name}] No prepared video waiting - nothing to post now.")
        return
    v = vids[0]
    outs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    outs = [o for o in outs if o.is_dir()]
    if not outs:
        notify("Aethrion: posting folder missing", f"{PROFILE_DIR.name}: Google Drive folder not found - video kept in 'ready'.")
        sys.exit("Google Drive posting folder not found (is Google Drive running?).")
    for o in outs:
        dst = o / v.name
        n = 2
        while dst.exists():
            dst = o / f"{v.stem} ({n}).mp4"
            n += 1
        shutil.copyfile(v, dst)
    posted = PROFILE_DIR / "posted"
    posted.mkdir(exist_ok=True)
    shutil.move(str(v), str(posted / v.name))
    for old in sorted(posted.glob("*.mp4"), key=lambda x: x.stat().st_mtime)[:-5]:   # keep the last 5 only
        try:
            old.unlink()
        except Exception:
            pass
    log(f"[{PROFILE_DIR.name}] Released for posting: {v.name}")
    notify("Aethrion video released", f"{PROFILE_DIR.name}: {v.stem[:80]} - posting to YouTube, Instagram, Facebook now.")


OUTPUT_SIZES = {"1080p": (1080, 1920), "1440p": (1440, 2560), "4k": (2160, 3840)}


def set_output_resolution(cfg):
    """1440p (2K) uploads get a much higher quality stream on YouTube than 1080p -> sharper Shorts.
    Instagram / Facebook simply scale it to 1080p."""
    global W, H
    W, H = OUTPUT_SIZES.get(str(cfg.get("output_resolution", "1440p")).lower(), (1440, 2560))
    USE_KOKORO[0] = bool(cfg.get("kokoro_voice", True))
    log(f"Output size: {W}x{H}")


def main():
    global CONFIG_FILE, STATE_FILE, HISTORY_DIR, PROFILE_DIR
    ap = argparse.ArgumentParser(description="Make one animated Short for a channel.")
    ap.add_argument("channel", nargs="?", help="india, usa or ads")
    ap.add_argument("--config", help="(old way) path to a settings file")
    ap.add_argument("--force", action="store_true", help="make a video now (ignore the schedule)")
    ap.add_argument("--lang", choices=list(LANGS), help="use this language once")
    ap.add_argument("--add-key", choices=list(KEY_FIELDS), help="save another API key")
    ap.add_argument("--list-keys", action="store_true", help="show how many keys are saved")
    ap.add_argument("--test-local-ai", action="store_true", help="make 1 test clip with the Mac AI")
    ap.add_argument("--test-gemini-video", action="store_true", help="make 1 test clip with Gemini video")
    ap.add_argument("--doctor", action="store_true", help="check every part and print a health report")
    ap.add_argument("--prepare-folders", action="store_true", help="create the Gemini clip folders with scripts now")
    ap.add_argument("--organize-flow", action="store_true", help="tidy up and number the Gemini script folders")
    ap.add_argument("--refresh-flow-scripts", action="store_true", help="rewrite waiting Flow scripts in the one-paste format")
    ap.add_argument("--reset-flow-scripts", action="store_true",
                    help="move ALL waiting (not yet posted) Gemini scripts to '_Old scripts (ignore)' - nothing is deleted")
    ap.add_argument("--flow-script", action="store_true", help="write a new Google Flow script (4 clips) now")
    ap.add_argument("--post-ready", action="store_true", help="release the prepared video of this channel now")
    ap.add_argument("--setup-notifications", action="store_true", help="show your phone notification channel")
    ap.add_argument("--veo", action="store_true", help="show today's Veo prompts, copy prompt 1, open Gemini")
    args = ap.parse_args()

    if args.veo:
        cfg = load_config(resolve_settings(args.channel or "india"))
        folder = veo_folder(cfg)
        f = folder / "VEO_PROMPTS_FOR_NEXT_VIDEO.txt" if folder else None
        if not f or not f.exists():
            sys.exit("No Veo prompts yet - they are written after the next video is made.")
        text = f.read_text(encoding="utf-8")
        prompts = [b.split("\n", 1)[1].strip() for b in text.split("--- Clip ")[1:] if "\n" in b]
        print(text)
        if prompts and shutil.which("pbcopy"):
            subprocess.run(["pbcopy"], input=prompts[0].encode("utf-8"))
            print("\n>>> Prompt 1 is COPIED. In Gemini: click Video, press Cmd+V, send.")
        if shutil.which("open"):
            subprocess.run(["open", "https://gemini.google.com/app"])
            subprocess.run(["open", str(folder)])
        print(f"Drop the downloaded clips into: {folder}")
        print("The next video uses them first (up to 10). No clips? The video is made automatically.")
        return

    if args.setup_notifications:
        topic = ensure_ntfy_topic()
        print("\nPHONE NOTIFICATIONS (free):")
        print("  1. Install the app 'ntfy' (App Store / Play Store).")
        print(f"  2. Tap + / Subscribe to topic and type exactly:  {topic}")
        print("  3. Keep the default server (ntfy.sh) and tap Subscribe.")
        notify("Aethrion test notification", "Notifications are working! You will get a message for every video and every problem.")
        print("\nA test notification was just sent to this Mac and to that topic.")
        return

    if args.doctor:
        doctor()
        return

    if args.organize_flow:
        c = load_config(resolve_settings("india"))
        if os.environ.get("AETHRION_VEO"):
            c["veo_clips_folder"] = os.environ["AETHRION_VEO"]
        organize_flow_folders(veo_folder(c))
        return

    if args.reset_flow_scripts:
        c = load_config(resolve_settings("india"))
        if os.environ.get("AETHRION_VEO"):
            c["veo_clips_folder"] = os.environ["AETHRION_VEO"]
        base = veo_folder(c)
        old = base / OLD_SCRIPTS
        old.mkdir(exist_ok=True)
        moved = 0
        print("Reset is switched OFF: unfinished stories are never moved away. They stay in AethrionVeoClips "
              "until all their clips are uploaded and the video is posted.")
        return
        for d in sorted(x for x in base.iterdir() if is_story_dir(x) and not (x / "POSTED.txt").exists()):
            dst, k = old / d.name, 2
            while dst.exists():
                dst, k = old / f"{d.name} ({k})", k + 1
            shutil.move(str(d), str(dst))
            moved += 1
        print(f"{moved} old script folder(s) moved to {base.name}/{OLD_SCRIPTS} (kept, not deleted)")
        return

    if args.refresh_flow_scripts:
        for prof in ("india", "usa"):
            c = load_config(resolve_settings(prof))
            if os.environ.get("AETHRION_VEO"):
                c["veo_clips_folder"] = os.environ["AETHRION_VEO"]
            n = refresh_flow_scripts(veo_folder(c))
            print(f"{prof}: {n} script(s) updated")
            if os.environ.get("AETHRION_VEO"):
                break
        return

    if args.prepare_folders:
        for prof in ("india", "usa"):
            c = load_config(resolve_settings(prof))
            prepare_veo_folders(c)
            print(f"{prof}: open Google Drive > {Path(c.get('veo_clips_folder', '')).name}")
        return

    if args.test_gemini_video:
        cfg = load_config(resolve_settings("india"))
        out_dir = HERE / "localai"
        out_dir.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aethrion_gtest_") as tmp:
            img = Path(tmp) / "s0.png"
            if not make_image(cfg, {"image_prompt": "a cute 3D Pixar-style baby elephant waving and smiling "
                                    "in a sunny jungle, vertical 9:16"}, img, 7, tmp):
                sys.exit("Could not get a test picture - try again in a few minutes.")
            t0 = time.time()
            out = gemini_video(cfg, img, "The baby elephant happily waves its trunk, flaps its ears and "
                               "takes two small steps forward, smooth natural motion, Pixar-quality 3D animation, "
                               "steady camera with a slow push-in", Path(tmp) / "g.mp4")
            if out:
                shutil.copyfile(out, out_dir / "TEST_GEMINI_CLIP.mp4")
                log(f"GEMINI VIDEO OK in {(time.time() - t0):.0f}s -> open {out_dir / 'TEST_GEMINI_CLIP.mp4'}")
            else:
                log("GEMINI VIDEO NOT WORKING YET: " + str(_GVIDEO["off"] or "unknown")[:300])
                log("Fix: turn on Cloud Billing for the Google Cloud project of your Gemini API key (see README).")
        return

    if args.test_local_ai:
        cfg = load_config(resolve_settings("india"))
        set_output_resolution(cfg)
        out_dir = HERE / "localai"
        out_dir.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aethrion_test_") as tmp:
            img = Path(tmp) / "s0.png"
            ok = make_image(cfg, {"image_prompt": "a cute 3D Pixar-style baby elephant waving and smiling "
                                  "in a sunny jungle, vertical 9:16"}, img, 7, tmp)
            if not ok:
                sys.exit("Could not get a test picture (Pollinations busy) - try again in a few minutes.")
            cfg["local_video_frames"] = 81
            t0 = time.time()
            res = local_ai_videos(cfg, [(0, img, "the baby elephant gently waves its trunk and smiles, "
                                         "small natural movements, the elephant keeps the same face and "
                                         "body, steady camera, consistent 3D cartoon")], tmp)
            if res.get(0):
                shutil.copyfile(res[0], out_dir / "TEST_CLIP.mp4")
                ok_s = clip_quality(res[0])
                log(f"TEST OK in {(time.time() - t0) / 60:.1f} min -> open {out_dir / 'TEST_CLIP.mp4'}")
                log(f"Quality check: clean for {ok_s:.1f}s of {media_duration(res[0]):.1f}s "
                    "(glitchy parts are cut off automatically in real videos)")
            else:
                log("TEST FAILED - send a screenshot of the lines above.")
        return

    if args.add_key:
        add_key(load_json(KEYS_FILE, {}), args.add_key)
        return
    if args.list_keys and not (args.channel or args.config):
        list_keys(load_json(KEYS_FILE, {}))
        return
    if not (args.channel or args.config):
        sys.exit("Tell me which channel: python3 generate.py india   (or usa / ads)")

    CONFIG_FILE = resolve_settings(args.config or args.channel)
    PROFILE_DIR = CONFIG_FILE.parent
    STATE_FILE = PROFILE_DIR / "state.json"
    HISTORY_DIR = PROFILE_DIR / "history"
    (PROFILE_DIR / "logs").mkdir(exist_ok=True)
    label = PROFILE_DIR.name
    cfg = load_config(CONFIG_FILE)
    cfg["_ch"] = label
    set_output_resolution(cfg)
    if args.post_ready:
        post_ready(cfg)
        return
    if args.flow_script:
        if os.environ.get("AETHRION_VEO"):
            cfg["veo_clips_folder"] = os.environ["AETHRION_VEO"]
        st = load_json(STATE_FILE, {})
        lk = args.lang or [l for l in cfg.get("languages", ["english"]) if l in LANGS][0]
        if cfg.get("language_rotation") == "weekly" and st.get("lang_week_anchor") and not args.lang:
            order = [l for l in cfg.get("languages", list(LANGS)) if l in LANGS]
            anchor = datetime.fromisoformat(st["lang_week_anchor"]).date()
            lk = order[((datetime.now().date() - anchor).days // 7) % len(order)]
        d = make_flow_script(cfg, st, lk, force=True)
        save_json(STATE_FILE, st)
        print(f"Open Google Drive > {d.parent.name} > {d.name}" if d else "Could not write the script (Gemini key?)")
        return
    if os.environ.get("AETHRION_CLOUD"):     # running on the free GitHub cloud server (Mac not needed)
        cfg["output_folders"] = [os.environ["AETHRION_OUT"]]
        if os.environ.get("AETHRION_VEO"):
            cfg["veo_clips_folder"] = os.environ["AETHRION_VEO"]
        cfg.pop("post_time", None)          # the cloud job itself starts at prime time
        cfg["local_video_ai"] = False        # no Apple-chip AI in the cloud
        cfg["sharpen_flow_clips"] = False
    if cfg.get("post_time"):                 # make now, release later at the region's prime time
        cfg["_real_outputs"] = cfg.get("output_folders") or [cfg.get("output_folder")]
        cfg["output_folders"] = [str(PROFILE_DIR / "ready")]
        (PROFILE_DIR / "ready").mkdir(exist_ok=True)
    if args.list_keys:
        list_keys(cfg)
        return
    state = load_json(STATE_FILE, {})

    if not cfg.get("enabled", True) and not args.force:
        log(f"{label} is switched off (\"enabled\": false). Nothing to do.")
        return
    if not args.force and not is_due(cfg, state):
        log(f"{label}: not due yet (last video {state.get('last_success')}). Nothing to do.")
        return

    order = [l for l in cfg.get("languages", list(LANGS)) if l in LANGS]
    if cfg.get("language_rotation") == "weekly" and len(order) > 1:
        # one language for a whole week (Mon-Sun), then the next language
        today = datetime.now().date()
        if not state.get("lang_week_anchor"):
            state["lang_week_anchor"] = (today - timedelta(days=today.weekday())).isoformat()
        anchor = datetime.fromisoformat(state["lang_week_anchor"]).date()
        idx = ((today - anchor).days // 7) % len(order)
        weekly = True
    else:
        idx = state.get("next_lang_index", 0) % len(order)
        weekly = False
    lang_key = args.lang or order[idx]
    if cfg.get("style") == "series" and state.get("series"):
        cfg["_series"] = state["series"]
        if not args.lang and state["series"].get("language") in LANGS:
            lang_key = state["series"]["language"]   # finish a series in the language it started
        log(f"[{label}] Continuing series '{state['series'].get('series_title')}' - part "
            f"{int(state['series'].get('part', 0)) + 1}/{state['series'].get('total')}")
    log(f"[{label}] Language this time: {LANGS[lang_key]['label']}" + (" (this week's language)" if weekly else ""))

    themes = (cfg.get("stock_themes") if cfg.get("own_video_style") == "stock" else None) or cfg.get("themes") or []
    if themes:  # rotate through the most popular Shorts niches
        t_idx = state.get("next_theme_index", 0) % len(themes)
        cfg["_theme_now"] = themes[t_idx]
        cfg["_theme_next"] = themes[(t_idx + 1) % len(themes)]
        log(f"[{label}] Theme this time: {themes[t_idx]}")
    try:
        archive_sweep(cfg)
    except Exception as e:
        log(f"   (archive tidy-up skipped: {str(e)[:100]})")
    prepare_veo_folders(cfg)
    try:
        refresh_flow_scripts(veo_folder(cfg))
    except Exception as e:
        log(f"   (script refresh skipped: {str(e)[:80]})")
    job_dir, veo_set = find_veo_job(cfg)
    if cfg.get("veo_full_video", True) and (job_dir is not None or len(veo_set) >= int(cfg.get("veo_full_min_clips", 3))):
        final, secs = stitch_veo_video(cfg, veo_set[:int(cfg.get("veo_full_max_clips", 8))], lang_key, job_dir)
        if cfg.get("flow_plus_auto", True) and cfg.get("make_own_videos", True):   # post BOTH every day
            try:
                log(f"[{label}] Also making today's automatic video (both are posted)")
                make_auto_video(cfg, state, lang_key)
            except Exception as e:
                log(f"[{label}] automatic video skipped today: {str(e)[:150]}")
    elif not cfg.get("make_own_videos", True):
        log(f"[{label}] No Flow/Gemini video waiting in your clips folder - nothing to post today (by your setting).")
        return
    elif cfg.get("auto_style", "quote") == "quote":
        final, secs = make_auto_video(cfg, state, lang_key)
    elif content_kind(cfg.get("_theme_now") or "")[0] == "skit":
        try:
            final, secs = make_skit_video(cfg, state, lang_key)
        except Exception as e:                       # skit failed -> make the normal video instead
            log(f"[{label}] Comic skit failed ({str(e)[:150]}) - making a stock-footage video instead")
            cfg["_theme_now"] = next((t for t in themes if content_kind(t)[0] != "skit"), cfg.get("_theme_now"))
            final, secs = make_video(cfg, state, lang_key)
    else:
        final, secs = make_video(cfg, state, lang_key)
    if themes:
        state["next_theme_index"] = (t_idx + 1) % len(themes)
    if not args.lang and not weekly:
        state["next_lang_index"] = (idx + 1) % len(order)
    state["last_success"] = datetime.now().isoformat(timespec="seconds")
    if cfg.get("flow_daily_script", True):
        try:
            made = None
            for _ in range(int(cfg.get("flow_scripts_per_run", 2))):   # fill up to the waiting limit, max 2 per run
                m = make_flow_script(cfg, state, lang_key)
                if not m:
                    break
                made = made or m
            base = veo_folder(cfg)
            waiting = [d for d in base.iterdir() if is_story_dir(d)
                       and not (d / "POSTED.txt").exists()
                       and not any(c.suffix.lower() in VIDEO_EXT for c in d.iterdir())] if base else []
            if waiting and not made:                 # daily reminder: a script is waiting for your clips
                w = sorted(waiting, key=lambda d: d.name)[0]       # the one to make FIRST
                notify("Reminder: Flow clips needed 🎬",
                       f"Make next: '{w.name}' is waiting for your clips ({len(waiting)} script(s) waiting). Make the clips "
                       f"in Gemini/Flow and upload them into that folder - or ignore to skip; automatic videos still post.",
                       click="https://drive.google.com/drive/folders/180RSkPVop-uJ1uoZ7uUPr25SevEYP5co")
        except Exception as e:
            log(f"   (Flow script skipped: {str(e)[:100]})")
    save_json(STATE_FILE, state)
    if cfg.get("veo_daily") and cfg.get("style") in ("story", "character"):
        nxt_lang = order[state.get("next_lang_index", 0) % len(order)]
        nxt_theme = themes[state.get("next_theme_index", 0) % len(themes)] if themes else None
        plan_next_episode(cfg, state, nxt_lang, nxt_theme)
    log(f"DONE [{label}]: {final.name} ({secs:.0f}s, {LANGS[lang_key]['label']}) saved to {final.parent}")
    msg = f"{final.stem[:120]} ({secs:.0f}s, {LANGS[lang_key]['label']})"
    if WARNINGS:
        msg += "\nNote: " + " ".join(WARNINGS)
    notify(f"Video ready - {label}", msg)


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0) and isinstance(e.code, str):
            notify("Aethrion video PROBLEM", f"{e.code[:220]}")
        raise
    except Exception as e:
        where = " ".join(a for a in sys.argv[1:] if not a.startswith("-")) or "channel"
        notify(f"Aethrion video FAILED - {where}",
               f"{type(e).__name__}: {str(e)[:200]}\nNothing was posted today. Check logs/run.log or ask Claude.")
        raise
