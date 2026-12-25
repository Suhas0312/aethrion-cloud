#!/usr/bin/env python3
"""QUIZ / RIDDLE Shorts - the format that gets COMMENTS and re-watches.

  0-1.5 s  big hook ("Only 3% get this right!")         -> stops the scroll
  then     question + options A / B / C appear while the voice reads them
  then     3-2-1 countdown with ticks + "Comment A, B or C"  -> people comment their answer
  end      the right answer lights up green + a one-line explanation (they learn something -> save/share)

India = Kannada (Karnataka GK, ಒಗಟು riddles, kids science, maths tricks). USA = English (trivia, riddles, science).
Called from generate.py: make_quiz_video(g, cfg, state, lang_key)
"""
import json
import random
import re
import shutil
import tempfile
from pathlib import Path

import quote_video as qv

KINDS = {
    "india": ["Karnataka general knowledge (places, rivers, kings, festivals, famous Kannadigas)",
              "a classic Kannada ogatu (riddle) for families", "a simple kids science question",
              "a quick maths / logic puzzle anyone can solve in 5 seconds", "India general knowledge for students",
              "a fun food or language question about Karnataka"],
    "usa": ["US general knowledge (states, presidents, landmarks)", "a classic family riddle",
            "a simple kids science question", "a quick maths / logic puzzle anyone can solve in 5 seconds",
            "fun animal facts", "world geography for students"],
}


FORMATS = {"quiz": 50, "this_or_that": 25, "nostalgia": 25}
NOSTALGIA = {"india": "80s / 90s / 2000s childhood in Karnataka and India (Doordarshan, Shaktimaan, ink pens, slate, "
                      "Parle-G, cassette tapes, landline phones, cycle tyre games, Chitrahaar, summer holidays at Ajji's)",
             "usa": "80s / 90s / 2000s American childhood (VHS, Walkman, Game Boy, Saturday morning cartoons, dial-up "
                    "internet, Tamagotchi, lunchboxes, Blockbuster, Pokemon cards, flip phones)"}


def format_prompt(fmt, lang_label, kind, avoid, audience, region):
    if fmt == "this_or_that":
        return f"""Create ONE 'THIS or THAT' choice post for an Instagram Reel / YouTube Short that makes people COMMENT
their pick. Theme: fun everyday choices for {audience} (food, childhood, travel, habits, school days, festivals).
Language: {lang_label} only (native script). Exactly 3 options would be wrong - give exactly 2 options (A and B),
each max 4 words, both loved by many people so the comments become a friendly debate. Family friendly.
Not one of these earlier ones: {avoid}
Return JSON only:
{{"hook": "max 6 words in {lang_label}, e.g. 'Choose ONE - no cheating!'", "question": "the choice question, max 12 words",
 "options": ["A text", "B text"], "answer": "", "explain": "one playful line in {lang_label} inviting people to defend their pick",
 "title": "{lang_label} title, max 45 chars, 1 emoji", "comment_question": "short line in {lang_label}: comment A or B and say why",
 "hashtags": ["5 hashtags: 2 big ones about this topic, 2 niche, 1 language/region tag"]}}"""
    if fmt == "nostalgia":
        return f"""Create ONE NOSTALGIA quiz for an Instagram Reel / YouTube Short about {NOSTALGIA[region]}.
Ask something only people who grew up then would know (what an object was used for, the name of a show/snack/game,
a classic habit). 100% TRUE. Language: {lang_label} only (native script). Exactly 3 short options, one correct.
Not one of these earlier questions: {avoid}
Return JSON only:
{{"hook": "max 6 words in {lang_label}, e.g. 'Only 90s kids can answer!'", "question": "max 16 words",
 "options": ["A text", "B text", "C text"], "answer": "A or B or C",
 "explain": "one warm nostalgic line in {lang_label} (max 14 words)", "title": "{lang_label} title, max 45 chars, 1 emoji",
 "comment_question": "short line in {lang_label}: comment your answer + your best childhood memory",
 "hashtags": ["5 hashtags: #90skids or #80skids style + 2 niche + 1 big + 1 language/region tag"]}}"""
    return quiz_prompt(lang_label, kind, avoid, audience)


