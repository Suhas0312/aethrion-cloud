#!/bin/zsh
# AETHRION - bring everything back on a NEW or RESET Mac (the cloud keeps running meanwhile).
# 1) Install Homebrew (https://brew.sh), then download from Google Drive > Aethrion_Backup into Downloads:
#       Aethrion_keys_LOCKED.bin  and  Aethrion_engine.tgz
# 2) Run:  zsh ~/Downloads/RESTORE_NEW_MAC.command      (it asks for your backup password)
set -e
DL="$HOME/Downloads"
[ -f "$DL/Aethrion_engine.tgz" ] && [ -f "$DL/Aethrion_keys_LOCKED.bin" ] || {
  echo "Put Aethrion_engine.tgz and Aethrion_keys_LOCKED.bin (from Google Drive > Aethrion_Backup) into Downloads first."; exit 1; }
command -v brew >/dev/null || { echo "Install Homebrew first: https://brew.sh"; exit 1; }
command -v gh >/dev/null || brew install gh
command -v rclone >/dev/null || brew install rclone
tar -xzf "$DL/Aethrion_engine.tgz" -C "$HOME"
TMP="$(mktemp -d)"
echo "Type your backup password:"
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in "$DL/Aethrion_keys_LOCKED.bin" -out "$TMP/keys.tgz"
tar -xzf "$TMP/keys.tgz" -C "$TMP"
cp "$TMP/keys/api_keys.json" "$HOME/Aethrion_Channels/Engine/api_keys.json" 2>/dev/null || true
mkdir -p "$HOME/Aethrion_KEYS_SAFE" && cp "$TMP/keys/meta.json" "$HOME/Aethrion_KEYS_SAFE/" 2>/dev/null || true
mkdir -p "$(dirname "$(rclone config file | tail -1)")" && cp "$TMP/keys/rclone.conf" "$(rclone config file | tail -1)" 2>/dev/null || true
rm -rf "$TMP"
touch "$HOME/.aethrion_cloud"
echo ""; echo "Now log in to GitHub once (choose: GitHub.com > HTTPS > Login with a web browser):"
gh auth status >/dev/null 2>&1 || gh auth login
[ -d "$HOME/aethrion-cloud/.git" ] || gh repo clone aethrion-cloud "$HOME/aethrion-cloud"
echo ""
echo "RESTORED. Your Mac is ready again. (The cloud never stopped - this only brings back your Mac copy.)"
