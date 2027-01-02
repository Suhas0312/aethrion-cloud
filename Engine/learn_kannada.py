#!/usr/bin/env python3
"""AETHRION - "Learn Kannada" Shorts: Ajji and her grandchild teach everyday Kannada words.

One video a day per channel, the TYPE changes every day (rotation):
  story   - a tiny story that teaches 6 words           ("Learn 6 Kannada words with one story")
  theme   - 8 words on one theme (fruits, family, ...)   ("8 fruit names in Kannada")
  phrases - 6 useful sentences for a real situation      ("Kannada for an auto ride")
  quiz    - "What does this word mean?" + reveal         ("Can you guess these 5 Kannada words?")
Each word: big card (Kannada script + how to say it + English meaning), Ajji says it, the child repeats it,
the narrator says the meaning in English. Ends with "How many did you know? Comment below".

All drawing is code (cairo, same engine as the Reporter skits) - original characters, no copied art.
Words come from Gemini when it works, else from the checked word bank below (never repeated).

Test:  SKIT_FAKE_TTS=1 python3 Engine/learn_kannada.py out.mp4 theme
"""
import json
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

W, H, FPS, SR = T.W, T.H, T.FPS, T.SR
TYPES = ["story", "theme", "howsay", "phrases", "quiz"]

AJJI = dict(gender="f", skin="#d9a175", hair="bun", hair_col="#ececec", shirt="#9c2a72", style="saree",
            pants="#9c2a72", shoes="#8a3b2b", acc=["glasses", "bindi"], arms="down")
KID = dict(gender="f", skin="#e8b48a", hair="ponytail", hair_col="#1d1410", shirt="#f4c542", style="collar",
           pants="#3b6fd8", shoes="#f4f4f4", acc=[], arms="down")

