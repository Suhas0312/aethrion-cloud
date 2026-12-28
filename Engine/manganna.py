#!/usr/bin/env python3
"""AETHRION - "Manganna" comedy series: a cheeky monkey who lives like a human (India: ಮಂಗಣ್ಣ, USA: Monty).

One numbered episode a day per channel (Part 1, Part 2, ...) - a recurring hero makes people follow.
Manganna gets into a funny everyday situation (lift, wedding buffet, interview, bus, shop, gym, ...)
with a person, 4-6 lines, monkey-twist punchline, then "What should Manganna do next? Part N+1 tomorrow".
Same drawing engine as the Reporter skits (talk_skit.py) - our own original character, drawn by code.
Jokes from Gemini (new every day), else the checked bank below (never repeated).

Test:  SKIT_FAKE_TTS=1 python3 Engine/manganna.py out.mp4 kannada 0
"""
import json
import random
import re
import shutil
import sys
import tempfile
from pathlib import Path

import talk_skit as T

HERO = dict(gender="m", animal="monkey", fur="#7a4a2a", skin="#f0c9a0", hair="none", hair_col="#7a4a2a",
            shirt="#2e8b57", style="collar", pants="#3a3d4a", shoes="#f4f4f4", acc=[], scale=1.0, arms="down")
HERO_NAME = {"kannada": "ಮಂಗಣ್ಣ", "english": "Monty"}
SERIES = {"kannada": "ಮಂಗಣ್ಣನ ತಮಾಷೆ", "english": "Monty the Monkey"}
HERO_VOICE = {"kannada": ("kn-IN-GaganNeural", "+16Hz"), "english": ("en-US-GuyNeural", "+18Hz")}

SITUATIONS = {
    "india": ["in an office lift", "at a wedding buffet", "at a job interview", "on a city bus", "buying bananas at a shop",
              "at the gym", "taking selfies with grandpa", "after exam results", "bargaining with an auto driver",
              "using the neighbour's WiFi", "at a bank queue", "at a barber shop", "at a temple fair", "at a cricket match",
              "at a mobile phone shop", "on the first day of a new job", "at a parent-teacher meeting", "ordering at a darshini",
              "during a power cut", "at a railway ticket counter", "learning to drive a scooter", "at a birthday party"],
    "usa": ["in an office elevator", "at a wedding buffet", "at a job interview", "on a city bus", "buying bananas at a grocery store",
            "at the gym", "taking selfies with grandpa", "after a big test", "haggling with a cab driver", "using the neighbor's WiFi",
            "at the bank", "at a barber shop", "at a county fair", "at a baseball game", "at a phone store",
            "on the first day of a new job", "at a parent-teacher meeting", "at a drive-thru", "during a power outage",
            "at a car wash", "learning to drive", "at a birthday party"]}

