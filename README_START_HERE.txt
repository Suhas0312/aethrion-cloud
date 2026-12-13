HOW TO INSTALL ANY NEW UPDATE FROM CLAUDE (even if old zips are still in Downloads):
   zsh ~/Aethrion_Channels/INSTALL_LATEST.command

AETHRION CHANNELS – START HERE
==============================

INSTALL / UPDATE (one command, safe to run again any time):
   zsh ~/Downloads/Aethrion_Channels/INSTALL.command

WHAT IS AUTOMATIC (both channels, every day)
 - India (AETHRION INFINITY 888): made 4:00 PM, posted 6:30 PM IST - YouTube, Instagram, Facebook
 - USA (Aethrion Frontier):       made 9:30 PM, posted 7:30 AM IST (9 PM New York)
 - Order each day: 1) your Flow/Gemini video if clips are waiting, else
                   2) automatic videos: 2 stock-footage (facts / travel / motivation) then 1 cartoon comic skit
YOUR PART (optional, ~15 min): see FLOW_DAILY_GUIDE.txt

FOLDERS
-------
Aethrion_Channels/
├── README_START_HERE.txt        <- this file
├── setup_mac.sh                 <- run ONCE (installs, moves your old files in, sets timers)
├── Engine/                      <- the machine (don't change unless asked)
│   ├── generate.py              makes the videos
│   ├── api_keys.json            your API keys (created by setup – keep private!)
│   ├── music/                   optional background music (.mp3)
│   └── schedules/               daily timer templates
├── India_AethrionInfinity888/   <- AETHRION INFINITY 888 (Kannada, English, Hindi, Tamil, Telugu)
│   ├── settings.json            channel settings
│   ├── Channel_Info_and_Share_Kit.txt   links, share messages, bio, growth checklist
│   ├── logs/run.log             what happened each day
│   ├── history/                 script of every video made
│   └── state.json               next language / topic (created automatically)
├── USA_AethrionFrontier/        <- AETHRION FRONTIER (English, USA)
│   ├── settings.json
│   ├── Channel_Info.txt
│   └── logs/  history/  state.json
├── Business_Ads/                <- paid ads for local shops (earn money)
│   ├── settings.json            put the shop's details here
│   ├── Local_Business_Ads_Kit.txt   prices, how-to, message for shop owners
│   └── ads/                     finished ads (never posted to your channels)
└── _Old_Backup/                 old folders & loose copies (delete after 1 week if all works)


ONE-TIME SETUP (Terminal, paste one line at a time)
---------------------------------------------------
mv ~/Downloads/Aethrion_Channels ~/
cd ~/Aethrion_Channels && chmod +x setup_mac.sh && ./setup_mac.sh


DAILY SCHEDULE (automatic – Mac must be ON, lid OPEN, logged in, charger plugged in)
Each video takes about 30-60 minutes (6 of 10 shots get real AI movement made on your Mac; max 45 min of AI).
You get a Mac pop-up + phone notification (ntfy app) when a video is ready or if anything fails.
---------------------------------------------------------------------------
4:00 PM  India  -> video saved to Google Drive "AethrionYouTube"
                -> Zapier posts it to YouTube @AethrionInfinity888, Instagram, Facebook
9:30 PM  USA    -> video saved to Google Drive "AethrionUSA"
                -> upload by hand to @AethrionFrontier until auto-posting is set up


USEFUL COMMANDS
---------------
cd ~/Aethrion_Channels/Engine
caffeinate -i python3 generate.py india --force     make an India video now
caffeinate -i python3 generate.py usa --force       make a USA video now
caffeinate -i python3 generate.py ads --force       make a shop ad (Business_Ads/ads)
python3 generate.py --add-key gemini                add another API key
python3 generate.py --list-keys                     show saved keys
python3 generate.py --test-local-ai                 make 1 test clip with the Mac AI (Engine/localai/TEST_CLIP.mp4)

MAC AI VIDEO QUALITY (Nov 2026 update)
- Engine: LTX-Video 0.9.5 (newer, less melting). The original LTX engine is the automatic backup.
- QUALITY CHECK: every AI clip is checked frame by frame. If it starts to melt or blur,
  the bad part is cut off; if less than 1 second is clean, the clip is thrown away and a
  smooth picture animation is used instead. Glitchy clips never reach your channels.
- The small 'pollinations.ai' mark at the bottom of free pictures is cropped off.
- AI SHARPENER: every Mac AI clip is made at 544x960 and then sharpened to full HD 1080x1920 with Real-ESRGAN.

python3 generate.py --setup-notifications           show your phone notification code + send a test
tail -30 ../India_AethrionInfinity888/logs/run.log  see what happened today (India)
tail -30 ../USA_AethrionFrontier/logs/run.log       see what happened today (USA)
launchctl list | grep aethrion                      check timers (com.aethrion.india / .usa)


PAUSE A CHANNEL
---------------
Open its settings.json and change  "enabled": true  to  "enabled": false


DON'T DELETE
------------
- the Aethrion_Channels folder (especially Engine/api_keys.json)
- Google Drive folders AethrionYouTube and AethrionUSA (Zapier watches them)
- ~/Library/LaunchAgents/com.aethrion.india.plist and com.aethrion.usa.plist (the timers)

GEMINI VIDEO (best quality, fully automatic) - Nov 2026
--------------------------------------------------------
The engine now asks Google's Gemini video model (gemini-omni-1.1-flash, 1080p, 9:16) for
up to 6 clips per video FIRST. If it is not available, it uses the Mac AI automatically.

Your Google AI Pro plan alone does NOT unlock this: Google bills API video separately.
To switch it on (do these yourself - card/UPI details are only for you to type):
 1. Open https://aistudio.google.com/apikey signed in as your Pro account.
 2. Create an API key there and press "Set up billing" (this links Google Cloud Billing).
 3. In Google Cloud Billing > Budgets & alerts, create a budget (e.g. Rs 500/month) so you
    get an email before you spend too much.
 4. As a Google AI Pro member you may get monthly Google Developer Program Cloud credits
    that pay for this - check your Billing > Credits page.
 5. Save the key:   cd ~/Aethrion_Channels/Engine && python3 generate.py --add-key gemini
 6. Test 1 clip:    python3 generate.py --test-gemini-video
    -> opens nothing by itself; look at Engine/localai/TEST_GEMINI_CLIP.mp4

Change how many Gemini clips each video uses: "gemini_video_max_clips" in settings.json
Turn it off: "gemini_video": false

MIXED CONTENT (Nov 2026)
------------------------
Both channels rotate 4 kinds of complete, easy-to-understand stories (no Part 1/2/3):
  FUN:        funny story with a big twist and a punchline
  MORAL:      story with a lesson -> narrator says "The moral of the story: ..."
  LEARN:      fun educational story with true facts -> "Remember: ..."
  MOTIVATION: never-give-up story -> "Remember: ..."
then like/follow/subscribe. Edit "themes" in settings.json - start each line with FUN:, MORAL:,
LEARN: or MOTIVATION:. For Kannada/Hindi/Tamil/Telugu Gemini checks every line a second time.

FINAL CLEAN-UP + BUDGET (Nov 2026)
----------------------------------
- Run once:  zsh ~/Aethrion_Channels/clean_mac.sh
  Keys, links and documents -> My_Keys_and_Details. Old copies -> Trash (asks YES first).
- Gemini video budget: max 2 Gemini clips per video (the opening shots, the most important ones)
  and max 40 per month for both channels together ("gemini_video_monthly_limit" in settings.json).
  The rest of every video is made free by the Mac AI.

MAXIMUM QUALITY (Nov 2026)
--------------------------
- Videos are made in 1440x2560 (2K). YouTube streams 2K uploads at a much higher quality than
  1080p, so Shorts look sharper; Instagram/Facebook scale them to 1080p automatically.
  Change with "output_resolution": "1080p" | "1440p" | "4k" in settings.json.
- Mac AI clips: 576x1024, 50 steps, then AI-sharpened with Real-ESRGAN x4plus ("sharpener": "best").
  "sharpener": "fast" = quicker, slightly softer.
- Every step in between is saved almost loss-free; the final file uses high-quality settings.
- A video now takes about 1.5-3 hours on the Mac. Keep it plugged in.

ANTIGRAVITY-STYLE UPGRADES (Nov 2026)
-------------------------------------
- New content type EXPLAIN: ("What happens if you swallow gum?", "Why do we yawn?") - myth-busting
  explainers. Their scenes are DRAWN by AI as animated 2D graphics (Gemini writes animated SVG,
  an invisible Chrome records it) -> razor sharp, no glitches. Turn on for other types with
  "drawn_animation_kinds": ["explain", "learn"].
- English voices now use Kokoro (free, offline, very natural). "kokoro_voice": false = Microsoft voices.
- Word-by-word yellow captions are ready but OFF (you asked for no text). Turn on with
  "text_on_video": true  (style: "caption_style": "karaoke").
- Posting stays with Zapier (YouTube + Instagram + Facebook). Direct YouTube API upload is not used:
  Google keeps videos from new unverified API projects PRIVATE until an audit.