def quiz_prompt(lang_label, kind, avoid, audience):
    return f"""Create ONE quiz question for an Instagram Reel / YouTube Short that makes people COMMENT their answer.
Type: {kind}. Audience: {audience}. Language: {lang_label} only (simple spoken words, native script).
Rules: 100% TRUE and checkable facts only (if unsure, choose another question). Easy enough that most people
want to try, tricky enough that some get it wrong. Exactly 3 short options (max 5 words each), exactly one correct.
Family friendly. Not one of these earlier questions: {avoid}
Return JSON only:
{{"hook": "max 6 words in {lang_label}, e.g. 'Only 3% get this right!' / 'Can you answer in 5 seconds?'",
 "question": "the question in {lang_label}, max 16 words",
 "options": ["A text", "B text", "C text"], "answer": "A or B or C",
 "explain": "one short line in {lang_label} why it is right (max 14 words)",
 "title": "{lang_label} title, max 45 chars, 1 emoji, curiosity",
 "comment_question": "short line in {lang_label} asking people to comment their answer (A, B or C) and tag a friend",
 "hashtags": ["5 hashtags: 2 big ones about this quiz topic, 2 niche, 1 language/region tag"]}}"""


def _font(g, lang_key, bold=True):
    f = g.find_font_file(lang_key) if lang_key != "english" else None
    if f:
        return f
    return qv._font(g, "english", "bold" if bold else "serif")


def layer(W, H):
    from PIL import Image
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def text_center(d, y, text, font, fill, W, maxw, shadow=True, line=1.25):
    words, rows, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            rows.append(cur)
            cur = w
    rows.append(cur)
    lh = int(font.size * line)
    for r in rows:
        x = (W - d.textlength(r, font=font)) // 2
        if shadow:
            d.text((x + 3, y + 4), r, font=font, fill=(0, 0, 0, 190))
        d.text((x, y), r, font=font, fill=fill)
        y += lh
    return y


def bank_quiz(state, region, lang_key):
    """Backup when Gemini is down: a checked quiz from Engine/quiz_bank.json (never one used recently)."""
    try:
        bank = json.loads((Path(__file__).parent / "quiz_bank.json").read_text(encoding="utf-8"))
    except Exception:
        return None
    pool = [b for b in bank if b.get("region") == region and b.get("lang") == lang_key]
    done = set(state.get("quiz_done") or [])
    fresh = [b for b in pool if b["question"] not in done]        # all used -> skip today (never a repeat)
    if not fresh:
        return None
    b = dict(random.choice(fresh))
    b.pop("region", None); b.pop("lang", None)
    return b


