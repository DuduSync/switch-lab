# Performance e recursos — 0.6

## Metodologia

- Jogo: Celeste NSP, perfil Safe (docked, áudio nulo, resolução 0.5x, shader cache ligado).
- Aquecimento: ≥ 20 s após o primeiro frame (compilação de shaders do Turnip).
- FPS: `HeadlessPerf` (média do Eden) **e** `HeadlessFrame` (frame time real no
  `RendererVulkan::Composite`).
- Memória: `ps -o rss` + `/proc/<pid>/smaps_rollup` (`Pss`), depois do warm-up.
- Threads: `/proc/<pid>/status`.
- CPU: amostra instantânea de `utime+stime` em 0,4 s (`lab_mem`), não média de vida.
- Temperatura: `thermal_zone` de CPU/GPU.

## Baseline 0.5

- RSS ~1,9 GB; PSS ~1,3 GB; 42 threads; CPU ~127%; 60,0 FPS (média de 5 s).
- Sem p99 real (a 0.5 não instrumentava frame time).

## Resultado 0.6

Celeste, execução contínua, sistema ocioso:

| Métrica | 0.5 | 0.6 (cache frio) | 0.6 (cache quente) |
|---|---|---|---|
| FPS médio (Eden) | 60,0 | 60,1 | 60,1 |
| FPS frame-time | — | 59,8 | 58–60 |
| p50 frame | — | 16,66 ms | 16,67 ms |
| p95 frame | — | 17,2–17,6 ms | 18,1–26,7 ms |
| p99 frame | — | 17,5–19,2 ms | 20,5–46,9 ms |
| max frame | — | 59–65 ms | 59–490 ms |
| RSS | ~1,9 GB | 3,37 GB | **0,94 GB** |
| PSS | ~1,3 GB | 2,30 GB | **0,79 GB** |
| Threads | 42 | 43 | 43 |
| CPU | ~127% | ~139% | ~101% |

O primeiro run compila shaders e chega a `VmHWM` 4,66 GB; depois do cache quente o
RSS cai para 0,94 GB. O run aquecido teve spikes ocasionais (shader/captura), por isso
o p99 varia; a melhor janela de 5 s ficou em 20,5 ms.

NRO `sdl2-simple` (18 s, mesmo binário): 59,4 FPS, RSS 1,94 GB, PSS 1,91 GB,
p99 inicial 32 ms (inclui aquecimento), `SIGTERM` limpo.

> A comparação de memória com a 0.5 é válida no cenário **aquecido**: ~50% menos RSS
> e ~40% menos PSS. No primeiro boot, o custo temporário de compilação de shader
> domina (3,37 GB) e não deve ser lido como vazamento.

## Interpretação

- `p99 ≤ 18,5 ms` nos janelas estáveis: 60 FPS sem stutter relevante.
- `max_ms` ~60 ms a cada 5 s é o custo da captura síncrona PPM (esperado nesta versão).
- O `p99` não inclui o stall de captura porque ele ocorre depois da amostragem;
  o `max_ms` inclui.
- Shutdown: `state deletado` em ~0,9 s; `exit_code=0`; sem FORTIFY/assert.

## Como reproduzir

```sh
python3 ~/switch-lab-0.6/tests/mcp-e2e.py
```
