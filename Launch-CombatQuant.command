#!/bin/bash
set -e
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:/Library/Frameworks/Python.framework/Versions/3.12/bin:/Library/Frameworks/Python.framework/Versions/3.11/bin:$PATH"
trap 'echo "Launch stopped. See START-HERE.txt for help."; read -r -p "Press Return to close."' ERR
echo "CombatQuant Studio | Local video analysis"
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  echo "FFmpeg and ffprobe are required. See START-HERE.txt."
  read -r -p "Press Return to close."
  exit 1
fi
if ! .studio-env/bin/python -c 'import sys' 2>/dev/null; then
  for candidate in python3.12 python3.11 python3; do
    if "$candidate" -c 'import sys; assert sys.version_info[:2] in [(3,11),(3,12)]' 2>/dev/null; then
      "$candidate" -m venv .studio-env
      break
    fi
  done
fi
if [ ! -x .studio-env/bin/python ]; then
  echo "Install Python 3.12 or 3.11 and reopen Studio."
  read -r -p "Press Return to close."
  exit 1
fi
if [ ! -f .studio-env/studio-v1 ] || ! .studio-env/bin/python -c 'import flask,waitress,cv2,av,mediapipe' 2>/dev/null; then
  echo "Setting up Studio in this folder. First launch needs internet and may take several minutes."
  .studio-env/bin/python -m pip install --disable-pip-version-check . -r studio/requirements.txt
  touch .studio-env/studio-v1
fi
exec .studio-env/bin/python -m studio.app
