#!/bin/zsh
# ============================================================================
#  Aethrion Channels - FINAL CLEAN-UP of your Mac
#  1. Saves your API keys, channel links and all documents in ONE folder:
#        ~/Aethrion_Channels/My_Keys_and_Details
#  2. Moves every OLD copy / old folder / old test video to the Trash
#     (nothing is destroyed - you can "Put Back" from the Trash until you empty it)
#  The AI video models (downloaded once, ~30 GB) are KEPT so you never download them again.
# ============================================================================
setopt NULL_GLOB
ROOT="$HOME/Aethrion_Channels"
ENGINE="$ROOT/Engine"
SAFE="$ROOT/My_Keys_and_Details"
mkdir -p "$SAFE"

# ---- 1. keep keys and details safe ------------------------------------------------
[ -f "$ENGINE/api_keys.json" ] && cp "$ENGINE/api_keys.json" "$SAFE/api_keys_BACKUP.json"
[ -d "$ROOT/My_Documents" ] && cp -R "$ROOT/My_Documents/." "$SAFE/"
cp "$ROOT/README_START_HERE.txt" "$SAFE/" 2>/dev/null
for P in India_AethrionInfinity888 USA_AethrionFrontier Business_Ads; do
  [ -f "$ROOT/$P/settings.json" ] && cp "$ROOT/$P/settings.json" "$SAFE/settings_$P.json"
done
TOPIC=$(python3 -c "import json;print(json.load(open('$ENGINE/api_keys.json')).get('ntfy_topic',''))" 2>/dev/null)
cat > "$SAFE/MY_DETAILS.txt" <<EOF
AETHRION - MY DETAILS (keep this folder safe, do not share api_keys files)
=========================================================================
India  : YouTube @AethrionInfinity888 | Instagram @aethrion_infinity_888 | Facebook page 1489339687590141
USA    : YouTube @AethrionFrontier    | Instagram @aethrion_frontier      | Facebook profile 61596743280895
Phone notifications (ntfy app) topic: $TOPIC
Videos go to Google Drive folders: AethrionYouTube (India) and AethrionUSA (USA) -> Zapier posts them.

Your API keys are in: api_keys_BACKUP.json (same as Engine/api_keys.json)
Get new keys any time (free):
  Gemini     : https://aistudio.google.com/apikey
  Groq       : https://console.groq.com/keys
  OpenRouter : https://openrouter.ai/keys
  HuggingFace: https://huggingface.co/settings/tokens
Add a key  : cd ~/Aethrion_Channels/Engine && python3 generate.py --add-key gemini
See keys   : cd ~/Aethrion_Channels/Engine && python3 generate.py --list-keys
If the engine ever loses its keys: cp ~/Aethrion_Channels/My_Keys_and_Details/api_keys_BACKUP.json ~/Aethrion_Channels/Engine/api_keys.json
EOF
echo "1/2 Keys, links and documents saved in: $SAFE"

# ---- 2. old things -> Trash -------------------------------------------------------
OLD=()
add() { [ -e "$1" ] && OLD+=("$1"); }
add "$ROOT/_Old_Backup"
add "$ROOT/My_Documents"                      # copied into My_Keys_and_Details above
add "$HOME/aethrion-animated-shorts"
add "$HOME/VideoGenerator"
for f in "$HOME/Downloads"/Aethrion_Channels* "$HOME/Downloads"/AnimatedShorts*.zip \
         "$HOME/Downloads"/generate*.py "$HOME/Downloads"/local_video*.py "$HOME/Downloads"/setup_mac*.sh \
         "$HOME/Downloads"/install*.sh "$HOME/Downloads"/config*.json "$HOME/Downloads"/com.aethrion.*.plist \
         "$HOME/Downloads"/TEST_CLIP*.mp4 "$HOME/Downloads"/TEST_GEMINI_CLIP*.mp4 \
         "$HOME/Downloads"/Aethrion_*Kit*.txt "$HOME/Downloads"/Local_Business_Ads_Kit*.txt \
         "$HOME/Downloads"/aethrion-animated-shorts*; do
  add "$f"
done
for f in "$ENGINE/localai"/TEST_*.mp4(N) "$ENGINE/__pycache__"(N); do add "$f"; done
for P in India_AethrionInfinity888 USA_AethrionFrontier Business_Ads; do
  for f in "$ROOT/$P/logs"/*(N.m+7); do add "$f"; done      # logs older than 7 days
done

if [ ${#OLD[@]} -eq 0 ]; then
  echo "2/2 Nothing old found - your Mac is already clean."
else
  echo ""
  echo "These OLD items will be moved to the Trash:"
  for f in "${OLD[@]}"; do echo "   - ${f/#$HOME/~}"; done
  echo ""
  read "ans?Type YES to move them to the Trash: "
  if [ "$ans" = "YES" ]; then
    for f in "${OLD[@]}"; do
      osascript -e "tell application \"Finder\" to delete POSIX file \"$f\"" >/dev/null 2>&1 \
        || mv -n "$f" "$HOME/.Trash/" 2>/dev/null || echo "   could not move: $f"
    done
    echo "2/2 Done. Old items are in the Trash (empty the Trash yourself when you are sure)."
  else
    echo "2/2 Skipped - nothing was moved."
  fi
fi

# old Part 1/2/3 series progress is not used any more (each video is a full story now)
python3 - <<'PY' 2>/dev/null
import json, pathlib
for p in ["India_AethrionInfinity888", "USA_AethrionFrontier"]:
    f = pathlib.Path.home() / "Aethrion_Channels" / p / "state.json"
    if f.exists():
        d = json.loads(f.read_text()); d["series"] = None; f.write_text(json.dumps(d, indent=2, ensure_ascii=False))
PY

echo ""
echo "Your ONE folder: ~/Aethrion_Channels"
echo "   Engine/                      the video maker (+ AI models)"
echo "   India_AethrionInfinity888/   India settings, logs"
echo "   USA_AethrionFrontier/        USA settings, logs"
echo "   Business_Ads/                ads for local shops"
echo "   My_Keys_and_Details/         keys backup, links, share & ads kits, README"
open "$ROOT" 2>/dev/null