# ------------------------------------------------------------------ checked word bank (original sets)
B = lambda kn, ro, en, line="": dict(kn=kn, roman=ro, en=en, line=line)
BANK = {
    "theme": [
        dict(key="fruits", title_en="8 fruit names in Kannada 🍎", title_kn="ಹಣ್ಣುಗಳ ಹೆಸರು 🍎", items=[
            B("ಸೇಬು", "sebu", "apple"), B("ಬಾಳೆಹಣ್ಣು", "baalehannu", "banana"), B("ಮಾವಿನಹಣ್ಣು", "maavinahannu", "mango"),
            B("ದ್ರಾಕ್ಷಿ", "draakshi", "grapes"), B("ಕಿತ್ತಳೆ", "kittale", "orange"), B("ಕಲ್ಲಂಗಡಿ", "kallangadi", "watermelon"),
            B("ಸೀಬೆಹಣ್ಣು", "seebehannu", "guava"), B("ಅನಾನಸ್", "ananas", "pineapple")]),
        dict(key="family", title_en="Family words in Kannada 👨‍👩‍👧", title_kn="ಕುಟುಂಬದ ಪದಗಳು 👨‍👩‍👧", items=[
            B("ಅಮ್ಮ", "amma", "mother"), B("ಅಪ್ಪ", "appa", "father"), B("ಅಜ್ಜಿ", "ajji", "grandmother"),
            B("ಅಜ್ಜ", "ajja", "grandfather"), B("ಅಣ್ಣ", "anna", "elder brother"), B("ಅಕ್ಕ", "akka", "elder sister"),
            B("ತಮ್ಮ", "tamma", "younger brother"), B("ತಂಗಿ", "tangi", "younger sister")]),
        dict(key="colours", title_en="Colours in Kannada 🌈", title_kn="ಬಣ್ಣಗಳು 🌈", items=[
            B("ಕೆಂಪು", "kempu", "red"), B("ಹಸಿರು", "hasiru", "green"), B("ನೀಲಿ", "neeli", "blue"),
            B("ಹಳದಿ", "haladi", "yellow"), B("ಬಿಳಿ", "bili", "white"), B("ಕಪ್ಪು", "kappu", "black"),
            B("ಗುಲಾಬಿ", "gulaabi", "pink"), B("ನೇರಳೆ", "nerale", "purple")]),
        dict(key="numbers", title_en="Count 1 to 8 in Kannada 🔢", title_kn="ಒಂದರಿಂದ ಎಂಟು 🔢", items=[
            B("ಒಂದು", "ondu", "one"), B("ಎರಡು", "eradu", "two"), B("ಮೂರು", "mooru", "three"), B("ನಾಲ್ಕು", "naalku", "four"),
            B("ಐದು", "aidu", "five"), B("ಆರು", "aaru", "six"), B("ಏಳು", "elu", "seven"), B("ಎಂಟು", "entu", "eight")]),
        dict(key="body", title_en="Body parts in Kannada 👀", title_kn="ದೇಹದ ಭಾಗಗಳು 👀", items=[
            B("ತಲೆ", "tale", "head"), B("ಕಣ್ಣು", "kannu", "eye"), B("ಮೂಗು", "moogu", "nose"), B("ಬಾಯಿ", "baayi", "mouth"),
            B("ಕಿವಿ", "kivi", "ear"), B("ಕೈ", "kai", "hand"), B("ಕಾಲು", "kaalu", "leg"), B("ಹಲ್ಲು", "hallu", "tooth")]),
        dict(key="kitchen", title_en="Kitchen words in Kannada ☕", title_kn="ಅಡುಗೆಮನೆ ಪದಗಳು ☕", items=[
            B("ನೀರು", "neeru", "water"), B("ಅನ್ನ", "anna", "cooked rice"), B("ಹಾಲು", "haalu", "milk"), B("ಉಪ್ಪು", "uppu", "salt"),
            B("ಸಕ್ಕರೆ", "sakkare", "sugar"), B("ಮೊಸರು", "mosaru", "curd"), B("ತುಪ್ಪ", "tuppa", "ghee"), B("ಕಾಫಿ", "kaafi", "coffee")]),
        dict(key="animals", title_en="Animal names in Kannada 🐘", title_kn="ಪ್ರಾಣಿಗಳ ಹೆಸರು 🐘", items=[
            B("ನಾಯಿ", "naayi", "dog"), B("ಬೆಕ್ಕು", "bekku", "cat"), B("ಹಸು", "hasu", "cow"), B("ಆನೆ", "aane", "elephant"),
            B("ಕುದುರೆ", "kudure", "horse"), B("ಹುಲಿ", "huli", "tiger"), B("ಕೋತಿ", "koti", "monkey"), B("ಮೀನು", "meenu", "fish")]),
        dict(key="days", title_en="Days of the week in Kannada 📅", title_kn="ವಾರದ ದಿನಗಳು 📅", items=[
            B("ಸೋಮವಾರ", "somavaara", "Monday"), B("ಮಂಗಳವಾರ", "mangalavaara", "Tuesday"), B("ಬುಧವಾರ", "budhavaara", "Wednesday"),
            B("ಗುರುವಾರ", "guruvaara", "Thursday"), B("ಶುಕ್ರವಾರ", "shukravaara", "Friday"), B("ಶನಿವಾರ", "shanivaara", "Saturday"),
            B("ಭಾನುವಾರ", "bhaanuvaara", "Sunday")]),
    ],
    "phrases": [
        dict(key="auto", title_en="Kannada for an auto ride 🛺", title_kn="ಆಟೋದಲ್ಲಿ ಮಾತಾಡಿ 🛺", items=[
            B("ಎಷ್ಟು ಆಗುತ್ತೆ?", "eshtu aagutte?", "How much will it be?"), B("ಮೀಟರ್ ಹಾಕಿ", "meter haaki", "Please put the meter on"),
            B("ಎಡಕ್ಕೆ ಹೋಗಿ", "edakke hogi", "Go left"), B("ಬಲಕ್ಕೆ ಹೋಗಿ", "balakke hogi", "Go right"),
            B("ನಿಧಾನವಾಗಿ ಹೋಗಿ", "nidhaanavaagi hogi", "Go slowly"), B("ಇಲ್ಲೇ ನಿಲ್ಲಿಸಿ", "ille nillisi", "Stop right here")]),
        dict(key="shop", title_en="Kannada for shopping 🛒", title_kn="ಅಂಗಡಿಯಲ್ಲಿ ಮಾತಾಡಿ 🛒", items=[
            B("ಇದು ಎಷ್ಟು?", "idu eshtu?", "How much is this?"), B("ತುಂಬಾ ಜಾಸ್ತಿ", "tumba jaasti", "That's too much"),
            B("ಸ್ವಲ್ಪ ಕಡಿಮೆ ಮಾಡಿ", "swalpa kadime maadi", "Reduce it a little"), B("ಒಂದು ಕೆಜಿ ಕೊಡಿ", "ondu kg kodi", "Give me one kilo"),
            B("ಚಿಲ್ಲರೆ ಇದೆಯಾ?", "chillare ideyaa?", "Do you have change?"), B("ಧನ್ಯವಾದ", "dhanyavaada", "Thank you")]),
        dict(key="meet", title_en="Say hello in Kannada 🙏", title_kn="ನಮಸ್ಕಾರ ಹೇಳಿ 🙏", items=[
            B("ನಮಸ್ಕಾರ", "namaskaara", "Hello"), B("ಹೇಗಿದ್ದೀರಾ?", "hegiddeera?", "How are you?"),
            B("ನಾನು ಚೆನ್ನಾಗಿದ್ದೀನಿ", "naanu chennaagiddeeni", "I am fine"), B("ನಿಮ್ಮ ಹೆಸರೇನು?", "nimma hesarenu?", "What is your name?"),
            B("ಊಟ ಆಯ್ತಾ?", "oota aaytaa?", "Did you eat?"), B("ಮತ್ತೆ ಸಿಗೋಣ", "matte sigona", "See you again")]),
        dict(key="hotel", title_en="Kannada at a restaurant 🍛", title_kn="ಹೋಟೆಲ್‌ನಲ್ಲಿ ಮಾತಾಡಿ 🍛", items=[
            B("ಒಂದು ಮಸಾಲೆ ದೋಸೆ", "ondu masaale dose", "One masala dosa"), B("ನೀರು ಕೊಡಿ", "neeru kodi", "Please give water"),
            B("ಖಾರ ಕಡಿಮೆ", "khaara kadime", "Less spicy"), B("ಊಟ ಚೆನ್ನಾಗಿದೆ", "oota chennaagide", "The food is good"),
            B("ಇನ್ನೊಂದು ಕಾಫಿ", "innondu kaafi", "One more coffee"), B("ಬಿಲ್ ಕೊಡಿ", "bill kodi", "Please bring the bill")]),
        dict(key="help", title_en="Kannada when you are lost 🗺️", title_kn="ದಾರಿ ಕೇಳಿ 🗺️", items=[
            B("ಬಸ್ ನಿಲ್ದಾಣ ಎಲ್ಲಿ?", "bus nildaana elli?", "Where is the bus stand?"), B("ಎಷ್ಟು ದೂರ?", "eshtu doora?", "How far?"),
            B("ನೇರವಾಗಿ ಹೋಗಿ", "neravaagi hogi", "Go straight"), B("ನನಗೆ ಗೊತ್ತಿಲ್ಲ", "nanage gottilla", "I don't know"),
            B("ಸ್ವಲ್ಪ ಸಹಾಯ ಮಾಡಿ", "swalpa sahaaya maadi", "Please help me a little"), B("ತುಂಬಾ ಧನ್ಯವಾದ", "tumba dhanyavaada", "Thank you so much")]),
    ],
    "story": [
        dict(key="slipper", title_en="Ajji's lost slipper - learn 6 Kannada words 🩴", title_kn="ಅಜ್ಜಿಯ ಚಪ್ಪಲಿ ಎಲ್ಲಿ? 🩴", items=[
            B("ಬೆಳಿಗ್ಗೆ", "beligge", "morning", "One morning, Ajji got ready to go out."),
            B("ಚಪ್ಪಲಿ", "chappali", "slipper", "But one slipper was missing!"),
            B("ಎಲ್ಲಿ?", "elli?", "where?", "She looked everywhere and asked..."),
            B("ನಾಯಿ", "naayi", "dog", "Then she saw the puppy wagging its tail."),
            B("ತೋಟ", "tota", "garden", "It ran into the garden."),
            B("ಸಿಕ್ತು!", "siktu!", "found it!", "There, under the tree... the slipper!")]),
        dict(key="rain", title_en="A rainy day - learn 6 Kannada words ☔", title_kn="ಮಳೆಯ ದಿನ ☔", items=[
            B("ಮಳೆ", "male", "rain", "Suddenly, it started to rain."),
            B("ಛತ್ರಿ", "chhatri", "umbrella", "The little girl opened her umbrella."),
            B("ಮನೆ", "mane", "house", "She ran all the way home."),
            B("ಬಿಸಿ", "bisi", "hot", "Ajji was making something hot."),
            B("ಚಹಾ", "chahaa", "tea", "A cup of ginger tea!"),
            B("ಖುಷಿ", "khushi", "happy", "Rain, tea and Ajji. So happy!")]),
        dict(key="market", title_en="A trip to the market - learn 6 Kannada words 🥕", title_kn="ಮಾರುಕಟ್ಟೆಗೆ ಹೋಗೋಣ 🥕", items=[
            B("ಮಾರುಕಟ್ಟೆ", "maarukatte", "market", "Ajji and the girl went to the market."),
            B("ತರಕಾರಿ", "tarakaari", "vegetables", "They bought fresh vegetables."),
            B("ಹೂವು", "hoovu", "flower", "And jasmine flowers for the hair."),
            B("ಚೀಲ", "cheela", "bag", "The bag got very heavy."),
            B("ದುಡ್ಡು", "duddu", "money", "Ajji counted the money carefully."),
            B("ಮನೆಗೆ", "manege", "to home", "Then they walked back home.")]),
        dict(key="cat", title_en="The naughty cat - learn 6 Kannada words 🐟", title_kn="ತುಂಟ ಬೆಕ್ಕು 🐟", items=[
            B("ಬೆಕ್ಕು", "bekku", "cat", "A naughty cat lived in the house."),
            B("ಅಡುಗೆಮನೆ", "adugemane", "kitchen", "One day it crept into the kitchen."),
            B("ಮೀನು", "meenu", "fish", "It saw a fish on the plate!"),
            B("ಓಡು", "odu", "run", "When Ajji came, it started to run."),
            B("ಹಿಡಿ", "hidi", "catch", "The girl shouted, catch it!"),
            B("ನಗು", "nagu", "laugh", "In the end, everyone had a big laugh.")]),
    ],
}

