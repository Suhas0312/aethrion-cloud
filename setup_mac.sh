#!/bin/zsh
# ============================================================================
#  Aethrion Channels - one-time setup / tidy-up for your Mac
#  - installs the free tools
#  - moves your API keys, progress and music from the old folder into this one
#  - replaces the old daily timers with the new ones
#  - moves the old folder and loose download copies into _Old_Backup (nothing deleted)
# ============================================================================
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
OLD="$HOME/aethrion-animated-shorts"
BACKUP="$ROOT/_Old_Backup"
ENGINE="$ROOT/Engine"
INDIA="$ROOT/India_AethrionInfinity888"
USA="$ROOT/USA_AethrionFrontier"
ADS="$ROOT/Business_Ads"
echo "Main folder: $ROOT"
mkdir -p "$BACKUP" "$INDIA/logs" "$USA/logs" "$ADS/logs" "$ADS/ads" "$ENGINE/music"

# ---- 1. free tools ---------------------------------------------------------
if ! command -v brew >/dev/null; then
  echo "Homebrew is needed. Install it from https://brew.sh then run this again."; exit 1
fi
command -v ffmpeg >/dev/null || brew install ffmpeg
brew install fribidi harfbuzz libraqm >/dev/null 2>&1 || true
python3 -m pip install --user --upgrade --quiet edge-tts certifi gradio_client pillow || echo "   (pip had a problem - check your internet and run this again)"
echo "1/5 Tools ready."

# ---- 1b. FREE AI VIDEO ON THIS MAC (LTX-Video, runs on the Apple chip) ------------------
if [ -f "$HOME/.aethrion_cloud" ]; then
  echo "1b  Videos are made in the CLOUD - the big Mac AI models are not needed (skipped)."
else
# Own Python 3.12 environment so it never clashes with your normal Python.
command -v uv >/dev/null || brew install uv
LAI="$ENGINE/localai"
mkdir -p "$LAI"
if [ ! -x "$LAI/.venv/bin/python" ]; then
  echo "    Installing the free Mac AI video engine (one time, ~5 GB)..."
  uv venv --python 3.12 "$LAI/.venv"
fi
uv pip install --python "$LAI/.venv/bin/python" --quiet --upgrade \
  torch torchvision diffusers transformers accelerate sentencepiece protobuf ftfy \
  imageio imageio-ffmpeg huggingface_hub spandrel kokoro-onnx soundfile playwright || echo "   (AI video install had a problem - run setup again later)"
if [ ! -f "$LAI/.model_ready" ]; then
  echo "    Downloading the free video model (one time, ~10-20 GB, can take a while)..."
  "$LAI/.venv/bin/python" -c "from huggingface_hub import snapshot_download; snapshot_download('Lightricks/LTX-Video', allow_patterns=['*.json','*.txt','text_encoder/*','tokenizer/*','transformer/*','vae/*','scheduler/*'])" \
    && touch "$LAI/.model_ready" || echo "   (model download interrupted - run setup again to continue)"
fi
if [ -f "$LAI/.model_ready" ] && [ ! -f "$LAI/.model095_ready" ]; then
  echo "    Downloading the NEWER video engine LTX-Video 0.9.5 (less melting, one time, ~5-8 GB)..."
  "$LAI/.venv/bin/python" -c "from huggingface_hub import snapshot_download; snapshot_download('Lightricks/LTX-Video-0.9.5', allow_patterns=['model_index.json','transformer/*','vae/*','scheduler/*'])" \
    && touch "$LAI/.model095_ready" || echo "   (new engine download interrupted - run setup again; the old engine still works)"
fi
if [ ! -f "$LAI/realesr-general-x4v3.pth" ]; then
  echo "    Downloading the free AI sharpener (Real-ESRGAN, 5 MB)..."
  curl -fL -o "$LAI/realesr-general-x4v3.pth.part" \
    https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth \
    && mv "$LAI/realesr-general-x4v3.pth.part" "$LAI/realesr-general-x4v3.pth" || echo "   (sharpener download failed - run setup again)"
fi
if [ ! -f "$LAI/RealESRGAN_x4plus.pth" ]; then
  echo "    Downloading the BEST AI sharpener (Real-ESRGAN x4plus, 64 MB)..."
  curl -fL -o "$LAI/RealESRGAN_x4plus.pth.part" \
    https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth \
    && mv "$LAI/RealESRGAN_x4plus.pth.part" "$LAI/RealESRGAN_x4plus.pth" || echo "   (best sharpener download failed - the fast one is used)"
fi
"$LAI/.venv/bin/python" -m playwright install chromium >/dev/null 2>&1 \
  && echo "    Drawing-animation recorder (Chromium) ready." || echo "   (Chromium for drawn animation failed - run setup again)"
mkdir -p "$LAI/kokoro"
for F in kokoro-v1.0.onnx voices-v1.0.bin; do
  if [ ! -f "$LAI/kokoro/$F" ]; then
    echo "    Downloading natural English voice Kokoro ($F)..."
    curl -fL -o "$LAI/kokoro/$F.part" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$F" \
      && mv "$LAI/kokoro/$F.part" "$LAI/kokoro/$F" || echo "   (Kokoro download failed - English uses Microsoft voices)"
  fi
done
echo "1b  Mac AI video engine ready."
fi

