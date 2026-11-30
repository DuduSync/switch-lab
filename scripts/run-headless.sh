#!/usr/bin/env bash
# switch-lab 0.5 — Eden nativo bionic + Turnip headless, perfil econômico (Safe).
set -u
LAB="/data/data/com.termux/files/home/switch-lab-0.5"
REAL_HOME="/data/data/com.termux/files/home"
BIN="$LAB/bin/eden-cli"
GAME="${SWITCH_LAB_GAME:-$LAB/games/sdl2-simple.nro}"
IN_HOME="$LAB/home"
CFG="$IN_HOME/.config/eden/sdl2-config.ini"
PPM="$LAB/shots/headless.ppm"
FIFO="$LAB/state/control.fifo"

mkdir -p "$IN_HOME/.config/eden" "$IN_HOME/.local/share/eden/keys" \
         "$LAB/shots" "$LAB/logs" "$LAB/state"

case "${SWITCH_LAB_PROFILE:-safe}" in
  performance) RES=0 ;;
  quality) RES=1 ;;
  *) RES=1 ;;
esac

python3 "$LAB/scripts/eden-config.py" "$CFG" 1 "$RES" \
  "${SWITCH_LAB_LOG_FILTER:-*:Warning Frontend:Info}" >/dev/null 2>&1 \
  || echo "aviso: falha ao ajustar config" >&2

if [ -f "$REAL_HOME/tmp/opencode/prod.keys" ]; then
    install -m 600 "$REAL_HOME/tmp/opencode/prod.keys" "$IN_HOME/.local/share/eden/keys/prod.keys"
fi

rm -f "$PPM" "$FIFO"

export HOME="$IN_HOME"
export XDG_CONFIG_HOME="$IN_HOME/.config"
export XDG_DATA_HOME="$IN_HOME/.local/share"
export LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-$PREFIX/lib}"
export SDL_VIDEODRIVER=dummy
export SDL_AUDIODRIVER=dummy
export SDL_JOYSTICK_HIDAPI=0
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/dev/null
export DBUS_SESSION_BUS_ADDRESS=unix:path=/dev/null
export VK_ICD_FILENAMES="${SWITCH_LAB_ICD:-$PREFIX/share/vulkan/icd.d/freedreno_icd.aarch64.json}"
export SWITCH_LAB_CAPTURE="$PPM"
export SWITCH_LAB_CAPTURE_INTERVAL="${SWITCH_LAB_CAPTURE_INTERVAL:-5}"
export SWITCH_LAB_CONTROL="$FIFO"
# Reduz fragmentação de alocadores no processo (best effort).

ARGS=(--headless -g "$GAME")
[ -n "${SWITCH_LAB_GDB_PORT:-}" ] && ARGS=(-d "$SWITCH_LAB_GDB_PORT" "${ARGS[@]}")

echo "[switch-lab-0.5] headless safe turnip icd=$VK_ICD_FILENAMES game=${GAME:-none}"
exec "$BIN" "${ARGS[@]}"
