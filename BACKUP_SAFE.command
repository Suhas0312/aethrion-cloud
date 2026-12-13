#!/bin/zsh
# AETHRION - SAFE BACKUP of everything a new/reset Mac needs, to YOUR Google Drive (RK account).
#   - Your secret keys (API keys, Google Drive link, Meta token) -> ONE locked file, protected by a
#     password that only you know (AES-256). Nobody (not Google, not Claude) can open it without it.
#   - The engine itself is also saved there (it is in your private GitHub too).
# Run any time:  zsh ~/Aethrion_Channels/BACKUP_SAFE.command
set -e
setopt NULL_GLOB
ROOT="$HOME/Aethrion_Channels"
TMP="$(mktemp -d)"
echo ""; echo "=========== AETHRION SAFE BACKUP ==========="
command -v rclone >/dev/null || { echo "rclone missing - run CLOUD_SETUP.command once first."; exit 1; }
mkdir -p "$TMP/keys"
[ -f "$ROOT/Engine/api_keys.json" ] && cp "$ROOT/Engine/api_keys.json" "$TMP/keys/"
[ -f "$HOME/Aethrion_KEYS_SAFE/meta.json" ] && cp "$HOME/Aethrion_KEYS_SAFE/meta.json" "$TMP/keys/"
RC="$(rclone config file | tail -1)"; [ -f "$RC" ] && cp "$RC" "$TMP/keys/rclone.conf"
for f in "$ROOT"/*/state.json; do [ -f "$f" ] && mkdir -p "$TMP/keys/state/$(basename "$(dirname "$f")")" && cp "$f" "$TMP/keys/state/$(basename "$(dirname "$f")")/"; done
ls "$TMP/keys" >/dev/null
echo "Choose a backup password (you need it to restore - write it down somewhere safe, e.g. on paper)."
tar -czf "$TMP/keys.tgz" -C "$TMP" keys
openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -in "$TMP/keys.tgz" -out "$TMP/Aethrion_keys_LOCKED.bin"
tar -czf "$TMP/Aethrion_engine.tgz" -C "$HOME" --exclude "Aethrion_Channels/Engine/api_keys.json" \
    --exclude "Aethrion_Channels/Engine/localai" --exclude "*/__pycache__" Aethrion_Channels
rclone copy "$TMP/Aethrion_keys_LOCKED.bin" "gdrive:Aethrion_Backup" -q
rclone copy "$TMP/Aethrion_engine.tgz" "gdrive:Aethrion_Backup" -q
rclone copy "$ROOT/RESTORE_NEW_MAC.command" "gdrive:Aethrion_Backup" -q 2>/dev/null || true
rm -rf "$TMP"
echo ""
echo "DONE. Saved in Google Drive > Aethrion_Backup:"
echo "   Aethrion_keys_LOCKED.bin  (your keys, locked with your password)"
echo "   Aethrion_engine.tgz       (the whole engine)"
echo "   RESTORE_NEW_MAC.command   (how to bring everything back)"
