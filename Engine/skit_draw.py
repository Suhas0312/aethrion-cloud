"""
Comic-skit drawings: 2D cartoon characters with talking mouths, as animated SVG scenes.
Used by generate.py (style SKIT). Pure Python - no extra libraries.
"""

HEAD = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920">'

CSS = """
.fb{transform-box:fill-box;transform-origin:center}
@keyframes blink{0%,92%,100%{transform:scaleY(1)}95%{transform:scaleY(.1)}}
.eye{transform-box:fill-box;transform-origin:center;animation:blink 3.2s infinite}
@keyframes talk{0%,100%{transform:translateY(0) rotate(0)}50%{transform:translateY(-6px) rotate(-1deg)}}
.talk{transform-box:fill-box;transform-origin:50% 100%;animation:talk .6s ease-in-out infinite}
@keyframes zoomx{from{transform:scale(1.0)}to{transform:scale(1.07)}}
.zx{transform-origin:540px 900px;animation:zoomx 6s ease-out both}
@keyframes shake{0%,100%{transform:translateX(0)}25%{transform:translateX(-12px)}75%{transform:translateX(12px)}}
.sh{animation:shake .15s linear 8 both;animation-delay:.2s}
@keyframes pop{0%{transform:scale(0)}70%{transform:scale(1.2)}100%{transform:scale(1)}}
.pop{transform-box:fill-box;transform-origin:center;animation:pop .4s ease-out both}
@keyframes bang{0%,100%{transform:rotate(0)}30%{transform:rotate(-35deg)}45%{transform:rotate(10deg)}}
.gavel{transform-box:fill-box;transform-origin:90% 90%;animation:bang .5s ease-in-out 3 both}
@keyframes up{0%,100%{transform:translateY(0)}50%{transform:translateY(-30px)}}
.hands{animation:up .8s ease-in-out infinite}
@keyframes jump{0%,100%{transform:translateY(0)}50%{transform:translateY(-40px)}}
.jump{animation:jump .5s ease-in-out infinite}
@keyframes tw{0%,100%{opacity:.2}50%{opacity:1}}
.tw{animation:tw 1.6s ease-in-out infinite}
"""

SKIN = {"light": "#f0c29a", "medium": "#e2a97f", "brown": "#c98c62", "dark": "#a86d48"}
TYPES = ("old_man", "grandma", "boy", "girl", "man", "woman", "teacher")


def bg(setting):
    s = (setting or "living_room").lower()
    if "court" in s:
        cols = "".join(f'<rect x="{x}" y="120" width="70" height="900" rx="12"/>' for x in range(40, 1080, 160))
        return (f'<rect width="1080" height="1920" fill="#c8a37a"/><rect width="1080" height="1100" fill="#e9d6b5"/>'
                f'<g fill="#b98a5e" opacity=".55">{cols}</g><rect y="1100" width="1080" height="820" fill="#8a5a36"/>'
                f'<rect y="1100" width="1080" height="40" fill="#6d4426"/>')
    if "class" in s or "school" in s:
        return ('<rect width="1080" height="1920" fill="#f3e6c8"/><rect x="90" y="180" width="900" height="520" rx="20" '
                'fill="#2f5d3a" stroke="#8a5a36" stroke-width="26"/><path d="M180 300 L480 300 M180 380 L600 380 M180 460 '
                'L420 460" stroke="#e8f0e0" stroke-width="10" opacity=".6"/><rect y="1150" width="1080" height="770" fill="#c9a27a"/>')
    if "kitchen" in s:
        tiles = "".join(f'<rect x="{x}" y="{y}" width="118" height="118" fill="#fff" stroke="#cfe3ea" stroke-width="4"/>'
                        for x in range(0, 1080, 120) for y in range(0, 1100, 120))
        return (f'<rect width="1080" height="1920" fill="#dff1f5"/>{tiles}<rect y="1100" width="1080" height="820" fill="#b07a4f"/>'
                f'<rect x="60" y="300" width="300" height="220" rx="16" fill="#9fd3e6" stroke="#6a9fb3" stroke-width="10"/>')
    if "street" in s or "market" in s:
        b = "".join(f'<rect x="{x}" y="{y}" width="200" height="{1200 - y}" fill="{c}"/>'
                    for x, y, c in [(0, 300, "#f2b880"), (220, 200, "#8ecae6"), (440, 350, "#f4a261"),
                                    (660, 250, "#90be6d"), (880, 320, "#e76f51")])
        return (f'<rect width="1080" height="1920" fill="#bde0fe"/>{b}<rect y="1150" width="1080" height="770" fill="#9a9a9a"/>')
    if "office" in s:
        return ('<rect width="1080" height="1920" fill="#e8edf3"/><rect x="120" y="200" width="380" height="420" fill="#bcd4e6" '
                'stroke="#7a95ab" stroke-width="12"/><rect x="580" y="200" width="380" height="420" fill="#bcd4e6" stroke="#7a95ab" '
                'stroke-width="12"/><rect y="1150" width="1080" height="770" fill="#6c7a89"/>')
    # living room (default)
    return ('<rect width="1080" height="1920" fill="#fde2c8"/><rect x="620" y="220" width="340" height="380" rx="14" '
            'fill="#a8dadc" stroke="#c9895b" stroke-width="14"/><rect x="60" y="760" width="560" height="260" rx="60" fill="#e76f51"/>'
            '<rect y="1120" width="1080" height="800" fill="#c9895b"/>')


