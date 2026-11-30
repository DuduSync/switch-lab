#!/usr/bin/env bash
# switch-lab 0.1 — launcher estável (proot glibc + Eden build-proot + lavapipe).
# Isolado: HOME/XDG dentro de ~/switch-lab-0.2/home; não usa a config do lab dev.
set -u
LAB="/data/data/com.termux/files/home/switch-lab-0.2"
BIN="$LAB/bin/eden-cli"
GAME="${SWITCH_LAB_GAME:-$LAB/games/sdl2-simple.nro}"
BACKEND="${SWITCH_LAB_BACKEND:-vulkan}"
ICD="${SWITCH_LAB_ICD:-/usr/share/vulkan/icd.d/lvp_icd.json}"
DISP="${DISPLAY:-:99}"
XDISP="127.0.0.1:${DISP#:}"
IN_HOME="$LAB/home"
CFG="$IN_HOME/.config/eden/sdl2-config.ini"

mkdir -p "$IN_HOME/.config/eden" "$IN_HOME/.local/share/eden/keys" \
         "$IN_HOME/.local/share/eden/sdmc" "$LAB/state" "$LAB/logs" "$LAB/shots"

case "${SWITCH_LAB_PROFILE:-balanced}" in
  performance) RES=0 ;;
  quality) RES=3 ;;
  *) RES=1 ;;
esac
BACK=$([ "$BACKEND" = null ] && echo 2 || echo 1)
proot-distro login ubuntu -- python3 "$LAB/scripts/eden-config.py" "$CFG" "$BACK" "$RES" "${SWITCH_LAB_LOG_FILTER:-}" >/dev/null 2>&1

# Chaves locais opcionais: nunca copiar para git; 600.
if [ -f "$HOME/tmp/opencode/prod.keys" ]; then
    install -m 600 "$HOME/tmp/opencode/prod.keys" "$IN_HOME/.local/share/eden/keys/prod.keys"
fi

CMD_ARGS=()
[ -n "$GAME" ] && CMD_ARGS+=("-g" "$GAME")
[ -n "${SWITCH_LAB_GDB_PORT:-}" ] && CMD_ARGS+=("-d" "$SWITCH_LAB_GDB_PORT")

echo "[switch-lab-0.2] backend=$BACKEND profile=${SWITCH_LAB_PROFILE:-balanced} icd=$ICD game=${GAME:-none} display=$XDISP"
exec proot-distro login ubuntu -- env \
    HOME="$IN_HOME" \
    XDG_CONFIG_HOME="$IN_HOME/.config" \
    XDG_DATA_HOME="$IN_HOME/.local/share" \
    LD_LIBRARY_PATH="$LAB/lib" \
    DISPLAY="$XDISP" \
    SDL_VIDEODRIVER=x11 \
    DBUS_SYSTEM_BUS_ADDRESS=unix:path=/dev/null \
    DBUS_SESSION_BUS_ADDRESS=unix:path=/dev/null \
    SDL_JOYSTICK_HIDAPI=0 \
    VK_ICD_FILENAMES="$ICD" \
    XDG_RUNTIME_DIR=/tmp \
    "$BIN" "${CMD_ARGS[@]}"
