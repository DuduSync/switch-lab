# switch-lab 0.1 — release estável

Laboratório headless de Switch no Termux, **sem APK**. Esta pasta é isolada da versão de desenvolvimento (`~/switch-lab`): binário, SDL3, config, estado, prints e logs ficam aqui.

## O que funciona nesta release

- Eden `ef22d01ad266118edfd67c7e04a07e4f019023a8` (`yuzu-cmd`/`eden-cli`) em proot Ubuntu glibc.
- Xvfb `:99` 1280x720 + openbox + screenshot/input via `ffmpeg`/`xdotool`.
- MCP local com 15 tools (`lab_start`, `lab_stop`, `lab_restart`, `lab_screenshot`, `lab_input_*`, `lab_log`, `lab_fps`, `lab_temperature`, `lab_status`, `lab_record`, `lab_probe`).
- Vulkan por **lavapipe (software)** — compatível e estável; Turnip/Adreno ainda falha neste build glibc.
- NRO e NSP (NSP precisa de `prod.keys` local em `home/.local/share/eden/keys/prod.keys`, modo 600).
- Validado com NRO `games/sdl2-simple.nro` (frame real) e Celeste NSP **também na 0.1** (intro/título/menu; 2–3 FPS no lavapipe em 0.5x).

## Início rápido

```sh
# display
Xvfb :99 -screen 0 1280x720x24 -ac -listen tcp -nolisten unix &
openbox --sm-disable &
export DISPLAY=:99

# NRO
SWITCH_LAB_GAME=$HOME/switch-lab-0.1/games/sdl2-simple.nro \
  bash ~/switch-lab-0.1/scripts/run-emu.sh

# print
ffmpeg -f x11grab -video_size 1280x720 -framerate 5 -i :99.0 -frames:v 1 -y shot.png
```

## MCP

Registrado no OpenCode como `switch-lab-0.1` (stdio, `protocol: legacy`). Exemplo:

```js
await tools["switch_lab_0_1"].lab_start({game:".../jogo.nro", backend:"vulkan"});
await tools["switch_lab_0_1"].lab_screenshot({});
```

Se o nome normalizado for outro, confira em `/mcps` ou `opencode mcp list`.

## Limitações honestas

- Renderização em **lavapipe**: 3–13 FPS no Celeste a 0.5x. Não é 60 FPS; a aceleração real (Turnip) está em desenvolvimento na pasta `~/switch-lab`.
- NSP: usar somente arquivos do dono; não subir para serviços externos. `prod.keys`/`title.keys` nunca vão para git nem para esta pasta (apenas link/cópia 600 local).
- Não rode esta release e a dev ao mesmo tempo no mesmo `:99` sem necessidade.

## Estrutura

```
bin/eden-cli              binário Eden (glibc)
lib/libSDL3.so*           SDL3 com X11
scripts/run-emu.sh        launcher isolado
scripts/eden-config.py    ajuste idempotente do ini
mcp/switch_lab_mcp.py     servidor MCP
games/                    NROs de teste
home/                     HOME/XDG isolados (config, saves, keys)
shots/ logs/ state/       artefatos
VERSION SHA256SUMS        proveniência
```

## Reverter/remover

Apagar esta pasta não afeta `~/switch-lab` (dev), o proot Ubuntu nem seus jogos. Para parar processos: `pkill -f switch-lab-0.1`.

## Repositório

- https://github.com/DuduSync/switch-lab
- Release 0.1: binário Eden + scripts + MCP. Jogos, chaves e firmware **não** entram no git.
- Print do NRO validado: `docs/screenshots/nro-0.1.png`.
