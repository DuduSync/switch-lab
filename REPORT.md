# switch-lab — relatório de engenharia (2026-11-29)

## Missão e resultado parcial

Laboratório **headless** no Termux/S25 Ultra para NRO/NSP sem instalar APK e sem abrir app Android. Display por Xvfb, agente com MCP local para ver/controlar/capturar. Estado neste relatório: Fases 0 e 1 concluídas, Fase 2 em andamento (build), Fase 3 depende de arquivos do dono.

## Regra de ouro — mapa de reuso

Nada foi escrito "do zero" em emulação. O emulador é o **Eden** (linhagem yuzu), forkado/clonado do código vivo; o que escrevemos é apenas a camada de operação (launcher, MCP, scripts de build/teste).

### Matriz de projetos (estado real 29/11/2026)

| Projeto | URL | Licença | Maturidade | ARM64/Linux | Esforço | Copiar | Escrever |
|---|---|---|---|---|---|---|---|
| **Eden** ⭐ base | https://git.eden-emu.dev/eden-emu/eden | GPL-3.0-or-later (trechos GPL-2.0 yuzu) | ativo, `ef22d01ad266118edfd67c7e04a07e4f019023a8` (29/11/2026); v0.2.1 | AppImage aarch64 + `yuzu-cmd` SDL3 Null/GL/VK | baixo-médio | `src/core`, `dynarmic`, `oaknut`, `video_core`, `audio_core`, `input_common`, `yuzu_cmd` | build headless + launcher + MCP |
| **suyu-main** reserva | https://github.com/suyu-emu/suyu-main | GPL-3.0 | ativo, `14a6e2f830158b52d53a0b3a37e4c3c15afacfcf` | código Linux arm64, sem pacote | baixo-médio | recompilador AArch64 estático/híbrido + CLI | validar target, integrar diff |
| Lemon | https://git.lemon-emu.org/lemon/Lemon-Project | GPL-3.0-or-later | ativo, `92e2c6ad2a…` | Android-only, sem CLI | médio | o que cortar do core Eden | frontend Linux |
| Strato | https://github.com/strato-emu/strato | GPL-3.0 | dormente desde 04/2024, `ae1566a4…` | Android ARM64 | alto | JIT NCE `guest.S` (referência) | tudo para Linux |
| Skyline | https://github.com/skyline-emu/skyline | MPL-2.0 histórico | código removido por pedido da Nintendo (18/08/2026) | Android ARMv8 | — | só Software Heritage `dc20a615…` | — |
| Yuzu/Ryujinx/Sudachi/Citron Neo | forks 404/451 | GPL/MIT | encerrados 2024–2026 | — | — | nada (risco DMCA) | — |
| Ryubing | https://git.ryujinx.app/projects/Ryubing | MIT | manutenção lenta | Linux/.NET, sem Android | médio-alto | ARMeilleure | runtime .NET no Termux |
| libjnivm | https://github.com/ChristopherHX/libjnivm | MIT | estável 2025, `f24b98c` | agnóstico | baixo-médio | VM/JNIEnv se portar `.so` | glue de classes |
| mcpelauncher-linker | https://github.com/minecraft-linux/mcpelauncher-linker | MIT | ativo 2026, `1ac3ea6` | ARM64 Linux | alto | linker bionic | shims libc/Android |
| VNX/Viridite | https://github.com/Viridite/VNX-Translation-Core | licença custom (sem venda, share-alike) | early 2026 | Horizon/ARM64 | muito alto | ideias de ELF loader | **não copiar código** sem aceitar licença |
| papersplease_nx | https://github.com/ChanseyIsTheBest/papersplease_nx | MIT | 2026, `…` | `.so` Android → Switch | médio | `so_util`, `jni_fake` | backend Linux |
| gtasa_nx | https://github.com/NaGaa95/gtasa_nx | MIT | 2026-11-04 | ARM64 wrapper | médio | padrão de config/FPS | display/input |
| Xvfb/xdotool/ffmpeg | https://github.com/termux/termux-packages | MIT/X11 | empacotado, testado | ARM64 Termux | muito baixo | comandos validados | supervisor |
| x11-mcp (Anti-2k) | https://github.com/Anti-2k/x11-mcp | MIT | 2026-10-23 | Python/X11 | baixo-médio | ideia de desktop privado | adaptar a Termux |
| MangoHud | https://github.com/flightlessmango/MangoHud | MIT | pacote Termux | ARM64 | baixo | log sem overlay | integrar se necessário |

### Componentes por camada

