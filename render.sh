#!/usr/bin/env bash
# Mystery History Animator - render MP4 lokal (Mac/Linux)
#   ./render.sh <project-id>             1080x1920, 30 fps, durasi penuh
#   ./render.sh <project-id> --preview   5 scene pertama, 540x960, 15 fps
#   ./render.sh <project-id> --frame 12  satu frame PNG di detik 12
set -e
cd "$(dirname "$0")"
if [ -z "$1" ]; then
  echo "Pakai: ./render.sh <project-id> [--preview] [--scenes 1-5] [--scale 0.5] [--frame DETIK]"
  ls projects 2>/dev/null | sed 's/^/  /'
  exit 1
fi
if [ ! -d .venv ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install --upgrade pip >/dev/null
  ./.venv/bin/pip install -r requirements.txt
fi
exec ./.venv/bin/python -m mha.render "$@"