# ---- 2. API keys -------------------------------------------------------------
if [ ! -f "$ENGINE/api_keys.json" ]; then
  if [ -f "$OLD/config.json" ]; then
    cp "$OLD/config.json" "$ENGINE/api_keys.json"
    echo "2/5 Your API keys were copied from the old folder."
  else
    cp "$ENGINE/api_keys_TEMPLATE.json" "$ENGINE/api_keys.json"
    echo "2/5 No old keys found. Add your Gemini key with:"
    echo "     cd \"$ENGINE\" && python3 generate.py --add-key gemini"
  fi
else
  echo "2/5 API keys already in place."
fi

# ---- 3. progress, history, music from the old folder -------------------------
if [ -d "$OLD" ]; then
  [ -f "$OLD/state_config_funny.json" ] && [ ! -f "$INDIA/state.json" ] && cp "$OLD/state_config_funny.json" "$INDIA/state.json"
  [ -f "$OLD/state_config_usa.json" ]   && [ ! -f "$USA/state.json" ]   && cp "$OLD/state_config_usa.json"   "$USA/state.json"
  [ -f "$OLD/state_config_ad.json" ]    && [ ! -f "$ADS/state.json" ]   && cp "$OLD/state_config_ad.json"    "$ADS/state.json"
  [ -d "$OLD/history/config_funny" ] && mkdir -p "$INDIA/history" && cp -Rn "$OLD/history/config_funny/" "$INDIA/history/" 2>/dev/null || true
  [ -d "$OLD/history/config_usa" ]   && mkdir -p "$USA/history"   && cp -Rn "$OLD/history/config_usa/"   "$USA/history/"   2>/dev/null || true
  [ -d "$OLD/ads" ] && cp -Rn "$OLD/ads/" "$ADS/ads/" 2>/dev/null || true
  for f in "$OLD"/music/*.mp3(N); do cp -n "$f" "$ENGINE/music/"; done
  echo "3/5 Progress, history, ads and music copied."
else
  echo "3/5 No old folder found - starting fresh."
fi

# ---- 4. daily timers ----------------------------------------------------------
LA="$HOME/Library/LaunchAgents"
mkdir -p "$LA"
for OLDNAME in com.aethrion.animatedshorts com.aethrion.frontier; do   # timers of the old folder
  if [ -f "$LA/$OLDNAME.plist" ]; then
    launchctl unload "$LA/$OLDNAME.plist" 2>/dev/null || true
    mv -f "$LA/$OLDNAME.plist" "$BACKUP/" 2>/dev/null || true
  fi
done
for CH in india usa; do                     # the daily jobs run inside Terminal (it can save into Google Drive)
  sed "s#__ROOT__#$ROOT#g" "$ENGINE/schedules/run_$CH.command" > "$ENGINE/schedules/run_${CH}_ready.command"
  sed "s#__ROOT__#$ROOT#g" "$ENGINE/schedules/post_$CH.command" > "$ENGINE/schedules/post_${CH}_ready.command"
  chmod +x "$ENGINE/schedules/run_${CH}_ready.command" "$ENGINE/schedules/post_${CH}_ready.command"
done
if [ -f "$HOME/.aethrion_cloud" ]; then
  echo "4/5 Daily work runs in the CLOUD (GitHub) - Mac timers stay off."
else
for NAME in com.aethrion.india com.aethrion.usa com.aethrion.india.post com.aethrion.usa.post; do
  sed "s#__ROOT__#$ROOT#g" "$ENGINE/schedules/$NAME.plist" > "$LA/$NAME.plist"
  launchctl unload "$LA/$NAME.plist" 2>/dev/null || true
  launchctl load "$LA/$NAME.plist"
done
echo "4/5 Daily timers set: India made 4:00 PM, posted 6:30 PM | USA made 9:30 PM, posted 7:30 AM IST (= 9 PM New York)."
fi

# ---- 5. tidy up: old folder + loose download copies -> _Old_Backup -------------
if [ -d "$OLD" ]; then
  mv -n "$OLD" "$BACKUP/aethrion-animated-shorts_old" && echo "    Old folder moved into _Old_Backup."
fi
mkdir -p "$BACKUP/Downloads_copies"
for f in generate.py config.json config_funny.json config_usa.json config_ad.json install.sh \
         com.aethrion.animatedshorts.plist com.aethrion.frontier.plist AnimatedShorts.zip \
         Aethrion_Channels.zip aethrion-animated-shorts Aethrion_Channels_Share_Kit.txt \
         Local_Business_Ads_Kit.txt; do
  [ -e "$HOME/Downloads/$f" ] && mv -n "$HOME/Downloads/$f" "$BACKUP/Downloads_copies/" 2>/dev/null || true
done
echo "5/5 Loose copies from Downloads moved into _Old_Backup/Downloads_copies."

echo ""
python3 -c "from PIL import features; print('Indian-language text support:', features.check_feature('raqm'))" 2>/dev/null || true
cd "$ENGINE" && python3 generate.py --list-keys || true
python3 generate.py --setup-notifications || true
echo ""
echo "Quick test of the Mac AI video (1 short clip, ~5-15 min):"
echo "   cd \"$ENGINE\" && python3 generate.py --test-local-ai"
echo ""
echo "ALL DONE. Make a full test video now:"
echo "   cd \"$ENGINE\" && caffeinate -i python3 generate.py india --force"
echo "   cd \"$ENGINE\" && caffeinate -i python3 generate.py usa --force"
echo "When everything works for a week, you can delete the _Old_Backup folder."
