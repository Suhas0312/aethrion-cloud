#!/usr/bin/env python3
"""
AETHRION WEEKLY GROWTH LOOP  (post -> measure -> learn -> adjust), runs in the cloud every Sunday.

1. MEASURE  - reads the last 14 days of Reels on both Instagram accounts with Meta's free API
              (views, reach, likes, comments, shares, saves) - the token is the one META_SETUP saved.
2. LEARN    - Gemini studies what worked (which shows, quote moods, languages, hooks) + this week's
              real Google Trends, and writes a short report + new ideas.
3. ADJUST   - next week's quote moods are weighted towards what worked, and new story ideas are
              queued for days the 30-day calendar leaves open. Nothing already planned is changed.
4. REPORT   - "Weekly growth report <date>.md" in Google Drive > Aethrion_Archive + a phone message.

    python3 growth_loop.py            (needs env META_JSON, Engine/api_keys.json, Drive at AETHRION_ARCHIVE)
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import generate as g  # noqa: E402

V = os.environ.get("META_API_VERSION", "v23.0")
G = f"https://graph.facebook.com/{V}"
CH = {"india": ("India_AethrionInfinity888", "1489339687590141"), "usa": ("USA_AethrionFrontier", "1512822025240957")}
MOOD_WORDS = ["love", "life", "motivation", "funny", "friendship", "emotional", "family", "hope", "self-respect",
              "childhood", "kids learning", "leadership", "work and career", "business wisdom", "learning every day",
              "opportunities", "kindness and social service"]


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.loads(r.read().decode() or "{}")


def reels(ig_id, token, days=14):
    since = datetime.utcnow() - timedelta(days=days)
    out, url = [], (f"{G}/{ig_id}/media?fields=id,caption,timestamp,media_product_type,like_count,comments_count,"
                    f"permalink&limit=50&access_token={urllib.parse.quote(token)}")
    while url and len(out) < 120:
        d = get(url)
        for m in d.get("data", []):
            ts = datetime.strptime(m["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")
            if ts < since:
                return out
            row = {"date": ts.strftime("%Y-%m-%d %H:%M"), "caption": (m.get("caption") or "")[:160],
                   "likes": m.get("like_count", 0), "comments": m.get("comments_count", 0), "link": m.get("permalink")}
            for metrics in ("views,reach,saved,shares", "reach,saved,shares", "reach"):
                try:
                    ins = get(f"{G}/{m['id']}/insights?metric={metrics}&access_token={urllib.parse.quote(token)}")
                    for it in ins.get("data", []):
                        row[it["name"]] = (it.get("values") or [{}])[0].get("value", it.get("total_value", {}).get("value"))
                    break
                except Exception:
                    continue
            out.append(row)
        url = d.get("paging", {}).get("next")
    return out


def kind_of(caption):
    c = caption.lower()
    for w in MOOD_WORDS:
        if f"#{w}" in c or w in c[:80]:
            return f"quote:{w}"
    return "story"


def main():
    meta = json.loads(os.environ.get("META_JSON") or "{}").get("pages", {})
    cfg = g.load_config(g.resolve_settings("india"))
    data = {}
    for ch, (folder, page_id) in CH.items():
        p = meta.get(page_id) or {}
        rows = []
        if p.get("ig_id") and p.get("token"):
            try:
                rows = reels(p["ig_id"], p["token"])
            except Exception as e:
                print(f"[growth] {ch}: Instagram stats not readable ({str(e)[:150]})")
        for r in rows:
            r["kind"] = kind_of(r["caption"])
        data[ch] = rows
        print(f"[growth] {ch}: {len(rows)} reels in the last 14 days")
    trends = {ch: g.google_trends("IN" if ch == "india" else "US") for ch in CH}
    prompt = f"""You are the growth manager of two YouTube Shorts / Instagram Reels channels.
AETHRION INFINITY (India, mostly Kannada, some English): Gemini animated stories (shows: Aa Dinagalu 90s kids,
Nagu Nagu Mane Kannada family comedy, Karnataka Hidden Wonders, One Minute of Wisdom, Stories That Touch the Heart,
Life Lessons) + 2 quote posts a day (moods: {', '.join(MOOD_WORDS)}).
Aethrion Frontier (USA, English only): stories (Laugh Every Day, Back in the 90s, Did You Know?) + 2 quote posts a day.

