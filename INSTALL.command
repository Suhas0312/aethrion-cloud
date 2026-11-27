#!/bin/zsh
# ============================================================================
#  AETHRION - ONE-STEP INSTALL / UPDATE  (safe to run again any time)
#  Keeps your API keys, progress, history, music and the downloaded AI models.
#  Run in Terminal:   zsh ~/Downloads/Aethrion_Channels/INSTALL.command
# ============================================================================
SRC="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HOME/Aethrion_Channels"
SAFE="$HOME/Aethrion_KEYS_SAFE"
echo ""
echo "=========== AETHRION INSTALL ==========="
if [ "$SRC" = "$ROOT" ]; then
  echo "Run this from the Downloads copy:  zsh ~/Downloads/Aethrion_Channels/INSTALL.command"; exit 1
fi
mkdir -p "$SAFE"
if [ -d "$ROOT" ]; then
  echo "1/4  Updating your existing setup (keys, progress and AI models are kept)..."
  [ -f "$ROOT/Engine/api_keys.json" ] && cp "$ROOT/Engine/api_keys.json" "$SAFE/api_keys.json"
  rsync -a --exclude "api_keys.json" --exclude "state.json" --exclude "history/" --exclude "logs/" \
        --exclude "localai/" --exclude "_Old_Backup/" "$SRC/" "$ROOT/"
else
  echo "1/4  Fresh install into your home folder (Aethrion_Channels)..."
  cp -R "$SRC" "$ROOT"
  [ -f "$SAFE/api_keys.json" ] && cp "$SAFE/api_keys.json" "$ROOT/Engine/api_keys.json"
fi
chmod +x "$ROOT"/*.sh "$ROOT"/*.command 2>/dev/null

echo "2/4  Tools, AI models (first time only - can take a while) and daily timers..."
zsh "$ROOT/setup_mac.sh"

cd "$ROOT/Engine" || exit 1
if ! python3 -c "import json,sys; k=json.load(open('api_keys.json')).get('gemini_api_key'); sys.exit(0 if k else 1)" 2>/dev/null; then
  echo ""
  echo ">>> Your free Gemini key is missing. Get it at https://aistudio.google.com/apikey (RK Gmail),"
  echo ">>> then paste it below (it is saved only on this Mac - never send it in chat)."
  python3 generate.py --add-key gemini
fi

echo "3/4  Creating the Flow/Gemini clip folders in Google Drive..."
python3 generate.py --prepare-folders
echo ""
echo "4/4  HEALTH CHECK"
python3 generate.py --doctor
echo ""
read "ans?Write a new 2-part Flow story script now (Google Drive > AethrionVeoClips)? y/n: "
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  python3 generate.py india --flow-script
fi
echo ""
echo "=========== ALL DONE ==========="
echo "Daily (automatic): India video made 4:00 PM, posted 6:30 PM | USA made 9:30 PM, posted 7:30 AM IST."
echo "Your part: open Google Drive > AethrionVeoClips, make the clips from 'SCRIPT - read me.txt', upload them there."
echo "New Flow script any time:  cd ~/Aethrion_Channels/Engine && python3 generate.py india --flow-script"
echo "If you see FAIL above, send a screenshot to Claude."
