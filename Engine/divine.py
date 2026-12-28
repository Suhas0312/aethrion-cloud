#!/usr/bin/env python3
"""AETHRION - daily devotional Short (India channel): the deity of the weekday, AI-painted.

Monday Shiva, Tuesday Hanuman, Wednesday Ganesha, Thursday Vishnu, Friday Lakshmi, Saturday Venkateshwara,
Sunday Krishna. Two free AI paintings (Pollinations FLUX / free HF Spaces via generate.make_image), slow camera
motion + crossfade, rising golden sparkles, Kannada greeting + mantra, calm tanpura + flute tune (made in code),
ending "comment the mantra" (devotional comments push reach a lot). No picture -> no video (never a blank one).

Test (offline, with a test picture):  python3 Engine/divine.py out.mp4 Mon test.png
"""
import math
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import talk_skit as T

W, H, FPS, SR = 1080, 1920, 24, 48000
STYLE = ("beautiful traditional Indian devotional digital painting, divine golden glow, ornate gold jewellery, "
         "rich saturated colours, soft cinematic light, highly detailed, serene and respectful, vertical portrait, "
         "no text, no watermark")
DEITY = {
    "Mon": ("ಶುಭ ಸೋಮವಾರ", "ಓಂ ನಮಃ ಶಿವಾಯ", "#shiva #omnamahshivaya #mahadev",
            ["Lord Shiva meditating on snowy Mount Kailash, blue skin, crescent moon and river Ganga in his matted hair, "
             "third eye, trishul and damaru, rudraksha beads, starry night sky", "Lord Shiva with gentle smile, "
             "Nandi bull beside him, Himalayan peaks at sunrise, glowing aura"]),
    "Tue": ("ಶುಭ ಮಂಗಳವಾರ", "ಜೈ ಶ್ರೀ ಆಂಜನೇಯ", "#hanuman #jaihanuman #anjaneya",
            ["Lord Hanuman with folded hands in devotion, golden mace, orange glowing aura, sunrise clouds",
             "Lord Hanuman flying over the ocean carrying the mountain, heroic, dramatic sky"]),
    "Wed": ("ಶುಭ ಬುಧವಾರ", "ಓಂ ಗಂ ಗಣಪತಯೇ ನಮಃ", "#ganesha #ganpati #vinayaka",
            ["Lord Ganesha seated on a lotus throne, modak sweets, mouse vahana, flowers, temple lamps glowing",
             "smiling Lord Ganesha blessing with raised hand, marigold garlands, golden temple background"]),
    "Thu": ("ಶುಭ ಗುರುವಾರ", "ಓಂ ನಮೋ ನಾರಾಯಣಾಯ", "#vishnu #narayana #guruvar",
            ["Lord Vishnu resting on the serpent Adishesha on the cosmic ocean, Goddess Lakshmi beside him, lotus",
             "Lord Vishnu standing with conch, discus, mace and lotus, divine blue skin, golden crown, heavenly light"]),
    "Fri": ("ಶುಭ ಶುಕ್ರವಾರ", "ಓಂ ಶ್ರೀ ಮಹಾಲಕ್ಷ್ಮ್ಯೈ ನಮಃ", "#lakshmi #mahalakshmi #varamahalakshmi",
            ["Goddess Lakshmi seated on a pink lotus, gold coins flowing from her hand, elephants, red silk saree",
             "Goddess Lakshmi smiling, diyas glowing around her, rangoli, festive golden light"]),
    "Sat": ("ಶುಭ ಶನಿವಾರ", "ಓಂ ನಮೋ ವೆಂಕಟೇಶಾಯ", "#venkateshwara #govinda #tirupati",
            ["Lord Venkateshwara of Tirumala, dark divine form, tall golden crown, namam on forehead, flower garlands, "
             "temple glow", "Lord Venkateshwara blessing devotees, golden temple tower, evening lamps"]),
    "Sun": ("ಶುಭ ಭಾನುವಾರ", "ಹರೇ ಕೃಷ್ಣ ಹರೇ ಕೃಷ್ಣ", "#krishna #harekrishna #radhakrishna",
            ["young Lord Krishna playing the flute, peacock feather crown, pink silk clothes, gold jewellery, "
             "night sky with glowing particles", "Lord Krishna with Radha under a tree by the Yamuna river, "
             "moonlight, fireflies, peaceful"]),
}