# M = Manganna (left), G = guest. Original jokes. guest = talk_skit.GUESTS key.
BANK = [
    dict(lang="kannada", guest="techie", scene="office", title="ಲಿಫ್ಟ್ ಬೇಡ!",
         lines=[["G", "ಯಾವ ಫ್ಲೋರ್‌ಗೆ ಹೋಗಬೇಕು?"], ["M", "ಹತ್ತನೇ ಫ್ಲೋರ್."], ["G", "ಹಾಗಾದ್ರೆ ಬಟನ್ ಒತ್ತಿ."],
                ["M", "ಯಾಕೆ ಬಟನ್? ಹೊರಗಿನ ಗೋಡೆ ಹತ್ತಿ ನಿಮಗಿಂತ ಮೊದಲೇ ತಲುಪ್ತೀನಿ!"]]),
    dict(lang="kannada", guest="amma", scene="shop", title="ಮದುವೆ ಊಟ",
         lines=[["G", "ಮಂಗಣ್ಣ, ಊಟ ಆಯ್ತಾ?"], ["M", "ಇನ್ನೂ ಇಲ್ಲ ಅಕ್ಕ."], ["G", "ಮತ್ತೆ ಕೈಯಲ್ಲಿ ಐದು ಬಾಳೆಹಣ್ಣು ಯಾಕೆ?"],
                ["M", "ಇದು ಸ್ಟಾರ್ಟರ್ ಅಷ್ಟೇ ಅಕ್ಕ!"]]),
    dict(lang="kannada", guest="techie", scene="office", title="ಇಂಟರ್‌ವ್ಯೂ",
         lines=[["G", "ನಿಮ್ಮ ದೊಡ್ಡ ಶಕ್ತಿ ಏನು?"], ["M", "ನಾನು ಒಂದೇ ಸಲ ಐದು ಕೆಲಸ ಮಾಡ್ತೀನಿ ಸರ್."], ["G", "ಅಬ್ಬಾ! ಹೇಗೆ?"],
                ["M", "ಎರಡು ಕೈ, ಎರಡು ಕಾಲು, ಒಂದು ಬಾಲ ಇದೆಯಲ್ಲ ಸರ್!"]]),
    dict(lang="kannada", guest="conductor", scene="bus", title="ಅರ್ಧ ಟಿಕೆಟ್",
         lines=[["G", "ಟಿಕೆಟ್ ತಗೊಳ್ಳಿ ಸರ್."], ["M", "ನಾನು ಸೀಟ್ ಮೇಲೆ ಕೂತಿಲ್ಲ."], ["G", "ಮತ್ತೆ ಎಲ್ಲಿದ್ದೀರಿ?"],
                ["M", "ಮೇಲಿನ ಕಂಬಿಗೆ ನೇತಾಡ್ತಿದ್ದೀನಿ, ಅದಕ್ಕೆ ಅರ್ಧ ಟಿಕೆಟ್ ಸಾಕು!"]]),
    dict(lang="kannada", guest="shopkeeper", scene="shop", title="ಬಾಳೆಹಣ್ಣಿನ ಚೌಕಾಸಿ",
         lines=[["M", "ಅಣ್ಣ, ಬಾಳೆಹಣ್ಣು ಎಷ್ಟು?"], ["G", "ಡಜನ್‌ಗೆ ಅರವತ್ತು ರೂಪಾಯಿ."], ["M", "ತುಂಬಾ ಜಾಸ್ತಿ!"],
                ["G", "ಮತ್ತೆ ಎಷ್ಟು ಕೊಡ್ತೀರಿ?"], ["M", "ಸಿಪ್ಪೆ ವಾಪಸ್ ಕೊಡ್ತೀನಿ, ಅರ್ಧ ರೇಟ್ ಹಾಕಿ!"]]),
    dict(lang="kannada", guest="gym_guy", scene="park", title="ಜಿಮ್ ಸಾಧನೆ",
         lines=[["G", "ದಿನಕ್ಕೆ ಎಷ್ಟು ಪುಷ್‌ಅಪ್ ಮಾಡ್ತೀಯ?"], ["M", "ನೂರು!"], ["G", "ಅಬ್ಬಾ, ನೂರಾ?"],
                ["M", "ಹೌದು, ಮರ ಹತ್ತೋದು ಇಳಿಯೋದು ಎಲ್ಲಾ ಸೇರಿಸಿ!"]]),
    dict(lang="kannada", guest="grandpa", scene="park", title="ನೂರು ಸೆಲ್ಫಿ",
         lines=[["G", "ಮಂಗಣ್ಣ, ನೂರು ಸೆಲ್ಫಿ ಯಾಕೆ ತಗೋತಿದ್ದೀಯ?"], ["M", "ಎಲ್ಲಾ ಫೋಟೋದಲ್ಲೂ ಮಂಗನ ತರ ಕಾಣ್ತಿದ್ದೀನಿ ಅಜ್ಜ."],
                ["G", "ನೀನು ಮಂಗನೇ ಅಲ್ವಾ!"], ["M", "ಶ್! ನನ್ನ ಫಾಲೋವರ್ಸ್‌ಗೆ ಅದು ಗೊತ್ತಿಲ್ಲ!"]]),
    dict(lang="kannada", guest="student", scene="school", title="ನೂರಕ್ಕೆ ನೂರು",
         lines=[["G", "ಮಂಗಣ್ಣ, ಎಕ್ಸಾಮ್‌ನಲ್ಲಿ ಎಷ್ಟು ಮಾರ್ಕ್ಸ್?"], ["M", "ನೂರಕ್ಕೆ ನೂರು!"], ["G", "ನಿಜವಾಗಲೂ?"],
                ["M", "ಹೌದು, ಐದು ಸಬ್ಜೆಕ್ಟ್ ಸೇರಿಸಿ!"]]),
    dict(lang="kannada", guest="auto_driver", scene="street", title="ಫ್ರೀ ಪ್ರಯಾಣ",
         lines=[["M", "ಅಣ್ಣ, ಪ್ಯಾಲೇಸ್‌ಗೆ ಬರ್ತೀರಾ?"], ["G", "ಇನ್ನೂರು ರೂಪಾಯಿ ಆಗುತ್ತೆ."], ["M", "ಅಷ್ಟೊಂದಾ? ಬೇಡ."],
                ["G", "ಮತ್ತೆ ಹೇಗೆ ಹೋಗ್ತೀಯ?"], ["M", "ಮರದಿಂದ ಮರಕ್ಕೆ ಜಿಗಿದು, ಫ್ರೀ ಆಗಿ, ಟ್ರಾಫಿಕ್ ಇಲ್ಲದೆ!"]]),
    dict(lang="kannada", guest="husband", scene="street", title="ವೈಫೈ ಕಳ್ಳ",
         lines=[["G", "ಮಂಗಣ್ಣ, ನನ್ನ ವೈಫೈ ಯಾಕೆ ಸ್ಲೋ?"], ["M", "ನನಗೇನು ಗೊತ್ತು ಅಣ್ಣ?"],
                ["G", "ನಿನ್ನ ಫೋನ್‌ನಲ್ಲಿ ನನ್ನ ವೈಫೈ ಯಾಕೆ ಇದೆ?"], ["M", "ಮರದ ಮೇಲೆ ಸಿಗ್ನಲ್ ಸೂಪರ್ ಆಗಿ ಬರುತ್ತೆ, ಅದಕ್ಕೆ!"]]),
    dict(lang="english", guest="techie", scene="office", title="No elevator needed",
         lines=[["G", "Which floor?"], ["M", "Tenth."], ["G", "Then press the button."],
                ["M", "Nah, I'll climb the outside wall. I'll beat you there!"]]),
    dict(lang="english", guest="techie", scene="office", title="The job interview",
         lines=[["G", "What's your biggest strength?"], ["M", "I can do five things at once."], ["G", "Five? How?"],
                ["M", "Two hands, two feet and one very talented tail!"]]),
    dict(lang="english", guest="shopkeeper", scene="shop", title="Banana deal",
         lines=[["M", "How much for the bananas?"], ["G", "Three dollars a bunch."], ["M", "Too much!"],
                ["G", "What's your offer?"], ["M", "I'll give you the peels back. Half price?"]]),
    dict(lang="english", guest="grandpa", scene="park", title="100 selfies",
         lines=[["G", "Why are you taking a hundred selfies?"], ["M", "In every photo I look like a monkey."],
                ["G", "You ARE a monkey!"], ["M", "Shh! My followers don't know that!"]]),
    dict(lang="english", guest="student", scene="school", title="Perfect score",
         lines=[["G", "How did you do on the test?"], ["M", "A hundred out of a hundred!"], ["G", "Really?"],
                ["M", "Yep. All five subjects combined!"]]),
    dict(lang="english", guest="gym_guy", scene="park", title="Gym goals",
         lines=[["G", "How many push-ups a day?"], ["M", "A hundred!"], ["G", "Wow, a hundred?"],
                ["M", "Climbing up and down the tree counts, right?"]]),
    dict(lang="english", guest="husband", scene="street", title="The WiFi thief",
         lines=[["G", "Why is my WiFi so slow?"], ["M", "No idea, neighbor."], ["G", "Then why is your phone connected to it?"],
                ["M", "The signal is amazing up in the tree!"]]),
    dict(lang="english", guest="auto_driver", scene="street", title="Free ride",
         lines=[["M", "How much to downtown?"], ["G", "Thirty dollars."], ["M", "Thirty? No thanks."],
                ["G", "So how will you get there?"], ["M", "Tree to tree, buddy. Zero dollars, zero traffic!"]]),
]


