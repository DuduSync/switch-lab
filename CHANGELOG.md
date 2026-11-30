# Changelog — switch-lab

## 0.4.0 — 2026-11-30

- Eden nativo bionic + Turnip/Adreno 830 + `VK_EXT_headless_surface`: **59,5 FPS no Celeste**.
- `--headless` no `eden-cli`; sem X11/proot/DRI3.
- Captura PPM interna (`SWITCH_LAB_CAPTURE`) e `lab_screenshot` em PNG.
- Input por FIFO SDL (`SWITCH_LAB_CONTROL`); A avançou o Celeste para o menu.
- MCP 15 tools; benchmark lê `HeadlessPerf`.
- Patch GPL documentado em `patches/eden-headless-turnip.patch`.

## 0.3.0

- Quiet logging: NRO 23,4 FPS / Celeste 12,9 FPS no lavapipe.

## 0.2.0

- Perfis e benchmark; NRO 19,1 / Celeste 9,9 FPS.

## 0.1.0

- Primeira release estável (proot/lavapipe).
