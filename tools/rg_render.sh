#!/usr/bin/env bash
# Satu perintah render HyperFrames untuk mystery-story. Jalan di image worker render-gpu (cloud RunPod atau
# `docker run` lokal) dan, sebagai cadangan, langsung di mesin. Dipanggil oleh mha/render_gpu.py, yang menyalin
# skrip ini + manifest yang sudah diisi ke <folder hf>/.rg/ sebelum render.
#
#   bash .rg/rg_render.sh <output.mp4> <fps> <crf>       (cwd = folder hf hasil `python -m mha.hf_export`)
#
# Dependensi tambahan (npm/pip) dibaca dari .rg/render-gpu.json dan dipasang ke cache di luar folder hf:
#   $RG_DEPS_DIR (bawaan ~/.cache/mha-rg), satu subfolder per daftar paket, jadi paket yang sama tidak dipasang ulang.
set -euo pipefail
OUT="${1:?output}"; FPS="${2:-30}"; CRF="${3:-21}"
MAN=".rg/render-gpu.json"
[ -f "$MAN" ] || { echo "manifest $MAN tidak ada" >&2; exit 2; }
[ -f index.html ] || { echo "index.html tidak ada di $(pwd), bukan folder hf" >&2; exit 2; }

field() { python3 -c 'import json,sys; v=json.load(open(sys.argv[1])).get(sys.argv[2]) or []; sys.stdout.write("".join(str(x) + "\n" for x in v))' "$MAN" "$1"; }
mapfile -t NPM < <(field npm)
mapfile -t PIP < <(field pip)
mapfile -t ARGS < <(field render_args)

ROOT="${RG_DEPS_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/mha-rg}"
KEY=$(printf '%s\n' "${NPM[@]}" "--" "${PIP[@]}" | sha1sum | cut -c1-12)
DEPS="$ROOT/$KEY"
mkdir -p "$DEPS"

echo "RG_PROGRESS 0.02 pasang dependensi"
if [ -x /opt/rg-deps/mystery/node_modules/.bin/hyperframes ]; then
  ln -sfn /opt/rg-deps/mystery/node_modules "$DEPS/npm/node_modules" 2>/dev/null || true
  mkdir -p "$DEPS/npm"; ln -sfn /opt/rg-deps/mystery/node_modules "$DEPS/npm/node_modules"
  touch "$DEPS/npm.ok"
fi
if [ "${#NPM[@]}" -gt 0 ] && [ ! -f "$DEPS/npm.ok" ]; then
  npm install --prefix "$DEPS/npm" --no-save --no-audit --no-fund --no-package-lock --loglevel=error "${NPM[@]}" >&2
  touch "$DEPS/npm.ok"
fi
if [ "${#PIP[@]}" -gt 0 ] && [ ! -f "$DEPS/pip.ok" ]; then
  python3 -m pip install --quiet --target "$DEPS/py" "${PIP[@]}" >&2
  touch "$DEPS/pip.ok"
fi
[ -d "$DEPS/py" ] && export PYTHONPATH="$DEPS/py${PYTHONPATH:+:$PYTHONPATH}"
export PATH="$DEPS/npm/node_modules/.bin:$PATH"
command -v hyperframes >/dev/null || { echo "hyperframes tidak terpasang (cek npm di $MAN)" >&2; exit 3; }

echo "RG_PROGRESS 0.05 render HyperFrames"
mkdir -p "$(dirname "$OUT")"
hyperframes render -o "$OUT" --fps "$FPS" --crf "$CRF" "${ARGS[@]}"
[ -s "$OUT" ] || { echo "render selesai tanpa file $OUT" >&2; exit 4; }
# hasil docker lokal (root) dikembalikan ke pemilik folder mesin
if [ -n "${RG_CHOWN:-}" ]; then chown -R "$RG_CHOWN" "$(dirname "$OUT")" 2>/dev/null || true; fi
echo "RG_PROGRESS 1 selesai"