def gemini_episode(g, cfg, lang, region, part, avoid, situation):
    guests = ", ".join(k for k in T.GUESTS if not (region == "usa" and k == "conductor"))
    hero = HERO_NAME[lang]
    prompt = f"""Write episode {part} of a comedy cartoon Short series about {hero}, a cheeky, lovable monkey who lives
and talks like a normal person in {'Bengaluru/Mysuru' if region == 'india' else 'an American town'}.
Language: {'natural spoken Kannada in Kannada script' if lang == 'kannada' else 'simple American English'}.
Situation this time: {hero} {situation}.
The joke must come from him being a monkey (tail, trees, bananas, climbing, jumping, monkey habits) clashing with
normal human life. Clean, family-friendly, no politics/religion/real people/brands. The last line is the punchline.
4 to 6 lines, each under 14 words, alternating M ({hero}) and G (the person). The person is one of: {guests}.
Do not reuse these episodes: {avoid}
Return JSON only: {{"guest": "...", "title": "short episode title, max 24 chars, no emoji",
"lines": [["G", "..."], ["M", "..."]], "question": "short comment question for viewers in the same language"}}"""
    t = g.gemini_text(cfg, prompt, timeout=90)
    if not t:
        return None
    try:
        s = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
        L = s.get("lines") or []
        ok = (s.get("guest") in T.GUESTS and 4 <= len(L) <= 7 and all(x[0] in ("M", "G") for x in L)
              and any(x[0] == "M" for x in L) and all(len(str(x[1])) < 140 for x in L) and s.get("title"))
        if ok and lang == "kannada" and (any(g.wrong_script(x[1], "kannada") for x in L)
                                         or not re.search(r"[\u0C80-\u0CFF]", L[0][1])):
            ok = False
        if not ok:
            return None
        s["lang"] = lang
        return s
    except Exception:
        return None


