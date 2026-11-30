# switch-lab 0.4 — Turnip headless 60 FPS

Release isolada em `~/switch-lab-0.4`. **Sem proot, sem X11, sem APK**: Eden nativo bionic + Turnip/Adreno 830 + surface Vulkan headless + captura PPM + input por FIFO SDL.

## Resultado medido

- Celeste NSP: **59,5 FPS médio** (59,3–59,8), 100% speed, no S25 Ultra.
- Frame real entregue pelo `lab_screenshot` (PNG do framebuffer, não tela preta).
- Input `lab_input_key({combo:"a"})` avançou do “Adjust Screen Size” para o menu CLIMB.
- Temperaturas: CPU ~60–62 °C, GPU ~54–56 °C.

## Como funciona

- `bin/eden-cli`: build nativo bionic do Eden `ef22d01…` com patch `patches/eden-headless-turnip.patch`.
- `--headless`: não cria janela; usa `VK_EXT_headless_surface` e swapchain headless.
- `SWITCH_LAB_CAPTURE`: o Eden copia o framebuffer para PPM a cada N segundos.
- `SWITCH_LAB_CONTROL`: FIFO lê `key <nome> down|up|tap` e injeta eventos SDL no guest.
- `scripts/run-headless.sh`: configura HOME/XDG isolados, Turnip ICD do Termux, chaves locais 600.

## Uso direto

```sh
SWITCH_LAB_GAME=$HOME/switch-lab-0.4/games/sdl2-simple.nro \
  bash ~/switch-lab-0.4/scripts/run-headless.sh
# frame:
ls ~/switch-lab-0.4/shots/headless.ppm
# input:
printf 'key a tap\n' > ~/switch-lab-0.4/state/control.fifo
```

MCP: `switch-lab-0.4` / `tools["switch_lab_0_4"]`.

```js
await tools["switch_lab_0_4"].lab_start({game:"...nsp"});
await tools["switch_lab_0_4"].lab_benchmark({seconds:10});
await tools["switch_lab_0_4"].lab_input_key({combo:"a"});
await tools["switch_lab_0_4"].lab_screenshot({});
```

## Dependências (Termux)

`pkg install mesa-vulkan-icd-freedreno vulkan-loader-generic ffmpeg` + libs já usadas pelo build (boost, ffmpeg, openssl, hidapi, etc.). O ICD precisa ser o Turnip 26.3.1 do Termux (`$PREFIX/share/vulkan/icd.d/freedreno_icd.aarch64.json`).

## Limitações honestas

- `lab_record` ainda não grava vídeo; use screenshots em sequência.
- Áudio headless não tem saída (sem sink); o jogo roda mudo.
- NSP exige dump/keys do dono; nada é distribuído nem enviado à rede.
- O patch é local/pessoal; não é PR no Eden. Fonte e commit estão documentados.

## Estrutura

```
bin/eden-cli              Eden nativo bionic
scripts/run-headless.sh   launcher headless
scripts/eden-config.py    config isolada
mcp/switch_lab_mcp.py     MCP (screenshot PPM, FPS, input FIFO)
patches/                  diff contra Eden ef22d01
docs/screenshots/         provas reais
games/                    NRO de teste (não vai pro git)
```
