#!/usr/bin/env python3
"""AETHRION - "Reporter skit": a talking 2D cartoon comedy Short (like the popular Kannada cartoon reels).

A reporter (our own character) interviews a funny guest (bus driver, auto driver, student, grandpa,
shopkeeper, techie, gym guy, husband, amma, farmer). Purple title bar on top, big subtitles, the
characters' mouths move with their voices, a "ba-dum-tss" at the punchline.

Everything is drawn by code (cairo) - no AI images, no paid tools. The jokes come from Gemini when it
works, else from the built-in joke bank below (so it keeps working with no AI at all).
Voices: free Microsoft Edge neural voices (Kannada: Sapna + Gagan; English: Jenny + Guy).

Test:  python3 Engine/talk_skit.py out.mp4 kannada      (SKIT_FAKE_TTS=1 for a silent-voice test)
"""
import asyncio
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import cairocffi as cairo

W, H, FPS, SR = 1080, 1920, 24, 48000
INK = "#2b1d14"
FONTS = {"kannada": ["/usr/share/fonts/truetype/noto/NotoSansKannada-Bold.ttf",
                     "/System/Library/Fonts/Supplemental/Kannada Sangam MN.ttc"],
         "english": ["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
                     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                     "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]}

# ------------------------------------------------------------------ characters
REPORTER = dict(gender="f", skin="#f2c39b", hair="ponytail", hair_col="#1d1410", shirt="#ffffff", style="collar",
                pants="#3a3d4a", shoes="#f4f4f4", acc=["id", "mic"], scale=1.0)
GUESTS = {
    "bus_driver": dict(gender="m", skin="#e0a97c", hair="spiky", hair_col="#1d1410", shirt="#3b6fd8", style="uniform",
                       pants="#2f3340", shoes="#222", acc=["cap", "mustache"], scale=1.04, arms="crossed", scene="bus"),
    "conductor": dict(gender="m", skin="#d49a6a", hair="neat", hair_col="#1d1410", shirt="#c8a36a", style="uniform",
                      pants="#5a4a35", shoes="#222", acc=["bag", "mustache"], scale=1.02, arms="down", scene="bus"),
    "auto_driver": dict(gender="m", skin="#c98d5e", hair="spiky", hair_col="#1d1410", shirt="#b9965c", style="uniform",
                        pants="#3d3a33", shoes="#222", acc=["towel", "mustache"], scale=1.0, arms="crossed", scene="street"),
    "student": dict(gender="m", skin="#eab48a", hair="spiky", hair_col="#21160f", shirt="#ffffff", style="collar",
                    pants="#25336b", shoes="#222", acc=["tie", "bag"], scale=0.9, arms="down", scene="school"),
    "grandpa": dict(gender="m", skin="#dca57a", hair="white_bald", hair_col="#f2f2f2", shirt="#fbf6ea", style="kurta",
                    pants="#ece6d6", shoes="#6b4a2b", acc=["glasses", "mustache_white"], scale=0.98, arms="down", scene="park"),
    "farmer": dict(gender="m", skin="#b97f50", hair="white_bald", hair_col="#e8e8e8", shirt="#ffffff", style="kurta",
                   pants="#f1ede2", shoes="#6b4a2b", acc=["towel", "mustache_white"], scale=1.0, arms="crossed", scene="park"),
    "shopkeeper": dict(gender="m", skin="#dba274", hair="neat", hair_col="#1d1410", shirt="#e87d3e", style="collar",
                       pants="#3a3d4a", shoes="#222", acc=["apron", "mustache"], scale=1.02, arms="crossed", scene="shop"),
    "techie": dict(gender="m", skin="#e6b48d", hair="neat", hair_col="#1d1410", shirt="#4c5866", style="hoodie",
                   pants="#2a2f3a", shoes="#f4f4f4", acc=["glasses", "id"], scale=1.0, arms="down", scene="office"),
    "gym_guy": dict(gender="m", skin="#d9a070", hair="spiky", hair_col="#1d1410", shirt="#e63950", style="tank",
                    pants="#2a2a2a", shoes="#f4f4f4", acc=[], scale=1.08, arms="crossed", scene="park"),
    "husband": dict(gender="m", skin="#e0aa7e", hair="neat", hair_col="#1d1410", shirt="#d64f9a", style="collar",
                    pants="#3a3d4a", shoes="#f4f4f4", acc=[], scale=1.02, arms="crossed", scene="street"),
    "amma": dict(gender="f", skin="#d9a175", hair="bun", hair_col="#1d1410", shirt="#e0457b", style="saree",
                 pants="#e0457b", shoes="#8a3b2b", acc=["bindi"], scale=0.96, arms="down", scene="shop"),
}

# ------------------------------------------------------------------ joke bank (original jokes, checked)
# lines: R = reporter, G = guest. Last line = punchline (by the guest).
BANK = [
    # ---------- India / Kannada
    dict(region="india", lang="kannada", guest="bus_driver", title="ಬಸ್ ಯಾಕೆ ಯಾವಾಗಲೂ ಲೇಟ್? 😂",
         lines=[["R", "ಸರ್, ನಿಮ್ಮ ಬಸ್ ಯಾವಾಗಲೂ ಲೇಟ್ ಯಾಕೆ?"], ["G", "ಮೇಡಂ, ನನ್ನ ಬಸ್ ಲೇಟ್ ಅಲ್ಲ."],
                ["R", "ಮತ್ತೆ?"], ["G", "ಟೈಮ್ ಟೇಬಲ್ ಸ್ವಲ್ಪ ಬೇಗ ಹೋಗುತ್ತೆ ಅಷ್ಟೇ!"]],
         question="ನಿಮ್ಮ ಊರಿನ ಬಸ್ ಎಷ್ಟು ಲೇಟ್ ಬರುತ್ತೆ?"),
    dict(region="india", lang="kannada", guest="auto_driver", title="ಆಟೋ ಮೀಟರ್ ರಹಸ್ಯ 😂",
         lines=[["R", "ಅಣ್ಣ, ನೀವು ಮೀಟರ್ ಯಾಕೆ ಹಾಕಲ್ಲ?"], ["G", "ಹಾಕ್ತೀನಿ ಮೇಡಂ, ಯಾರು ಬೇಡ ಅಂದ್ರು?"],
                ["R", "ಹಾಗಾದ್ರೆ ಈಗ ಹಾಕಿ."], ["G", "ಸರಿ, ಮೀಟರ್ ಮೇಲೆ ಐವತ್ತು ರೂಪಾಯಿ ಎಕ್ಸ್ಟ್ರಾ!"]],
         question="ನಿಮಗೂ ಹೀಗೆ ಆಗಿದ್ಯಾ?"),
    dict(region="india", lang="kannada", guest="student", title="ಪರೀಕ್ಷೆಗೆ ಹತ್ತು ಗಂಟೆ ಓದು 😂",
         lines=[["R", "ಪರೀಕ್ಷೆಗೆ ಹೇಗೆ ಓದ್ತಿದ್ದೀಯ?"], ["G", "ದಿನಾ ಹತ್ತು ಗಂಟೆ ಮೇಡಂ."],
                ["R", "ವಾವ್! ದಿನಾ ಹತ್ತು ಗಂಟೆ ಓದ್ತೀಯಾ?"],
                ["G", "ಇಲ್ಲ, ಹತ್ತು ಗಂಟೆಗೆ ಪುಸ್ತಕ ತೆಗೀತೀನಿ, ಹತ್ತೂ ಐದಕ್ಕೆ ನಿದ್ದೆ!"]],
         question="ನೀವು ಪರೀಕ್ಷೆಗೆ ಹೇಗೆ ಓದ್ತಿದ್ರಿ?"),
    dict(region="india", lang="kannada", guest="grandpa", title="ಅಜ್ಜನ ಆರೋಗ್ಯದ ಗುಟ್ಟು 😂",
         lines=[["R", "ಅಜ್ಜ, ನಿಮ್ಮ ಆರೋಗ್ಯದ ಗುಟ್ಟು ಏನು?"], ["G", "ದಿನಾ ಬೆಳಿಗ್ಗೆ ಐದು ಗಂಟೆಗೆ ವಾಕಿಂಗ್ ಮಗಳೇ."],
                ["R", "ಅಬ್ಬಾ! ಎಷ್ಟು ವರ್ಷದಿಂದ?"], ["G", "ನಾಳೆಯಿಂದ ಶುರು ಮಾಡ್ತೀನಿ!"]],
         question="ನಿಮ್ಮ ನಾಳೆಯಿಂದ ಶುರು ಮಾಡೋ ಪ್ಲಾನ್ ಯಾವುದು?"),
    dict(region="india", lang="kannada", guest="shopkeeper", title="ಈ ಅಂಗಡಿಯಲ್ಲಿ ಎಲ್ಲಾ ಸಿಗುತ್ತೆ 😂",
         lines=[["R", "ಸರ್, ನಿಮ್ಮ ಅಂಗಡಿಯಲ್ಲಿ ಎಲ್ಲಾ ಸಿಗುತ್ತಾ?"], ["G", "ಎಲ್ಲಾ ಸಿಗುತ್ತೆ ಮೇಡಂ!"],
                ["R", "ಚಿಲ್ಲರೆ ಸಿಗುತ್ತಾ?"], ["G", "ಅದೊಂದು ಬಿಟ್ಟು ಎಲ್ಲಾ ಸಿಗುತ್ತೆ!"]],
         question="ನಿಮಗೆ ಚಿಲ್ಲರೆ ಬದಲು ಚಾಕೊಲೇಟ್ ಸಿಕ್ಕಿದ್ಯಾ?"),
    dict(region="india", lang="kannada", guest="techie", title="ಸಾಫ್ಟ್‌ವೇರ್ ಕೆಲಸದ ಸತ್ಯ 😂",
         lines=[["R", "ಸಾಫ್ಟ್‌ವೇರ್ ಕೆಲಸ ಹೇಗಿದೆ?"], ["G", "ತುಂಬಾ ಬ್ಯುಸಿ ಮೇಡಂ."],
                ["R", "ದಿನಾ ಏನು ಮಾಡ್ತೀರಿ?"], ["G", "ಬೆಳಿಗ್ಗೆ ಮೀಟಿಂಗ್, ಮಧ್ಯಾಹ್ನ ಮೀಟಿಂಗ್, ಸಂಜೆ ಮೀಟಿಂಗ್."],
                ["R", "ಹಾಗಾದ್ರೆ ಕೆಲಸ ಯಾವಾಗ?"], ["G", "ಅದನ್ನ ನಾಳೆ ಮೀಟಿಂಗ್‌ನಲ್ಲಿ ಡಿಸೈಡ್ ಮಾಡ್ತೀವಿ!"]],
         question="ನಿಮ್ಮ ಆಫೀಸ್‌ನಲ್ಲಿ ದಿನಕ್ಕೆ ಎಷ್ಟು ಮೀಟಿಂಗ್?"),
    dict(region="india", lang="kannada", guest="husband", title="ಬೆಂಗಳೂರು ಟ್ರಾಫಿಕ್ ಅನುಭವ 😂",
         lines=[["R", "ಬೆಂಗಳೂರು ಟ್ರಾಫಿಕ್ ಬಗ್ಗೆ ಏನು ಹೇಳ್ತೀರಿ?"], ["G", "ಆಫೀಸ್‌ಗೆ ಹೊರಟಾಗ ನಾನು ಸಿಂಗಲ್ ಆಗಿದ್ದೆ."],
                ["R", "ಈಗ?"], ["G", "ಆಫೀಸ್ ತಲುಪೋ ಹೊತ್ತಿಗೆ ಮದುವೆ ಆಗಿ ಮಕ್ಕಳೂ ಆಗಿದ್ರು!"]],
         question="ನಿಮ್ಮ ಆಫೀಸ್ ತಲುಪೋಕೆ ಎಷ್ಟು ಹೊತ್ತು?"),
    dict(region="india", lang="kannada", guest="gym_guy", title="ಮೂರು ವರ್ಷದ ಜಿಮ್ ರಿಸಲ್ಟ್ 😂",
         lines=[["R", "ನೀವು ಎಷ್ಟು ವರ್ಷದಿಂದ ಜಿಮ್‌ಗೆ ಹೋಗ್ತಿದ್ದೀರಿ?"], ["G", "ಮೂರು ವರ್ಷದಿಂದ ಮೇಡಂ."],
                ["R", "ಅಬ್ಬಾ! ಏನು ಬದಲಾವಣೆ ಆಯ್ತು?"], ["G", "ಜಿಮ್ ಓನರ್ ಹೊಸ ಕಾರು ತಗೊಂಡ!"]],
         question="ನಿಮ್ಮ ಜಿಮ್ ಮೆಂಬರ್‌ಶಿಪ್ ಕಥೆ ಏನು?"),
    dict(region="india", lang="kannada", guest="husband", title="ಮನೆಯಲ್ಲಿ ಬಾಸ್ ಯಾರು? 😂",
         lines=[["R", "ಸರ್, ನಿಮ್ಮ ಮನೆಯಲ್ಲಿ ಬಾಸ್ ಯಾರು?"], ["G", "ಖಂಡಿತ ನಾನೇ ಬಾಸ್!"],
                ["R", "ನಿಜವಾಗಲೂ?"], ["G", "ಹೌದು, ಹೀಗೆ ಹೇಳೋಕೆ ನನ್ನ ಹೆಂಡತಿ ಪರ್ಮಿಷನ್ ಕೊಟ್ಟಿದ್ದಾಳೆ!"]],
         question="ನಿಮ್ಮ ಮನೆಯ ನಿಜವಾದ ಬಾಸ್ ಯಾರು?"),
    dict(region="india", lang="kannada", guest="amma", title="ಅಮ್ಮನ ವೈಫೈ ಪವರ್ 😂",
         lines=[["R", "ಅಮ್ಮ, ನಿಮ್ಮ ಮಕ್ಕಳು ಮೊಬೈಲ್ ಜಾಸ್ತಿ ನೋಡ್ತಾರಾ?"], ["G", "ಇಲ್ಲಮ್ಮ, ವೈಫೈ ಪಾಸ್‌ವರ್ಡ್ ನನ್ನ ಹತ್ರ ಇದೆ."],
                ["R", "ಸೂಪರ್! ಹಾಗಾದ್ರೆ ಮಕ್ಕಳು ಏನು ಮಾಡ್ತಾರೆ?"],
                ["G", "ದಿನಾ ನನ್ನ ಕಾಲು ಒತ್ತುತ್ತಾರೆ, ಮನೆ ಕೆಲಸ ಎಲ್ಲಾ ಮಾಡ್ತಾರೆ!"]],
         question="ನಿಮ್ಮ ಮನೆಯ ವೈಫೈ ಪಾಸ್‌ವರ್ಡ್ ಯಾರ ಹತ್ರ ಇದೆ?"),
    dict(region="india", lang="kannada", guest="farmer", title="ಮಳೆ ಬರಿಸೋ ಉಪಾಯ 😂",
         lines=[["R", "ಅಜ್ಜ, ಈ ವರ್ಷ ಮಳೆ ಬರುತ್ತಾ?"], ["G", "ಖಂಡಿತ ಬರುತ್ತೆ ಮಗಳೇ."],
                ["R", "ಅಷ್ಟು ಹೇಗೆ ಗೊತ್ತು?"], ["G", "ಇವತ್ತು ನಾನು ಛತ್ರಿ ಮನೆಯಲ್ಲೇ ಬಿಟ್ಟು ಬಂದಿದ್ದೀನಿ!"]],
         question="ನಿಮಗೂ ಛತ್ರಿ ಮರೆತಾಗಲೇ ಮಳೆ ಬರುತ್ತಾ?"),
    dict(region="india", lang="kannada", guest="conductor", title="ಕಂಡಕ್ಟರ್ ದೊಡ್ಡ ಕಷ್ಟ 😂",
         lines=[["R", "ಸರ್, ನಿಮ್ಮ ಕೆಲಸದಲ್ಲಿ ದೊಡ್ಡ ಕಷ್ಟ ಏನು?"], ["G", "ಚಿಲ್ಲರೆ ಮೇಡಂ."],
                ["R", "ಪ್ರಯಾಣಿಕರು ಚಿಲ್ಲರೆ ಕೊಡಲ್ವಾ?"], ["G", "ಕೊಡ್ತಾರೆ, ಆದರೆ ನಾನು ವಾಪಸ್ ಕೊಡಬೇಕಲ್ಲ, ಅದೇ ಕಷ್ಟ!"]],
         question="ಕಂಡಕ್ಟರ್ ನಿಮಗೆ ಚಿಲ್ಲರೆ ವಾಪಸ್ ಕೊಟ್ಟಿದ್ದಾರಾ?"),
    # ---------- USA / English
    dict(region="usa", lang="english", guest="bus_driver", title="Why is the bus always late? 😂",
         lines=[["R", "Sir, why is your bus always late?"], ["G", "My bus is never late."],
                ["R", "Then what?"], ["G", "Everyone else is just too early!"]],
         question="How late is your bus usually?"),
    dict(region="usa", lang="english", guest="student", title="Studying 10 hours a day 😂",
         lines=[["R", "How do you study for exams?"], ["G", "Ten hours a day."],
                ["R", "Wow! Ten hours of studying?"], ["G", "No. Ten hours of planning to start tomorrow!"]],
         question="Be honest, how do you study?"),
    dict(region="usa", lang="english", guest="grandpa", title="Grandpa's health secret 😂",
         lines=[["R", "Sir, what's your secret to staying healthy?"], ["G", "A long walk every morning at five."],
                ["R", "Amazing! For how many years?"], ["G", "I start tomorrow!"]],
         question="What are you starting tomorrow?"),
    dict(region="usa", lang="english", guest="techie", title="A day in tech 😂",
         lines=[["R", "What do you do all day at work?"], ["G", "Meetings in the morning, meetings after lunch."],
                ["R", "So when do you actually work?"], ["G", "We'll decide that in tomorrow's meeting!"]],
         question="How many meetings did you have today?"),
    dict(region="usa", lang="english", guest="gym_guy", title="3 years of gym results 😂",
         lines=[["R", "How long have you been going to the gym?"], ["G", "Three years!"],
                ["R", "Wow, what changed?"], ["G", "The gym owner bought a brand new truck!"]],
         question="Tag the friend who pays for the gym and never goes"),
    dict(region="usa", lang="english", guest="husband", title="Who's the boss at home? 😂",
         lines=[["R", "Who's the boss in your house?"], ["G", "Me, of course!"],
                ["R", "Really?"], ["G", "Yes! My wife gave me permission to say that!"]],
         question="Who's the real boss in your house?"),
    dict(region="usa", lang="english", guest="farmer", title="How to make it rain 😂",
         lines=[["R", "Will it rain this week?"], ["G", "Oh, it'll rain today for sure."],
                ["R", "How do you know?"], ["G", "I left my umbrella at home!"]],
         question="Does it always rain when you forget your umbrella?"),
    dict(region="usa", lang="english", guest="shopkeeper", title="The store that has everything 😂",
         lines=[["R", "Sir, do you sell everything here?"], ["G", "Everything you can imagine!"],
                ["R", "Do you have a bag for my things?"], ["G", "That's ten cents extra!"]],
         question="What's the weirdest thing you paid extra for?"),
]

# Topics people relate to most (= more views, shares and comments). One per day, in rotation, so every skit is new.
TOPICS = {
    "india": ["relatives asking about marks, salary and marriage at a family function", "Bengaluru house rent and strict house owners",
              "Bengaluru traffic and potholes", "power cut at the worst moment", "WhatsApp uncle's good-morning forwards",
              "tomato and onion prices", "cricket match on a working day", "Monday morning at office",
              "online shopping that looks different when it arrives", "exam results day at home", "mother's slipper discipline",
              "wedding buffet and relatives", "monsoon rain, puddles and umbrellas", "new year gym resolution",
              "cab fare surge when it rains", "phone battery at 1 percent", "kids and homework help from parents",
              "asking the boss for leave", "festival shopping and discount sales", "the neighbour aunty who knows everything",
              "hunting for free WiFi", "late night food delivery cravings", "college canteen memories",
              "Sunday plans that end in sleeping", "two-wheeler parking fights", "filter coffee vs tea debate at home"],
    "usa": ["Monday morning at work", "grocery prices going up", "online shopping returns", "New Year gym resolutions",
            "finding a parking spot", "phone battery at 1 percent", "kids and screen time", "holiday dinner questions from relatives",
            "work-from-home video meetings", "coffee addiction", "weather forecasts that are always wrong", "holiday sale shopping",
            "pets who rule the house", "fast food drive-thru orders", "self-checkout machines", "family group chats",
            "tipping screens everywhere", "Sunday plans that end on the couch", "neighbors and their leaf blowers",
            "the friend who is always 'five minutes away'"]}

COMMENT = {"kannada": "ಕಾಮೆಂಟ್ ಮಾಡಿ", "english": "COMMENT BELOW"}

TEXT = {"kannada": {"reporter": "ರಿಪೋರ್ಟರ್", "guest": {
            "bus_driver": "ಬಸ್ ಡ್ರೈವರ್", "conductor": "ಕಂಡಕ್ಟರ್", "auto_driver": "ಆಟೋ ಡ್ರೈವರ್", "student": "ವಿದ್ಯಾರ್ಥಿ",
            "grandpa": "ಅಜ್ಜ", "farmer": "ರೈತ", "shopkeeper": "ಅಂಗಡಿ ಮಾಲೀಕ", "techie": "ಟೆಕ್ಕಿ", "gym_guy": "ಜಿಮ್ ಹುಡುಗ",
            "husband": "ಗಂಡ", "amma": "ಅಮ್ಮ"},
            "bus_sign": "ಮೈಸೂರು", "shop": "ಅಂಗಡಿ", "school": "ಶಾಲೆ", "office": "ಟೆಕ್ ಪಾರ್ಕ್", "news": "ಸುದ್ದಿ"},
        "english": {"reporter": "Reporter", "guest": {
            "bus_driver": "Bus Driver", "conductor": "Conductor", "auto_driver": "Cab Driver", "student": "Student",
            "grandpa": "Grandpa", "farmer": "Farmer", "shopkeeper": "Store Owner", "techie": "Tech Guy", "gym_guy": "Gym Guy",
            "husband": "Husband", "amma": "Mom"},
            "bus_sign": "DOWNTOWN", "shop": "STORE", "school": "SCHOOL", "office": "TECH PARK", "news": "NEWS"}}

VOICES = {"kannada": {"f": ("kn-IN-SapnaNeural", "+0Hz"), "m": ("kn-IN-GaganNeural", "+0Hz"),
                      "amma": ("kn-IN-SapnaNeural", "-12Hz"), "student": ("kn-IN-GaganNeural", "+18Hz"),
                      "old": ("kn-IN-GaganNeural", "-10Hz")},
          "english": {"f": ("en-US-JennyNeural", "+0Hz"), "m": ("en-US-GuyNeural", "+0Hz"),
                      "amma": ("en-US-AriaNeural", "-6Hz"), "student": ("en-US-GuyNeural", "+22Hz"),
                      "old": ("en-US-ChristopherNeural", "-8Hz")}}


# ------------------------------------------------------------------ helpers
def rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def shade(h, k):
    r, g, b = rgb(h)
    return (max(0, min(1, r * k)), max(0, min(1, g * k)), max(0, min(1, b * k)))


def font_file(lang):
    for f in FONTS.get(lang, []) + FONTS["english"]:
        if Path(f).exists():
            return f
    return None


def ell(c, x, y, rx, ry):
    c.save(); c.translate(x, y); c.scale(max(rx, .01), max(ry, .01)); c.arc(0, 0, 1, 0, 2 * math.pi); c.restore()


def rrect(c, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()


def paint(c, col, lw=6, outline=True):
    c.set_source_rgb(*(rgb(col) if isinstance(col, str) else col))
    if outline:
        c.fill_preserve(); c.set_source_rgb(*rgb(INK)); c.set_line_width(lw); c.stroke()
    else:
        c.fill()


def limb(c, x1, y1, x2, y2, w, col):
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.move_to(x1, y1); c.line_to(x2, y2)
    c.set_source_rgb(*rgb(INK)); c.set_line_width(w + 12); c.stroke()
    c.move_to(x1, y1); c.line_to(x2, y2)
    c.set_source_rgb(*rgb(col)); c.set_line_width(w); c.stroke()


def surf_to_rgba(s):
    """cairo ARGB32 (premultiplied BGRA) -> numpy premultiplied RGBA uint8"""
    s.flush()
    a = np.ndarray((s.get_height(), s.get_stride() // 4, 4), np.uint8, buffer=s.get_data())[:, :s.get_width()]
    return a[..., [2, 1, 0, 3]].copy()


# ------------------------------------------------------------------ person drawing
def draw_person(c, p, mouth=0.0, blink=False, look=0, expr="normal", mic=None, facing=1):
    """Local coords: feet centre at (0,0), up = negative y. facing 1 = looks right, -1 = left."""
    sk, sh, pa = p["skin"], p["shirt"], p["pants"]
    female = p["gender"] == "f"
    saree = p["style"] == "saree"
    # legs + shoes
    if saree:
        c.move_to(-120, -400); c.line_to(120, -400); c.line_to(140, -30); c.line_to(-140, -30); c.close_path()
        paint(c, pa)
        c.move_to(-120, -330); c.curve_to(-40, -300, 40, -250, 135, -60); c.set_source_rgb(*shade(pa, .75))
        c.set_line_width(14); c.stroke()
    else:
        for sx in (-1, 1):
            rrect(c, sx * 12 - (62 if sx < 0 else 0), -400, 62, 375, 22); paint(c, pa)
    for sx in (-1, 1):
        ell(c, sx * 48, -22, 58, 26); paint(c, p["shoes"])
    # torso
    tw = 112 if not female else 100
    if p["style"] == "tank":
        tw = 128
    rrect(c, -tw, -735, 2 * tw, 375 if p["style"] != "kurta" else 430, 38); paint(c, sh)
    if p["style"] in ("collar", "uniform"):
        c.move_to(-48, -735); c.line_to(0, -680); c.line_to(48, -735); c.line_to(22, -745); c.line_to(0, -712)
        c.line_to(-22, -745); c.close_path(); paint(c, sh if p["style"] == "collar" else shade(sh, 1.1), 5)
        c.set_source_rgb(*rgb(INK))
        for k in range(4):
            ell(c, 0, -650 + k * 62, 6, 6); c.fill()
        if p["style"] == "uniform":
            rrect(c, -95, -660, 60, 48, 8); paint(c, shade(sh, .85), 4)
    if p["style"] == "hoodie":
        rrect(c, -70, -760, 140, 70, 30); paint(c, shade(sh, .85))
        limb(c, -22, -700, -30, -600, 6, "#dddddd"); limb(c, 22, -700, 30, -600, 6, "#dddddd")
        rrect(c, -70, -520, 140, 80, 20); paint(c, shade(sh, .9), 4)
    if p["style"] == "kurta":
        c.set_source_rgb(*rgb(INK)); c.set_line_width(5)
        c.move_to(0, -735); c.line_to(0, -600); c.stroke()
        for k in range(3):
            ell(c, 0, -715 + k * 40, 5, 5); c.fill()
    if p["style"] == "saree":
        c.move_to(-tw + 10, -735); c.line_to(tw - 5, -735); c.line_to(-tw + 25, -380); c.close_path()
        paint(c, shade(sh, .78), 4)
        c.move_to(-tw, -470); c.line_to(tw, -470); c.set_source_rgb(*rgb("#f4c542")); c.set_line_width(14); c.stroke()
    if p["style"] not in ("kurta", "saree"):
        rrect(c, -tw + 4, -390, 2 * tw - 8, 30, 6); paint(c, "#3b2a20", 4)
    acc = p.get("acc", [])
    if "apron" in acc:
        rrect(c, -85, -640, 170, 300, 20); paint(c, "#2f7d4a")
        rrect(c, -40, -560, 80, 50, 8); paint(c, shade("#2f7d4a", .8), 4)
    if "tie" in acc:
        c.move_to(-14, -712); c.line_to(14, -712); c.line_to(22, -520); c.line_to(0, -490); c.line_to(-22, -520)
        c.close_path(); paint(c, "#c0392b", 4)
    if "bag" in acc:
        c.set_source_rgb(*rgb("#7a4a2a")); c.set_line_width(18)
        c.move_to(-tw + 20, -730); c.line_to(tw - 10, -470); c.stroke()
        rrect(c, tw - 50, -500, 90, 100, 14); paint(c, "#8b5a33")
    if "towel" in acc:
        c.move_to(-tw, -735); c.curve_to(-40, -760, 60, -740, tw, -700); c.line_to(tw - 10, -650)
        c.curve_to(40, -690, -60, -700, -tw + 5, -680); c.close_path(); paint(c, "#e8d9b0", 4)
    if "id" in acc:
        c.set_source_rgb(*rgb("#2c5ad9")); c.set_line_width(10)
        c.move_to(-40, -735); c.line_to(-10 if not female else 30, -560); c.line_to(40, -735); c.stroke()
        rrect(c, -35 + (0 if not female else 30), -575, 60, 80, 8); paint(c, "#ffffff", 5)
    # arms
    arms = p.get("arms", "down")
    shx = tw - 8
    if "mic" in acc and mic is not None:
        # far arm down (the mic arm is drawn after the head, so the mic is in front of the face)
        limb(c, -shx * facing, -700, -(shx + 30) * facing, -440, 50, sh); ell(c, -(shx + 30) * facing, -430, 28, 28); paint(c, sk, 5)
    elif arms == "crossed":
        for sx in (-1, 1):
            limb(c, sx * shx, -700, sx * (shx + 18), -560, 54, sh)
        limb(c, -shx - 10, -560, shx - 10, -545, 54, sh)
        limb(c, shx + 10, -585, -shx + 20, -575, 54, sh)
        ell(c, shx - 5, -548, 26, 26); paint(c, sk, 5); ell(c, -shx + 15, -578, 26, 26); paint(c, sk, 5)
    else:
        for sx in (-1, 1):
            limb(c, sx * shx, -700, sx * (shx + 30), -440, 50, sh if p["style"] != "tank" else sk)
            ell(c, sx * (shx + 30), -430, 28, 28); paint(c, sk, 5)
    # neck + head
    rrect(c, -32, -790, 64, 70, 14); paint(c, sk, 5)
    hy = -925
    for sx in (-1, 1):
        if p.get("animal") != "monkey":
            ell(c, sx * 140, hy + 10, 30, 38); paint(c, sk, 5)
    if p["hair"] == "ponytail":
        c.move_to(-120 * facing, hy - 20)
        c.curve_to(-230 * facing, hy + 60, -210 * facing, hy + 230, -120 * facing, hy + 250)
        c.curve_to(-160 * facing, hy + 150, -140 * facing, hy + 80, -90 * facing, hy + 40); c.close_path()
        paint(c, p["hair_col"])
    if p["hair"] == "bun":
        ell(c, -90 * facing, hy - 120, 62, 58); paint(c, p["hair_col"])
        ell(c, -50 * facing, hy - 155, 16, 16); paint(c, "#f4f4f4", 3)
    if p.get("animal") == "monkey":                  # Manganna the monkey: fur head, big ears, face mask
        fur = p.get("fur", "#7a4a2a")
        for sx in (-1, 1):
            ell(c, sx * 158, hy + 5, 58, 64); paint(c, fur)
            ell(c, sx * 160, hy + 8, 34, 40); paint(c, sk, 4)
        ell(c, 0, hy - 5, 150, 160); paint(c, fur)
        c.move_to(-40, hy - 150); c.curve_to(-20, hy - 215, 25, hy - 205, 10, hy - 150); c.close_path(); paint(c, fur, 5)
        for sx in (-1, 1):
            ell(c, sx * 55 + 10 * facing, hy - 22, 78, 80); c.set_source_rgb(*rgb(sk)); c.fill()
        ell(c, 10 * facing, hy + 72, 112, 82); c.set_source_rgb(*rgb(sk)); c.fill()
        ell(c, 10 * facing, hy + 72, 112, 82); c.set_source_rgb(*rgb(INK)); c.set_line_width(5); c.stroke()
    else:
        ell(c, 0, hy, 140, 155); paint(c, sk)
    # hair on top
    hc = p["hair_col"]
    if p["hair"] in ("ponytail", "bun"):
        c.move_to(-145, hy + 10); c.curve_to(-160, hy - 190, 160, hy - 200, 145, hy + 10)
        c.curve_to(130, hy - 70, 40, hy - 110, -20 * facing, hy - 60)
        c.curve_to(-60, hy - 100, -120, hy - 80, -145, hy + 10); c.close_path(); paint(c, hc)
    elif p["hair"] == "spiky" and "cap" in acc:
        for sx in (-1, 1):
            c.move_to(sx * 148, hy - 10); c.line_to(sx * 150, hy - 60); c.line_to(sx * 110, hy - 70); c.close_path()
            paint(c, hc, 4)
    elif p["hair"] == "spiky":
        c.move_to(-148, hy - 10)
        pts = [(-150, -120), (-110, -100), (-95, -185), (-50, -130), (-10, -205), (25, -135), (75, -195),
               (90, -120), (150, -150), (148, -10)]
        for (x, y) in pts:
            c.line_to(x, hy + y)
        c.curve_to(110, hy - 80, -60, hy - 90, -148, hy - 10); c.close_path(); paint(c, hc)
    elif p["hair"] == "neat":
        c.move_to(-146, hy + 5); c.curve_to(-160, hy - 185, 150, hy - 200, 146, hy - 5)
        c.curve_to(120, hy - 90, 30, hy - 120, -40, hy - 95); c.curve_to(-90, hy - 85, -130, hy - 50, -146, hy + 5)
        c.close_path(); paint(c, hc)
    elif p["hair"] == "white_bald":
        for sx in (-1, 1):
            c.move_to(sx * 150, hy + 20); c.curve_to(sx * 165, hy - 50, sx * 120, hy - 95, sx * 85, hy - 105)
            c.curve_to(sx * 110, hy - 60, sx * 120, hy - 10, sx * 120, hy + 30); c.close_path(); paint(c, hc, 5)
    if "cap" in acc:
        c.move_to(-150, hy - 50); c.curve_to(-150, hy - 230, 150, hy - 230, 150, hy - 50); c.close_path()
        paint(c, shade(sh, .8))
        c.move_to(-10 * facing, hy - 55); c.curve_to(120 * facing, hy - 75, 220 * facing, hy - 50, 215 * facing, hy - 30)
        c.curve_to(150 * facing, hy - 35, 50 * facing, hy - 40, -10 * facing, hy - 40); c.close_path()
        paint(c, shade(sh, .6))
        ell(c, 0, hy - 140, 22, 18); paint(c, "#f4c542", 4)
    # face
    ex = 55
    lookx = 12 * look
    for sx in (-1, 1):
        x = sx * ex + 10 * facing
        if blink:
            c.move_to(x - 36, hy - 15); c.curve_to(x - 15, hy, x + 15, hy, x + 36, hy - 15)
            c.set_source_rgb(*rgb(INK)); c.set_line_width(8); c.stroke()
        else:
            big = 1.18 if expr == "shock" else 1.0
            ell(c, x, hy - 20, 42 * big, 52 * big); paint(c, "#ffffff", 6)
            pr = 10 if expr == "shock" else 19
            ell(c, x + lookx, hy - 15, pr, pr + 2); c.set_source_rgb(*rgb("#111")); c.fill()
            ell(c, x + lookx - 6, hy - 22, 5, 5); c.set_source_rgb(1, 1, 1); c.fill()
        # eyebrows
        c.set_source_rgb(*rgb(INK if p["hair"] != "white_bald" else "#cfcfcf")); c.set_line_width(11)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        lift = -18 if expr == "shock" else (6 if expr == "laugh" else 0)
        c.move_to(x - 34, hy - 85 + lift + (sx * 4 if expr == "normal" else 0))
        c.curve_to(x - 10, hy - 100 + lift, x + 12, hy - 100 + lift, x + 34, hy - 88 + lift); c.stroke()
    if "glasses" in acc:
        c.set_source_rgb(*rgb("#222")); c.set_line_width(7)
        for sx in (-1, 1):
            x = sx * ex + 10 * facing
            ell(c, x, hy - 18, 54, 50); c.stroke()
        c.move_to(-ex + 10 * facing + 54, hy - 22); c.line_to(ex + 10 * facing - 54, hy - 22); c.stroke()
    if "bindi" in acc:
        ell(c, 10 * facing, hy - 105, 9, 9); c.set_source_rgb(*rgb("#d62828")); c.fill()
    # nose
    c.set_source_rgb(*rgb(INK)); c.set_line_width(6)
    c.move_to(14 * facing, hy + 30); c.curve_to(32 * facing, hy + 55, 20 * facing, hy + 66, 4 * facing, hy + 64); c.stroke()
    # mouth
    mx, my = 10 * facing, hy + 98
    if expr == "laugh":
        c.move_to(mx - 55, my - 12); c.curve_to(mx - 40, my + 60, mx + 40, my + 60, mx + 55, my - 12); c.close_path()
        paint(c, "#7a1f2b", 6)
        c.move_to(mx - 45, my - 8); c.line_to(mx + 45, my - 8); c.line_to(mx + 40, my + 6); c.line_to(mx - 40, my + 6)
        c.close_path(); c.set_source_rgb(1, 1, 1); c.fill()
    elif expr == "shock":
        ell(c, mx, my + 8, 24, 30); paint(c, "#7a1f2b", 6)
    elif mouth < 0.15:
        c.move_to(mx - 38, my - 6); c.curve_to(mx - 15, my + 16, mx + 15, my + 16, mx + 38, my - 6)
        c.set_source_rgb(*rgb(INK)); c.set_line_width(7); c.stroke()
    else:
        oh = 10 + 30 * mouth
        ell(c, mx, my + 4, 32 + 6 * mouth, oh); paint(c, "#7a1f2b", 6)
        ell(c, mx, my + 4 + oh * 0.5, 18, oh * 0.35); c.set_source_rgb(*rgb("#ff7b8a")); c.fill()
    if "mustache" in acc or "mustache_white" in acc:
        mc = "#1d1410" if "mustache" in acc else "#eeeeee"
        c.move_to(mx, my - 22)
        c.curve_to(mx - 30, my - 42, mx - 75, my - 30, mx - 70, my - 2)
        c.curve_to(mx - 50, my - 20, mx - 20, my - 16, mx, my - 12)
        c.curve_to(mx + 20, my - 16, mx + 50, my - 20, mx + 70, my - 2)
        c.curve_to(mx + 75, my - 30, mx + 30, my - 42, mx, my - 22); c.close_path(); paint(c, mc, 4)
    if "mic" in acc and mic is not None:
        hx, hy2 = mic
        limb(c, shx * facing, -700, hx * facing, hy2, 50, sh)
        c.save(); c.translate(hx * facing, hy2)
        c.rotate(0.55 * facing if hx > 170 else 0.15 * facing)
        rrect(c, -14, -120, 28, 150, 10); paint(c, "#1b1b1b", 5)
        rrect(c, -30, -150, 60, 50, 12); paint(c, "#e2385c", 5)
        ell(c, 0, -185, 38, 42); paint(c, "#2a2a2a", 5)
        c.restore()
        ell(c, hx * facing, hy2, 30, 30); paint(c, sk, 5)
    if expr == "laugh" or (p is not REPORTER and expr == "normal"):
        c.set_source_rgba(1, .45, .45, .25)
        for sx in (-1, 1):
            ell(c, sx * 85 + 10 * facing, hy + 50, 26, 15); c.fill()


SPR_W, SPR_H = 760, 1300


def person_sprite(p, scale, **kw):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, SPR_W, SPR_H)
    c = cairo.Context(s)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.translate(SPR_W / 2, SPR_H - 20); c.scale(scale, scale)
    draw_person(c, p, **kw)
    return surf_to_rgba(s)


# ------------------------------------------------------------------ backgrounds
def sky_and_ground(c, horizon=1250):
    g = cairo.LinearGradient(0, 0, 0, horizon)
    g.add_color_stop_rgb(0, *rgb("#5bb8f0")); g.add_color_stop_rgb(1, *rgb("#cdeeff"))
    c.rectangle(0, 0, W, horizon); c.set_source(g); c.fill()
    for (x, y, s) in ((180, 520, 1.0), (760, 430, 1.3), (520, 640, .8)):
        for dx, dy, r in ((0, 0, 60), (55, -25, 70), (115, 0, 60), (55, 20, 55)):
            ell(c, x + dx * s, y + dy * s, r * s, r * s * .8); c.set_source_rgb(1, 1, 1); c.fill()
    # paving with perspective
    c.rectangle(0, horizon, W, H - horizon); c.set_source_rgb(*rgb("#d9b9a3")); c.fill()
    c.set_source_rgb(*rgb("#8d6e5e")); c.set_line_width(4)
    vx = W / 2
    for k in range(-12, 13):
        c.move_to(vx + k * 40, horizon); c.line_to(vx + k * 260, H); c.stroke()
    y, step = horizon, 18
    while y < H:
        c.move_to(0, y); c.line_to(W, y); c.stroke(); y += step; step *= 1.28


def tree(c, x, y, s=1.0):
    rrect(c, x - 22 * s, y - 40 * s, 44 * s, 240 * s, 12 * s); paint(c, "#8a5a33")
    for dx, dy, r in ((0, -120, 130), (-100, -40, 95), (100, -40, 95), (-50, -200, 90), (60, -210, 95)):
        ell(c, x + dx * s, y + dy * s, r * s, r * s * .85); paint(c, "#4caf50", 6)
    for dx, dy, r in ((-30, -150, 40), (60, -90, 35)):
        ell(c, x + dx * s, y + dy * s, r * s, r * s * .7); c.set_source_rgb(*rgb("#7cd36b")); c.fill()


def bus(c, label):
    x0, y0, w, h = -40, 720, 1200, 600
    rrect(c, x0, y0, w, h, 60); paint(c, "#2741b8", 8)
    rrect(c, x0, y0 + h - 230, w, 120, 20); paint(c, "#7b4fe0", 6)
    for k in range(5):
        rrect(c, 250 + k * 170, y0 + 60, 140, 260, 18); paint(c, "#a8d8f5", 6)
        c.set_source_rgba(1, 1, 1, .6); c.set_line_width(10)
        c.move_to(270 + k * 170, y0 + 240); c.line_to(350 + k * 170, y0 + 90); c.stroke()
    rrect(c, 40, y0 + 60, 170, 560, 18); paint(c, "#ffcf7a", 6)          # open door
    rrect(c, 70, y0 + 330, 110, 180, 20); paint(c, "#6b3fd1", 5)          # seat
    rrect(c, 260, y0 - 70, 400, 70, 14); paint(c, "#111111", 6)            # route board
    for wx in (320, 930):
        ell(c, wx, y0 + h, 105, 105); paint(c, "#1f1f1f", 8); ell(c, wx, y0 + h, 50, 50); paint(c, "#dcdcdc", 6)
    return [(label, 460, y0 - 35, 46, "#ffb300")]


def shop(c, label):
    rrect(c, 60, 560, 960, 700, 10); paint(c, "#f4e1c1", 8)
    for k in range(8):
        c.rectangle(60 + k * 120, 560, 120, 120); c.set_source_rgb(*rgb("#e63950" if k % 2 == 0 else "#ffffff")); c.fill()
    c.rectangle(60, 560, 960, 120); c.set_source_rgb(*rgb(INK)); c.set_line_width(6); c.stroke()
    rrect(c, 300, 450, 480, 100, 16); paint(c, "#2f7d4a", 6)
    for row in range(3):
        rrect(c, 130, 740 + row * 150, 820, 18, 4); paint(c, "#8a5a33", 4)
        for k in range(9):
            col = ["#f4c542", "#e63950", "#3b6fd8", "#4caf50", "#ff8c42"][(k + row) % 5]
            rrect(c, 150 + k * 88, 670 + row * 150, 62, 70, 8); paint(c, col, 4)
    return [(label, 540, 500, 54, "#ffffff")]


def school(c, label):
    rrect(c, 40, 520, 1000, 740, 10); paint(c, "#f6d28b", 8)
    c.move_to(20, 530); c.line_to(540, 330); c.line_to(1060, 530); c.close_path(); paint(c, "#c0392b", 8)
    for r in range(2):
        for k in range(4):
            rrect(c, 110 + k * 240, 640 + r * 260, 150, 170, 10); paint(c, "#a8d8f5", 6)
    rrect(c, 380, 430, 320, 90, 14); paint(c, "#ffffff", 6)
    return [(label, 540, 475, 52, "#c0392b")]


def park(c, label):
    tree(c, 200, 1000, 1.25); tree(c, 880, 980, 1.1); tree(c, 540, 900, .8)
    rrect(c, 330, 1120, 420, 30, 8); paint(c, "#a0662f", 6); rrect(c, 330, 1070, 420, 28, 8); paint(c, "#a0662f", 6)
    for fx in (60, 140, 960, 1030):
        ell(c, fx, 1240, 18, 18); paint(c, "#ff6fa8", 4)
    return []


def office(c, label):
    rrect(c, 120, 330, 840, 930, 10); paint(c, "#7fa7c9", 8)
    for r in range(6):
        for k in range(5):
            rrect(c, 170 + k * 155, 450 + r * 125, 120, 90, 6); paint(c, "#cfe8fb", 5)
    rrect(c, 330, 360, 420, 70, 12); paint(c, "#16324f", 6)
    return [(label, 540, 395, 44, "#ffffff")]


SCENES = {"bus": bus, "shop": shop, "school": school, "park": park, "office": office, "street": shop}


LATIN_FONTS = ["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
               "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]


def fonts_for(lang, size):
    """(main font, latin font): the Kannada font has no English letters, so 'vs', 'WiFi'... use the Latin font."""
    from PIL import ImageFont, features
    lay = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    main = ImageFont.truetype(font_file(lang), size, layout_engine=lay)
    lf = next((f for f in LATIN_FONTS if Path(f).exists()), font_file(lang))
    return main, ImageFont.truetype(lf, size, layout_engine=lay)


def runs(txt, lang):
    if lang != "kannada":
        return [(txt, False)]
    return [(m, bool(re.match(r"[A-Za-z]", m))) for m in re.findall(r"[A-Za-z]+|[^A-Za-z]+", txt)]


def mixed_len(d, txt, lang, fm, fl, stroke=0):
    return sum(d.textlength(t, font=(fl if lat else fm)) for t, lat in runs(txt, lang)) + 2 * stroke


def mixed_draw(d, x, baseline, txt, lang, fm, fl, fill, stroke=0, stroke_fill=None):
    for t, lat in runs(txt, lang):
        f = fl if lat else fm
        d.text((x, baseline), t, font=f, fill=fill, anchor="ls", stroke_width=stroke, stroke_fill=stroke_fill)
        x += d.textlength(t, font=f)


def pil_text(img, txt, cx, cy, size, col, lang, stroke=6, maxw=1000):
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    fm, fl = fonts_for(lang, size)
    while mixed_len(d, txt, lang, fm, fl, stroke) > maxw and size > 24:
        size -= 3; fm, fl = fonts_for(lang, size)
    w = mixed_len(d, txt, lang, fm, fl, stroke)
    asc, desc = fm.getmetrics()
    mixed_draw(d, cx - w / 2 + stroke, cy + (asc - desc) / 2 - size * 0.12, txt, lang, fm, fl, col, stroke, INK)


def make_background(scene, title, lang):
    from PIL import Image
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    c = cairo.Context(s); c.set_line_join(cairo.LINE_JOIN_ROUND)
    sky_and_ground(c)
    if scene not in ("park",):
        tree(c, 90, 1150, .8); tree(c, 1010, 1130, .75)
    labels = SCENES.get(scene, park)(c, TEXT[lang].get({"bus": "bus_sign", "shop": "shop", "street": "shop",
                                                       "school": "school", "office": "office"}.get(scene, ""), ""))
    # title bar (purple, like the popular reels)
    c.rectangle(0, 215, W, 150); c.set_source_rgb(*rgb("#8e24aa")); c.fill()
    c.rectangle(0, 215, W, 10); c.set_source_rgb(*rgb("#6a1b7a")); c.fill()
    c.rectangle(0, 355, W, 10); c.set_source_rgb(*rgb("#6a1b7a")); c.fill()
    img = Image.fromarray(surf_to_rgba(s)[..., :3])
    for (txt, x, y, size, col) in labels:
        if txt:
            pil_text(img, txt, x, y, size, col, lang, stroke=4, maxw=440)
    pil_text(img, re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", title).strip(), W / 2, 292, 86,
             "#ffffff", lang, stroke=7, maxw=1020)
    return np.asarray(img).copy()


def caption_card(name, text, lang, col):
    """Subtitle card (speaker name + line, wrapped to 2-3 lines) -> premultiplied RGBA array."""
    from PIL import Image, ImageDraw, ImageFont, features
    lay = ImageFont.Layout.RAQM if features.check_feature("raqm") else ImageFont.Layout.BASIC
    ff = font_file(lang)
    size = 60
    while True:
        f, fl = fonts_for(lang, size)
        dd = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        words, rows, cur = text.split(), [], ""
        for w_ in words:
            t = (cur + " " + w_).strip()
            if mixed_len(dd, t, lang, f, fl) > 900 and cur:
                rows.append(cur); cur = w_
            else:
                cur = t
        rows.append(cur)
        if len(rows) <= 3 or size <= 40:
            break
        size -= 4
    lh = int(size * 1.5)
    hgt = 90 + lh * len(rows)
    img = Image.new("RGBA", (W - 60, hgt), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 30, W - 66, hgt - 4], 40, fill=(255, 255, 255, 240), outline=INK, width=7)
    fn, fnl = fonts_for(lang, 40)
    nw = mixed_len(d, name, lang, fn, fnl)
    d.rounded_rectangle([40, 4, 40 + nw + 50, 64], 22, fill=col, outline=INK, width=5)
    a2, d2 = fn.getmetrics()
    mixed_draw(d, 65, 34 + (a2 - d2) / 2 - 4, name, lang, fn, fnl, "#ffffff")
    y = 78
    asc, desc = f.getmetrics()
    for r in rows:
        w_ = mixed_len(d, r, lang, f, fl)
        mixed_draw(d, (W - 60) / 2 - w_ / 2, y + lh / 2 + (asc - desc) / 2 - size * 0.1, r, lang, f, fl, "#1b1b1b")
        y += lh
    a = np.asarray(img).astype(np.uint16)
    a[..., :3] = a[..., :3] * a[..., 3:4] // 255
    return a.astype(np.uint8)


def blit(frame, spr, x, y):
    """Paste a premultiplied RGBA sprite onto an RGB frame (clipped)."""
    h, w = spr.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    s = spr[y0 - y:y1 - y, x0 - x:x1 - x]
    reg = frame[y0:y1, x0:x1]
    a = s[..., 3:4].astype(np.uint16)
    reg[:] = ((reg.astype(np.uint16) * (255 - a) + 127) // 255 + s[..., :3]).astype(np.uint8)


# ------------------------------------------------------------------ audio
def tts(text, voice, pitch, out_mp3):
    if os.environ.get("SKIT_FAKE_TTS"):
        dur = 0.6 + 0.075 * len(text)
        t = np.arange(int(dur * SR)) / SR
        env = (0.5 + 0.5 * np.sin(2 * math.pi * 4.3 * t)) ** 2
        sig = 0.25 * env * np.sin(2 * math.pi * (170 + 30 * np.sin(2 * math.pi * 1.3 * t)) * t)
        wav = str(out_mp3) + ".wav"
        write_wav(wav, np.stack([sig, sig], 1))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav, str(out_mp3)], check=True)
        return
    import edge_tts

    async def go():
        await edge_tts.Communicate(text, voice, pitch=pitch, rate="+4%").save(str(out_mp3))
    last = None
    for _ in range(3):
        try:
            asyncio.run(go())
            if Path(out_mp3).exists() and Path(out_mp3).stat().st_size > 3000:
                return
        except Exception as e:
            last = e
        import time; time.sleep(4)
    raise RuntimeError(f"voice failed: {last}")


def load_audio(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    nz = np.nonzero(np.abs(a) > 0.01)[0]                    # trim silence at both ends
    return a[max(0, nz[0] - 800):nz[-1] + 1600] if len(nz) else a


def write_wav(path, st):
    import wave
    st = np.clip(st, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((st * 32767).astype(np.int16).tobytes())


def pluck(f, d, amp=.15):
    t = np.arange(int(d * SR)) / SR
    return amp * np.exp(-4 * t) * (np.sin(2 * math.pi * f * t) + .4 * np.sin(4 * math.pi * f * t))


def music(dur, seed):
    rnd = random.Random(seed)
    out = np.zeros(int(dur * SR) + SR)
    roots = [261.63, 220.0, 174.61, 196.0]
    scale = [1, 9 / 8, 5 / 4, 3 / 2, 5 / 3, 2]
    beat, t, i = 0.3, 0.0, 0
    while t < dur:
        r = roots[(i // 8) % 4]
        if i % 2 == 0:
            n = pluck(r / 2, .5, .10); k = int(t * SR); out[k:k + len(n)] += n[:len(out) - k]
        f = r * rnd.choice(scale)
        n = pluck(f, .35, .06 if rnd.random() < .7 else 0); k = int(t * SR); out[k:k + len(n)] += n[:len(out) - k]
        t += beat; i += 1
    return out[:int(dur * SR)]


def badum(amp=.5):
    t1 = np.arange(int(.12 * SR)) / SR
    tom = lambda f: amp * np.exp(-25 * t1) * np.sin(2 * math.pi * f * t1 * (1 - .3 * t1))
    t2 = np.arange(int(.7 * SR)) / SR
    rng = np.random.default_rng(3)
    cym = amp * .5 * np.exp(-5 * t2) * rng.standard_normal(len(t2))
    cym = cym - np.concatenate([[0], cym[:-1]]) * .9                     # bright
    out = np.zeros(int(1.0 * SR))
    out[:len(t1)] += tom(160); k = int(.18 * SR); out[k:k + len(t1)] += tom(120)
    k = int(.36 * SR); out[k:k + len(t2)] += cym[:len(out) - k] + tom(90)[:0].sum()
    return out


# ------------------------------------------------------------------ render
def voice_for(guest, lang):
    v = VOICES[lang]
    if guest == "amma":
        return v["amma"]
    if guest == "student":
        return v["student"]
    if guest in ("grandpa", "farmer"):
        return v["old"]
    return v["m"]


def render(out, skit, lang, seed=1):
    rnd = random.Random(seed)
    gkey = skit["guest"]
    gp = dict(GUESTS[gkey])
    scene = skit.get("scene") or gp.get("scene", "park")
    names = TEXT[lang]
    LEFT = skit.get("left_spec") or REPORTER                   # reporter by default, or a series hero
    left_name = skit.get("left_name") or names["reporter"]
    left_voice = tuple(skit.get("left_voice") or VOICES[lang]["f"])
    with tempfile.TemporaryDirectory(prefix="skit_") as tmp:
        tmp = Path(tmp)
        # 1) voices
        clips = []
        for i, (who, txt) in enumerate(skit["lines"]):
            v, pitch = left_voice if who == "R" else voice_for(gkey, lang)
            mp3 = tmp / f"l{i}.mp3"
            tts(txt, v, pitch, mp3)
            clips.append(load_audio(mp3))
        # 2) timeline
        t, lead, gap = 0.9, 0.9, 0.38
        segs = []
        for (who, txt), a in zip(skit["lines"], clips):
            d = len(a) / SR
            segs.append((t, t + d, who, txt, a))
            t += d + gap
        punch_t = segs[-1][1] + 0.15
        total = punch_t + 3.4                           # time for the "comment below" question card
        n = int(total * FPS)
        # 3) audio mix
        mix = np.zeros(int(total * SR) + SR)
        speech_env = np.zeros_like(mix)
        for (a0, a1, who, txt, a) in segs:
            k = int(a0 * SR); mix[k:k + len(a)] += a * 1.0; speech_env[k:k + len(a)] = 1
        bd = badum(.55); k = int(punch_t * SR); mix[k:k + len(bd)] += bd
        mu = music(total, seed)
        duck = np.convolve(speech_env[:len(mu)], np.ones(4800) / 4800, mode="same")
        mix[:len(mu)] += mu * (1 - 0.65 * duck)
        mix = mix[:int(total * SR)]
        peak = np.max(np.abs(mix)) or 1
        mix = mix / peak * 0.92
        write_wav(tmp / "mix.wav", np.stack([mix, mix], 1))
        # mouth levels per frame
        lvl = np.zeros(n); spk = [None] * n; cur_line = [-1] * n
        for li, (a0, a1, who, txt, a) in enumerate(segs):
            for fi in range(int(a0 * FPS), min(n, int(a1 * FPS) + 1)):
                k0 = int((fi / FPS - a0) * SR)
                chunk = a[max(0, k0):max(0, k0) + SR // FPS]
                lvl[fi] = float(np.sqrt(np.mean(chunk ** 2))) if len(chunk) else 0
                spk[fi] = who
        for li, (a0, a1, who, txt, a) in enumerate(segs):                 # subtitle stays until next line starts
            end = segs[li + 1][0] if li + 1 < len(segs) else total
            for fi in range(int(a0 * FPS), min(n, int(end * FPS))):
                cur_line[fi] = li
        mx = max(lvl.max(), 1e-6)
        lvl = np.clip(lvl / (mx * 0.55), 0, 1)
        # 4) sprites
        bg = make_background(scene, skit["title"], lang)
        rs, gs = LEFT.get("scale", 1.0) * 1.04, gp["scale"] * 1.04
        mic_guest, mic_self = (235, -700), (150, -690)
        R, G = {}, {}
        for m in (0, 1, 2):
            for bl in (False, True):
                for mk, mp in (("g", mic_guest), ("s", mic_self)):
                    R[(m, bl, mk)] = person_sprite(LEFT, rs, mouth=m / 2, blink=bl, look=1, mic=mp, facing=1)
                G[(m, bl)] = person_sprite(gp, gs, mouth=m / 2, blink=bl, look=-1, facing=-1)
        R["shock"] = person_sprite(LEFT, rs, expr=skit.get("left_end", "shock"), look=1, mic=mic_guest, facing=1)
        G["laugh"] = person_sprite(gp, gs, expr=skit.get("right_end") or "laugh", look=-1, facing=-1)
        cards = [caption_card(left_name if who == "R" else (skit.get("right_name") or names["guest"][gkey]), txt, lang,
                              "#e2385c" if who == "R" else "#2c6fd6") for (_, _, who, txt, _) in segs]
        cq = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", str(skit.get("question") or "")).strip()
        cta = caption_card(COMMENT[lang], cq, lang, "#1f9d55") if cq else None
        # 5) frames -> ffmpeg
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
               "-i", "-", "-i", str(tmp / "mix.wav"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", "-shortest",
               "-movflags", "+faststart", str(out)]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        blink_r = sorted(rnd.uniform(1, total) for _ in range(int(total / 3)))
        blink_g = sorted(rnd.uniform(1, total) for _ in range(int(total / 3)))
        rx, gx, base_y = 300 - SPR_W // 2, 790 - SPR_W // 2, 1900 - SPR_H
        for fi in range(n):
            tt = fi / FPS
            fr = bg.copy()
            who = spk[fi]
            m = 0 if who is None else (2 if lvl[fi] > .55 else (1 if lvl[fi] > .18 else 0))
            pun = tt >= punch_t
            br = any(0 <= tt - b < .12 for b in blink_r)
            bgk = any(0 <= tt - b < .12 for b in blink_g)
            mic_k = "s" if who == "R" else "g"
            if fi > 0 and spk[fi] is None and cur_line[fi] >= 0:
                mic_k = "s" if segs[cur_line[fi]][2] == "R" and tt < segs[cur_line[fi]][1] + .2 else "g"
            rspr = R["shock"] if pun else R[(m if who == "R" else 0, br, mic_k)]
            gspr = G["laugh"] if pun else G[(m if who == "G" else 0, bgk)]
            ry = base_y + int(4 * math.sin(tt * 2.1)) - (int(6 * abs(math.sin(tt * 9))) if who == "R" else 0)
            gy = base_y + int(4 * math.sin(tt * 1.8 + 1)) - (int(6 * abs(math.sin(tt * 8))) if who == "G" else 0)
            if pun:
                gy -= int(10 * abs(math.sin((tt - punch_t) * 14)))
                ry += int(min(1, (tt - punch_t) * 6) * 18)
            blit(fr, gspr, gx, gy)
            blit(fr, rspr, rx, ry)
            li = cur_line[fi]
            if pun and cta is not None and tt >= punch_t + 1.0:      # ask viewers to comment (more comments = more reach)
                li = -1
                pop = min(1.0, (tt - punch_t - 1.0) * 6)
                blit(fr, cta, 30, 395 + int((1 - pop) * 40))
            if li >= 0:
                card = cards[li]
                pop = min(1.0, (tt - segs[li][0]) * 8 + .4)
                yy = 395 + int((1 - pop) * 30)
                blit(fr, card, 30, yy)
            if pun:                                   # little camera punch-in + shake
                p_ = min(1.0, (tt - punch_t) * 5)
                z = 1 + 0.06 * p_
                sx = int(8 * math.sin((tt - punch_t) * 40) * max(0, 1 - (tt - punch_t) * 2))
                from PIL import Image
                big = np.asarray(Image.fromarray(fr).resize((int(W * z), int(H * z)), Image.BILINEAR))
                ox = (big.shape[1] - W) // 2 + sx
                oy = (big.shape[0] - H) // 2 + int(140 * (z - 1) * 2)
                ox = max(0, min(big.shape[1] - W, ox)); oy = max(0, min(big.shape[0] - H, oy))
                fr = np.ascontiguousarray(big[oy:oy + H, ox:ox + W])
            ff.stdin.write(fr.tobytes())
        ff.stdin.close()
        if ff.wait() != 0:
            raise RuntimeError("ffmpeg failed")
    return total


# ------------------------------------------------------------------ pick a skit (Gemini first, bank backup)
def gemini_skit(g, cfg, lang, region, avoid, topic="", avoid_guests=()):
    guests = ", ".join(k for k in GUESTS if not (region == "usa" and k in ("conductor",)) and k not in avoid_guests)
    prompt = f"""Write ONE short ORIGINAL comedy skit for a vertical cartoon Short: a TV reporter (woman) interviews a
funny guest on the street. Language: {'Kannada (Kannada script, natural everyday Bengaluru/Mysuru spoken Kannada)' if lang == 'kannada' else 'simple American English'}.
Audience: {'Kannada families and young people' if region == 'india' else 'American families and young adults'}.
TOPIC this time: {topic or 'any relatable everyday situation'} - build the joke around it.
The goal is MANY views, shares and comments: viewers must think "this is SO true" and tag a friend.
Line 1 must hook in 2 seconds (a surprising or very relatable question).
It must be clean, family-friendly, relatable everyday humour (traffic, exams, office, prices, family, weather, gym,
mobile phones) with a clear twist in the LAST line said by the guest. No politics, religion, castes, real people or brands.
4 to 6 lines, each under 14 words, alternating reporter (R) and guest (G), starting with R, ending with G.
Guest must be one of: {guests}.
Do not reuse these jokes: {avoid}
Return JSON only: {{"guest": "...", "title": "{'Kannada' if lang == 'kannada' else 'English'} title, max 32 chars, ends with 😂",
"lines": [["R", "..."], ["G", "..."]], "question": "short comment question in the same language"}}"""
    t = g.gemini_text(cfg, prompt, timeout=90)
    if not t:
        return None
    try:
        s = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
        ok = (s.get("guest") in GUESTS and 4 <= len(s.get("lines", [])) <= 7 and s["lines"][0][0] == "R"
              and s["lines"][-1][0] == "G" and all(len(str(x[1])) < 140 for x in s["lines"]) and s.get("title"))
        if ok and lang == "kannada" and (any(g.wrong_script(x[1], "kannada") for x in s["lines"])
                                         or not re.search(r"[\u0C80-\u0CFF]", s["lines"][0][1])):
            ok = False
        return s if ok else None
    except Exception:
        return None


def bank_skit(state, region, lang, avoid_guests=()):
    """A ready-made joke never used before on this channel (None when all are used: then no skit, never a repeat)."""
    pool = [b for b in BANK if b["region"] == region and b["lang"] == lang]
    done = set(state.get("skit_done") or [])
    fresh = [b for b in pool if b["title"] not in done]
    if not fresh:
        return None
    best = [b for b in fresh if b["guest"] not in avoid_guests] or fresh
    return dict(random.choice(best))


def make_talk_skit(g, cfg, state, lang_key):
    india = "India" in str(cfg.get("_ch") or "")
    lang = "kannada" if india else "english"
    region = "india" if india else "usa"
    skit = None
    topics = TOPICS[region]
    ti = int(state.get("skit_topic_i", random.randrange(len(topics)))) % len(topics)
    topic = topics[ti]
    state["skit_topic_i"] = ti + 1
    recent_guests = tuple((state.get("skit_guests") or [])[-3:])
    if cfg.get("skit_use_gemini", True):
        for attempt in range(2):
            try:
                skit = gemini_skit(g, cfg, lang, region, "; ".join((state.get("skit_done") or [])[-40:]) or "(none)",
                                   topic, recent_guests)
            except Exception as e:
                g.log(f"   skit writer: {str(e)[:80]}")
            if skit and str(skit["title"]).strip() in set(state.get("skit_done") or []):
                skit = None                              # same title as before -> never repeat
            if skit:
                break
    if not skit:
        skit = bank_skit(state, region, lang, recent_guests)
        if not skit:
            raise RuntimeError("no new joke today (Gemini busy and every ready-made joke already used) - skipped, no repeat")
        g.log("   skit: using a ready-made joke from the bank (never used before)")
    g.log(f"[skit] topic: {topic}")
    g.log(f"[skit] {skit['guest']}: {skit['title']}")
    tags = (["#kannadacomedy", "#kannadafunny", "#comedy", "#cartoon", "#kannada"] if india else
            ["#comedy", "#funny", "#cartoon", "#animation", "#relatable"])
    title = str(skit["title"])[:60]
    out_dirs = [Path(f).expanduser() for f in (cfg.get("output_folders") or [cfg.get("output_folder")]) if f]
    with tempfile.TemporaryDirectory(prefix="talkskit_") as tmp:
        tmp = Path(tmp)
        dur = render(tmp / "final.mp4", skit, lang, seed=random.randint(1, 10 ** 6))
        name = g.safe_filename(f"{title} #shorts #comedy {'#kannadacomedy' if india else '#funny'}"[:95])
        talk = "\n".join(("🎤 " if w == "R" else "😎 ") + x for w, x in skit["lines"])
        script = {"title": title, "description": talk, "hashtags": tags,
                  "comment_question": skit.get("question") or ("ನಿಮಗೂ ಹೀಗೆ ಆಗಿದ್ಯಾ? 😂" if india else "Relatable? 😂"),
                  "mood": "funny"}
        g.write_post_kit(out_dirs[0] if out_dirs else tmp, name, script, cfg, lang)
        finals = []
        for od in out_dirs:
            od.mkdir(parents=True, exist_ok=True)
            part = Path(tempfile.gettempdir()) / f"skit_partial_{random.randint(1, 10 ** 9)}.mp4"
            shutil.copyfile(tmp / "final.mp4", part)
            dst = od / f"{name}.mp4"
            shutil.move(str(part), str(dst))
            finals.append(dst)
    state.setdefault("skit_guests", []).append(skit["guest"])
    state["skit_guests"] = state["skit_guests"][-20:]
    state.setdefault("skit_done", []).append(title)
    state["skit_done"] = state["skit_done"][-400:]
    g.log(f"Skit ready ({dur:.0f}s): {finals[0].name if finals else '-'}")
    return (finals[0] if finals else None), dur


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "skit_test.mp4"
    lang = sys.argv[2] if len(sys.argv) > 2 else "kannada"
    idx = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    pool = [b for b in BANK if b["lang"] == lang]
    sk = pool[idx % len(pool)]
    print("skit:", sk["title"])
    import time; t0 = time.time()
    d = render(out, sk, lang, seed=idx + 1)
    print(f"done {out} {d:.1f}s in {time.time() - t0:.0f}s")
