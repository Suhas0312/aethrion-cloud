#!/bin/zsh
# AETHRION - install the NEWEST downloaded update, whatever its name:
#   Aethrion_Channels_FULL.zip, Aethrion_Channels_FULL (1).zip, Aethrion_Channels_FULL 2.zip ...
# Then runs the backup and moves all the old update zips to the Trash (you can still restore them from there).
# Run any time:  zsh ~/Aethrion_Channels/INSTALL_LATEST.command
setopt NULL_GLOB 2>/dev/null
DL="$HOME/Downloads"
cd "$DL" || { echo "Downloads folder not found"; exit 1; }

# newest Aethrion zip in Downloads (by download time)
Z=$(ls -t "$DL"/Aethrion_Channels_FULL*.zip 2>/dev/null | head -1)
if [ -z "$Z" ]; then
  echo "No Aethrion_Channels_FULL zip found in Downloads. Download it from Claude first."
  exit 1
fi
echo "Installing: $(basename "$Z")  (downloaded $(date -r "$Z" '+%d %b %Y %H:%M'))"

rm -rf "$DL/Aethrion_Channels"
if ! unzip -oq "$Z" -d "$DL" || [ ! -f "$DL/Aethrion_Channels/UPDATE_CLOUD.command" ]; then
  echo "PROBLEM: this zip could not be opened. Download it again from Claude, then run this again."
  exit 1
fi

if ! zsh "$DL/Aethrion_Channels/UPDATE_CLOUD.command"; then
  echo "PROBLEM: the update did not finish. Copy the text above and show it to Claude."
  exit 1
fi

echo ""
echo "Now the safe backup (type YOUR backup password when asked):"
zsh "$HOME/Aethrion_Channels/BACKUP_SAFE.command"

# tidy up: all update zips + the unzipped folder go to the Trash (not deleted for ever)
for F in "$DL"/Aethrion_Channels_FULL*.zip; do
  [ -f "$F" ] && mv "$F" "$HOME/.Trash/$(date +%H%M%S)_$(basename "$F")" 2>/dev/null
done
[ -d "$DL/Aethrion_Channels" ] && mv "$DL/Aethrion_Channels" "$HOME/.Trash/Aethrion_Channels_$(date +%H%M%S)" 2>/dev/null
echo ""
echo "ALL DONE. Old update zips moved to the Trash. Next time just run:"
echo "   zsh ~/Aethrion_Channels/INSTALL_LATEST.command"
