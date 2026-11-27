#!/bin/zsh -l
# Opened automatically at prime time: releases the prepared usa video for posting.
cd "__ROOT__/Engine" || exit 1
python3 generate.py usa --post-ready 2>&1 | tee -a "__ROOT__/USA_AethrionFrontier/logs/run.log"
sleep 5
