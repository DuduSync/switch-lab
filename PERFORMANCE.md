# Performance — switch-lab 0.4 (Turnip headless)

Medições no S25 Ultra (SM-S938B), Celeste NSP base v0, 1280x720, Turnip 26.3.1:

| Métrica | Valor |
|---|---|
| FPS médio (benchmark 6 s) | **59,5** |
| FPS mín/máx | 59,3 / 59,8 |
| Speed | 100% |
| CPU | ~60–62 °C |
| GPU | ~54–56 °C |

## Como foi possível

- `VK_EXT_headless_surface` + swapchain sem X11.
- Turnip do Termux funcionando nativamente (bionic), sem DRI3.
- Captura PPM via `RequestScreenshot` interno do Eden (framebuffer emulado).
- Log `HeadlessPerf` só em `Frontend:Info` para medir FPS sem poluir.

## Limitações

- Áudio mudo no headless.
- Gravação de vídeo ainda não implementada.
- O ganho é específico do caminho headless; a janela X11 com Turnip continua bloqueada por DRI3.