def music(dur, seed):
    """Calm tanpura drone + soft bansuri melody (Mohanam scale) + temple bell at the start."""
    rnd = random.Random(seed)
    n = int(dur * SR) + SR
    out = np.zeros(n)
    base = 138.6                                       # C#3 ~ comfortable devotional pitch
    t_ = np.arange(int(1.6 * SR)) / SR
    def tan(f):
        env = np.exp(-1.2 * t_)
        return env * sum(np.sin(2 * math.pi * f * k * t_ + k) / (k ** 1.3) for k in range(1, 9)) * 0.06
    pattern = [base * 1.5 / 2 * 2, base * 2, base * 2, base]          # Pa Sa Sa Sa(low)
    t, i = 0.0, 0
    while t < dur:
        s = tan(pattern[i % 4]); k = int(t * SR); out[k:k + len(s)] += s[:n - k]
        t += 0.8; i += 1
    scale = [1, 9 / 8, 5 / 4, 3 / 2, 5 / 3, 2]         # Mohanam: S R2 G3 P D2 S'
    t = 1.2
    while t < dur - 1.0:
        f = base * 4 * rnd.choice(scale) / 2
        d = rnd.choice([0.6, 0.9, 1.2])
        tt = np.arange(int(d * SR)) / SR
        vib = np.sin(2 * math.pi * f * tt + 0.004 * f * np.sin(2 * math.pi * 5 * tt))
        env = np.minimum(1, tt * 8) * np.exp(-1.5 * tt)
        s = 0.07 * env * (vib + 0.15 * np.sin(4 * math.pi * f * tt)) + 0.004 * env * np.random.default_rng(int(t * 10)).standard_normal(len(tt))
        k = int(t * SR); out[k:k + len(s)] += s[:n - k]
        t += d + rnd.choice([0, 0.2, 0.4])
    tb = np.arange(int(3 * SR)) / SR                   # bell
    bell = 0.16 * np.exp(-1.3 * tb) * (np.sin(2 * math.pi * 880 * tb) + .5 * np.sin(2 * math.pi * 2210 * tb) + .3 * np.sin(2 * math.pi * 3520 * tb))
    out[:len(bell)] += bell
    out = out[:int(dur * SR)]
    fade = np.ones_like(out); fl = int(1.5 * SR); fade[-fl:] = np.linspace(1, 0, fl)
    return out / (np.max(np.abs(out)) or 1) * 0.85 * fade


def text_layer(txt, size, col, glow="#ffcc33", maxw=1000):
    """Gold text with soft glow -> premultiplied RGBA."""
    from PIL import Image, ImageDraw, ImageFilter
    fm, fl = T.fonts_for("kannada", size)
    d0 = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    while T.mixed_len(d0, txt, "kannada", fm, fl) > maxw and size > 30:
        size -= 4; fm, fl = T.fonts_for("kannada", size)
    w = int(T.mixed_len(d0, txt, "kannada", fm, fl)) + 80
    h = int(size * 1.9)
    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    T.mixed_draw(d, 40, h * 0.7, txt, "kannada", fm, fl, glow, 6, glow)
    g = base.filter(ImageFilter.GaussianBlur(14))
    top = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d2 = ImageDraw.Draw(top)
    T.mixed_draw(d2, 40, h * 0.7, txt, "kannada", fm, fl, col, 4, "#5a2a00")
    out = Image.alpha_composite(g, top)
    a = np.asarray(out).astype(np.uint16)
    a[..., :3] = a[..., :3] * a[..., 3:4] // 255
    return a.astype(np.uint8)


