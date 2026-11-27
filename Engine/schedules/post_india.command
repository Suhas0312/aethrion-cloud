#!/bin/zsh -l
# Opened automatically at prime time: releases the prepared india video for posting.
cd "__ROOT__/Engine" || exit 1
python3 generate.py india --post-ready 2>&1 | tee -a "__ROOT__/India_AethrionInfinity888/logs/run.log"
sleep 5
