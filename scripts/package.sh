#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# package.sh <linux|windows|macos> <tiles|console> <tree>
# Кладёт в dist/release архив dcss-<версия>-ru<N>-<платформа>-<режим>.zip.
# ASSUMPTION: на всех платформах zip, а не AppImage или .dmg: лаунчер
# распаковывает его без внешних программ.
# Раскладка: один каталог, внутри бинарник рядом с dat/ (так ищет files.cc).
source "$(dirname "$0")/common.sh"

[ $# -eq 3 ] || die "использование: package.sh <платформа> <режим> <tree>"
platform="$1" mode="$2" tree="$3"
src="$tree/crawl-ref/source"
name="dcss-$(lock version)-ru$(lock ru_revision)-$platform-$mode"
exe=crawl
if [ "$platform" = windows ]; then exe=crawl.exe; fi
[ -f "$src/$exe" ] || die "нет $src/$exe, сначала соберите"

out="$ROOT/dist/release"
stage="$(mktemp -d)"
trap 'rm -rf "${stage:?}"' EXIT
pkg="$stage/$name"
mkdir -p "$pkg" "$out"
cp "$src/$exe" "$pkg/"
if [ "$platform" = linux ]; then strip "$pkg/$exe"; fi
cp -R "$src/dat" "$pkg/dat"
if [ "$mode" = tiles ] && [ -f "$src/contrib/fonts/DejaVuSans.ttf" ]; then
    mkdir -p "$pkg/dat/tiles"
    cp "$src/contrib/fonts/DejaVuSans.ttf" "$src/contrib/fonts/DejaVuSansMono.ttf" "$pkg/dat/tiles/"
    if [ -f "$ROOT/docs/DEJAVU-LICENSE.txt" ]; then
        cp "$ROOT/docs/DEJAVU-LICENSE.txt" "$pkg/DEJAVU-LICENSE.txt"
    fi
fi
cp -R "$tree/crawl-ref/docs" "$pkg/docs"
cp -R "$tree/crawl-ref/settings" "$pkg/settings"
cp "$tree/crawl-ref/LICENSE" "$tree/crawl-ref/CREDITS.txt" "$pkg/"
cat > "$pkg/README-RU.txt" <<EOF
Неофициальный русский перевод Dungeon Crawl Stone Soup.
Лицензия GPL-2.0-or-later. Изменённые исходники лежат в том же релизе:
https://github.com/ZeQuato/dcss-ru/releases
EOF
# TODO(team): windows: положить рядом нужные DLL; macos: собрать .app.
"$PYTHON" "$ROOT/tools/mkzip.py" --base "$stage" "$out/$name.zip" "$name"
echo "$out/$name.zip"
