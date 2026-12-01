#!/usr/bin/env bash
# Build nativo bionic do Eden para o switch-lab (Termux/S25).
# Reproduz o binário 0.5: clang bionic + SDL3 do Termux, sem proot.
set -euo pipefail

SRC="${EDEN_SRC:-$HOME/switch-lab/src/eden}"
BUILD="${EDEN_BUILD:-$SRC/build-termux}"
JOBS="${JOBS:-6}"

cd "$SRC"

CFLAGS_C="-U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -D__ANDROID__"
CFLAGS_CXX="-U__ANDROID__ -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0"
# C: compila como bionic de verdade (zstd/qsort_r etc.).
# C++: -U__ANDROID__ é a dívida técnica herdada da 0.5 (paths Linux contra bionic);
# a 0.7+ migra para EDEN_TERMUX_BIONIC.
cmake -S . -B "$BUILD" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_SYSTEM_NAME=Linux \
  -DCMAKE_SYSTEM_PROCESSOR=aarch64 \
  -DCMAKE_C_COMPILER=clang \
  -DCMAKE_CXX_COMPILER=clang++ \
  -DENABLE_QT=OFF \
  -DENABLE_QT_TRANSLATION=OFF \
  -DENABLE_WERROR=ON \
  -DYUZU_CMD=ON \
  -DENABLE_CUBEB=OFF \
  -DYUZU_USE_BUNDLED_SDL3=OFF \
  -DVulkanHeaders_FORCE_BUNDLED=ON \
  -DVulkanUtilityLibraries_FORCE_BUNDLED=ON \
  -DENABLE_OPENGL=OFF \
  -DENABLE_VULKAN=ON \
  -DCMAKE_C_FLAGS="$CFLAGS_C" \
  -DCMAKE_CXX_FLAGS="$CFLAGS_CXX" \
  -DCMAKE_EXE_LINKER_FLAGS="-U__ANDROID__" \
  "$@"

if [ "${CONFIGURE_ONLY:-0}" = "1" ]; then
    echo "configure only: ok"
    exit 0
fi

cmake --build "$BUILD" --target yuzu-cmd -j "$JOBS"
ls -lh "$BUILD/bin/eden-cli"