TEXT = {"india": {"intro": "Learn Kannada with Ajji", "outro": "How many did you know? Comment below!",
                  "cta": "ಕಾಮೆಂಟ್ ಮಾಡಿ", "cq": "ನಿಮಗೆ ಎಷ್ಟು ಪದ ಗೊತ್ತಿತ್ತು? 👇"},
        "usa": {"intro": "Learn Kannada with Ajji", "outro": "How many did you know? Comment below!",
                "cta": "COMMENT", "cq": "How many did you already know? 👇"}}
NARRATOR = {"india": ("en-IN-NeerjaNeural", "+0Hz"), "usa": ("en-US-JennyNeural", "+0Hz")}
AJJI_V = ("kn-IN-SapnaNeural", "-14Hz")
KID_V = ("kn-IN-SapnaNeural", "+28Hz")


# ------------------------------------------------------------------ word card
def word_card(item, idx, total, reveal=True, ask=False):
    from PIL import Image, ImageDraw
    cw, ch = W - 60, 390
    img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, cw - 4, ch - 4], 46, fill=(255, 250, 236, 245), outline=T.INK, width=8)
    d.rounded_rectangle([cw - 150, 22, cw - 26, 78], 24, fill="#8e24aa")
    fm, fl = T.fonts_for("kannada", 36)
    t = f"{idx}/{total}"
    T.mixed_draw(d, cw - 88 - T.mixed_len(d, t, "kannada", fm, fl) / 2, 62, t, "kannada", fm, fl, "#ffffff")
    # Kannada word (big)
    size = 118
    fm, fl = T.fonts_for("kannada", size)
    while T.mixed_len(d, item["kn"], "kannada", fm, fl) > cw - 120 and size > 50:
        size -= 6; fm, fl = T.fonts_for("kannada", size)
    w = T.mixed_len(d, item["kn"], "kannada", fm, fl)
    T.mixed_draw(d, cw / 2 - w / 2, 175, item["kn"], "kannada", fm, fl, "#1a7f5a", 3, "#0e4d36")
    # how to say it
    fm, fl = T.fonts_for("english", 58)
    ro = item["roman"]
    w = T.mixed_len(d, ro, "english", fm, fl)
    d.rounded_rectangle([cw / 2 - w / 2 - 26, 205, cw / 2 + w / 2 + 26, 283], 30, fill="#ffd54f", outline=T.INK, width=5)
    T.mixed_draw(d, cw / 2 - w / 2, 265, ro, "english", fm, fl, "#2b1d14")
    # meaning
    mean = ("= " + item["en"]) if reveal else ("= ?" if ask else "")
    if mean:
        size = 56
        fm, fl = T.fonts_for("english", size)
        while T.mixed_len(d, mean, "english", fm, fl) > cw - 80 and size > 30:
            size -= 4; fm, fl = T.fonts_for("english", size)
        w = T.mixed_len(d, mean, "english", fm, fl)
        T.mixed_draw(d, cw / 2 - w / 2, 352, mean, "english", fm, fl, "#c62828" if not reveal else "#333333")
    a = np.asarray(img).astype(np.uint16)
    a[..., :3] = a[..., :3] * a[..., 3:4] // 255
    return a.astype(np.uint8)


