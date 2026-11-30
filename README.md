# switch-lab 0.2 — performance profile

Release isolada em `~/switch-lab-0.2`. Foco: **perfil de performance + benchmark**, mantendo o caminho estável de render (lavapipe/software).

## O que mudou da 0.1

- `SWITCH_LAB_PROFILE=performance|balanced|quality` (0.25x, 0.5x, 1x).
- Tool MCP `lab_benchmark` (FPS médio/min/máx + temperatura por N segundos).
- `PERFORMANCE.md` com medições e o bloqueio do Turnip (DRI3).
- Config/keys/saves isolados em `home/`; nada de chaves no git.
- NRO de teste e MCP próprios.

## Uso rápido

```sh
export DISPLAY=:99
SWITCH_LAB_PROFILE=performance \
SWITCH_LAB_GAME=$HOME/switch-lab-0.2/games/sdl2-simple.nro \
  bash ~/switch-lab-0.2/scripts/run-emu.sh
```

MCP: servidor `switch-lab-0.2`, namespace `switch_lab_0_2`.

```js
await tools["switch_lab_0_2"].lab_start({game:"...nro", backend:"vulkan"});
await tools["switch_lab_0_2"].lab_benchmark({seconds:10});
await tools["switch_lab_0_2"].lab_screenshot({});
```

NSP: usar apenas dump do dono; colocar `prod.keys` local (600) em
`home/.local/share/eden/keys/prod.keys`. Não subir jogos/chaves para fora.

## Realidade de performance

- Celeste no perfil `balanced` (0.5x): **~10–13 FPS**; `performance` (0.25x): **~10 FPS** (gargalo é rasterizador software, não resolução).
- Turnip/Adreno 830 inicia, mas **exige DRI3** para apresentar; Xvfb/Xephyr/Weston headless não oferecem DRI3. Build nativo bionic + Wayland é experimental e aborta (`pthread_mutex`/FORTIFY).
- 60 FPS não é possível no caminho software atual; ver `PERFORMANCE.md` para o plano de hardware.

## Estrutura

```
bin/eden-cli            Eden glibc/proot
lib/libSDL3.so*         SDL3 X11
scripts/run-emu.sh      launcher com perfis
scripts/eden-config.py  ini idempotente
mcp/switch_lab_mcp.py   MCP 16 tools (inclui benchmark)
docs/screenshots/       print do NRO
PERFORMANCE.md          medições e bloqueios
```
