#!/usr/bin/env python3
"""AETHRION - "Nutty & Bruno" original 2D cartoon series, made 100% by code (no Gemini video, no AI video,
no copyrighted characters, music + sound effects synthesized). Wordless slapstick -> works on both channels.

Every episode = setting x stolen item x slapstick hit x kind ending (6 x 4 x 3 x 3 = 216 combinations), never
the same combination twice in a row. Title + lesson card in the channel language (Kannada India / English USA).

Called from generate.py:  cartoon.make_cartoon_video(g, cfg, state, lang_key)
Test on a computer:       python3 cartoon.py out.mp4 [kannada|english] [seed]
"""
import json
import math
import random
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
import cairocffi as cairo

W, H, FPS, DUR = 1080, 1920, 30, 18.0
GROUND = 1480
SFX_FONT = "Sans"

SETTINGS = ["day", "sunset", "snow", "rainbow"]
ITEMS = ["bone", "ball", "sandwich", "cupcake", "cookie", "slipper"]
HITS = ["acorns", "apples", "bucket"]
ENDINGS = ["gift", "sorry", "play"]

ITEM_NAME = {"english": {"bone": "Bone", "ball": "Ball", "sandwich": "Sandwich", "cupcake": "Cupcake",
                         "cookie": "Cookie", "slipper": "Slipper"},
             "kannada": {"bone": "ಮೂಳೆ", "ball": "ಚೆಂಡು", "sandwich": "ಸ್ಯಾಂಡ್‌ವಿಚ್", "cupcake": "ಕಪ್‌ಕೇಕ್",
                         "cookie": "ಬಿಸ್ಕತ್ತು", "slipper": "ಚಪ್ಪಲಿ"}}
TEXT = {
    "english": {"series": "Nutty & Bruno", "ep": "The {item} Heist",
                "moral": {"gift": "Friends share!", "sorry": "Sorry is a magic word!", "play": "Play together, laugh together!"},
                "cta": "Like  |  Share  |  Follow", "next": "New episode every day!",
                "title": "Nutty & Bruno: The {item} Heist {emoji}",
                "question": {"gift": "What would YOU share with your best friend?",
                             "sorry": "Who do you need to say sorry to today?",
                             "play": "What's your favourite game to play with a friend?"}},
    "kannada": {"series": "ನಟ್ಟಿ ಮತ್ತು ಬ್ರೂನೋ", "ep": "{item} ಕಳ್ಳತನ!",
                "moral": {"gift": "ಸ್ನೇಹಿತರು ಹಂಚಿಕೊಳ್ಳುತ್ತಾರೆ!", "sorry": "ಕ್ಷಮಿಸಿ ಅನ್ನೋದು ಮ್ಯಾಜಿಕ್ ಪದ!",
                          "play": "ಜೊತೆಯಾಗಿ ಆಡೋಣ, ಜೊತೆಯಾಗಿ ನಗೋಣ!"},
                "cta": "ಲೈಕ್  |  ಶೇರ್  |  ಫಾಲೋ", "next": "ಪ್ರತಿದಿನ ಹೊಸ ಕಥೆ!",
                "title": "ನಟ್ಟಿ ಮತ್ತು ಬ್ರೂನೋ: {item} ಕಳ್ಳತನ {emoji}",
                "question": {"gift": "ನಿಮ್ಮ ಬೆಸ್ಟ್ ಫ್ರೆಂಡ್ ಜೊತೆ ನೀವು ಏನು ಹಂಚಿಕೊಳ್ತೀರಾ?",
                             "sorry": "ಇವತ್ತು ನೀವು ಯಾರಿಗೆ 'ಸಾರಿ' ಹೇಳಬೇಕು?",
                             "play": "ಸ್ನೇಹಿತರ ಜೊತೆ ನಿಮ್ಮ ನೆಚ್ಚಿನ ಆಟ ಯಾವುದು?"}},
}
EMOJI = {"bone": "🦴", "ball": "⚽", "sandwich": "🥪", "cupcake": "🧁", "cookie": "🍪", "slipper": "🩴"}
FONT_FILES = {"kannada": ["/usr/share/fonts/truetype/noto/NotoSansKannada-Bold.ttf",
                          "/System/Library/Fonts/Supplemental/Kannada Sangam MN.ttc"],
              "english": ["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                          "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                          "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]}

EP = {}       # the current episode (setting, item, hit, ending, lang, seed) - set by render()


# ------------------------------------------------------------------ helpers
def clamp(v, a=0.0, b=1.0): return max(a, min(b, v))
def seg(t, a, b): return clamp((t - a) / (b - a))
def ease(p): return p * p * (3 - 2 * p)
def lerp(a, b, p): return a + (b - a) * p
def rgb(h): h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))

def ellipse(c, x, y, rx, ry, rot=0.0):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(rx, ry); c.arc(0, 0, 1, 0, 2 * math.pi); c.restore()

def fill(c, col, outline=True, lw=6):
    c.set_source_rgb(*rgb(col))
    if outline:
        c.fill_preserve(); c.set_source_rgb(*rgb("#2b1d14")); c.set_line_width(lw); c.stroke()
    else:
        c.fill()

