# Performance / recursos — 0.5 Safe

Baseline 0.4 (Celeste, Turnip headless, 60 FPS):
- RSS 4,0–4,6 GB; PSS 3,6–3,7 GB; 46 threads; CPU 166–176%.

0.5 Safe (mesmo jogo, 60 FPS):
- RSS ~1,9 GB; PSS ~1,3 GB; 42 threads; CPU ~127%.
- Redução: ~55% RSS, ~63% PSS, ~25% CPU; 60,0 FPS estável.

## Como

- Áudio nulo + SDL audio dummy.
- Docked mode (buffers menores que handheld no headless).
- Captura a cada 5 s.
- Config aplicada na seção correta com `key\default=false`.
- Sem mimalloc tuning (o eager commit causava crash).

## Metodologia

`ps -o rss,pcpu,nlwp`, `/proc/<pid>/smaps_rollup` (`Pss`), e `HeadlessPerf` do Eden. Medição após o shader cache aquecer (~15–20 s).