def word_card_png(item, idx, total, out_png, width=1020):
    """Word card as a normal (straight-alpha) PNG for ffmpeg overlay (used on the Sing & Learn Gemini clips)."""
    from PIL import Image
    a = word_card(item, idx, total).astype(np.uint16)
    al = a[..., 3:4]
    rgb = np.where(al > 0, np.minimum(255, a[..., :3] * 255 // np.maximum(al, 1)), 0)
    im = Image.fromarray(np.concatenate([rgb, al], 2).astype(np.uint8), "RGBA")
    if im.width != width:
        im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    im.save(out_png)
    return out_png


def howsay_card(item, idx, total):
    """'How do you say BANANA in Kannada?' card."""
    from PIL import Image, ImageDraw
    cw, ch = W - 60, 390
    img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, cw - 4, ch - 4], 46, fill=(255, 250, 236, 245), outline=T.INK, width=8)
    for txt, size, y, col in (("How do you say", 50, 95, "#555555"), (item["en"], 112, 235, "#1b1b1b"),
                              ("in Kannada?", 50, 330, "#555555")):
        fm, fl = T.fonts_for("english", size)
        while T.mixed_len(d, txt, "english", fm, fl) > cw - 80 and size > 40:
            size -= 6; fm, fl = T.fonts_for("english", size)
        w = T.mixed_len(d, txt, "english", fm, fl)
        T.mixed_draw(d, cw / 2 - w / 2, y, txt, "english", fm, fl, col)
    a = np.asarray(img).astype(np.uint16)
    a[..., :3] = a[..., :3] * a[..., 3:4] // 255
    return a.astype(np.uint8)