def make_quiz_video(g, cfg, state, lang_key, force_lang=None, fmt=None):
    from PIL import ImageDraw, ImageFont, features
    g._preload_text_libs()
    india = "India" in str(cfg.get("_ch") or "")
    lang_key = force_lang or ("kannada" if india else "english")   # India also gets English quizzes; USA English only
    if not india:
        lang_key = "english"
    fmt = fmt or random.choices(list(FORMATS), weights=list(FORMATS.values()))[0]
    lang = g.LANGS[lang_key]
    W, H = g.W, g.H
    kind = random.choice(cfg.get("quiz_kinds") or KINDS["india" if india else "usa"])
    audience = ("Kannada-speaking families, students and young people" if india else
                "American families, students and young adults")
    avoid = "; ".join((state.get("quiz_done") or [])[-40:]) or "(none)"
    q = None
    for attempt in range(3):
        if attempt:
            import time
            time.sleep(30 * attempt)
        try:
            t = g.gemini_text(cfg, format_prompt(fmt, lang["label"], kind, avoid, audience, "india" if india else "usa"))
            if t is None:                     # every Gemini model is busy/down right now - use the backup bank
                g.log("   Gemini busy - using a ready-made quiz from the backup bank")
                break
            t = re.sub(r"^```(?:json)?|```$", "", (t or "").strip()).strip()
            q = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
            n_opt = 2 if fmt == "this_or_that" else 3
            q["options"] = [str(o) for o in (q.get("options") or [])][:n_opt]
            ok = (len(q["options"]) == n_opt and not g.wrong_script(q.get("question", ""), lang_key)
                  and (fmt == "this_or_that" or str(q.get("answer", "")).strip()[:1].upper() in "ABC"))
            if ok:
                break
            q = None
        except Exception as e:
            g.log(f"   quiz writing retry: {str(e)[:80]}")
    if not q:
        q = bank_quiz(state, "india" if india else "usa", lang_key)
        if q:
            fmt = q.pop("fmt")
    if not q:
        raise RuntimeError("could not write a quiz today")
    ans = None if fmt == "this_or_that" else "ABC".index(str(q["answer"]).strip()[:1].upper())
    state.setdefault("quiz_done", []).append(q["question"])
    g.log(f"[quiz] {fmt} ({lang_key}): {q['question']} -> {q['options'][ans] if ans is not None else 'A or B'}")
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    F = lambda s, bold=True: ImageFont.truetype(str(_font(g, lang_key, bold)), s, layout_engine=layout)
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    with tempfile.TemporaryDirectory(prefix="quiz_") as tmp:
        tmp = Path(tmp)
        # voice: hook + question + options
        letters = ["A", "B", "C"]
        spoken = f"{q.get('hook', '')} ... {q['question']} ... " + " ... ".join(
            f"{letters[i]}: {o}" for i, o in enumerate(q["options"]))
        said = tmp / "said.mp3"
        style = f"Say this in {lang['label']} like an energetic, friendly quiz-show host, clear and exciting: "
        ok = False
        try:
            ok = g.gemini_tts(cfg, spoken, lang_key, said, voice="Puck" if not india else "Achird", style=style)
        except Exception:
            ok = False
        if not ok:
            g.make_voice(spoken, cfg.get("voices", {}).get(lang_key, lang["voice"]), said)
        say_s = g.media_duration(said)
        t_opts = 1.6 + say_s * 0.45                      # options appear while the question is read
        t_count = 1.2 + say_s + 0.3                      # then 3-2-1
        t_reveal = t_count + 3.2
        cta = tmp / "cta.mp3"
        o_text = g.OUTRO.get(lang_key, g.OUTRO["english"])
        try:
            ok2 = g.gemini_tts(cfg, o_text, lang_key, cta)
        except Exception:
            ok2 = False
        if not ok2:
            g.make_voice(o_text, cfg.get("voices", {}).get(lang_key, lang["voice"]), cta)
        cta_s = g.media_duration(cta)
        total = t_reveal + max(3.0, cta_s + 0.8)
        # layers
        acc = (255, 196, 60)
        base = layer(W, H)
        d = ImageDraw.Draw(base)
        hk = str(q.get("hook") or "")
        hs = int(W * 0.06)
        while True:
            hf = F(hs)
            hw = d.textlength(hk, font=hf)
            if hw <= W * 0.82 or hs < 30:
                break
            hs -= 3
        d.rounded_rectangle(((W - hw) // 2 - 40, int(H * 0.11), (W + hw) // 2 + 40, int(H * 0.11) + int(hs * 1.6)),
                            radius=60, fill=acc + (240,))
        d.text(((W - hw) // 2, int(H * 0.11) + 14), hk, font=hf, fill=(25, 20, 30, 255))
        box_top = int(H * 0.22)
        d.rounded_rectangle((int(W * 0.06), box_top, int(W * 0.94), int(H * 0.47)), radius=40, fill=(10, 12, 24, 175),
                            outline=acc + (220,), width=4)
        text_center(d, box_top + 40, q["question"], F(int(W * 0.062)), (255, 255, 255, 255), W, int(W * 0.8))
        bf = ImageFont.truetype(str(qv._font(g, "english", "serif")), int(W * 0.027), layout_engine=layout)
        brand = "@" + cfg.get("brand_hashtag", "#Aethrion").lstrip("#")
        d.text(((W - d.textlength(brand, font=bf)) // 2, H - int(H * 0.1)), brand, font=bf, fill=(255, 255, 255, 220))
        base.save(tmp / "base.png")
        opt_files, hi_files = [], []
        of = F(int(W * 0.056))
        for i, o in enumerate(q["options"]):
            for hi in (False, True):
                L = layer(W, H)
                ld = ImageDraw.Draw(L)
                y0 = int(H * 0.50) + i * int(H * 0.085)
                fill = ((40, 170, 90, 240) if hi else (255, 255, 255, 225))
                ld.rounded_rectangle((int(W * 0.1), y0, int(W * 0.9), y0 + int(H * 0.068)), radius=34, fill=fill)
                ld.ellipse((int(W * 0.12), y0 + 14, int(W * 0.12) + int(H * 0.068) - 28, y0 + int(H * 0.068) - 14),
                           fill=(25, 20, 30, 255) if not hi else (255, 255, 255, 255))
                lf = ImageFont.truetype(str(qv._font(g, "english", "bold")), int(W * 0.045), layout_engine=layout)
                ld.text((int(W * 0.12) + 22, y0 + 18), letters[i], font=lf, fill=acc + (255,) if not hi else (40, 170, 90, 255))
                ld.text((int(W * 0.24), y0 + 16), o, font=of,
                        fill=(25, 20, 30, 255) if not hi else (255, 255, 255, 255))
                p = tmp / f"opt{i}{'h' if hi else ''}.png"
                L.save(p)
                (hi_files if hi else opt_files).append(p)
        cnt = []
        cf = F(int(W * 0.16))
        for n in (3, 2, 1):
            L = layer(W, H)
            ld = ImageDraw.Draw(L)
            cx, cy, r = W // 2, int(H * 0.855), int(W * 0.085)
            ld.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(10, 12, 24, 200), outline=acc + (255,), width=8)
            ld.text((cx - ld.textlength(str(n), font=cf) // 2, cy - int(cf.size * 0.62)), str(n), font=cf, fill=(255, 255, 255, 255))
            p = tmp / f"c{n}.png"
            L.save(p)
            cnt.append(p)
        L = layer(W, H)
        ld = ImageDraw.Draw(L)
        cm = "ಕಾಮೆಂಟ್‌ನಲ್ಲಿ ನಿಮ್ಮ ಉತ್ತರ ಬರೆಯಿರಿ" if india else "Comment your answer"
        yy = text_center(ld, int(H * 0.745), cm, F(int(W * 0.042)), acc + (255,), W, int(W * 0.9))
        lat = ImageFont.truetype(str(qv._font(g, "english", "bold")), int(W * 0.042), layout_engine=layout)
        text_center(ld, yy - 6, " / ".join(letters[:len(q["options"])]), lat, acc + (255,), W, int(W * 0.9))
        L.save(tmp / "comment.png")
        L = layer(W, H)
        ld = ImageDraw.Draw(L)
        text_center(ld, int(H * 0.76), str(q.get("explain", "")), F(int(W * 0.042)), (255, 255, 255, 255), W, int(W * 0.84))
        L.save(tmp / "explain.png")
        # background (nature video) + music + tick
        bg = None
        try:
            bq = random.choice(qv.NATURE)
            bg = g.pexels_clip(cfg, bq, tmp / "bg.mp4") or qv.commons_still_video(g, bq, tmp, int(total) + 2)
        except Exception:
            bg = None
        qv.make_music("opportunities", total, tmp / "music.mp3")
        g.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=1200:d=0.06", "-af", "volume=0.7,apad=pad_dur=0.94",
               "-t", "1", str(tmp / "tick.wav")])
        if bg:
            vin = ["-stream_loop", "-1", "-i", str(bg)]
            vbg = (f"[0:v]scale={int(W * 1.06)}:{int(H * 1.06)}:force_original_aspect_ratio=increase,crop={W}:{H},"
                   f"eq=brightness=-0.14:saturation=1.1,vignette=PI/5,fps={g.FPS},setsar=1[bg]")
        else:
            vin = ["-f", "lavfi", "-i", f"gradients=s={W}x{H}:c0=0x0c1f3a:c1=0x3a1f5c:speed=0.01:r={g.FPS}"]
            vbg = "[0:v]format=yuv420p[bg]"
        imgs = [tmp / "base.png"] + opt_files + hi_files + cnt + [tmp / "comment.png", tmp / "explain.png"]
        ins = vin + sum([["-loop", "1", "-i", str(p)] for p in imgs], []) + \
            ["-i", str(tmp / "music.mp3"), "-i", str(said), "-i", str(cta), "-i", str(tmp / "tick.wav")]
        n_img = len(imgs)
        a0 = 1 + n_img
        chain, last = vbg, "bg"
        def ov(idx, start, end, tag):
            nonlocal chain, last
            chain += (f";[{idx}:v]format=rgba,fade=t=in:st={start:.2f}:d=0.25:alpha=1[l{tag}];"
                      f"[{last}][l{tag}]overlay=0:0:enable='between(t,{start:.2f},{end:.2f})'[v{tag}]")
            last = f"v{tag}"
        ov(1, 0.0, total, "base")
        n = len(q["options"])
        i_opt, i_hi = 2, 2 + n
        i_cnt = 2 + 2 * n
        i_cm, i_ex = i_cnt + 3, i_cnt + 4
        for i in range(n):           # this-or-that keeps both options on screen to the end (no wrong answer)
            ov(i_opt + i, t_opts + i * 0.35, total if ans is None else t_reveal, f"o{i}")
        if ans is not None:
            ov(i_hi + ans, t_reveal, total, "hi")
        for k in range(3):
            ov(i_cnt + k, t_count + k, t_count + k + 1, f"c{k}")
        ov(i_cm, t_count, t_reveal, "cm")
        ov(i_ex, t_reveal + 0.2, total, "ex")
        ms = lambda t: int(t * 1000)
        graph = (chain + f";[{last}]fade=t=out:st={total - 0.4:.2f}:d=0.4[v];"
                 f"[{a0 + 1}:a]adelay=1200|1200,volume=1.5[s];"
                 f"[{a0 + 2}:a]adelay={ms(t_reveal + 0.6)}|{ms(t_reveal + 0.6)},volume=1.5[c];"
                 f"[{a0 + 3}:a]asplit=3[t1][t2][t3];"
                 f"[t1]adelay={ms(t_count)}|{ms(t_count)}[k1];[t2]adelay={ms(t_count + 1)}|{ms(t_count + 1)}[k2];"
                 f"[t3]adelay={ms(t_count + 2)}|{ms(t_count + 2)}[k3];"
                 f"[{a0}:a]volume=0.35[m];[m][s][c][k1][k2][k3]amix=inputs=6:duration=first:normalize=0,"
                 f"loudnorm=I=-14:TP=-1.5[a]")
        g.run(["ffmpeg", "-y", "-v", "error"] + ins + ["-filter_complex", graph, "-map", "[v]", "-map", "[a]",
              "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
              "-r", str(g.FPS), "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tmp / "final.mp4")])
        tags = " ".join(["#shorts", "#quiz"] + [t for t in (q.get("hashtags") or []) if t.lower() not in ("#shorts", "#quiz")][:1])
        name = g.safe_filename(f"{q.get('title') or 'Quiz'} {tags}"[:95])
        script = {"title": q.get("title", ""), "description": "", "hashtags": q.get("hashtags", []),
                  "comment_question": q.get("comment_question", ""), "mood": ("childhood nostalgia" if fmt == "nostalgia" else "kids learning quiz")}
        script["description"] = q["question"] + "\n" + "\n".join(f"{letters[i]}) {o}" for i, o in enumerate(q["options"]))
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang_key)
        finals = []
        for od in out_dirs:
            od.mkdir(parents=True, exist_ok=True)
            part = Path(tempfile.gettempdir()) / f"quiz_partial_{random.randint(1, 10**9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part)
            dst = od / f"{name}.mp4"
            shutil.move(str(part), str(dst))
            finals.append(dst)
        g.log(f"Quiz video ready ({total:.0f}s): {finals[0].name if finals else '-'}")
        return (finals[0] if finals else None), total
