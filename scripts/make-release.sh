#!/usr/bin/env bash
# Empacota uma release do switch-lab no GitHub (DuduSync/switch-lab).
# Uso: VERSION=0.6.0 LAB=~/switch-lab-0.6 SRC=~/switch-lab/src/eden PUSH=1 bash make-release.sh
# Sem PUSH=1 só monta o worktree local e mostra o diff.
set -euo pipefail

VERSION="${VERSION:?defina VERSION (ex. 0.6.0)}"
LAB="${LAB:-$HOME/switch-lab-$VERSION}"
SRC="${SRC:-$HOME/switch-lab/src/eden}"
REPO="${REPO:-https://github.com/DuduSync/switch-lab.git}"
WORK="${WORK:-$HOME/tmp/opencode/release-v$VERSION}"
BRANCH="v${VERSION%.*}"

[ -x "$LAB/bin/eden-cli" ] || { echo "binário ausente: $LAB/bin/eden-cli"; exit 1; }

# Patch reproduzível do Eden (inclui arquivos novos).
if [ -d "$SRC/.git" ]; then
    mkdir -p "$LAB/patches"
    git -C "$SRC" add -N src/video_core/headless_telemetry.cpp src/video_core/headless_telemetry.h 2>/dev/null || true
    git -C "$SRC" diff > "$LAB/patches/eden-0.6-m1.patch"
    echo "patch: $LAB/patches/eden-0.6-m1.patch ($(wc -l < "$LAB/patches/eden-0.6-m1.patch") linhas)"
fi

echo "$VERSION" > "$LAB/VERSION"

# Checksums do que vai no repo (sem jogo/chave/log/captura/estado).
cd "$LAB"
find . -maxdepth 3 -type f \
    ! -path './home/*' ! -path './games/*' ! -path './logs/*' \
    ! -path './shots/*' ! -path './state/*' ! -path './recordings/*' ! -path './cache/*' \
    ! -name 'SHA256SUMS' -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS
echo "sha256: $(wc -l < SHA256SUMS) arquivos"

rm -rf "$WORK"
git clone -q --depth 1 "$REPO" "$WORK"
cd "$WORK"
git checkout -q -b "$BRANCH" 2>/dev/null || git checkout -q "$BRANCH"

for f in bin scripts mcp patches docs tests; do
    [ -e "$LAB/$f" ] && { rm -rf "$WORK/$f"; cp -a "$LAB/$f" "$WORK/$f"; }
done
for f in README.md CHANGELOG.md PERFORMANCE.md MANIFEST.txt VERSION SHA256SUMS \
         LICENSE LICENSE-GPL-3.0-or-later.txt LICENSE-MIT.txt LICENSE-ZLIB.txt \
         THIRD_PARTY.md .gitignore; do
    [ -e "$LAB/$f" ] && cp -a "$LAB/$f" "$WORK/$f"
done

git add -A
if git diff --cached --quiet; then
    echo "nada novo para commitar"
else
    git commit -q -m "switch-lab $VERSION"
fi
git tag -a "v$VERSION" -m "switch-lab $VERSION" 2>/dev/null || true

echo "=== proibidos no stage ==="
git status --short | grep -E 'home/|prod\.keys|\.nsp|\.nsz|\.nro|\.xci' && {
    echo "ERRO: conteúdo proibido no stage"; exit 1;
} || echo "nenhum"

echo "=== resumo ==="
git log --oneline -1
git tag --points-at HEAD

if [ "${PUSH:-0}" = "1" ]; then
    git -c credential.helper='!f() { echo "username=x-access-token"; echo "password=${GITHUB_PERSONAL_ACCESS_TOKEN}"; }; f' \
        push -u origin "$BRANCH"
    git -c credential.helper='!f() { echo "username=x-access-token"; echo "password=${GITHUB_PERSONAL_ACCESS_TOKEN}"; }; f' \
        push origin "v$VERSION"
    echo "publicado: branch $BRANCH tag v$VERSION"
else
    echo "worktree pronto em $WORK (PUSH=1 para publicar)"
fi
