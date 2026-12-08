#!/usr/bin/env bash
# Prompt 1: install ffmpeg, yt-dlp, scenedetect and faster-whisper (+ Python deps). Safe to re-run.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v ffmpeg >/dev/null; then
  if command -v apt-get >/dev/null; then sudo -n true 2>/dev/null && SUDO=sudo || SUDO=""
    $SUDO apt-get update -qq && $SUDO apt-get install -y -qq ffmpeg fonts-inter || $SUDO apt-get install -y -qq ffmpeg
  elif command -v brew >/dev/null; then brew install ffmpeg
  else echo "Install ffmpeg manually: https://ffmpeg.org/download.html"; exit 1; fi
fi

# Debian/Ubuntu's system pip can't upgrade itself; that must not stop the install.
python3 -m pip install -q --upgrade pip 2>/dev/null || echo "(skipped pip self-upgrade)"
python3 -m pip install -q -r requirements.txt

# Bundle a bold font so thumbnails/labels look the same everywhere
mkdir -p assets/fonts
if [ ! -f assets/fonts/Inter-Black.otf ]; then
  for f in /usr/share/fonts/opentype/inter/Inter-Black.otf /Library/Fonts/Inter-Black.otf; do
    [ -f "$f" ] && cp "$f" assets/fonts/ && break
  done
fi
[ -f assets/fonts/Inter-Black.otf ] || echo "Optional: put a heavy font at assets/fonts/Inter-Black.otf (https://rsms.me/inter/)"

[ -f .env ] || { cp .env.example .env; echo "Created .env — fill it in (see CONNECT.md). Never paste keys into chat."; }
# Fetch the Whisper model now so verticals never render without captions mid-run.
python3 -c "from pipeline.config import cfg; from pipeline.media import _whisper; _whisper(cfg()['vertical']['whisper_model'])" \
  && echo "✓ Whisper model ready" \
  || echo "✗ Could not download the Whisper model (huggingface.co blocked?). Verticals will have no captions until it can."
python3 -m pipeline doctor || true
