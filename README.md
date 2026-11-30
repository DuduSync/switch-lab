# switch-lab 0.5 — Safe / econômico

Versão de recursos: mesmo Turnip headless da 0.4, com consumo menor de RAM/CPU e 60 FPS no Celeste.

## Números medidos (S25 Ultra, Celeste)

| Versão | RSS | PSS | Threads | CPU | FPS |
|---|---|---|---|---|---|
| 0.4 | 4,0–4,6 GB | 3,6–3,7 GB | 46 | 166–176% | 59,5 |
| **0.5 Safe** | **~1,9 GB** | **~1,3 GB** | **42** | **~127%** | **60,0** |

Medição: `ps` + `/proc/<pid>/smaps_rollup`, após o jogo estabilizar. Queda de ~55% no RSS e ~63% no PSS, sem perder os 60 FPS.

## O que mudou

- Áudio **nulo** (`output_engine=3`, `audio_muted=true`) e `SDL_AUDIODRIVER=dummy`.
- `use_docked_mode=1` (menos buffers que handheld).
- Captura PPM a cada **5 s** (era 1 s), reduzindo I/O/CPU.
- Config por seção com `key\default=false` (a 0.4 escrevia áudio/resolução na seção errada).
- Shader cache ligado, NCE ligado, 0.5x, VSync off, log quiet.
- Sem tuning agressivo de mimalloc (causava crash no load).

## Uso

```sh
SWITCH_LAB_GAME=$HOME/switch-lab-0.5/games/sdl2-simple.nro \
  bash ~/switch-lab-0.5/scripts/run-headless.sh
```

MCP: `switch-lab-0.5` / `tools["switch_lab_0_5"]`.

```js
await tools["switch_lab_0_5"].lab_start({game:"...nsp"});
await tools["switch_lab_0_5"].lab_benchmark({seconds:10});
await tools["switch_lab_0_5"].lab_screenshot({});
await tools["switch_lab_0_5"].lab_input_key({combo:"a"});
```

## Limitações

- Áudio mudo (headless).
- `lab_record` de vídeo ainda não implementado.
- NSP exige keys/dump do dono; nada é distribuído.
- No shutdown forçado (`SIGTERM`) o Eden pode logar um assert de `host_memory`; durante o jogo ficou estável por >90 s. `lab_stop` encerra mesmo assim.