def mouth(cx, cy, w, track, sec, lip="#7a2a20"):
    if not track:
        track = [0]
    ry = {0: 3, 1: w * 0.18, 2: w * 0.34}
    kt = ";".join(f"{i / len(track):.4f}" for i in range(len(track)))
    v1 = ";".join(f"{ry[v]:.1f}" for v in track)
    v2 = ";".join(f"{ry[v] * 0.45:.1f}" for v in track)
    return (f'<ellipse cx="{cx}" cy="{cy}" rx="{w / 2}" ry="3" fill="#5a1410" stroke="{lip}" stroke-width="6">'
            f'<animate attributeName="ry" values="{v1}" keyTimes="{kt}" dur="{sec:.3f}s" calcMode="discrete" fill="freeze"/>'
            f'</ellipse><ellipse cx="{cx}" cy="{cy + 8}" rx="{w * 0.25}" ry="0" fill="#e86a6a">'
            f'<animate attributeName="ry" values="{v2}" keyTimes="{kt}" dur="{sec:.3f}s" calcMode="discrete" fill="freeze"/>'
            f'</ellipse>')


def brows(emotion, hair="#2b1a10"):
    e = (emotion or "").lower()
    if e in ("angry", "smug"):
        return (f'<path d="M380 800 L490 835 M700 800 L590 835" stroke="{hair}" stroke-width="16" stroke-linecap="round"/>')
    if e in ("shocked", "surprised", "scared"):
        return (f'<path d="M380 780 Q435 750 490 780 M590 780 Q645 750 700 780" stroke="{hair}" stroke-width="14" '
                f'fill="none" stroke-linecap="round"/>')
    if e == "sad":
        return (f'<path d="M380 830 L490 800 M700 830 L590 800" stroke="{hair}" stroke-width="14" stroke-linecap="round"/>')
    return (f'<path d="M385 815 Q435 790 490 815 M590 815 Q645 790 695 815" stroke="{hair}" stroke-width="14" '
            f'fill="none" stroke-linecap="round"/>')


