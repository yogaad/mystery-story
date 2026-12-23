#!/usr/bin/env bash
# Build image render slim mystery-story.
#   render/build.sh [tag]        bawaan tag: ghcr.io/yogaad/mystery-story-render:<sha commit terakhir yang mengubah
#                                render/ atau tools/rg_render.sh>, jadi tag tetap sama selama isi image tidak berubah
# Env:
#   RG_WORKER_REF   commit render-gpu yang handler-nya dipakai (bawaan di bawah, sama dengan image gabungan)
#   RG_WORKER_SRC   folder checkout render-gpu (kalau sudah ada), selain itu di-clone
#   PROXY_CA        file CA tambahan untuk build di belakang proxy (dipasang sebagai build secret, tidak masuk image)
#   PUSH=1          docker push setelah build
set -euo pipefail
cd "$(dirname "$0")"
RG_WORKER_REF="${RG_WORKER_REF:-81bcec889000e0bc48f85b0c4d1036f8c7767f07}"
REF="$(git log -1 --format=%H -- . ../tools/rg_render.sh | cut -c1-12)"
TAG="${1:-ghcr.io/yogaad/mystery-story-render:${REF:-dev}}"
HF_PACKAGE="$(python3 -c 'import json; print(next(p for p in json.load(open("../render-gpu.json"))["npm"] if p.split("@")[0]=="hyperframes"))')"

rm -rf .build && mkdir -p .build/worker
src="${RG_WORKER_SRC:-}"
if [ -z "$src" ]; then
  src="$(mktemp -d)/render-gpu"
  git clone -q --filter=blob:none https://github.com/yogaad/render-gpu "$src"
fi
git -C "$src" fetch -q origin "$RG_WORKER_REF" 2>/dev/null || true
git -C "$src" show "$RG_WORKER_REF:worker/handler.py" > .build/worker/handler.py
git -C "$src" show "$RG_WORKER_REF:worker/nvenc.py" > .build/worker/nvenc.py
echo "$RG_WORKER_REF" > .build/worker/RG_WORKER_REF

args=(--build-arg "HF_PACKAGE=$HF_PACKAGE" -t "$TAG")
[ -n "${PROXY_CA:-}" ] && args+=(--secret "id=proxy_ca,src=$PROXY_CA")
DOCKER_BUILDKIT=1 docker build "${args[@]}" ${DOCKER_BUILD_ARGS:-} .
docker image inspect "$TAG" --format 'ukuran tak terkompresi: {{.Size}} byte'
[ "${PUSH:-0}" = "1" ] && docker push "$TAG"
echo "$TAG"
