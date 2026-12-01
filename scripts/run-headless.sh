#!/usr/bin/env bash
# switch-lab 0.6 — Eden nativo bionic + Turnip headless.
# O LAB é derivado do próprio script: cada cópia da árvore vira uma instância
# isolada (HOME/XDG, shader cache, TMPDIR, SD, FIFO e logs próprios).
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB="${SWITCH_LAB_ROOT:-$(cd "$SCRIPT_DIR/.." && pwd)}"
REAL_HOME="${SWITCH_LAB_REAL_HOME:-/data/data/com.termux/files/home}"
BIN="$LAB/bin/eden-cli"
IN_HOME="$LAB/home"
CFG="$IN_HOME/.config/eden/sdl2-config.ini"
PPM="$LAB/shots/headless.ppm"
FIFO="$LAB/state/control.fifo"

mkdir -p "$IN_HOME/.config/eden" "$IN_HOME/.local/share/eden/keys" \
         "$LAB/shots" "$LAB/logs" "$LAB/state" "$LAB/cache/mesa" "$LAB/tmp" "$LAB/games"

if [ -z "${SWITCH_LAB_GAME:-}" ]; then
    GAME="$(find "$LAB/games" -maxdepth 1 -type f -name '*.nro' 2>/dev/null | head -1)"
    GAME="${GAME:-$LAB/games/sdl2-simple.nro}"
else
    GAME="$SWITCH_LAB_GAME"
fi

case "${SWITCH_LAB_PROFILE:-safe}" in
  performance) RES=0 ;;
  quality) RES=1 ;;
  *) RES=1 ;;
esac

python3 "$LAB/scripts/eden-config.py" "$CFG" 1 "$RES" \
  "${SWITCH_LAB_LOG_FILTER:-*:Warning Frontend:Info}" >/dev/null 2>&1 \
  || echo "aviso: falha ao ajustar config" >&2

# Chaves: usa a cópia local da instância; só copia do dono se ainda não existir.
KEYS="$IN_HOME/.local/share/eden/keys/prod.keys"
if [ ! -s "$KEYS" ] && [ -f "${SWITCH_LAB_KEYS:-$REAL_HOME/tmp/opencode/prod.keys}" ]; then
    install -m 600 "${SWITCH_LAB_KEYS:-$REAL_HOME/tmp/opencode/prod.keys}" "$KEYS"
fi

rm -f "$PPM" "$PPM.tmp" "$FIFO"

export HOME="$IN_HOME"
export XDG_CONFIG_HOME="$IN_HOME/.config"
export XDG_DATA_HOME="$IN_HOME/.local/share"
export XDG_CACHE_HOME="$LAB/cache"
export MESA_SHADER_CACHE_DIR="$LAB/cache/mesa"
export TMPDIR="$LAB/tmp"
export LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-$PREFIX/lib}"
export SDL_VIDEODRIVER=dummy
export SDL_VIDEO_DRIVER=dummy
export SDL_AUDIODRIVER=dummy
export SDL_JOYSTICK_HIDAPI=0
export SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1
export DBUS_SYSTEM_BUS_ADDRESS=unix:path=/dev/null
export DBUS_SESSION_BUS_ADDRESS=unix:path=/dev/null
export VK_ICD_FILENAMES="${SWITCH_LAB_ICD:-$PREFIX/share/vulkan/icd.d/freedreno_icd.aarch64.json}"
export SWITCH_LAB_CAPTURE="$PPM"
export SWITCH_LAB_CAPTURE_INTERVAL="${SWITCH_LAB_CAPTURE_INTERVAL:-5}"
export SWITCH_LAB_CONTROL="$FIFO"

ARGS=(--headless -g "$GAME")
[ -n "${SWITCH_LAB_GDB_PORT:-}" ] && ARGS=(-d "$SWITCH_LAB_GDB_PORT" "${ARGS[@]}")

echo "[switch-lab] instance=$LAB headless profile=${SWITCH_LAB_PROFILE:-safe} icd=$VK_ICD_FILENAMES game=${GAME:-none}"
exec "$BIN" "${ARGS[@]}"