- **CPU/JIT:** dynarmic + oaknut (Eden); alternativa NCE ARM64 nativa (Strato, suyu-main).
- **GPU:** Vulkan + Sirit/shader_recompiler; OpenGL desligado no build; Turnip 26.3.1 em `/dev/kgsl-3d0`.
- **Áudio:** cubeb desligado no build (`ENABLE_CUBEB=OFF`), engine Null no ini para evitar ALSA.
- **Input:** `input_common` + SDL3; teclado/gamepad, analógico mapeado por teclado no MCP.
- **JNI/Android framework:** `src/android`/JNI do Eden **não usado** (não há APK); referências para `.so` Android ficam em libjnivm/papersplease_nx, fora do caminho atual.
- **Frontend:** `yuzu-cmd` (SDL3), com `emu_window_sdl3_null.cpp` e `_vk.cpp` já no repo.
- **X11/MCP:** Xvfb + openbox + `ffmpeg x11grab` + `xdotool`; `switch-lab-mcp` escrito aqui (não existe servidor X11 oficial no MCP).

## Decisão (Fase 0)

Base: **Eden** @ `ef22d01ad266118edfd67c7e04a07e4f019023a8` — único com core vivo, CLI headless e pacote aarch64. Reserva: **suyu-main** @ `14a6e2f830158b52d53a0b3a37e4c3c15afacfcf`, por recompilação AArch64 nativa. Motivo código: `src/yuzu_cmd/CMakeLists.txt` lista `emu_window_sdl3_null.cpp`/`_vk.cpp`; `src/common/settings_enums.h:137` traz `RendererBackend` com Null=2. DMCA 2026 removeu Citron Neo e apagou código do Skyline — não são pontos de partida.

## Fase 1 — validada

```
Xvfb :99 -screen 0 1280x720x24 -ac -listen tcp -nolisten unix &
openbox --sm-disable &
DISPLAY=:99 xdotool getdisplaygeometry      # 1280 720
ffmpeg -f x11grab -video_size 1280x720 -framerate 5 -i :99.0 -frames:v 1 shot.png
```

Auto-teste `tools/xprobe.c`: teclas `a`, `b` mudaram pixel (200,200) de branco para azul; `ImageChops.getbbox()` = (100,100,520,360). Prints: `shots/phase1-probe-a.png`, `phase1-probe-b.png`.

## Fase 2 — em andamento

- AppImage aarch64 `Eden-Linux-v0.2.1-aarch64-gcc-standard.AppImage`, sha256 `494014f67401bbbe7d48da7128d769734cf97863bfb2349d48cd2a118173e769`, extraído em `bin/squashfs-root` sem FUSE. Serve como prova de conceito com backend Null; o SDL do AppImage não tem driver x11.
- Build real: `src/eden/build-proot`, CMake + Ninja + clang glibc, SDL3 com X11. Comando em `~/switch-lab/Padroes/...` (nota no cérebro) e em `scripts/build-eden.sh` (se presente). Progresso acompanhado em `logs/eden-build.log`.
- NRO de teste criado localmente: `tools/mininro/start.S` + `link.ld` + `switch-tools/elf2nro`, `roms/mininro.nro` e `roms/mininro-exit.nro` (16 KiB cada). Eden carregou e executou por ~20 s com backend Null, sintetizou system archives e atualizou relógio do sistema; nenhum arquivo do usuário foi usado.

## MCP — `switch-lab`

`mcp/switch_lab_mcp.py`, stdio, 15 tools: `lab_status`, `lab_display`, `lab_start`, `lab_stop`, `lab_restart`, `lab_screenshot` (PNG + base64), `lab_input_key/type/click/analog`, `lab_log`, `lab_fps`, `lab_temperature`, `lab_record`, `lab_probe`. Registrado em `~/.config/opencode/opencode.jsonc` com `protocol: legacy`; `opencode mcp list` → connected. Estado em `state/mcp-state.json`.

## RESULTADO FINAL (30/11/2026)

- **NRO gráfico renderizando**: `roms/sdl2-simple.nro` (homebrew SDL2 compilado com devkitPro/libnx) roda no `build-proot/bin/eden-cli` com Vulkan/lavapipe; janela no Xvfb mostra retângulos RGB animados e título `FPS: 18–24 (100%)`. Print olhada pelo agente: `shots/eden-lavapipe.png`, `shots/final-before-input.png`, `shots/shot-20261130-001221.png`.
- **Input provado**: `lab_input_key({combo:"a"})` + `lab_input_analog({stick:"left",x:1,y:0})` moveram os retângulos de x≈224 para x≈465 entre prints.
- **MCP validado**: `lab_start`, `lab_stop`, `lab_restart` (bug de PID fantasma corrigido), `lab_screenshot`, `lab_input_*`, `lab_log`, `lab_fps`, `lab_temperature`, `lab_status`, `lab_record`, `lab_probe`.
- **Roblox NX**: `roms/roblox-nx.nro` (SHA256 `bdb6c2f2…`) carrega (`Loading Roblox NX`) mas fica em **FPS 0 / tela preta**; não apareceram linhas `AppBridgeInit`/`StartApp` no log. Arquivos em `sdmc/switch/roblox-nx/` foram preservados.
- **GPU real (Turnip)**: `vulkaninfo` vê `Adreno (TM) 830v1`, mas o Eden falha em `RendererVulkan` com `VK_ERROR_INITIALIZATION_FAILED` (loader não enumera GPU válida para o emulador). Renderização funcional hoje é **lavapipe (software)** — honestamente, performance de NSP comercial será limitada.
- **NSP**: nenhum arquivo foi fornecido até o momento; não há como medir desempenho ou afirmar jogabilidade. O lab está pronto para receber o arquivo local.

