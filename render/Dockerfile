# syntax=docker/dockerfile:1.7
# Image render slim khusus mystery-story untuk endpoint RunPod render-gpu (handler sama dengan image gabungan).
# Isi hanya yang dipakai render HyperFrames: node 22 + hyperframes (terpasang), chrome-headless-shell yang dipin
# hyperframes, ffmpeg/ffprobe statis, python3 + SDK runpod, handler render-gpu. Aset project (gambar, audio)
# ikut bundel job, font Google (Montserrat dll.) ditarik hyperframes saat render (worker butuh internet), paket tambahan dari render-gpu.json dipasang
# tools/rg_render.sh saat job butuh. Build: render/build.sh (menyiapkan handler dari render-gpu, lalu docker build).
ARG HF_PACKAGE=hyperframes@0.10.41

FROM node:22-bookworm-slim AS node

# ---- hyperframes + Chrome (npm registry, unduhan Chrome milik hyperframes)
FROM node AS deps
ARG HF_PACKAGE
ENV HYPERFRAMES_CACHE_DIR=/opt/hf-cache
WORKDIR /opt/rg-deps/mystery-story
RUN --mount=type=secret,id=proxy_ca,required=false \
    if [ -f /run/secrets/proxy_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca; fi; \
    npm install --no-save --no-audit --no-fund --no-package-lock --loglevel=error "$HF_PACKAGE" \
    && echo "$HF_PACKAGE" > rg-deps.txt \
    && ./node_modules/.bin/hyperframes browser ensure

# ---- SDK runpod untuk handler (wheel cp312, sama dengan python3 Ubuntu 24.04)
FROM python:3.12-slim-bookworm AS py
RUN --mount=type=secret,id=proxy_ca,required=false \
    if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi; \
    pip install --no-cache-dir --target /opt/py "runpod>=1.7,<3"

# ---- ffmpeg + ffprobe dengan pustaka bersama (jauh lebih kecil dari dua biner statis)
FROM jrottenberg/ffmpeg:7.1-ubuntu2404 AS ffmpeg

# ---- image akhir
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
# Pustaka yang diminta chrome-headless-shell (readelf NEEDED) + python3 untuk handler + satu font cadangan.
# libgbm.so.1 diambil sendiri dari paket libgbm1 tanpa driver mesa (mesa-libgallium menarik LLVM ±180 MB);
# Chrome di sini merender lewat SwiftShader (--no-browser-gpu), driver GPU mesa tidak dipakai.
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3 ca-certificates fonts-dejavu-core fontconfig-config \
      libglib2.0-0t64 libnspr4 libnss3 libatk1.0-0t64 libatk-bridge2.0-0t64 libatspi2.0-0t64 libdbus-1-3 \
      libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxrandr2 libxkbcommon0 \
      libexpat1 libudev1 libasound2t64 libdrm2 \
    && cd /tmp && apt-get download libgbm1 \
    && dpkg-deb -x libgbm1_*.deb /tmp/gbm \
    && cp -a /tmp/gbm/usr/lib/x86_64-linux-gnu/libgbm.so.1* /usr/lib/x86_64-linux-gnu/ \
    && ldconfig && rm -rf /tmp/gbm /tmp/*.deb /var/lib/apt/lists/*
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
COPY --from=ffmpeg /usr/local/lib /opt/ffmpeg/lib
COPY --from=ffmpeg /usr/local/bin/ffmpeg /usr/local/bin/ffprobe /opt/ffmpeg/bin/
RUN for b in ffmpeg ffprobe; do \
      printf '#!/bin/sh\nLD_LIBRARY_PATH=/opt/ffmpeg/lib exec /opt/ffmpeg/bin/%s "$@"\n' "$b" > /usr/local/bin/$b; \
      chmod +x /usr/local/bin/$b; done \
    && ffmpeg -hide_banner -encoders | grep -q libx264 && ffprobe -version >/dev/null
COPY --from=py /opt/py /opt/py
COPY --from=deps /opt/rg-deps /opt/rg-deps
COPY --from=deps /opt/hf-cache/chrome /opt/hf-cache/chrome
ENV PYTHONPATH=/opt/py \
    HYPERFRAMES_CACHE_DIR=/opt/hf-cache \
    RG_BAKED_DEPS=/opt/rg-deps/mystery-story \
    NVIDIA_DRIVER_CAPABILITIES=compute,utility,video
RUN /opt/rg-deps/mystery-story/node_modules/.bin/hyperframes browser path \
    && python3 -c "import runpod"
COPY .build/worker/ /worker/
WORKDIR /worker
RUN python3 -c 'import handler' \
    && browser="$(find /opt/hf-cache/chrome -type f -name chrome-headless-shell -print -quit)" \
    && "$browser" --no-sandbox --disable-dev-shm-usage --dump-dom 'data:text/html,<p>render-ok</p>' | grep -q render-ok
CMD ["python3", "-u", "/worker/handler.py"]