Real Instagram numbers of the last 14 days (views/reach/likes/comments/shares/saved per post):
INDIA: {json.dumps(data.get('india', [])[:60], ensure_ascii=False)}
USA: {json.dumps(data.get('usa', [])[:60], ensure_ascii=False)}
Real trending searches today - India: {trends['india'] or '(unavailable)'} | USA: {trends['usa'] or '(unavailable)'}

Judge by shares, saves, comments and views together (not likes alone). Never invent numbers; if there is little
data say so and give your best careful guess. Return JSON only:
{{"report": "8-12 short lines in simple English: what worked, what did not, why, and 3 concrete changes",
 "mood_weights": {{"india": {{"love": 1.0, ...one weight 0.5-2.0 per mood...}}, "usa": {{...}}}},
 "ideas": {{"india": [5 ideas as "SHOWKIND: one-line original story idea" where SHOWKIND is one of FUN, EMOTION,
            NOSTALGIA, TRAVEL, MORAL, MOTIVATION - Kannada-family/Karnataka flavour, true facts only],
           "usa": [3 ideas, same format, American family flavour]}},
 "best_hooks": ["5 short hook lines that would suit next week's posts"]}}"""
    plan = None
    for _ in range(4):
        try:
            t = g.gemini_text(cfg, prompt)
            t = re.sub(r"^```(?:json)?|```$", "", (t or "").strip()).strip()
            plan = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
            break
        except Exception as e:
            print(f"[growth] retry: {str(e)[:120]}")
            time.sleep(600)
    if not plan:
        sys.exit("[growth] could not write this week's plan")
    # ADJUST: weights + idea queue go into each channel's state (the daily runs read them)
    for ch, (folder, _) in CH.items():
        sf = g.ROOT / folder / "state.json"
        st = g.load_json(sf, {})
        w = (plan.get("mood_weights") or {}).get(ch) or {}
        st["quote_mood_weights"] = {k: max(0.5, min(2.0, float(v))) for k, v in w.items()
                                    if isinstance(v, (int, float))}
        if ch == "india":                              # the India run writes all Gemini scripts
            q = [{"ed": e, "idea": i} for e in CH for i in (plan.get("ideas") or {}).get(e, [])
                 if isinstance(i, str) and ":" in i]
            st["idea_queue"] = [x for x in (st.get("idea_queue") or []) if isinstance(x, dict)][-6:] + q
        st["best_hooks"] = plan.get("best_hooks", [])[:8]
        g.save_json(sf, st)
    today = datetime.utcnow() + timedelta(hours=5, minutes=30)
    md = [f"# Weekly growth report - {today:%d %b %Y}", "", plan.get("report", ""), "",
          "## New story ideas queued", ""]
    for ch in CH:
        md += [f"**{ch.upper()}**"] + [f"- {i}" for i in (plan.get("ideas") or {}).get(ch, [])] + [""]
    md += ["## Hooks to try", ""] + [f"- {h}" for h in plan.get("best_hooks", [])] + ["", "## Raw numbers", ""]
    for ch, rows in data.items():
        md.append(f"**{ch.upper()}** ({len(rows)} posts)")
        for r in sorted(rows, key=lambda r: -(r.get("views") or r.get("reach") or 0))[:15]:
            md.append(f"- {r['date']} | views {r.get('views', '-')} | reach {r.get('reach', '-')} | likes {r['likes']} | "
                      f"comments {r['comments']} | shares {r.get('shares', '-')} | saved {r.get('saved', '-')} | "
                      f"{r['caption'][:60].replace(chr(10), ' ')}")
        md.append("")
    arch = Path(os.environ.get("AETHRION_ARCHIVE", str(HERE.parent / "Aethrion_Archive")))
    try:
        arch.mkdir(parents=True, exist_ok=True)
        (arch / f"Weekly growth report {today:%Y-%m-%d}.md").write_text("\n".join(md), encoding="utf-8")
    except Exception as e:
        print(f"[growth] report not saved to Drive: {e}")
    print("\n".join(md))
    first = (plan.get("report") or "").splitlines()[:4]
    g.notify("Weekly growth report 📈", "\n".join(first)[:900] + "\nFull report: Drive > Aethrion_Archive")


if __name__ == "__main__":
    main()
