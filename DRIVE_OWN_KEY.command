#!/bin/zsh
# AETHRION - give the cloud its OWN Google Drive login key (stops the "shared client_id is being retired" warning).
# Run:  zsh ~/Aethrion_Channels/DRIVE_OWN_KEY.command
echo ""; echo "=========== OWN GOOGLE DRIVE KEY ==========="
echo "Have the Client ID and Client secret from Google Cloud ready (Claude set them up in your browser)."
read "CID?Paste the Client ID and press Enter: "
read -s "CSEC?Paste the Client secret (hidden) and press Enter: "; echo ""
[ ${#CID} -lt 20 ] || [ ${#CSEC} -lt 10 ] && { echo "That does not look right - nothing changed."; exit 1; }
rclone config update gdrive client_id "$CID" client_secret "$CSEC" >/dev/null || exit 1
echo "A browser opens: choose  rkenterprises2k26@gmail.com  -> Continue (ignore 'Google hasn't verified this app' -> Advanced -> Go to app) -> Allow."
rclone config reconnect gdrive: --auto-confirm || { echo "Login did not finish - run this again."; exit 1; }
rclone lsd gdrive: | grep -q AethrionVeoClips || { echo "Cannot see your Drive folders - did you pick the RK account?"; exit 1; }
gh secret set RCLONE_CONF --repo "$(gh api user -q .login)/aethrion-cloud" < "$(rclone config file | tail -1)" && \
  echo "DONE. The cloud now uses your own Drive key. The warning is gone."
