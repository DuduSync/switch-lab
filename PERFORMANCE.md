# Performance — switch-lab 0.2

Medições reais no S25 Ultra (SM-S938B), Termux, render por **lavapipe** (llvmpipe),
Xvfb `:99` 1280x720, Celeste NSP base v0.

| Perfil | Resolução interna | FPS observado | Observação |
|---|---|---|---|
| `quality` | 1x (1280x720) | ~3–5 | mais nítido, mais lento |
| `balanced` | 0.5x (640x360) | ~10–13 | melhor custo/benefício |
| `performance` | 0.25x (320x180) | ~10 | sem ganho relevante; gargalo de shader/raster |

Temperatura de CPU/GPU durante testes: ~52–57 °C.

## O que foi tentado para acelerar

1. **NCE (Native Code Execution)** — `cpu_backend=1`; já ativo no build. Não resolve o gargalo, que é GPU.
2. **Turnip 26.3.1 (Adreno 830)** — enumera e cria surface, mas o WSI exige **DRI3** para apresentar. Xvfb, Xephyr e Xwayland/Weston headless não expõem DRI3.
3. **Build nativo bionic (sem proot)** — compilou, mas:
   - X11: aborta em `No DRI3 support detected - required for presentation`.
   - Wayland: passa do DRI3, mas aborta em `FORTIFY: pthread_mutex_lock called on a destroyed mutex`. Rebuild com `-D_FORTIFY_SOURCE=0` também aborta (mutex realmente destruído).
4. **SwiftShader** — só há ICD bionic; o Eden proot é glibc e não carrega.
5. **0.25x** — não ganhou FPS: o custo está na tradução de shaders/CPU, não nos pixels.

## Próximo caminho para 60 FPS

- Corrigir o build nativo bionic (mutex/FORTIFY + Wayland) e usar Turnip sem DRI3.
- Ou implementar present headless (Vulkan offscreen + readback para X11/SHM) no Eden.
- Ou rodar com um servidor X com DRI3 real (exige DRM/GPU e não é headless).

Enquanto isso, a 0.3 é honesta: **estável, reproduzível e ~13 FPS no Celeste**, não 60.

## Medições da 0.2/0.3 (benchmark MCP, 30/11)

- NRO `sdl2-simple.nro`, perfil `balanced`: **23,4 FPS médio** (23–24); 0.2 era 19,1.
- Celeste 0.3 com quiet logging: **12,9 FPS médio** (12–13); 0.2 era 9,9.
- Temperaturas: CPU ~53–54 °C, GPU ~48–49 °C.
- Comparativo 0.1: Celeste ficava em 2–3 FPS nas telas iniciais; a 0.2 entrega ~10 FPS no mesmo hardware, ainda longe de 60.
