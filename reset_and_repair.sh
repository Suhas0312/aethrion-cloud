#!/bin/zsh
# ============================================================================
#  AETHRION - FULL RESET & REPAIR (keeps your API keys and the downloaded AI models)
#  Run:  zsh ~/Downloads/Aethrion_Channels/reset_and_repair.sh
# ============================================================================
NEW="$(cd "$(dirname "$0")" && pwd)"          # the fresh copy you just unzipped
ROOT="$HOME/Aethrion_Channels"
SAFE="$HOME/Aethrion_KEYS_SAFE"
KEEP="$HOME/.aethrion_models_keep"
STAMP=$(date +%Y%m%d_%H%M%S)

if [ "$NEW" = "$ROOT" ]; then
  echo "Please run this from the unzipped download:  zsh ~/Downloads/Aethrion_Channels/reset_and_repair.sh"; exit 1
fi
echo "STEP 1/7  Stopping the old daily timers and any running video job..."
for N in com.aethrion.india com.aethrion.usa com.aethrion.animatedshorts com.aethrion.frontier; do
  launchctl unload "$HOME/Library/LaunchAgents/$N.plist" 2>/dev/null
done
pkill -f "generate.py" 2>/dev/null

echo "STEP 2/7  Saving your API keys (safe copy in ~/Aethrion_KEYS_SAFE)..."
mkdir -p "$SAFE"
[ -f "$ROOT/Engine/api_keys.json" ] && cp "$ROOT/Engine/api_keys.json" "$SAFE/api_keys_$STAMP.json" && cp "$ROOT/Engine/api_keys.json" "$SAFE/api_keys.json"
[ -d "$ROOT/My_Keys_and_Details" ] && cp -R "$ROOT/My_Keys_and_Details/." "$SAFE/My_Keys_and_Details/" 2>/dev/null
if [ ! -f "$SAFE/api_keys.json" ]; then
  echo "   (no saved keys found - you can add them later with: python3 generate.py --add-key gemini)"
fi

echo "STEP 3/7  Keeping the big AI models (so nothing is downloaded again)..."
rm -rf "$KEEP" 2>/dev/null; mkdir -p "$KEEP"
[ -d "$ROOT/Engine/localai" ] && mv "$ROOT/Engine/localai" "$KEEP/localai"
[ -d "$ROOT/Engine/music" ] && mv "$ROOT/Engine/music" "$KEEP/music"

echo "STEP 4/7  Moving the old folder to the Trash (you can still restore it from the Trash)..."
[ -d "$ROOT" ] && mv "$ROOT" "$HOME/.Trash/Aethrion_Channels_old_$STAMP"

echo "STEP 5/7  Installing the fresh engine..."
cp -R "$NEW" "$ROOT"
[ -d "$KEEP/localai" ] && rm -rf "$ROOT/Engine/localai" && mv "$KEEP/localai" "$ROOT/Engine/localai"
[ -d "$KEEP/music" ] && mkdir -p "$ROOT/Engine/music" && cp -Rn "$KEEP/music/." "$ROOT/Engine/music/" && rm -rf "$KEEP/music"
[ -f "$SAFE/api_keys.json" ] && cp "$SAFE/api_keys.json" "$ROOT/Engine/api_keys.json"
[ -d "$SAFE/My_Keys_and_Details" ] && mkdir -p "$ROOT/My_Keys_and_Details" && cp -Rn "$SAFE/My_Keys_and_Details/." "$ROOT/My_Keys_and_Details/"
mkdir -p "$ROOT/India_AethrionInfinity888/logs" "$ROOT/USA_AethrionFrontier/logs" "$ROOT/Business_Ads/logs"

echo "STEP 6/7  Setup: tools, AI models check, daily timers (4:00 PM India, 9:30 PM USA)..."
zsh "$ROOT/setup_mac.sh"

echo ""
echo "Creating the Gemini clip folders (with scripts) in your Google Drive..."
cd "$ROOT/Engine" && python3 generate.py --prepare-folders
echo ""
echo "STEP 7/7  HEALTH CHECK"
cd "$ROOT/Engine" && python3 generate.py --doctor

echo ""
echo "If you see FAIL lines above, send a screenshot of this window to Claude."
echo ""
read "ans?Make a TEST video for USA now and post it (takes 1-3 hours, keep the Mac plugged in)? Type y or n: "
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  cd "$ROOT/Engine" && caffeinate -i python3 generate.py usa --force 2>&1 | tee -a "$ROOT/USA_AethrionFrontier/logs/run.log"
fi
echo "Done. From now on videos are made every day automatically."
