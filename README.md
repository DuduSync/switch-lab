# switch-lab 0.6 — headless com telemetria real

Eden nativo bionic + Turnip + `VK_EXT_headless_surface`, sem APK, sem X11 e sem proot.
Esta versão ataca o que a auditoria da 0.5 apontou: teardown, FPS médio enganoso e
captura PPM não atômica.

## O que mudou em relação à 0.5

- **Frame time real** (`HeadlessFrame fps=… avg_ms=… p50_ms=… p95_ms=… p99_ms=… max_ms=…`):
  medido no caminho do `RendererVulkan::Composite`, não só a média de 5 s.
- **Screenshot atômico**: o Eden escreve `headless.ppm.tmp` + `rename()`, e o MCP valida
  header P6, tamanho e mtime antes de converter. Nunca entrega frame truncado.
- **Shutdown seguro**: `SDL_AppQuit` junta a thread de captura e a thread do FIFO **antes**
  de `ShutdownMainProcess()`. O callback de screenshot deixa de ser uma thread `detach`.
- **`HostMemory::Unmap` fora do range** loga `Out-of-range unmap` e faz clamp em vez de
  abortar no teardown (o antigo assert `host_memory.cpp:770`).
- **Launcher por instância**: o root é derivado do caminho do script; HOME/XDG, shader
  cache, TMPDIR, SD, FIFO, captura e logs ficam isolados por cópia da árvore.
- **MCP 0.6**: `lab_mem` (RSS/PSS/threads/CPU), `lab_health` (assert/FORTIFY/PPM age),
  `lab_input_seq`, `lab_pad_button/axis/reset` (gamepad virtual nativo), `lab_screenshot(fresh=True)`
  e `lab_record` em timelapse.

## Números (Celeste, S25 Ultra)

| Versão | RSS | PSS | Threads | CPU | FPS | p99 |
|---|---|---|---|---|---|---|
| 0.5 | ~1,9 GB | ~1,3 GB | 42 | ~127% | 60,0 | não medido |
| **0.6 (cache frio)** | 3,37 GB | 2,30 GB | 43 | ~139% | 59,8–60,1 | 17,5–19,2 ms |
| **0.6 (cache quente)** | **0,94 GB** | **0,79 GB** | 43 | ~101% | 58–60 | 20,5 ms¹ |

¹ melhor janela de 5 s após o warm-up; o run aquecido teve spikes ocasionais de shader/captura (max 60–490 ms). O pico de RSS na primeira execução (`VmHWM`) foi 4,66 GB e caiu para 0,94 GB depois que o cache de shader assentou.

**Com cache quente, a 0.6 usa ~50% menos RSS e ~40% menos PSS que a 0.5**, mantendo 60 FPS.

## Build reproduzível

```sh
# dependências Termux já usadas pela 0.5
pkg install clang cmake ninja sdl3 vulkan-loader-generic mesa-vulkan-icd-freedreno \
            boost openssl fmt zstd lz4 libopus ffmpeg hidapi libusb

# fonte + patch
git clone https://git.eden-emu.dev/eden-emu/eden.git ~/switch-lab/src/eden
cd ~/switch-lab/src/eden
git checkout ef22d01ad266118edfd67c7e04a07e4f019023a8
git apply ~/switch-lab-0.6/patches/eden-0.6-m1.patch

# build (script desta release)
bash ~/switch-lab-0.6/scripts/build-termux.sh
```

O build usa `-DCMAKE_SYSTEM_NAME=Linux` (o CMake do Termux detecta `ANDROID=ON`),
SDL3 do Termux, headers Vulkan bundled, `ENABLE_CUBEB=OFF` e `-j6`.
`-U__ANDROID__` no C++ ainda é a dívida herdada da 0.5; os arquivos C compilam como
bionic de verdade. A migração para `EDEN_TERMUX_BIONIC` é meta da 0.7+.

## Uso

```sh
SWITCH_LAB_GAME=/caminho/jogo.nsp \
  bash ~/switch-lab-0.6/scripts/run-headless.sh
```

MCP: `switch-lab-0.6` (`tools["switch_lab_0_6"]`), com
`lab_start`, `lab_benchmark`, `lab_screenshot`, `lab_mem`, `lab_health`,
`lab_input_key`, `lab_input_seq`, `lab_input_analog`, `lab_pad_button`,
`lab_pad_axis`, `lab_pad_reset`, `lab_record`, `lab_log`.

## Limitações honestas

- Só Celeste (2D) e NROs foram validados; jogo 3D comercial ainda não.
- Áudio mudo (sink nulo); vídeo 60 FPS ainda não existe (`lab_record` é timelapse).
- A captura é síncrona: um stall por captura aparece no `max_ms`/`p99`.
- `-U__ANDROID__` global no C++ continua sendo dívida técnica.
- NSP/NSZ, chaves e firmware não são distribuídos; use dump próprio.
