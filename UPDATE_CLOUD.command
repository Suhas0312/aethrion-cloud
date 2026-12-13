#!/bin/zsh
# AETHRION - put Claude's newest engine into your cloud (GitHub). Safe to run any time.
# Run:  zsh ~/Downloads/Aethrion_Channels/UPDATE_CLOUD.command
SRC="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HOME/Aethrion_Channels"
touch "$HOME/.aethrion_cloud"
if [ "$SRC" != "$ROOT" ]; then
  rsync -a --exclude "api_keys.json" --exclude "state.json" --exclude "history/" --exclude "logs/" \
        --exclude "localai/" --exclude "_Old_Backup/" "$SRC/" "$ROOT/"
fi
printf 'n\n' | zsh "$ROOT/CLOUD_SETUP.command" || { echo ""; echo "PROBLEM: the cloud was NOT updated (see the message above). Show it to Claude."; exit 1; }
# keep a copy of the engine (no keys) in Google Drive > Aethrion_Backup as well
( T="$(mktemp -d)"; tar -czf "$T/Aethrion_engine.tgz" -C "$HOME" --exclude "Aethrion_Channels/Engine/api_keys.json" \
    --exclude "Aethrion_Channels/Engine/localai" --exclude "*/__pycache__" Aethrion_Channels \
  && rclone copy "$T/Aethrion_engine.tgz" "gdrive:Aethrion_Backup" -q \
  && rclone copy "$ROOT/RESTORE_NEW_MAC.command" "gdrive:Aethrion_Backup" -q; rm -rf "$T" ) 2>/dev/null \
  && echo "Engine copy saved in Google Drive > Aethrion_Backup." || true
echo ""
echo "UPDATED. The cloud uses the new engine from the next run."
