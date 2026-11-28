#!/bin/zsh
# AETHRION - free up space on your Mac. The videos are made in the CLOUD now, so the big AI models
# on this Mac are not used any more. Your keys, settings and Google Drive files are NOT touched.
# Run:  zsh ~/Aethrion_Channels/FREE_MAC_SPACE.command
setopt NULL_GLOB
ITEMS=(
  "$HOME/Aethrion_Channels/Engine/localai"
  "$HOME/.aethrion_models_keep"
  $HOME/.cache/huggingface/hub/models--Lightricks--*
  "$HOME/Library/Caches/ms-playwright"
  "$HOME/Aethrion_Channels/_Old_Backup"
  $HOME/Aethrion_Channels/*/ready
  $HOME/Aethrion_Channels/*/posted
  $HOME/.Trash/Aethrion_Channels_old_*
  "$HOME/Downloads/Aethrion_Channels"
)
OLDZIPS=($(ls -t $HOME/Downloads/Aethrion_*.zip $HOME/Downloads/generate*.py 2>/dev/null | tail -n +2))
echo ""; echo "These are NOT needed any more (the cloud makes the videos):"
TOTAL=0
for P in "${ITEMS[@]}" "${OLDZIPS[@]}"; do
  [ -e "$P" ] || continue
  S=$(du -sk "$P" 2>/dev/null | cut -f1); TOTAL=$((TOTAL+S))
  printf "  %8s MB   %s\n" $((S/1024)) "$P"
done
echo "  ----------------------------------------------"
echo "  Total that can be freed: about $((TOTAL/1024/1024)) GB ($((TOTAL/1024)) MB)"
[ $TOTAL -eq 0 ] && { echo "Nothing to remove - already clean."; exit 0; }
echo ""
read "ans?Type YES to delete these permanently (they are not needed): "
[ "$ans" = "YES" ] || { echo "Nothing deleted."; exit 0; }
touch "$HOME/.aethrion_cloud"            # so a future INSTALL does not download the models again
for P in "${ITEMS[@]}" "${OLDZIPS[@]}"; do [ -e "$P" ] && rm -rf "$P"; done
echo "Done. Freed about $((TOTAL/1024/1024)) GB. Videos keep posting from the cloud as before."
echo "(Kept: ~/Aethrion_Channels settings, ~/aethrion-cloud, your keys, the newest download zip.)"
