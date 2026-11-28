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
printf 'n\n' | zsh "$ROOT/CLOUD_SETUP.command"
echo ""
echo "UPDATED. The cloud uses the new engine from the next run."