def character(c, track, sec, emotion="", action="", big=True):
    """One character close-up (1080x1920 space). c = {type, shirt, skin, name}."""
    t = c.get("type", "man") if c.get("type") in TYPES else "man"
    skin = SKIN.get(c.get("skin", "medium"), c.get("skin") if str(c.get("skin", "")).startswith("#") else SKIN["medium"])
    shirt = c.get("shirt") or {"old_man": "#1d1d24", "grandma": "#2f9e5b", "boy": "#fafafa", "girl": "#ff8fb1",
                               "man": "#4f86c6", "woman": "#c0392b", "teacher": "#6c5ce7"}[t]
    hair = {"old_man": "#e8e8e8", "grandma": "#9a9aa0"}.get(t, "#1c1c1c")
    parts = [f'<path d="M190 1920 Q200 1330 540 1300 Q880 1330 890 1920Z" fill="{shirt}" stroke="#222" stroke-width="10"/>']
    if t == "old_man" and c.get("robe"):
        parts.append('<path d="M500 1310 L540 1460 L580 1310Z" fill="#fff"/>')
    if t == "boy":
        parts.append('<path d="M520 1320 L560 1320 L585 1620 L540 1680 L495 1620Z" fill="#d0021b"/>')
    parts.append(f'<circle cx="540" cy="900" r="300" fill="{skin}" stroke="#4a2c1a" stroke-width="10"/>')
    parts.append(f'<ellipse cx="240" cy="920" rx="40" ry="62" fill="{skin}" stroke="#4a2c1a" stroke-width="8"/>'
                 f'<ellipse cx="840" cy="920" rx="40" ry="62" fill="{skin}" stroke="#4a2c1a" stroke-width="8"/>')
    # hair
    if t == "old_man":
        parts.append('<path d="M260 820 Q270 700 330 690 M820 820 Q810 700 750 690" stroke="#ddd" stroke-width="26" fill="none" stroke-linecap="round"/>')
    elif t == "grandma":
        parts.append('<path d="M250 820 Q300 560 540 560 Q780 560 830 820 Q760 680 540 690 Q320 680 250 820Z" fill="#9a9aa0"/>'
                     '<circle cx="540" cy="560" r="95" fill="#9a9aa0" stroke="#6b6b72" stroke-width="8"/>'
                     '<circle cx="540" cy="760" r="14" fill="#d0021b"/>')
    elif t == "boy":
        parts.append('<path d="M270 800 Q300 600 540 600 Q780 600 810 800 Q700 690 540 700 Q380 690 270 800Z" fill="#1c1c1c"/>' +
                     "".join(f'<path d="M{x} 690 L{x + 40} {560 - (i % 2) * 40} L{x + 80} 690Z" fill="#1c1c1c"/>'
                             for i, x in enumerate(range(300, 760, 80))))
    elif t == "girl":
        parts.append('<path d="M240 900 Q240 580 540 580 Q840 580 840 900 Q760 700 540 700 Q320 700 240 900Z" fill="#2b1a10"/>'
                     '<path d="M820 760 Q960 820 900 1100" stroke="#2b1a10" stroke-width="70" fill="none" stroke-linecap="round"/>'
                     '<circle cx="815" cy="745" r="26" fill="#ff5fa2"/>')
    elif t == "woman":
        parts.append('<path d="M220 1150 Q200 600 540 580 Q880 600 860 1150 Q840 760 540 700 Q240 760 220 1150Z" fill="#3b2314"/>')
    elif t == "teacher":
        parts.append('<path d="M240 860 Q260 590 540 590 Q820 590 840 860 Q760 700 540 700 Q320 700 240 860Z" fill="#3b2314"/>')
    else:  # man
        parts.append('<path d="M250 820 Q270 600 540 600 Q810 600 830 820 Q760 690 540 700 Q320 690 250 820Z" fill="#1c1c1c"/>')
    # eyes, glasses, brows, nose, cheeks
    parts.append('<g class="eye"><ellipse cx="435" cy="880" rx="34" ry="40" fill="#fff"/><ellipse cx="645" cy="880" rx="34" ry="40" fill="#fff"/>'
                 '<circle cx="443" cy="886" r="18" fill="#2b1a10"/><circle cx="637" cy="886" r="18" fill="#2b1a10"/>'
                 '<circle cx="449" cy="878" r="6" fill="#fff"/><circle cx="643" cy="878" r="6" fill="#fff"/></g>')
    if t in ("old_man", "grandma", "teacher") or c.get("glasses"):
        g = "#222" if t != "grandma" else "#7a4a1a"
        parts.append(f'<circle cx="435" cy="880" r="64" fill="none" stroke="{g}" stroke-width="9"/>'
                     f'<circle cx="645" cy="880" r="64" fill="none" stroke="{g}" stroke-width="9"/>'
                     f'<path d="M499 880 L581 880" stroke="{g}" stroke-width="9"/>')
    parts.append(brows(emotion, "#eee" if t == "old_man" else hair))
    parts.append('<path d="M545 920 Q525 965 550 978" stroke="#9a5a3a" stroke-width="10" fill="none" stroke-linecap="round"/>'
                 '<ellipse cx="400" cy="995" rx="40" ry="22" fill="#ff9a9a" opacity=".5"/>'
                 '<ellipse cx="680" cy="995" rx="40" ry="22" fill="#ff9a9a" opacity=".5"/>')
    parts.append(mouth(540, 1060, 115, track, sec))
    if t == "old_man":
        parts.append('<path d="M390 985 Q460 945 540 970 Q620 945 690 985 Q640 1008 540 992 Q440 1008 390 985Z" '
                     'fill="#f3f3f3" stroke="#bbb" stroke-width="5"/>')
    # gestures
    a = (action or "").lower()
    extra = ""
    if a == "point":
        extra = (f'<g class="pop" style="animation-delay:.6s"><path d="M860 1300 L1010 1170" stroke="{skin}" stroke-width="60" '
                 f'stroke-linecap="round"/><path d="M1010 1170 L1065 1130" stroke="{skin}" stroke-width="24" stroke-linecap="round"/></g>')
    elif a in ("hands_up", "shrug"):
        extra = (f'<g class="hands"><path d="M150 1320 L150 1060 M930 1320 L930 1060" stroke="{skin}" stroke-width="56" '
                 f'stroke-linecap="round"/></g>')
    elif a == "bang":
        extra = ('<g class="gavel"><rect x="760" y="1420" width="200" height="80" rx="16" fill="#6d4426" stroke="#3b2414" '
                 'stroke-width="8"/><rect x="845" y="1490" width="30" height="220" fill="#8a5a36" stroke="#3b2414" stroke-width="6"/></g>')
    body = "".join(parts)
    cls = "sh" if (emotion or "").lower() in ("shocked", "angry") else ""
    return f'<g class="{cls}"><g class="talk">{body}</g>{extra}</g>'


