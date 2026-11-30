#!/bin/zsh
# AETHRION - connect Facebook Pages + Instagram to the cloud (free Meta API). Safe to run again any time.
# Run:  zsh ~/Aethrion_Channels/META_SETUP.command
echo ""; echo "=========== FACEBOOK + INSTAGRAM -> CLOUD ==========="
echo "1. In Chrome open:  https://business.facebook.com/latest/settings/system_users?business_id=1897515924405215"
echo "2. Click  rkenterprises2k26  ->  Generate token"
echo "3. App: Aethrion Poster | Token expiration: Never"
echo "4. Tick these permissions:  pages_show_list, pages_read_engagement, pages_manage_posts,"
echo "   instagram_basic, instagram_content_publish, business_management"
echo "5. Click Generate token -> Copy it.  Then come back here."
echo ""
read -s "TOKEN?Paste the token here (it stays hidden) and press Enter: "
echo ""
[ ${#TOKEN} -lt 50 ] && { echo "That does not look like a token - nothing saved."; exit 1; }
export TOKEN
JSON=$(python3 - <<'PY'
import json, os, ssl, urllib.request
try:
    import certifi; ctx = ssl.create_default_context(cafile=certifi.where())
except Exception:
    ctx = ssl.create_default_context()
tok = os.environ["TOKEN"]
url = "https://graph.facebook.com/v23.0/me/accounts?fields=id,name,access_token,instagram_business_account{id,username},connected_instagram_account{id,username}&limit=50&access_token=" + tok
pages = {}
while url:
    d = json.load(urllib.request.urlopen(url, context=ctx, timeout=60))
    for p in d.get("data", []):
        ig = p.get("instagram_business_account") or p.get("connected_instagram_account") or {}
        if not ig.get("id"):                     # ask the page itself (with its own page token)
            try:
                q = json.load(urllib.request.urlopen("https://graph.facebook.com/v23.0/" + p["id"] +
                    "?fields=instagram_business_account{id,username}&access_token=" + p["access_token"], context=ctx, timeout=60))
                ig = q.get("instagram_business_account") or {}
            except Exception:
                pass
        pages[p["id"]] = {"name": p["name"], "token": p["access_token"], "ig_id": ig.get("id", ""),
                          "ig_user": ig.get("username", "")}
    url = d.get("paging", {}).get("next")
print(json.dumps({"pages": pages}))
PY
) || { echo "Could not read your pages - check the token and the permissions, then run this again."; exit 1; }
echo "$JSON" | python3 -c "
import json,sys
d=json.load(sys.stdin)['pages']
print('Connected pages:')
for k,v in d.items(): print('  -', v['name'], '| Instagram:', '@'+v['ig_user'] if v['ig_user'] else 'not linked')
if not d: print('  (none - give the system user access to your Pages first)')"
mkdir -p "$HOME/Aethrion_KEYS_SAFE" && echo "$JSON" > "$HOME/Aethrion_KEYS_SAFE/meta.json" && chmod 600 "$HOME/Aethrion_KEYS_SAFE/meta.json"
echo "$JSON" | gh secret set META_JSON --repo "$(gh api user -q .login)/aethrion-cloud" && echo "Saved privately to GitHub. The cloud now posts Reels to Facebook + Instagram."
