# Changelog — switch-lab

## 0.6.0 — 2026-12-01

- Telemetria de frame time real no `RendererVulkan::Composite`:
  `HeadlessFrame fps/avg/p50/p95/p99/max`.
- Screenshot PPM atômico (`tmp` + `rename`) e leitura validada no MCP.
- Shutdown seguro: join da thread de captura e do FIFO antes de
  `ShutdownMainProcess`; callback de screenshot síncrono no headless.
- Gamepad virtual nativo do Eden via FIFO: `pad button`, `pad axis` (analógico
  real) e `pad reset`; MCP com `lab_pad_button`, `lab_pad_axis`, `lab_pad_reset`.
- `HostMemory::Unmap` fora do range não aborta mais (clamp + log).
- Launcher independente de caminho, com isolamento por instância
  (HOME/XDG, shader cache, TMPDIR, SD, FIFO, logs).
- MCP: `lab_mem`, `lab_health`, `lab_input_seq`, `lab_screenshot(fresh=True)`,
  `lab_record` (timelapse) e logs sem ANSI.
- Build reproduzível documentado (`scripts/build-termux.sh`, patch M1).

### Resultado medido (Celeste, 68 s, cache frio)

- 59,8–60,1 FPS; p50 16,66 ms; p95 17,2–17,6 ms; p99 17,5–19,2 ms.
- `max` 59–65 ms uma vez a cada 5 s (captura PPM síncrona).
- Shutdown `exit_code=0`, `state deletado` em ~0,9 s.
- RSS 3,37 GB / PSS 2,30 GB na primeira execução; comparação aquecida pendente.
- NRO `sdl2-simple`: 59,4 FPS, RSS 1,94 GB, PSS 1,91 GB, stop limpo.

## 0.5.0
- Safe econômico: RSS ~1,9 GB, PSS ~1,3 GB, CPU ~127%, 60 FPS no Celeste.
- Áudio nulo/dummy, docked, captura 5 s, config por seção.

## 0.4.0
- Turnip headless 59,5 FPS; captura PPM; input por FIFO.

## 0.3.0
- Quiet logging; lavapipe ~13 FPS.

## 0.2.0 / 0.1.0
- Perfis/benchmark; primeira release estável.
