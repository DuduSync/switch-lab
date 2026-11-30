# Changelog — switch-lab

## 0.1.0 — 2026-11-30

- Primeira release estável isolada em `~/switch-lab-0.1`.
- Eden `ef22d01ad266118edfd67c7e04a07e4f019023a8` compilado em proot Ubuntu (glibc, SDL3/X11).
- Xvfb `:99` + openbox + `ffmpeg x11grab` + `xdotool`.
- MCP stdio com 15 tools e estado persistente.
- Vulkan via lavapipe (software); Turnip/Adreno falha no build glibc (`VK_ERROR_INITIALIZATION_FAILED`).
- Validado: NRO `sdl2-simple.nro` e Celeste NSP (título, menu, gameplay) — inclusive rodando pela MCP da própria 0.1.
- Input: `keyboard_enabled=true`; foco real via openbox/xdotool.
- Config/keys/saves isolados em `home/` (não usa `/root/.config` do lab dev).

### Limitações conhecidas

- Performance de software (3–13 FPS no Celeste 0.5x); meta de 60 FPS depende do Turnip nativo (em desenvolvimento).
- NSP exige `prod.keys` local (600) e não é distribuído.