def bank_episode(state, lang):
    done = set(state.get("manganna_done") or [])
    fresh = [b for b in BANK if b["lang"] == lang and b["title"] not in done]
    return dict(random.choice(fresh)) if fresh else None


def to_skit(ep, lang, part):
    """Episode -> talk_skit.render input (M = left hero, G = right guest)."""
    nxt = part + 1
    q = ep.get("question") or ""
    follow = (f"ಮುಂದೆ ಏನಾಗುತ್ತೆ? ಭಾಗ {nxt} ನಾಳೆ!" if lang == "kannada" else f"Part {nxt} tomorrow - follow!")
    title_bar = (f"{SERIES[lang]} {'ಭಾಗ' if lang == 'kannada' else 'Part'} {part}: {ep['title']}")
    return dict(guest=ep["guest"], scene=ep.get("scene") or T.GUESTS[ep["guest"]].get("scene"),
                title=title_bar, lines=[["R" if w == "M" else "G", x] for w, x in ep["lines"]],
                question=(q + " " + follow).strip(), left_spec=HERO, left_name=HERO_NAME[lang],
                left_voice=HERO_VOICE[lang], left_end="laugh", right_end="shock")


def make_manganna_video(g, cfg, state, lang_key):
    india = "India" in str(cfg.get("_ch") or "")
    lang, region = ("kannada", "india") if india else ("english", "usa")
    part = int(state.get("manganna_part", 0)) + 1
    sit = SITUATIONS[region]
    si = int(state.get("manganna_sit_i", random.randrange(len(sit)))) % len(sit)
    state["manganna_sit_i"] = si + 1
    ep = None
    if cfg.get("manganna_use_gemini", True):
        try:
            ep = gemini_episode(g, cfg, lang, region, part, "; ".join((state.get("manganna_done") or [])[-40:]) or "(none)",
                                sit[si])
            if ep and ep["title"] in set(state.get("manganna_done") or []):
                ep = None
        except Exception as e:
            g.log(f"   manganna writer: {str(e)[:80]}")
    if not ep:
        ep = bank_episode(state, lang)
        if not ep:
            raise RuntimeError("no new Manganna episode today (Gemini busy, bank used) - skipped, no repeat")
        g.log("   manganna: using a ready-made episode from the bank")
    g.log(f"[manganna] part {part}: {ep['title']} ({ep['guest']})")
    skit = to_skit(ep, lang, part)
    head = f"{SERIES[lang]} {'ಭಾಗ' if india else 'Part'} {part} - {ep['title']} 😂"
    tags = (["#kannadacomedy", "#kannadacartoon", "#comedy", "#cartoon", "#monkey"] if india else
            ["#comedy", "#funny", "#cartoon", "#monkey", "#animation"])
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    with tempfile.TemporaryDirectory(prefix="manganna_") as tmp:
        tmp = Path(tmp)
        dur = T.render(tmp / "final.mp4", skit, lang, seed=random.randint(1, 10 ** 6))
        name = g.safe_filename(f"{head} #shorts #comedy {'#kannadacomedy' if india else '#funny'}"[:95])
        talk = "\n".join(("🐒 " if w == "M" else "🙂 ") + x for w, x in ep["lines"])
        script = {"title": head, "description": talk, "hashtags": tags, "comment_question": skit["question"],
                  "mood": "funny"}
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang)
        finals = []
        for od in out_dirs:
            od.mkdir(parents=True, exist_ok=True)
            part_f = Path(tempfile.gettempdir()) / f"mg_partial_{random.randint(1, 10 ** 9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part_f)
            dst = od / f"{name}.mp4"
            shutil.move(str(part_f), str(dst))
            finals.append(dst)
    state["manganna_part"] = part
    state.setdefault("manganna_done", []).append(ep["title"])
    state["manganna_done"] = state["manganna_done"][-400:]
    g.log(f"Manganna episode ready ({dur:.0f}s): {finals[0].name if finals else '-'}")
    return (finals[0] if finals else None), dur


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "manganna_test.mp4"
    lang = sys.argv[2] if len(sys.argv) > 2 else "kannada"
    idx = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    eps = [b for b in BANK if b["lang"] == lang]
    ep = eps[idx % len(eps)]
    d = T.render(out, to_skit(ep, lang, idx + 1), lang, seed=idx + 1)
    print("done", out, round(d, 1))