## Celeste (NSP do dono) — 30/11

- Fonte local: `/sdcard/Download/Celeste [NSZ].rar` (base `01002B30028F6000` + update). Extraído com 7z para `games/Celeste/`; nada foi enviado para fora.
- NSZ → NSP com `nsz -D --keys <local> -o ...` (requires keys locais, não impressas). Base convertida: `games/Celeste/nsp/Celeste [01002B30028F6000][v0] (1.10 GB).nsp`.
- Eden carregou (`Loading Celeste (01002B30028F6000)`), passou pelo “Adjust Screen Size”, tela de título, menu CLIMB e gameplay da Madeline.
- Prints: `shots/celeste-keyboard-on.png`, `celeste-openbox2.png`, `celeste-menu2.png`, `celeste-climb.png`, `celeste-gameplay2.png`. Clipe: `shots/record-20261130-100357.mp4` (18 s, 1280x720, H.264).
- Desempenho honesto com **lavapipe (software)**: 3–13 FPS, 100% speed; temperatura ~52–57 °C. Turnip/Adreno continua falhando no `RendererVulkan` (`VK_ERROR_INITIALIZATION_FAILED`).
- Input: teclado só passou a funcionar após `keyboard_enabled=true` no `sdl2-config.ini`; o `a` precisou de foco real (openbox + `xdotool windowactivate`).
- Update NSZ ainda não aplicado; base v0 rodou.

## Tentativa de renderização (histórico)

- Pacote oficial `Eden-Ubuntu-24.04-v0.2.0-rc2-aarch64.deb` extraído em `bin/eden-deb`; dependências antigas (ffmpeg 6, fmt 9, httplib 0.14, SDL2 com X11) resolvidas em `bin/compat-libs` via pacotes `noble` de `ports.ubuntu.com` — nada de APK.
- Xvfb precisa rodar com `-listen tcp`; no proot usamos `DISPLAY=127.0.0.1:99.0`. `SDL_Init` travava em `_dbus_read`; resolvido com `DBUS_SYSTEM_BUS_ADDRESS=unix:path=/dev/null` e `DBUS_SESSION_BUS_ADDRESS=unix:path=/dev/null`.
- NROs gráficos compilados localmente com devkitPro/libnx (`sdl2-simple`, `simplegfx`) e o `roblox-nx.nro` fornecido localmente fazem Eden rc2 abortar/segfaultar. Isso aponta para versão antiga do core; o build do `master` (commit `ef22d01…`) é o caminho em curso.
- SDL3 do Termux e do Ubuntu 26.04 não têm driver X11; build próprio `src/SDL3` com `-DSDL_X11=ON` em `opt/sdl3-x11`.

## Limites honestos

- Termux/CMake marca `CMAKE_SYSTEM_NAME=Android` e o SDL3 do Termux só tem drivers `android dummy offscreen` — por isso o binário com janela X11 é glibc/proot, não bionic puro.
- `EGL_PLATFORM=surfaceless` no Mesa stock cai em llvmpipe; aceleração real é Vulkan/Turnip direto.
- Analógico do MCP é teclado mapeado (Eden default: setas/IJKL), não HID/gamepad real.
- Sem firmware/keys/NSP fornecidos, não há base para afirmar desempenho em jogos comerciais.
- Projetos de emulação Switch sofrem pressão legal; Eden está em forge própria justamente por isso.

## Referências

- Eden: https://git.eden-emu.dev/eden-emu/eden · https://codeberg.org/eden-emu/eden
- suyu-main: https://github.com/suyu-emu/suyu-main
- DMCA 2026: https://github.com/github/dmca/blob/master/2026/11/2026-11-06-nintendo-4.md
- Switchbrew NRO0: https://switchbrew.org/wiki/NRO0
- OpenCode MCP: https://opencode.ai/docs/mcp-servers/
