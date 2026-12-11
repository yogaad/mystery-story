#!/usr/bin/env bash
# Mystery History Animator - start lokal (Mac/Linux)
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install --upgrade pip >/dev/null
  ./.venv/bin/pip install -r requirements.txt
fi
exec ./.venv/bin/python -m mha "$@"
