# switch-lab 0.3 — quiet performance

Release isolada em `~/switch-lab-0.3`. Foco: reduzir overhead de logging/GPU e medir o ganho real.

## O que mudou da 0.2

- **Quiet logging por padrão**: `log_filter="*:Warning"`, `gpu_log_* = false`.
- Ganho medido no Celeste: **9,9 → 10,8 FPS** (~+9%) e menos temperatura.
- Launcher com `SWITCH_LAB_LOG_FILTER` e `SWITCH_LAB_GDB_PORT` (`-d`).
- MCP 16 tools com `lab_benchmark`.
- Config/keys/saves isolados em `home/`.

## Uso

```sh
export DISPLAY=:99
SWITCH_LAB_PROFILE=balanced \
SWITCH_LAB_GAME=$HOME/switch-lab-0.3/games/sdl2-simple.nro \
  bash ~/switch-lab-0.3/scripts/run-emu.sh
```

MCP: `switch-lab-0.3` / `tools["switch_lab_0_3"]`.

```js
await tools["switch_lab_0_3"].lab_start({game:"...nro"});
await tools["switch_lab_0_3"].lab_benchmark({seconds:10});
```

NSP: chaves locais 600 em `home/.local/share/eden/keys/prod.keys`; não distribuir.

## Performance honesta

- NRO `sdl2-simple`: ~19 FPS (lavapipe).
- Celeste NSP: ~10,8 FPS médio no `balanced`; 0.2 ficava em ~9,9.
- 60 FPS continua bloqueado: Turnip exige DRI3; build nativo Wayland falha em surface lost/mutex. Ver `PERFORMANCE.md`.
