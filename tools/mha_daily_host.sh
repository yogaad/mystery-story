#!/usr/bin/env bash
# Daily mystery-story run from the server host (cron or by hand). Installed by Muse as /usr/local/bin/mha-daily.
#
# Keys: the container's own env first; when it is empty there, the key is read from the host keychain CLI `aikeys`
# and passed to this one `docker exec` only (never printed, never written to disk).
#
# Settings (env, or edit the defaults below once at install time):
#   MHA_CONTAINER   name of the app container (docker ps)
#   MHA_DAILY_DIR   folder for daily output + ledger INSIDE the container, on a mounted volume so it survives redeploys
#   MHA_HF_CLI      HyperFrames CLI inside the container (e.g. "npx hyperframes"); empty = Python renderer
#   AIKEYS          path to the aikeys CLI on the host (cron has a short PATH)
# Usage: mha-daily [run|status|topics ...]   (default: run)
set -u
MHA_CONTAINER="${MHA_CONTAINER:-mystery-story}"
MHA_DAILY_DIR="${MHA_DAILY_DIR:-/app/projects/daily}"
MHA_HF_CLI="${MHA_HF_CLI:-}"
AIKEYS="${AIKEYS:-$(command -v aikeys || echo /usr/local/bin/aikeys)}"

has_env() {   # 0 when the variable is set and non-empty inside the container
  docker exec "$MHA_CONTAINER" sh -c "[ -n \"\${$1:-}\" ]"
}

args=(-e "MHA_DAILY_DIR=$MHA_DAILY_DIR")
[ -n "$MHA_HF_CLI" ] && args+=(-e "MHA_HF_CLI=$MHA_HF_CLI")
for pair in IMEIJI_API_KEY:imeiji_api_key RELAY_API_KEY:relay_api_key; do
  var="${pair%%:*}"; name="${pair##*:}"
  if ! has_env "$var" && [ -x "$AIKEYS" ]; then
    val="$("$AIKEYS" get "$name" 2>/dev/null | tail -n 1)"
    if [ -n "$val" ]; then
      export "$var=$val"
      args+=(-e "$var")   # value comes from this shell's env, so it never shows in ps or logs
    fi
  fi
done
unset val

[ "$#" -eq 0 ] && set -- run
exec docker exec "${args[@]}" "$MHA_CONTAINER" python -m mha.daily "$@"
