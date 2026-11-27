#!/bin/zsh -l
# Opened automatically every day by the Aethrion timer. Runs in Terminal (which has permission
# to save into Google Drive). You can watch the progress; the window can stay open.
cd "/Users/suhasm/Aethrion_Channels/Engine" || exit 1
echo "=== Aethrion usa video - $(date) ==="
caffeinate -i python3 generate.py usa 2>&1 | tee -a "/Users/suhasm/Aethrion_Channels/USA_AethrionFrontier/logs/run.log"
echo ""
echo "Finished. You can close this window."