def rrect(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()

def sfx(c, s, x, y, size, col="#ffffff", outline="#2b1d14", lw=10, rot=0.0):
    """Sound-effect words (BONK!, Z, !) - Latin letters only, drawn with cairo."""
    c.save(); c.translate(x, y); c.rotate(rot)
    c.select_font_face(SFX_FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD); c.set_font_size(size)
    xb, yb, ew, eh, _, _ = c.text_extents(s); c.move_to(-ew / 2 - xb, -yb - eh / 2)
    c.text_path(s); c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_source_rgb(*rgb(outline)); c.set_line_width(lw); c.stroke_preserve()
    c.set_source_rgb(*rgb(col)); c.fill(); c.restore()

def font_file(lang):
    for f in FONT_FILES.get(lang, []) + FONT_FILES["english"]:
        if Path(f).exists():
            return f
    return None

def text_card(lines, lang, box_col, width=940):
    """Rounded card with centred lines (any script, shaped with PIL/raqm) -> cairo surface."""
    from PIL import Image, ImageDraw, ImageFont, features
    layout = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    ff = font_file(lang)
    rows = []
    for (txt, size, col, stroke) in lines:
        f = ImageFont.truetype(ff, size, layout_engine=layout) if ff else ImageFont.load_default()
        while f.getbbox(txt)[2] - f.getbbox(txt)[0] > width - 80 and size > 30:
            size -= 4; f = ImageFont.truetype(ff, size, layout_engine=layout)
        rows.append((txt, f, col, stroke, size))
    hgt = 70 + sum(int(r[4] * 1.45) for r in rows)
    img = Image.new("RGBA", (width, hgt), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([5, 5, width - 6, hgt - 6], 55, fill=box_col, outline="#2b1d14", width=10)
    y = 40
    for txt, f, col, stroke, size in rows:
        bb = d.textbbox((0, 0), txt, font=f, stroke_width=stroke)
        d.text(((width - (bb[2] - bb[0])) / 2 - bb[0], y - bb[1] + (size * 1.45 - (bb[3] - bb[1])) / 2), txt, font=f,
               fill=col, stroke_width=stroke, stroke_fill="#2b1d14")
        y += int(size * 1.45)
    data = bytearray(img.tobytes("raw", "BGRa"))
    return cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, width, hgt), data

# ------------------------------------------------------------------ scenery
PALETTE = {
    "day":     dict(sky=("#7fd3ff", "#d6f3ff"), sun=(180, 300, "#ffe066"), hills=("#9be37b", "#8bd86a"), grass="#6cc24a", tuft="#58b03a", leaf=("#3fa34d", "#4cb85c", "#52c463", "#5ccf6c")),
    "sunset":  dict(sky=("#ff9a62", "#ffd9a0"), sun=(200, 820, "#fff0a8"), hills=("#c88b5a", "#b97c4f"), grass="#7cae4a", tuft="#6a9a3c", leaf=("#3d8a45", "#47984f", "#4fa457", "#58ad60")),
    "snow":    dict(sky=("#a9cfee", "#eaf5ff"), sun=(180, 300, "#fff6c9"), hills=("#ffffff", "#f1f7ff"), grass="#f6fbff", tuft="#d9e8f5", leaf=("#2f7d4a", "#378a52", "#3f965a", "#47a062")),
    "rainbow": dict(sky=("#8fc6ef", "#dff0ff"), sun=(900, 260, "#ffe066"), hills=("#8fd477", "#7fcb66"), grass="#62b944", tuft="#4f9f34", leaf=("#3fa34d", "#4cb85c", "#52c463", "#5ccf6c")),
}

def make_background(setting):
    P = PALETTE[setting]
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, GROUND)
    g.add_color_stop_rgb(0, *rgb(P["sky"][0])); g.add_color_stop_rgb(1, *rgb(P["sky"][1])); c.set_source(g); c.paint()
    if setting == "rainbow":
        for k, col in enumerate(("#ff595e", "#ff924c", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93")):
            c.arc(540, 1300, 760 - k * 34, math.pi, 2 * math.pi); c.set_line_width(34); c.set_source_rgba(*rgb(col), 0.55); c.stroke()
    sx, sy, sc = P["sun"]
    c.set_source_rgb(*rgb(sc)); c.arc(sx, sy, 95, 0, 2 * math.pi); c.fill()
    if setting != "sunset":
        for i in range(12):
            a = i * math.pi / 6; c.set_line_width(14); c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.move_to(sx + 120 * math.cos(a), sy + 120 * math.sin(a)); c.line_to(sx + 160 * math.cos(a), sy + 160 * math.sin(a))
            c.set_source_rgb(*rgb(sc)); c.stroke()
    for hx, r, col in ((150, 420, P["hills"][0]), (820, 520, P["hills"][1])):
        c.arc(hx, GROUND + 120, r, math.pi, 2 * math.pi); c.set_source_rgb(*rgb(col)); c.fill()
    c.rectangle(0, GROUND, W, H - GROUND); c.set_source_rgb(*rgb(P["grass"])); c.fill()
    rnd = random.Random(3)
    for _ in range(140):
        x, y = rnd.uniform(0, W), rnd.uniform(GROUND + 30, H - 40)
        c.set_source_rgb(*rgb(P["tuft"])); c.set_line_width(5); c.set_line_cap(cairo.LINE_CAP_ROUND)
        for d in (-10, 0, 10):
            c.move_to(x, y); c.line_to(x + d, y - 22); c.stroke()
    if setting == "rainbow":                                                     # puddles after the rain
        for px, py, rx in ((180, 1640, 110), (760, 1740, 140)):
            ellipse(c, px, py, rx, 26); c.set_source_rgba(*rgb("#7fb8e6"), 0.85); c.fill()
    elif setting != "snow":
        for fx, fy, col in ((90, 1640, "#ff6b9d"), (980, 1700, "#ffd23f"), (300, 1780, "#b388ff"), (700, 1620, "#ff8a5b")):
            for k in range(5):
                a = k * 2 * math.pi / 5; c.arc(fx + 16 * math.cos(a), fy + 16 * math.sin(a), 12, 0, 2 * math.pi)
                c.set_source_rgb(*rgb(col)); c.fill()
            c.arc(fx, fy, 9, 0, 2 * math.pi); c.set_source_rgb(*rgb("#fff3b0")); c.fill()
    # Bruno's dog house
    c.move_to(30, GROUND); c.line_to(30, GROUND - 210); c.line_to(150, GROUND - 320); c.line_to(270, GROUND - 210); c.line_to(270, GROUND)
    c.close_path(); fill(c, "#e85d4a")
    c.move_to(10, GROUND - 200); c.line_to(150, GROUND - 340); c.line_to(290, GROUND - 200); c.set_line_width(26)
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_source_rgb(*rgb("#ffffff" if setting == "snow" else "#7a3b2e")); c.stroke()
    c.arc(150, GROUND - 90, 70, math.pi, 2 * math.pi); c.line_to(220, GROUND); c.line_to(80, GROUND); c.close_path()
    c.set_source_rgb(*rgb("#3b1f17")); c.fill()
    sfx(c, "BRUNO", 150, GROUND - 235, 38, "#fff3b0", "#7a3b2e", 6)
    s.flush(); return s

def draw_tree_trunk(c):
    c.move_to(790, GROUND + 10); c.curve_to(810, 1100, 805, 900, 815, 640); c.line_to(905, 640)
    c.curve_to(905, 900, 900, 1100, 930, GROUND + 10); c.close_path(); fill(c, "#8b5a3c")
    c.set_source_rgb(*rgb("#6e432b")); c.set_line_width(5)
    for y in (900, 1080, 1260):
        c.move_to(830, y); c.curve_to(850, y - 20, 870, y + 10, 885, y - 10); c.stroke()
    c.arc(860, 1150, 26, 0, 2 * math.pi); c.set_source_rgb(*rgb("#3b1f17")); c.fill()

def draw_canopy(c, t, bucket_tipped=0.0):
    P = PALETTE[EP["setting"]]; sway = math.sin(t * 1.3) * 6
    for (x, y, r), col in zip(((860, 560, 230), (700, 640, 150), (1010, 650, 150), (790, 430, 150), (950, 440, 150), (870, 330, 130)),
                              (P["leaf"][0], P["leaf"][1], P["leaf"][1], P["leaf"][2], P["leaf"][2], P["leaf"][3])):
        c.arc(x + sway, y, r, 0, 2 * math.pi); fill(c, col)
        if EP["setting"] == "snow":
            c.arc(x + sway, y - r * 0.55, r * 0.55, math.pi * 1.1, math.pi * 1.9); c.set_line_width(30)
            c.set_source_rgb(1, 1, 1); c.stroke()
    if EP["hit"] == "acorns":
        for (x, y) in ((760, 560), (900, 520), (980, 640), (830, 690), (700, 620), (930, 380)):
            draw_acorn(c, x + sway, y, 0.8)
    elif EP["hit"] == "apples":
        for (x, y) in ((760, 560), (900, 520), (980, 640), (830, 690), (700, 620), (930, 380)):
            draw_apple(c, x + sway, y, 0.8)
    else:                                                                        # water bucket on a branch
        c.save(); c.translate(705 + sway, 745); c.rotate(-bucket_tipped * 1.9)
        c.move_to(-45, -70); c.line_to(45, -70); c.line_to(35, 0); c.line_to(-35, 0); c.close_path(); fill(c, "#7d8fa3")
        ellipse(c, 0, -70, 45, 12); fill(c, "#4aa3ff" if bucket_tipped < 0.3 else "#5b6c80", lw=4)
        c.restore()

def draw_acorn(c, x, y, s=1.0, rot=0.0):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(s, s)
    ellipse(c, 0, 8, 17, 21); fill(c, "#c98b4b", lw=4)
    ellipse(c, 0, -8, 21, 12); fill(c, "#7a4a28", lw=4)
    c.move_to(0, -18); c.line_to(3, -30); c.set_line_width(5); c.set_source_rgb(*rgb("#5a3418")); c.stroke()
    c.restore()

def draw_apple(c, x, y, s=1.0, rot=0.0):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(s, s)
    c.arc(-9, 4, 19, 0, 2 * math.pi); c.arc(9, 4, 19, 0, 2 * math.pi); fill(c, "#e63946", lw=4)
    c.move_to(0, -12); c.line_to(2, -28); c.set_line_width(5); c.set_source_rgb(*rgb("#5a3418")); c.stroke()
    ellipse(c, 12, -24, 11, 6, -0.5); fill(c, "#52c463", lw=3)
    c.restore()

def draw_flower(c, x, y, s=1.0):
    c.save(); c.translate(x, y); c.scale(s, s)
    c.move_to(0, 0); c.line_to(0, 50); c.set_line_width(6); c.set_source_rgb(*rgb("#3fa34d")); c.stroke()
    for k in range(6):
        a = k * math.pi / 3; ellipse(c, 18 * math.cos(a), 18 * math.sin(a), 14, 10, a); fill(c, "#ff6b9d", lw=3)
    c.arc(0, 0, 10, 0, 2 * math.pi); fill(c, "#ffd23f", lw=3)
    c.restore()

def draw_item(c, kind, x, y, s=1.0, rot=0.0):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(s, s)
    if kind == "bone":
        rrect(c, -55, -13, 110, 26, 12)
        for bx in (-55, 55):
            for by in (-14, 14):
                c.new_sub_path(); c.arc(bx, by, 18, 0, 2 * math.pi)
        c.set_fill_rule(cairo.FILL_RULE_WINDING); fill(c, "#fffaf0", lw=5)
    elif kind == "ball":
        c.arc(0, 0, 34, 0, 2 * math.pi); fill(c, "#ff4d4d", lw=5)
        c.move_to(-34, 0); c.curve_to(-12, -16, 12, 16, 34, 0); c.set_line_width(8); c.set_source_rgb(1, 1, 1); c.stroke()
    elif kind == "sandwich":
        for dy, col in ((14, "#e9b872"), (4, "#7bc96f"), (-4, "#e63946"), (-14, "#e9b872")):
            c.move_to(-55, dy); c.line_to(55, dy); c.line_to(0, dy - 34); c.close_path(); fill(c, col, lw=4)
    elif kind == "cupcake":
        c.move_to(-30, 0); c.line_to(30, 0); c.line_to(22, 34); c.line_to(-22, 34); c.close_path(); fill(c, "#ff9aa2", lw=4)
        c.arc(-14, -6, 18, 0, 2 * math.pi); c.arc(14, -6, 18, 0, 2 * math.pi); c.arc(0, -22, 20, 0, 2 * math.pi)
        c.set_fill_rule(cairo.FILL_RULE_WINDING); fill(c, "#fff3e6", lw=4)
        c.arc(0, -44, 8, 0, 2 * math.pi); fill(c, "#e63946", lw=3)
    elif kind == "cookie":
        c.arc(0, 0, 38, 0, 2 * math.pi); fill(c, "#d9a05b", lw=5)
        for (dx, dy) in ((-14, -10), (12, -16), (6, 10), (-10, 16), (20, 6)):
            c.arc(dx, dy, 5, 0, 2 * math.pi); c.set_source_rgb(*rgb("#5a3418")); c.fill()
    else:  # slipper
        ellipse(c, 0, 0, 62, 24); fill(c, "#4aa3ff", lw=5)
        c.move_to(-10, -18); c.curve_to(0, -40, 25, -40, 30, -12); c.set_line_width(10); c.set_source_rgb(*rgb("#ffd23f")); c.stroke()
    c.restore()

# ------------------------------------------------------------------ characters
def draw_bruno(c, x, t, mode, run_phase=0.0, eye_open=0.0, dizzy=0.0, smile=0.0, squash=0.0, wag=0.0, wet=0.0, hop=0.0):
    c.save(); c.translate(x, GROUND - hop)
    if mode == "sleep":
        breath = math.sin(t * 2 * math.pi / 2.2) * 0.03
        c.translate(0, 60); c.scale(1 + breath, 1 - breath)
    sq = squash
    c.scale(1 + 0.25 * sq, 1 - 0.25 * sq)
    c.save(); c.translate(-125, -150); c.rotate(-0.5 + wag)
    c.move_to(0, 0); c.curve_to(-30, -40, -50, -70, -40, -110); c.set_line_width(26); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_source_rgb(*rgb("#2b1d14")); c.stroke_preserve(); c.set_line_width(16); c.set_source_rgb(*rgb("#c47a3f")); c.stroke(); c.restore()
    if mode != "sleep":
        for i, lx in enumerate((-85, -55, 70, 100)):
            sw = math.sin(run_phase + (i % 2) * math.pi + (i // 2) * 0.6) * (0.75 if mode == "run" else 0.0)
            c.save(); c.translate(lx, -95); c.rotate(sw)
            rrect(c, -17, 0, 34, 100, 15); fill(c, "#a8622f" if i in (0, 2) else "#c47a3f"); c.restore()
    ellipse(c, 0, -135, 145, 78); fill(c, "#c47a3f")
    ellipse(c, 15, -110, 95, 40); fill(c, "#f2c99a", outline=False)
    ellipse(c, -60, -160, 40, 28, 0.3); fill(c, "#8f4f22", outline=False)
    hy = -215 if mode != "sleep" else -175
    hr = 0.35 if mode == "sleep" else (math.sin(t * 25) * 0.05 if mode == "run" else 0.0)
    c.save(); c.translate(140, hy); c.rotate(hr)
    rrect(c, -55, 40, 80, 22, 10); fill(c, "#e63946", lw=5)
    c.arc(0, 0, 82, 0, 2 * math.pi); fill(c, "#c47a3f")
    ellipse(c, 65, 25, 52, 36); fill(c, "#f2c99a")
    ellipse(c, 105, 10, 15, 12); fill(c, "#2b1d14", outline=False)
    c.arc(100, 5, 4, 0, 2 * math.pi); c.set_source_rgb(1, 1, 1); c.fill()
    c.set_source_rgb(*rgb("#2b1d14")); c.set_line_width(5); c.set_line_cap(cairo.LINE_CAP_ROUND)
    if smile > 0.5:
        c.move_to(40, 38); c.curve_to(60, 70, 95, 70, 110, 40); c.close_path()
        c.set_source_rgb(*rgb("#7a1f1f")); c.fill_preserve(); c.set_source_rgb(*rgb("#2b1d14")); c.stroke()
        ellipse(c, 78, 55, 14, 8); c.set_source_rgb(*rgb("#ff7b8a")); c.fill()
    elif mode == "run":
        ellipse(c, 80, 48, 22, 16); c.set_source_rgb(*rgb("#7a1f1f")); c.fill()
    else:
        c.move_to(60, 45); c.curve_to(72, 52, 85, 52, 96, 44); c.stroke()
    ex, ey = 25, -20
    if dizzy > 0:
        c.save(); c.translate(ex, ey); c.set_source_rgb(*rgb("#2b1d14")); c.set_line_width(5)
        for k in range(30):
            a = k * 0.5 + t * 14; r = 2 + k * 0.6
            (c.move_to if k == 0 else c.line_to)(r * math.cos(a), r * math.sin(a))
        c.stroke(); c.restore()
    elif eye_open <= 0.05:
        c.move_to(ex - 18, ey); c.curve_to(ex - 8, ey + 12, ex + 8, ey + 12, ex + 18, ey)
        c.set_line_width(6); c.set_source_rgb(*rgb("#2b1d14")); c.stroke()
    else:
        big = 1.0 + 0.4 * clamp(eye_open - 1.0, 0, 1)
        ellipse(c, ex, ey, 20 * big, 24 * big * min(1, eye_open)); fill(c, "#ffffff", lw=4)
        c.arc(ex + 6, ey + 2, 10 * big, 0, 2 * math.pi); c.set_source_rgb(*rgb("#2b1d14")); c.fill()
        c.arc(ex + 9, ey - 3, 3.5, 0, 2 * math.pi); c.set_source_rgb(1, 1, 1); c.fill()
    ellipse(c, -35, 5, 32, 62, 0.35 + (math.sin(t * 22) * 0.4 if mode == "run" else 0)); fill(c, "#8f4f22")
    c.restore()
    if wet > 0:                                                                  # dripping wet after the bucket
        for k in range(6):
            p = ((t * 1.4) + k / 6) % 1
            dx = -120 + k * 55; dy = -230 + p * 200
            ellipse(c, dx, dy, 8, 13); c.set_source_rgba(*rgb("#4aa3ff"), (1 - p) * wet); c.fill()
    c.restore()
    return (x + 140 * (1 + 0.25 * sq), GROUND - hop + hy * (1 - 0.25 * sq) + (60 if mode == "sleep" else 0))

def draw_nutty(c, x, y, facing, t, hop=0.0, holding=None, grin=0.0, run=False, climb=False, laugh=0.0, wave_=0.0):
    c.save(); c.translate(x, y - hop); c.scale(facing * 1.15, 1.15)
    if climb:
        c.rotate(-0.25)
    wob = math.sin(t * 9) * 0.06 + (math.sin(t * 30) * 0.08 if laugh else 0)
    c.save(); c.translate(-30, -70); c.rotate(-0.25 + wob + (math.sin(t * 20) * 0.2 if run else 0))
    ellipse(c, -40, -60, 48, 92, -0.35); fill(c, "#d9772b")
    ellipse(c, -30, -150, 42, 36, 0.4); fill(c, "#d9772b")
    ellipse(c, -36, -70, 18, 60, -0.35); fill(c, "#f3a65a", outline=False)
    c.restore()
    lp = math.sin(t * 28) * 10 if run else 0
    ellipse(c, -12 + lp, -8, 20, 10); fill(c, "#b35f1f", lw=4)
    ellipse(c, 22 - lp, -8, 20, 10); fill(c, "#b35f1f", lw=4)
    ellipse(c, 0, -68, 40, 58); fill(c, "#d9772b")
    ellipse(c, 12, -60, 22, 40); fill(c, "#fde2c4", outline=False)
    c.save(); c.translate(20, -138); c.rotate(wob)
    c.move_to(-14, -26); c.line_to(-6, -62); c.line_to(12, -30); c.close_path(); fill(c, "#d9772b", lw=4)
    c.move_to(-9, -32); c.line_to(-5, -50); c.line_to(5, -32); c.close_path(); c.set_source_rgb(*rgb("#ff9aa2")); c.fill()
    c.arc(0, 0, 40, 0, 2 * math.pi); fill(c, "#d9772b")
    ellipse(c, 26, 14, 20, 15); fill(c, "#fde2c4", outline=False)
    c.arc(44, 6, 7, 0, 2 * math.pi); c.set_source_rgb(*rgb("#2b1d14")); c.fill()
    ellipse(c, 6, 18, 9, 6); c.set_source_rgb(*rgb("#ff9aa2")); c.fill()
    rrect(c, 31, 21, 11, 13, 3); fill(c, "#ffffff", lw=3)
    if laugh:
        c.move_to(8, -10); c.curve_to(14, -22, 24, -22, 30, -10); c.set_line_width(5)
        c.set_source_rgb(*rgb("#2b1d14")); c.stroke()
    else:
        ellipse(c, 18, -10, 13, 16); fill(c, "#ffffff", lw=4)
        c.arc(22, -8, 8, 0, 2 * math.pi); c.set_source_rgb(*rgb("#2b1d14")); c.fill()
        c.arc(24, -12, 3, 0, 2 * math.pi); c.set_source_rgb(1, 1, 1); c.fill()
        if grin:
            c.move_to(4, -30); c.line_to(32, -22); c.set_line_width(5); c.set_source_rgb(*rgb("#2b1d14")); c.stroke()
    if grin or laugh:
        c.move_to(18, 26); c.curve_to(26, 36, 38, 36, 46, 26); c.set_line_width(4); c.set_source_rgb(*rgb("#2b1d14")); c.stroke()
    c.restore()
    ay = -95 if holding else -70
    ellipse(c, 32, ay + (math.sin(t * 16) * 12 if wave_ else 0), 11, 22, -0.6 if holding else 0.3); fill(c, "#b35f1f", lw=4)
    if holding == "item":
        draw_item(c, EP["item"], 38, -140, 0.85, 0.15)
    elif holding == "gift":
        gift(c, 48, -110, 1.1)
    c.restore()

def gift(c, x, y, s=1.0):
    {"acorns": draw_acorn, "apples": draw_apple}.get(EP["hit"], lambda c_, x_, y_, s_: draw_flower(c_, x_, y_ - 20, s_))(c, x, y, s)

# ------------------------------------------------------------------ effects
def zzz(c, t, x, y):
    for k in range(3):
        p = ((t * 0.6) + k / 3) % 1.0
        c.save(); c.set_source_rgba(0.17, 0.11, 0.08, 1 - p)
        c.select_font_face(SFX_FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        c.set_font_size(40 + 50 * p); c.move_to(x + 40 * p + math.sin(p * 6) * 15, y - 160 * p); c.show_text("Z"); c.restore()

def burst(c, x, y, r, col="#ffd23f"):
    c.save(); c.translate(x, y); c.move_to(r, 0)
    for k in range(1, 25):
        a = k * math.pi / 12; rr = r if k % 2 == 0 else r * 0.62
        c.line_to(rr * math.cos(a), rr * math.sin(a))
    c.close_path(); fill(c, col, lw=8); c.restore()

def stars_circle(c, x, y, t):
    for k in range(4):
        a = t * 6 + k * math.pi / 2
        sx, sy = x + 90 * math.cos(a), y + 30 * math.sin(a)
        c.save(); c.translate(sx, sy); c.rotate(t * 5); c.move_to(0, -18)
        for i in range(1, 10):
            ang = -math.pi / 2 + i * math.pi / 5; rr = 18 if i % 2 == 0 else 8
            c.line_to(rr * math.cos(ang), rr * math.sin(ang))
        c.close_path(); fill(c, "#ffd23f", lw=3); c.restore()

def heart(c, x, y, s, alpha):
    c.save(); c.translate(x, y); c.scale(s, s)
    c.move_to(0, 10); c.curve_to(-30, -15, -15, -40, 0, -22); c.curve_to(15, -40, 30, -15, 0, 10)
    c.set_source_rgba(*rgb("#ff4d6d"), alpha); c.fill(); c.restore()

def note(c, x, y, s, alpha):
    c.save(); c.translate(x, y); c.scale(s, s); c.set_source_rgba(*rgb("#2b1d14"), alpha)
    ellipse(c, 0, 0, 12, 9, -0.4); c.fill(); c.rectangle(9, -45, 5, 45); c.fill(); c.rectangle(9, -45, 22, 7); c.fill(); c.restore()

def speed_lines(c, x, y, n=5):
    c.set_source_rgba(1, 1, 1, 0.9); c.set_line_width(8); c.set_line_cap(cairo.LINE_CAP_ROUND)
    for k in range(n):
        yy = y - 60 - k * 40; c.move_to(x - 40 - (k % 2) * 30, yy); c.line_to(x - 140 - (k % 3) * 40, yy); c.stroke()

def snowfall(c, t):
    rnd = random.Random(11)
    for _ in range(70):
        x0, sp, r = rnd.uniform(0, W), rnd.uniform(60, 140), rnd.uniform(4, 9)
        y = (rnd.uniform(0, H) + t * sp) % GROUND; x = x0 + math.sin(t + x0) * 20
        c.arc(x, y, r, 0, 2 * math.pi); c.set_source_rgba(1, 1, 1, 0.9); c.fill()

# ------------------------------------------------------------------ the story
ITEM_GROUND = (600, GROUND - 26)
DROPS = [(10.6, 700), (11.2, 735), (11.8, 690)]

def frame(c, t, bg, cards):
    hit, ending = EP["hit"], EP["ending"]
    c.save()
    Z = 1.2
    c.translate(600, 1300); c.scale(Z, Z); c.translate(-600, -1300)
    if 9.95 < t < 10.45:
        k = (10.45 - t) / 0.5; c.translate(random.uniform(-22, 22) * k, random.uniform(-22, 22) * k)
    c.set_source_surface(bg, 0, 0); c.paint()
    if EP["setting"] != "snow":
        cl = (t * 25) % (W + 600) - 300
        for (cx, cy) in ((cl, 520), (cl - 650, 380)):
            for (dx, dy, r) in ((0, 0, 60), (60, -25, 70), (130, 0, 60), (65, 20, 55)):
                c.arc(cx + dx, cy + dy, r, 0, 2 * math.pi); c.set_source_rgba(1, 1, 1, 0.95); c.fill()

    nut = dict(x=960, y=GROUND, facing=-1, hop=0, holding=None, grin=0, run=False, climb=False, laugh=0, wave_=0)
    behind_tree = False
    if t < 3.0:
        behind_tree = True
        nut.update(x=lerp(980, 870, ease(seg(t, 0.8, 1.8))), grin=1 if t > 1.9 else 0, hop=abs(math.sin(t * 4)) * 6)
    elif t < 6.0:
        nut.update(x=lerp(870, 650, seg(t, 3.0, 5.8)), hop=abs(math.sin(t * math.pi * 3.3)) * 28, grin=1)
    elif t < 6.9:
        nut.update(x=650, holding="item" if t > 6.3 else None, grin=1, hop=10 if 6.3 < t < 6.5 else 0)
    elif t < 8.0:
        nut.update(x=650, holding="item", facing=1 if t > 7.5 else -1, hop=30 if 7.2 < t < 7.4 else 0)
    elif t < 8.7:
        nut.update(x=lerp(650, 845, ease(seg(t, 8.0, 8.7))), facing=1, holding="item", run=True, hop=abs(math.sin(t * 30)) * 14)
    elif t < 9.6:
        nut.update(x=845, y=lerp(GROUND, 720, ease(seg(t, 8.7, 9.6))), facing=1, holding="item", climb=True, run=True)
    elif t < 12.6:
        nut.update(x=930, y=735, facing=-1, holding="item", laugh=1 if t > 10.1 else 0, hop=abs(math.sin(t * 10)) * 8)
    elif t < 13.4:
        nut.update(x=845, y=lerp(730, GROUND, ease(seg(t, 12.6, 13.4))), facing=-1, holding="item", climb=True, run=True)
    elif t < 14.1:
        nut.update(x=lerp(845, 880, ease(seg(t, 13.4, 14.1))), facing=-1, holding="item", hop=abs(math.sin(t * 14)) * 40)
    elif t < 14.6:
        nut.update(x=880, facing=-1, holding="gift" if ending == "gift" else None, grin=1)
    else:
        bounce = abs(math.sin(t * 6)) * (60 if ending == "play" else 18)
        nut.update(x=880, facing=-1, grin=1, hop=bounce, wave_=1 if t > 15.2 else 0)

    dog = dict(x=300, mode="sleep", run_phase=0, eye_open=0, dizzy=0, smile=0, squash=0, wag=0, wet=0, hop=0)
    if 6.8 <= t < 7.7:
        dog.update(eye_open=1.0 if t < 7.2 else 1.6)
    elif 7.7 <= t < 8.2:
        dog.update(mode="stand", eye_open=1.6)
    elif 8.2 <= t < 9.95:
        p = seg(t, 8.2, 9.95)
        dog.update(mode="run", x=lerp(300, 520, p * p), run_phase=t * 26, eye_open=1.2)
    elif 9.95 <= t < 12.9:
        sq = 0.9 if t < 10.15 else 0.9 * math.exp(-(t - 10.15) * 6)
        dog.update(mode="stand", x=520, squash=sq, dizzy=1, wet=1 if (hit == "bucket" and t > 10.7) else 0)
    elif 12.9 <= t < 14.4:
        dog.update(mode="stand", x=520, eye_open=1.0, wet=0.6 if hit == "bucket" else 0)
    elif t >= 14.4:
        dog.update(mode="stand", x=520, eye_open=1.0, smile=1, wag=math.sin(t * 18) * 0.6,
                   hop=abs(math.sin(t * 6 + 1.5)) * 50 if ending == "play" else 0)

    in_tree = 9.0 <= t < 13.0
    if behind_tree:
        draw_nutty(c, t=t, **nut)
    draw_tree_trunk(c)
    if t < 6.3:
        draw_item(c, EP["item"], *ITEM_GROUND)
    if t >= 14.4:
        draw_item(c, EP["item"], 735, GROUND - 26)
        if ending == "gift":
            gift(c, 815, GROUND - 26, 1.1)
    head = draw_bruno(c, t=t, **dog)
    if not behind_tree and not in_tree:
        draw_nutty(c, t=t, **nut)
    tip = ease(seg(t, 10.1, 10.5)) if hit == "bucket" else 0
    draw_canopy(c, t, tip)
    if in_tree:
        c.move_to(820, 745); c.curve_to(900, 735, 980, 745, 1040, 720); c.set_line_width(26)
        c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_source_rgb(*rgb("#2b1d14")); c.stroke_preserve()
        c.set_line_width(18); c.set_source_rgb(*rgb("#8b5a3c")); c.stroke()
        draw_nutty(c, t=t, **nut)
    if EP["setting"] == "snow":
        snowfall(c, t)

    if t < 6.8:
        zzz(c, t, head[0] + 40, head[1] - 80)
    if 7.2 <= t < 8.2:
        sfx(c, "!", head[0] + 20, head[1] - 170, 150, "#ff4d4d", lw=12, rot=-0.1)
    if 7.2 <= t < 7.9:
        sfx(c, "?!", 650, GROUND - 330, 90, "#ffd23f", lw=10)
    if 8.2 <= t < 9.95:
        speed_lines(c, dog["x"] - 120, GROUND - 60)
    if 9.95 <= t < 11.0:
        k = seg(t, 9.95, 10.15)
        burst(c, 760, GROUND - 330, 160 * k + 1)
        sfx(c, "BONK!", 760, GROUND - 330, 95 * k + 1, "#ff4d4d", lw=12, rot=-0.15)
    if 10.15 <= t < 12.9:
        stars_circle(c, head[0], head[1] - 95, t)
    if hit in ("acorns", "apples"):
        drawer = draw_acorn if hit == "acorns" else draw_apple
        for t0, ax in DROPS:
            if t0 <= t < t0 + 0.75:
                p = seg(t, t0, t0 + 0.45)
                ay = lerp(650, head[1] - 80, p * p)
                if t > t0 + 0.45:
                    ay = head[1] - 80 - math.sin((t - t0 - 0.45) / 0.3 * math.pi) * 80; ax += (t - t0 - 0.45) * 300
                drawer(c, ax, ay, 1.2, t * 8)
                if t0 + 0.42 < t < t0 + 0.6:
                    sfx(c, "TOK!" if hit == "acorns" else "BOP!", ax + 70, head[1] - 210, 55, "#ffffff", "#7a4a28", 8)
    elif 10.35 <= t < 11.6:                                                     # SPLASH from the bucket
        p = seg(t, 10.35, 10.75)
        for k in range(16):
            a = -math.pi / 2 + (k - 8) * 0.12
            dx = 700 + (head[0] - 700) * p + math.cos(a) * 60 * (k % 3)
            dy = 760 + (head[1] - 100 - 760) * p + (k % 4) * 25
            ellipse(c, dx, dy, 10, 16); c.set_source_rgba(*rgb("#4aa3ff"), 0.9); c.fill()
        if t > 10.7:
            sfx(c, "SPLASH!", head[0], head[1] - 220, 70, "#4aa3ff", lw=10, rot=0.1)
    if 10.2 <= t < 12.6:
        sfx(c, "hee hee!", 690, 640 + math.sin(t * 12) * 6, 52, "#ffd23f", lw=8)
    if ending == "sorry" and 14.1 <= t < 15.4:
        rrect(c, 760, GROUND - 430, 250, 110, 40); fill(c, "#ffffff")
        sfx(c, "Sorry!", 885, GROUND - 375, 54, "#ff8a3d", "#2b1d14", 6)
    if t >= 14.4:
        for k in range(3):
            p = ((t - 14.4) * 0.5 + k / 3) % 1
            if ending == "play":
                note(c, 560 + k * 110 + math.sin(p * 8) * 20, head[1] - 120 - p * 260, 1.4, 1 - p)
            else:
                heart(c, 560 + k * 70 + math.sin(p * 8) * 20, head[1] - 120 - p * 260, 1.6, 1 - p)
    c.restore()

    if t < 2.2:                                                                  # title card
        c.save(); c.set_source_surface(cards["title"][0], (W - cards["title"][0].get_width()) / 2, 150)
        c.paint_with_alpha(1 - seg(t, 1.6, 2.2)); c.restore()
    if t >= 15.4:                                                                # lesson + follow card
        c.save(); c.set_source_surface(cards["end"][0], (W - cards["end"][0].get_width()) / 2, 160)
        c.paint_with_alpha(seg(t, 15.4, 16.0)); c.restore()

# ------------------------------------------------------------------ sound (synthesized - no copyright)
SR = 44100
def tone(f, d, amp=0.3, decay=6.0, kind="pluck"):
    n = int(SR * d); tt = np.arange(n) / SR
    w = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(4 * np.pi * f * tt) + 0.15 * np.sin(6 * np.pi * f * tt)) if kind == "pluck" \
        else np.sin(2 * np.pi * f * tt)
    return amp * w * np.exp(-decay * tt)

def sweep(f0, f1, d, amp=0.4, vib=0.0):
    n = int(SR * d); tt = np.arange(n) / SR
    f = np.linspace(f0, f1, n) * (1 + vib * np.sin(2 * np.pi * 18 * tt))
    return amp * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.linspace(1, 0.2, n)

def noise(d, amp=0.2, lp=0.9, seed=1):
    n = int(SR * d); x = np.random.default_rng(seed).standard_normal(n)
    from itertools import accumulate
    y = np.fromiter(accumulate(x, lambda a, b: lp * a + (1 - lp) * b), float, n)
    return amp * y / (np.abs(y).max() + 1e-9)

def make_audio(path, seed):
    rnd = random.Random(seed)
    mix = np.zeros(int(SR * DUR) + SR)
    def put(sig, t0):
        i = int(t0 * SR); mix[i:i + len(sig)] += sig[: max(0, len(mix) - i)]
    root = rnd.choice([261.6, 293.7, 329.6, 349.2])
    scale = [1, 9 / 8, 5 / 4, 3 / 2, 5 / 3, 2, 9 / 4, 5 / 2]
    melody = [rnd.choice(scale[:6]) for _ in range(8)] * 2
    beat = 60 / rnd.choice([138, 150, 160])
    for i in range(int(DUR / beat)):
        t0 = i * beat; quiet = 0.45 if t0 < 6.8 else (0.8 if t0 < 15 else 1.0)
        put(tone(root * melody[i % len(melody)], beat * 1.6, 0.11 * quiet), t0)
        if i % 2 == 0:
            put(tone(root / 2 * (1 if (i // 8) % 2 == 0 else 1.5), beat * 2, 0.10 * quiet, 4), t0)
    for k in range(4):
        t0 = 0.3 + k * 1.65
        if t0 < 6.5:
            put(noise(0.9, 0.09, 0.985) * np.hanning(int(SR * 0.9)), t0); put(sweep(90, 70, 0.9, 0.08), t0)
    for k in range(9):
        put(tone(root * 2 * [1.25, 1.125, 1][k % 3], 0.2, 0.16, 14), 3.05 + k * 0.31)
    put(tone(880, 0.15, 0.25, 20), 6.3)
    for k, f in enumerate((523, 659, 784, 1046)):
        put(tone(f, 0.25, 0.18, 8), 7.2 + k * 0.06)
    put(noise(1.75, 0.18, 0.6, 2) * np.linspace(0.2, 1, int(SR * 1.75)), 8.2)
    for k in range(14):
        put(tone(root * 2 * (1 + (k % 4) * 0.12), 0.1, 0.1, 25), 8.0 + k * 0.12)
    put(sweep(140, 45, 0.5, 0.8), 9.95)
    put(sweep(700, 180, 0.9, 0.35, vib=0.08), 10.0)
    if EP["hit"] == "bucket":
        put(noise(0.8, 0.35, 0.4, 3) * np.linspace(1, 0, int(SR * 0.8)), 10.7)
    else:
        for t0, _ in DROPS:
            put(tone(1400 if EP["hit"] == "acorns" else 700, 0.12, 0.3, 30, "sine"), t0 + 0.45)
            put(tone(1900 if EP["hit"] == "acorns" else 520, 0.1, 0.18, 35, "sine"), t0 + 0.5)
    for k in range(6):
        put(tone(1100 + (k % 2) * 180, 0.12, 0.12, 18, "sine"), 10.3 + k * 0.16)
    for k, f in enumerate((523, 659, 784, 1046, 1318)):
        put(tone(f, 0.6, 0.15, 5), 14.4 + k * 0.08)
    mix = mix[: int(SR * DUR)]
    fade = int(SR * 0.8); mix[-fade:] *= np.linspace(1, 0, fade)
    mix = np.tanh(mix * 1.4) * 0.85
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())

# ------------------------------------------------------------------ render one episode
def episode_text(ep, lang):
    T = TEXT[lang if lang in TEXT else "english"]
    item = ITEM_NAME[lang if lang in ITEM_NAME else "english"][ep["item"]]
    return T, item

def render(out, ep, lang="english"):
    EP.clear(); EP.update(ep)
    random.seed(ep.get("seed", 7))
    T, item = episode_text(ep, lang)
    L = lang if lang in TEXT else "english"
    cards = {"title": text_card([(T["series"], 92, "#ffffff", 6), (T["ep"].format(item=item), 60, "#fff3b0", 4)], L, "#ff8a3d"),
             "end": text_card([(T["moral"][ep["ending"]], 78, "#ff8a3d", 4), (T["cta"], 56, "#ffffff", 5),
                               (T["next"], 46, "#3fa34d", 0)], L, "#ffffff")}
    out = Path(out); wav = out.with_suffix(".wav")
    make_audio(wav, ep.get("seed", 7))
    bg = make_background(ep["setting"])
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); ctx = cairo.Context(surf)
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                           "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    for i in range(int(DUR * FPS)):
        frame(ctx, i / FPS, bg, cards); surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
    ff.stdin.close(); ff.wait(); wav.unlink(missing_ok=True)
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg failed while making the cartoon")
    return out

def pick_episode(state, ch_key, month):
    """Never repeat a recent combination; snow only Dec-Feb for USA, never for India (no snow in Karnataka)."""
    done = set(state.get("cartoon_done") or [])
    settings = [s for s in SETTINGS if s != "snow"] + (["snow"] if ch_key == "usa" and month in (12, 1, 2) else [])
    combos = [(s, i, h, e) for s in settings for i in ITEMS for h in HITS for e in ENDINGS]
    recent = [x.split("|") for x in (state.get("cartoon_done") or [])[-4:]]
    r_items = {x[1] for x in recent if len(x) > 3}; r_hits = {x[2] for x in recent[-2:] if len(x) > 3}
    r_end = {x[3] for x in recent[-1:] if len(x) > 3}
    fresh = [cb for cb in combos if "|".join(cb) not in done and cb[1] not in r_items and cb[2] not in r_hits
             and cb[3] not in r_end] or [cb for cb in combos if "|".join(cb) not in done] or combos
    s, i, h, e = random.choice(fresh)
    return {"setting": s, "item": i, "hit": h, "ending": e, "seed": random.randint(1, 10 ** 6)}

# ------------------------------------------------------------------ pipeline entry (called by generate.py)
def make_cartoon_video(g, cfg, state, lang_key):
    from datetime import datetime, timedelta
    india = "India" in str(cfg.get("_ch") or "")
    lang = "kannada" if india else "english"
    month = (datetime.utcnow() + timedelta(hours=5, minutes=30)).month
    ep = pick_episode(state, "india" if india else "usa", month)
    T, item = episode_text(ep, lang)
    title = T["title"].format(item=item, emoji=EMOJI[ep["item"]])
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    with tempfile.TemporaryDirectory(prefix="cartoon_") as tmp:
        tmp = Path(tmp)
        render(tmp / "final.mp4", ep, lang)
        name = g.safe_filename(f"{title} #shorts #cartoon #funnyanimals"[:95])
        script = {"title": title,
                  "description": f"{T['series']} - {T['ep'].format(item=item)}\n{T['moral'][ep['ending']]}",
                  "hashtags": ["#cartoon", "#animation", "#funnyanimals", "#kidsvideos", "#nuttyandbruno"],
                  "comment_question": T["question"][ep["ending"]], "mood": "funny cartoon story"}
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang)
        finals = []
        for od in out_dirs:
            od.mkdir(parents=True, exist_ok=True)
            part = Path(tempfile.gettempdir()) / f"cartoon_partial_{random.randint(1, 10 ** 9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part)
            dst = od / f"{name}.mp4"
            shutil.move(str(part), str(dst))
            finals.append(dst)
    state.setdefault("cartoon_done", []).append("|".join((ep["setting"], ep["item"], ep["hit"], ep["ending"])))
    state["cartoon_done"] = state["cartoon_done"][-120:]
    g.log(f"[cartoon] {ep['setting']} / {ep['item']} / {ep['hit']} / {ep['ending']}")
    g.log(f"Cartoon ready ({DUR:.0f}s): {finals[0].name if finals else '-'}")
    return (finals[0] if finals else None), DUR


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "cartoon_test.mp4"
    lang = sys.argv[2] if len(sys.argv) > 2 else "english"
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 7
    random.seed(seed)
    ep = pick_episode({}, "india" if lang == "kannada" else "usa", 12)
    print("episode:", ep)
    render(out, ep, lang)
    print("done", out)