def render(out, imgs, day, seed=1, dur=17.0):
    from PIL import Image
    greet, mantra, _, _ = DEITY[day]
    rnd = random.Random(seed)
    pics = []
    for p in imgs:
        im = Image.open(p).convert("RGB")
        r = max(W * 1.14 / im.width, H * 1.14 / im.height)
        im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
        pics.append(np.asarray(im))
    if len(pics) == 1:
        pics.append(pics[0])
    with tempfile.TemporaryDirectory(prefix="divine_") as tmp:
        tmp = Path(tmp)
        mu = music(dur, seed)
        T.write_wav(tmp / "m.wav", np.stack([mu, mu], 1))
        g_top = text_layer(greet, 96, "#fff3c4")
        g_man = text_layer(mantra, 84, "#ffffff")
        cta = T.caption_card("ಕಾಮೆಂಟ್ ಮಾಡಿ", f"ಕಾಮೆಂಟ್‌ನಲ್ಲಿ ಬರೆಯಿರಿ: {mantra}", "kannada", "#c77800")
        # sparkle sprite
        yy, xx = np.mgrid[-24:25, -24:25]
        rr = np.sqrt(xx ** 2 + yy ** 2)
        spark = np.clip(1.6 * np.exp(-(rr / 7) ** 2) + 0.5 * np.exp(-((np.abs(xx) * np.abs(yy) + 1) / 6)), 0, 1)
        parts = [[rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(25, 70), rnd.uniform(0, 6.28), rnd.uniform(.4, 1)]
                 for _ in range(70)]
        n = int(dur * FPS)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", str(tmp / "m.wav"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out)]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        half = dur / 2
        for fi in range(n):
            t = fi / FPS
            def cam(pic, p, zoom_in=True):
                ph, pw = pic.shape[:2]
                z = (1.0 + 0.12 * p) if zoom_in else (1.12 - 0.12 * p)       # 1.0 .. 1.12 of the 1.14x picture
                cw = int(W * 1.14 / z); ch = int(H * 1.14 / z)
                cw = min(cw, pw); ch = min(ch, ph)
                x0 = (pw - cw) // 2 + int((pw - cw) * 0.15 * math.sin(p * 1.5)); y0 = int((ph - ch) * (0.35 - 0.2 * p))
                x0 = max(0, min(pw - cw, x0)); y0 = max(0, min(ph - ch, y0))
                return np.asarray(Image.fromarray(pic[y0:y0 + ch, x0:x0 + cw]).resize((W, H), Image.BILINEAR))
            if t < half - 0.6:
                fr = cam(pics[0], t / half)
            elif t > half + 0.6:
                fr = cam(pics[1], (t - half) / half, zoom_in=False)
            else:
                k = (t - (half - 0.6)) / 1.2
                a = cam(pics[0], t / half).astype(np.uint16); b = cam(pics[1], 0.0, zoom_in=False).astype(np.uint16)
                fr = ((a * (1 - k) + b * k)).astype(np.uint8)
            fr = np.ascontiguousarray(fr)
            if t < 0.8:                                            # fade in from black
                fr = (fr.astype(np.float32) * (t / 0.8)).astype(np.uint8)
            # sparkles (additive)
            f32 = fr.astype(np.int16)
            for p in parts:
                y = (p[1] - p[2] * t) % H; x = p[0] + 18 * math.sin(t * 1.3 + p[3])
                tw = (0.5 + 0.5 * math.sin(t * 4 + p[3])) * p[4]
                xi, yi = int(x), int(y)
                if 24 <= xi < W - 25 and 24 <= yi < H - 25:
                    add = (spark * 255 * tw)[..., None] * np.array([1.0, 0.85, 0.45])
                    f32[yi - 24:yi + 25, xi - 24:xi + 25] += add.astype(np.int16)
            fr = np.clip(f32, 0, 255).astype(np.uint8)
            # text
            a1 = min(1.0, max(0.0, (t - 0.6) * 2))
            if a1 > 0:
                lay = g_top.copy(); lay = (lay.astype(np.float32) * a1).astype(np.uint8)
                T.blit(fr, lay, (W - lay.shape[1]) // 2, 250)
            if t < dur - 3.4:
                a2 = min(1.0, max(0.0, (t - 2.2) * 1.5))
                if a2 > 0:
                    lay = (g_man.astype(np.float32) * a2).astype(np.uint8)
                    T.blit(fr, lay, (W - lay.shape[1]) // 2, 1430)
            else:
                pop = min(1.0, (t - (dur - 3.4)) * 5)
                T.blit(fr, cta, 30, 1380 + int((1 - pop) * 40))
            if t > dur - 0.8:
                fr = (fr.astype(np.float32) * max(0.0, (dur - t) / 0.8)).astype(np.uint8)
            ff.stdin.write(fr.tobytes())
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return dur


def make_divine_video(g, cfg, state, lang_key):
    from datetime import datetime, timedelta
    day = (datetime.utcnow() + timedelta(hours=5, minutes=30)).strftime("%a")
    greet, mantra, tags, prompts = DEITY[day]
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    with tempfile.TemporaryDirectory(prefix="divinek_") as tmp:
        tmp = Path(tmp)
        imgs = []
        seed0 = random.randint(1, 10 ** 6)
        for i, p in enumerate(prompts):
            png = tmp / f"d{i}.png"
            if g.make_image(cfg, {"image_prompt": p + ", " + STYLE, "keywords": "temple"}, png, seed0 + i, tmp):
                imgs.append(png)
        if not imgs:
            raise RuntimeError("no free AI picture available right now - devotional video skipped (no blank video)")
        dur = render(tmp / "final.mp4", imgs, day, seed=seed0)
        title = f"{greet} 🙏 {mantra}"
        name = g.safe_filename(f"{title} #shorts {tags.split()[0]} #devotional"[:95])
        script = {"title": title, "description": f"{greet} 🙏\n{mantra}\nಕಾಮೆಂಟ್‌ನಲ್ಲಿ ಬರೆಯಿರಿ: {mantra} 🙏",
                  "hashtags": tags.split() + ["#devotional", "#kannada", "#bhakti"],
                  "comment_question": f"{mantra} 🙏", "mood": "hope"}
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang_key)
        finals = []
        for od in out_dirs:
            od.mkdir(parents=True, exist_ok=True)
            part = Path(tempfile.gettempdir()) / f"divine_partial_{random.randint(1, 10 ** 9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part)
            dst = od / f"{name}.mp4"
            shutil.move(str(part), str(dst))
            finals.append(dst)
    g.log(f"Devotional video ready ({dur:.0f}s, {len(imgs)} AI picture(s)): {finals[0].name if finals else '-'}")
    return (finals[0] if finals else None), dur


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "divine_test.mp4"
    day = sys.argv[2] if len(sys.argv) > 2 else "Sun"
    imgs = sys.argv[3:] or []
    print("done", render(out, imgs, day, seed=4))
