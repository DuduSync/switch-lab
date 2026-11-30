# Third-party / proveniência

## Eden (bin/eden-cli)

- Projeto: Eden Emulator
- Fonte: https://git.eden-emu.dev/eden-emu/eden
- Commit usado: `ef22d01ad266118edfd67c7e04a07e4f019023a8` (2026-11-29)
- Licença: **GPL-3.0-or-later** (com partes GPL-2.0-or-later da linhagem yuzu)
- Texto: `LICENSE-GPL-3.0-or-later.txt`
- O binário é distribuído sem alterações de código; scripts desta release apenas o executam.

## SDL3 (lib/libSDL3.so*)

- Projeto: Simple DirectMedia Layer 3
- Fonte: https://github.com/libsdl-org/SDL
- Versão: 3.4.2
- Licença: zlib (texto em `LICENSE-ZLIB.txt`, se presente; caso contrário, upstream)

## xprobe

- Código próprio desta release (`tools/xprobe.c`), MIT.

## Homebrew de teste (não incluído no git)

- `games/sdl2-simple.nro` é build do exemplo `graphics/sdl2/sdl2-simple` do
  projeto switchbrew/switch-examples (MIT/BSD conforme upstream), compilado
  localmente com devkitPro/libnx. Não é jogo comercial.

## Jogos, chaves e firmware

Não são distribuídos neste repositório. O usuário deve usar apenas seus
próprios dumps e manter `prod.keys`/`title.keys` fora do git.
