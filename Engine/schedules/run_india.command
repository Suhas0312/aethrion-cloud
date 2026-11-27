#!/bin/zsh -l
# Opened automatically every day by the Aethrion timer. Runs in Terminal (which has permission
# to save into Google Drive). You can watch the progress; the window can stay open.
cd "__ROOT__/Engine" || exit 1
echo "=== Aethrion india video - $(date) ==="
caffeinate -i python3 generate.py india 2>&1 | tee -a "__ROOT__/India_AethrionInfinity888/logs/run.log"
echo ""
echo "Finished. You can close this window."
