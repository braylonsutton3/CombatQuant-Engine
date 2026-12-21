#!/bin/bash
set -eu
cd "$HOME/Downloads/CombatQuant-Engine-main" || exit 1
export PATH="/opt/homebrew/opt/ffmpeg-full/bin:/opt/homebrew/bin:$PATH"
video=$(osascript -e 'POSIX path of (choose file with prompt "Choose a CombatQuant training video")') || exit 0
out="results/$(date +%Y%m%d-%H%M%S)-$$"
.venv312/bin/python -m combatquant analyze "$video" -o "$out" && open "$out"
