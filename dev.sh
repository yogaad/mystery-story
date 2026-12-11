#!/usr/bin/env bash
# Mystery History Animator - jalankan lokal: ./dev.sh   (port default 7681; kalau terpakai, cari port bebas berikutnya)
# Opsi: ./dev.sh --port 7690   ./dev.sh --no-browser
set -e
cd "$(dirname "$0")"
PY=python3
if [ -x .venv/bin/python ]; then PY=.venv/bin/python; fi
if ! "$PY" -c "import PIL, numpy" 2>/dev/null; then
  echo "Memasang Pillow + numpy sekali ..."
  "$PY" -m pip install --user -r requirements.txt
fi
PORT="${MHA_PORT:-7681}"
for a in "$@"; do [ "$prev" = "--port" ] && PORT="$a"; prev="$a"; done
PORT=$("$PY" - "$PORT" <<'PYEOF'
import socket, sys
p = int(sys.argv[1])
for q in range(p, p + 20):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", q)); s.close(); print(q); break
    except OSError:
        s.close()
else:
    print(p)
PYEOF
)
ARGS=()
skip=0
for a in "$@"; do
  if [ $skip = 1 ]; then skip=0; continue; fi
  if [ "$a" = "--port" ]; then skip=1; continue; fi
  ARGS+=("$a")
done
exec "$PY" -m mha --port "$PORT" "${ARGS[@]}"