def _esc(t):
    return str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def name_tag(label):
    """Speaker name pill at the top of the frame."""
    if not label:
        return ""
    w = min(900, 120 + 46 * len(str(label)))
    return (f'<g class="pop"><rect x="{540 - w / 2:.0f}" y="150" width="{w}" height="120" rx="60" fill="#ffd400" '
            f'stroke="#222" stroke-width="8"/><text x="540" y="232" text-anchor="middle" font-size="70" '
            f'font-weight="800" font-family="Arial Rounded MT Bold, Arial, sans-serif" fill="#222">{_esc(label)}</text></g>')


def scene_svg(setting, char, track, sec, emotion="", action="", label=""):
    return (HEAD + f'<defs><style>{CSS}</style></defs>{bg(setting)}<g class="zx">'
            f'{character(char, track, sec, emotion, action)}</g>{name_tag(label)}</svg>')


def group_svg(setting, chars, track, sec):
    """Wide shot of all characters (used for the ending / narrator lines)."""
    n = max(1, len(chars))
    s = 0.42 if n >= 3 else 0.5
    step = 1080 / n
    g = ""
    for i, c in enumerate(chars):
        cx = step * (i + 0.5)
        g += (f'<g transform="translate({cx - 540 * s:.0f} {1920 - 1920 * s - 80:.0f}) scale({s})">'
              f'{character(c, [0], sec, "happy", "")}</g>')
    return (HEAD + f'<defs><style>{CSS}</style></defs>{bg(setting)}<g class="zx">{g}</g></svg>')