# ------------------------------------------------------------------ render
def render(out, lesson, region, seed=1):
    rnd = random.Random(seed)
    kind = lesson["kind"]
    items = lesson["items"]
    nar_v, nar_p = NARRATOR[region]
    tx = TEXT[region]
    scene = {"story": "park", "theme": "shop", "phrases": "bus", "quiz": "school", "howsay": "park"}.get(kind, "park")
    blang = "kannada" if region == "india" else "english"
    with tempfile.TemporaryDirectory(prefix="learn_") as tmp:
        tmp = Path(tmp)
        n_say = 0

        def say(text, voice):
            nonlocal n_say
            n_say += 1
            p = tmp / f"s{n_say}.mp3"
            T.tts(text, voice[0], voice[1], p)
            return T.load_audio(p)

        # timeline of events: (start, audio, who, card_state)
        ev = []                       # (t0, audio, who)   who in nar/ajji/kid
        cards = []                    # (t0, t1, card image)
        t = 0.6
        total_n = len(items)
        intro = {"story": f"Learn {total_n} Kannada words with one little story!",
                 "theme": f"Learn {total_n} Kannada words in a few seconds!",
                 "phrases": f"{total_n} Kannada sentences you will really use!",
                 "quiz": f"Can you guess these {total_n} Kannada words?",
                 "howsay": f"Do you know how to say these {total_n} words in Kannada?"}[kind]
        a = say(intro, (nar_v, nar_p)); ev.append((t, a, "nar")); t += len(a) / SR + 0.35
        for i, it in enumerate(items, 1):
            c_start = t
            if kind == "story" and it.get("line"):
                a = say(it["line"], (nar_v, nar_p)); ev.append((t, a, "nar")); t += len(a) / SR + 0.2
            if kind == "howsay":
                c_q = t
                a = say(f"How do you say {it['en']} in Kannada?", (nar_v, nar_p)); ev.append((t, a, "nar"))
                t += len(a) / SR + 1.5                                         # thinking time
                cards.append((c_q, t, howsay_card(it, i, total_n)))
                r0 = t
                a = say(it["kn"], AJJI_V); ev.append((t, a, "ajji")); t += len(a) / SR + 0.3
                a = say(it["kn"], KID_V); ev.append((t, a, "kid")); t += len(a) / SR + 0.45
                cards.append((r0, t, word_card(it, i, total_n)))
                continue
            if kind == "quiz":
                card_q = word_card(it, i, total_n, reveal=False, ask=True)
                a = say(it["kn"], AJJI_V); ev.append((t, a, "ajji")); c_q = t; t += len(a) / SR + 0.15
                a = say(f"What does {it['roman'].rstrip('?!')} mean?", (nar_v, nar_p)); ev.append((t, a, "nar"))
                t += len(a) / SR + 1.6                                         # thinking time
                cards.append((c_q, t, card_q))
                a = say(f"It means {it['en']}!", (nar_v, nar_p)); ev.append((t, a, "nar"))
                r0 = t; t += len(a) / SR + 0.45
                cards.append((r0, t, word_card(it, i, total_n)))
                continue
            a = say(it["kn"], AJJI_V); ev.append((t, a, "ajji")); k0 = t; t += len(a) / SR + 0.25
            a = say(f"It means {it['en']}.", (nar_v, nar_p)); ev.append((t, a, "nar")); t += len(a) / SR + 0.2
            a = say(it["kn"], KID_V); ev.append((t, a, "kid")); t += len(a) / SR + 0.4
            cards.append((k0, t, word_card(it, i, total_n)))
        a = say(tx["outro"], (nar_v, nar_p)); ev.append((t, a, "nar")); out_t = t; t += len(a) / SR + 1.6
        total = t
        n = int(total * FPS)
        # audio mix
        mix = np.zeros(int(total * SR) + SR); env = np.zeros_like(mix)
        for (t0, a, who) in ev:
            k = int(t0 * SR); mix[k:k + len(a)] += a; env[k:k + len(a)] = 1
        mu = T.music(total, seed)
        duck = np.convolve(env[:len(mu)], np.ones(4800) / 4800, mode="same")
        mix[:len(mu)] += mu * (1 - 0.7 * duck)
        mix = mix[:int(total * SR)]; mix = mix / (np.max(np.abs(mix)) or 1) * 0.92
        T.write_wav(tmp / "mix.wav", np.stack([mix, mix], 1))
        # mouth levels
        lvl = {"ajji": np.zeros(n), "kid": np.zeros(n)}
        for (t0, a, who) in ev:
            if who not in lvl:
                continue
            for fi in range(int(t0 * FPS), min(n, int((t0 + len(a) / SR) * FPS) + 1)):
                k0 = int((fi / FPS - t0) * SR)
                ch = a[max(0, k0):max(0, k0) + SR // FPS]
                lvl[who][fi] = float(np.sqrt(np.mean(ch ** 2))) if len(ch) else 0
        for k in lvl:
            m = max(lvl[k].max(), 1e-6); lvl[k] = np.clip(lvl[k] / (m * 0.55), 0, 1)
        # sprites
        title = lesson["title_kn"] if region == "india" else lesson["title_en"]
        bg = T.make_background(scene, title, blang)
        AJ = {(m, b): T.person_sprite(AJJI, 0.98, mouth=m / 2, blink=b, look=1, facing=1) for m in (0, 1, 2) for b in (0, 1)}
        KD = {(m, b): T.person_sprite(KID, 0.8, mouth=m / 2, blink=b, look=-1, facing=-1) for m in (0, 1, 2) for b in (0, 1)}
        AJ["laugh"] = T.person_sprite(AJJI, 0.98, expr="laugh", look=1, facing=1)
        KD["laugh"] = T.person_sprite(KID, 0.8, expr="laugh", look=-1, facing=-1)
        intro_card = T.caption_card("AETHRION", tx["intro"], "english", "#8e24aa")
        cta = T.caption_card(tx["cta"], re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", tx["cq"]).strip(),
                             "kannada", "#1f9d55")
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", str(tmp / "mix.wav"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest",
               "-movflags", "+faststart", str(out)]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        blinks = [sorted(rnd.uniform(1, total) for _ in range(int(total / 3))) for _ in range(2)]
        ax, kx, base = 290 - T.SPR_W // 2, 800 - T.SPR_W // 2, 1915 - T.SPR_H
        for fi in range(n):
            tt = fi / FPS
            fr = bg.copy()
            end = tt >= out_t
            ma = 2 if lvl["ajji"][fi] > .55 else (1 if lvl["ajji"][fi] > .18 else 0)
            mk = 2 if lvl["kid"][fi] > .55 else (1 if lvl["kid"][fi] > .18 else 0)
            ba = any(0 <= tt - b < .12 for b in blinks[0]); bk = any(0 <= tt - b < .12 for b in blinks[1])
            aspr = AJ["laugh"] if end else AJ[(ma, int(ba))]
            kspr = KD["laugh"] if end else KD[(mk, int(bk))]
            ay = base + int(4 * math.sin(tt * 2)) - (int(5 * abs(math.sin(tt * 9))) if ma else 0)
            ky = base + int(4 * math.sin(tt * 2.3 + 1)) - (int(8 * abs(math.sin(tt * 10))) if mk else 0)
            if end:
                ky -= int(14 * abs(math.sin((tt - out_t) * 9)))
            T.blit(fr, kspr, kx, ky)
            T.blit(fr, aspr, ax, ay)
            shown = None
            for (c0, c1, img) in cards:
                if c0 <= tt < c1:
                    shown = (c0, img)
            if end:
                pop = min(1.0, (tt - out_t) * 6)
                T.blit(fr, cta, 30, 395 + int((1 - pop) * 40))
            elif shown:
                pop = min(1.0, (tt - shown[0]) * 7)
                sc = 0.85 + 0.15 * pop
                img = shown[1]
                if sc < 0.999:
                    from PIL import Image
                    h0, w0 = img.shape[:2]
                    im2 = np.asarray(Image.fromarray(img, "RGBA").resize((int(w0 * sc), int(h0 * sc))))
                    T.blit(fr, im2, 30 + (w0 - im2.shape[1]) // 2, 390 + (h0 - im2.shape[0]) // 2)
                else:
                    T.blit(fr, img, 30, 390)
            elif tt < (cards[0][0] if cards else 2):
                T.blit(fr, intro_card, 30, 395)
            ff.stdin.write(fr.tobytes())
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return total


# ------------------------------------------------------------------ pick a lesson
def all_bank_words():
    out = []
    for k in ("theme", "story"):
        for s in BANK[k]:
            out += [dict(kn=i["kn"], roman=i["roman"], en=i["en"]) for i in s["items"] if len(i["kn"]) <= 10]
    return out


def bank_lesson(state, kind):
    done = set(state.get("learn_done") or [])
    if kind in ("quiz", "howsay"):
        recent = set((state.get("learn_quiz_words") or [])[-60:])
        pool = [w for w in all_bank_words() if w["roman"] not in recent] or all_bank_words()
        pick = random.sample(pool, min(5, len(pool)))
        if kind == "howsay":
            return dict(kind="howsay", key="howsay_" + "_".join(w["roman"] for w in pick), items=pick,
                        title_en="How do you say these in Kannada? 🤔", title_kn="ಕನ್ನಡದಲ್ಲಿ ಹೇಗೆ ಹೇಳ್ತೀರಾ? 🤔")
        return dict(kind="quiz", key="quiz_" + "_".join(w["roman"] for w in pick), items=pick,
                    title_en="Can you guess these 5 Kannada words? 🤔", title_kn="ಈ ಪದಗಳ ಅರ್ಥ ಗೊತ್ತಾ? 🤔")
    fresh = [s for s in BANK[kind] if s["key"] not in done]
    if not fresh:
        return None
    s = dict(random.choice(fresh)); s["kind"] = kind
    return s


def gemini_lesson(g, cfg, kind, region, avoid):
    what = {"story": "a tiny, sweet story (6 steps) between a Kannada grandmother (Ajji) and her granddaughter; "
                     "each step teaches ONE everyday Kannada word and has a short English story line (max 12 words)",
            "theme": "8 everyday Kannada words on ONE simple theme (e.g. vegetables, weather, school, clothes, "
                     "places in town, feelings, verbs)",
            "phrases": "6 short, really useful spoken Kannada sentences for ONE real situation in Bengaluru/Mysuru "
                       "(e.g. at the bus stop, at the doctor, at the tea stall, with a neighbour, at the office)",
            "quiz": "5 common everyday Kannada words for a guessing quiz",
            "howsay": "5 everyday English words (objects, nature, body, food) and how to say them in Kannada"}[kind]
    prompt = f"""Create content for a 'Learn Kannada' YouTube Short: {what}.
Audience: {'people living in Karnataka who want to learn Kannada' if region == 'india' else 'English speakers and NRI families abroad learning Kannada'}.
Use correct, natural, spoken Kannada in Kannada script, a simple English-letter pronunciation, and the English meaning.
Do not reuse these topics: {avoid}
Return JSON only:
{{"key": "short-topic-id", "title_en": "catchy English title, max 45 chars, ends with one emoji",
"title_kn": "Kannada title, max 30 chars, ends with one emoji",
"items": [{{"kn": "Kannada", "roman": "pronunciation", "en": "meaning", "line": "English story line (story only, else empty)"}}]}}"""
    t = g.gemini_text(cfg, prompt, timeout=90)
    if not t:
        return None
    try:
        s = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
        need = {"story": 6, "theme": 8, "phrases": 6, "quiz": 5, "howsay": 5}[kind]
        it = s.get("items") or []
        ok = (abs(len(it) - need) <= 1 and all(re.search(r"[\u0C80-\u0CFF]", x.get("kn", "")) and
              re.fullmatch(r"[A-Za-z0-9 '?!.,\-]+", x.get("roman", "") or "-") and x.get("en") for x in it)
              and s.get("title_en") and s.get("title_kn"))
        if kind == "story":
            ok = ok and all(x.get("line") for x in it)
        if not ok:
            return None
        s["kind"] = kind
        s["key"] = str(s.get("key") or s["title_en"])[:40]
        return s
    except Exception:
        return None


def make_learn_video(g, cfg, state, lang_key):
    india = "India" in str(cfg.get("_ch") or "")
    region = "india" if india else "usa"
    i = int(state.get("learn_type_i", 0))
    kind = (cfg.get("learn_types") or TYPES)[i % len(cfg.get("learn_types") or TYPES)]
    state["learn_type_i"] = i + 1
    lesson = None
    if cfg.get("learn_use_gemini", True):
        try:
            lesson = gemini_lesson(g, cfg, kind, region, "; ".join((state.get("learn_done") or [])[-40:]) or "(none)")
            if lesson and lesson["key"] in set(state.get("learn_done") or []):
                lesson = None
        except Exception as e:
            g.log(f"   learn writer: {str(e)[:80]}")
    if not lesson:
        lesson = bank_lesson(state, kind)
        if not lesson:
            raise RuntimeError(f"no new '{kind}' lesson today (Gemini busy, bank used) - skipped, no repeat")
        g.log("   learn: using the checked word bank")
    g.log(f"[learn] {kind}: {lesson['title_en']}")
    title = (lesson["title_kn"] + " | Learn Kannada") if india else lesson["title_en"]
    tags = (["#learnkannada", "#kannada", "#kannadawords", "#spokenkannada", "#bengaluru"] if india else
            ["#learnkannada", "#kannada", "#languagelearning", "#learnlanguages", "#india"])
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    with tempfile.TemporaryDirectory(prefix="learnk_") as tmp:
        tmp = Path(tmp)
        dur = render(tmp / "final.mp4", lesson, region, seed=random.randint(1, 10 ** 6))
        name = g.safe_filename(f"{title} #shorts #learnkannada"[:95])
        words = "\n".join(f"{x['kn']} ({x['roman']}) = {x['en']}" for x in lesson["items"])
        script = {"title": title, "description": "Learn Kannada with Ajji!\n" + words, "hashtags": tags,
                  "comment_question": TEXT[region]["cq"], "mood": "learning every day"}
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang_key)
        finals = []
        for od in out_dirs:
            od.mkdir(parents=True, exist_ok=True)
            part = Path(tempfile.gettempdir()) / f"learn_partial_{random.randint(1, 10 ** 9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part)
            dst = od / f"{name}.mp4"
            shutil.move(str(part), str(dst))
            finals.append(dst)
    if kind in ("quiz", "howsay"):
        state.setdefault("learn_quiz_words", []).extend(x["roman"] for x in lesson["items"])
        state["learn_quiz_words"] = state["learn_quiz_words"][-200:]
    else:
        state.setdefault("learn_done", []).append(lesson["key"])
        state["learn_done"] = state["learn_done"][-300:]
    g.log(f"Learn video ready ({dur:.0f}s): {finals[0].name if finals else '-'}")
    return (finals[0] if finals else None), dur


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "learn_test.mp4"
    kind = sys.argv[2] if len(sys.argv) > 2 else "theme"
    region = sys.argv[3] if len(sys.argv) > 3 else "india"
    les = bank_lesson({}, kind)
    print("lesson:", les["title_en"])
    import time; t0 = time.time()
    d = render(out, les, region, seed=3)
    print(f"done {out} {d:.1f}s in {time.time() - t0:.0f}s")
