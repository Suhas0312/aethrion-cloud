#!/bin/zsh
# ============================================================================
#  AETHRION -> FREE CLOUD (GitHub Actions). After this, videos are made and posted every day
#  even when your Mac is closed, in a bag, or switched off.
#  Run:  zsh ~/Aethrion_Channels/CLOUD_SETUP.command
#  Your keys go straight from this Mac into your PRIVATE GitHub secrets - nobody sees them.
# ============================================================================
set -e
ROOT="$HOME/Aethrion_Channels"
REPO_DIR="$HOME/aethrion-cloud"
REPO_NAME="aethrion-cloud"
echo ""; echo "=========== AETHRION CLOUD SETUP ==========="
command -v brew >/dev/null || { echo "Homebrew missing - install from https://brew.sh first."; exit 1; }
command -v gh >/dev/null || brew install gh
command -v rclone >/dev/null || brew install rclone
[ -f "$ROOT/Engine/api_keys.json" ] || { echo "No API keys found in $ROOT/Engine - run INSTALL.command first."; exit 1; }

echo ""; echo "STEP 1/5  GitHub login (a browser opens - sign in as Suhas0312, then come back here)"
gh auth status >/dev/null 2>&1 || gh auth login --hostname github.com --git-protocol https --web

echo ""; echo "STEP 2/5  Google Drive connection for the cloud"
if ! rclone listremotes | grep -q '^gdrive:$'; then
  echo "   A browser opens: choose the account  rkenterprises2k26@gmail.com  and click Allow."
  rclone config create gdrive drive scope=drive >/dev/null
fi
rclone lsd gdrive: | grep -E "AethrionYouTube|AethrionUSA|AethrionVeoClips" || \
  { echo "   Could not see the Aethrion folders - did you pick the RK account? Run:  rclone config delete gdrive  and try again."; exit 1; }

echo ""; echo "STEP 3/5  Copying the engine into your private GitHub project..."
mkdir -p "$REPO_DIR"
EXTRA=()
if gh repo view "$REPO_NAME" >/dev/null 2>&1 && [ -d "$REPO_DIR/.git" ]; then
  (cd "$REPO_DIR" && git pull -q origin main 2>/dev/null || true)     # keep the cloud's progress (topics / language)
  EXTRA=(--exclude "state.json")
fi
rsync -a --delete "${EXTRA[@]}" --exclude ".git/" --exclude "Engine/api_keys.json" --exclude "Engine/localai/" \
  --exclude "logs/" --exclude "history/" --exclude "ready/" --exclude "posted/" --exclude "_Old_Backup/" \
  --exclude "My_Keys_and_Details/" --exclude "*.mp4" --exclude ".DS_Store" "$ROOT/" "$REPO_DIR/"
cd "$REPO_DIR"
[ -d .git ] || git init -q -b main
git add -A
git add -f India_AethrionInfinity888/state.json USA_AethrionFrontier/state.json 2>/dev/null || true
git -c user.name="Suhas" -c user.email="suhas0312@users.noreply.github.com" commit -qm "Aethrion engine update" || true
if gh repo view "$REPO_NAME" >/dev/null 2>&1; then
  git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$(gh api user -q .login)/$REPO_NAME.git"
  git push -q -u origin main || { git pull -q --no-rebase -X ours origin main && git push -q -u origin main; }
else
  gh repo create "$REPO_NAME" --private --source . --push
fi

echo ""; echo "STEP 4/5  Saving your keys as PRIVATE GitHub secrets..."
gh secret set AETHRION_KEYS_JSON < "$ROOT/Engine/api_keys.json"
gh secret set RCLONE_CONF < "$(rclone config file | tail -1)"
echo "   Done (keys are hidden - even you can't read them back on GitHub)."

echo ""; echo "STEP 5/5  Switching off the Mac timers (the cloud does the daily work now)"
for N in com.aethrion.india com.aethrion.usa com.aethrion.india.post com.aethrion.usa.post; do
  launchctl unload "$HOME/Library/LaunchAgents/$N.plist" 2>/dev/null || true
done
touch "$HOME/.aethrion_cloud"
echo "   Mac timers off. (To use the Mac again instead of the cloud: rm ~/.aethrion_cloud && zsh ~/Aethrion_Channels/setup_mac.sh)"

echo ""
read "ans?Make a TEST video in the cloud now (USA, it WILL be posted, ~15-30 min)? y/n: "
if [ "$ans" = "y" ] || [ "$ans" = "Y" ]; then
  gh workflow run daily.yml -f channel=usa && sleep 5 && gh run list --limit 1
  echo "   Watch it here:  https://github.com/$(gh api user -q .login)/$REPO_NAME/actions"
fi
echo ""
echo "=========== CLOUD READY ==========="
echo "India: made + posted ~6:05-6:30 PM IST | USA: ~7:05-7:30 AM IST - every day, Mac can be closed."
echo "Flow clips: keep uploading to Drive > AethrionVeoClips - the cloud stitches and posts them too."
echo "After any engine update from Claude: run this file again (it only updates)."
