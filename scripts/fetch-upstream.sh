#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Скачать и проверить исходники из upstream.lock, распаковать в upstream/crawl-ref.
# В архиве релиза исходники лежат в stone_soup-<версия>/source, а в git в
# crawl-ref/source. ASSUMPTION: содержимое патчимых файлов в архиве и в теге
# одинаково (для 0.35.0 проверено diff -r). Мы приводим архив к раскладке git, чтобы патчи были общими.
source "$(dirname "$0")/common.sh"

dest="$ROOT/upstream"
stamp="$dest/.sha256"
want="$(lock tarball_sha256)"
if [ -f "$stamp" ] && [ "$(cat "$stamp")" = "$want" ]; then
    echo "upstream $(lock version) уже на месте"
    exit 0
fi
[ ! -e "$dest" ] || die "в $dest другая версия: удалите или переименуйте каталог и повторите"

cache="$ROOT/dist/cache"
mkdir -p "$cache"
tarball="$cache/$(basename "$(lock tarball_url)")"
[ -f "$tarball" ] || curl -fL --retry 3 -o "$tarball" "$(lock tarball_url)"
got="$(sha256_of "$tarball")"
[ "$got" = "$want" ] || die "sha256 архива не совпал: $got, ожидалось $want ($tarball)"

mkdir -p "$dest/crawl-ref"
tar -xf "$tarball" -C "$dest/crawl-ref" --strip-components=1 \
    --exclude='*/source/android-project/*' \
    --exclude='*/Xcode/*'
[ -f "$dest/crawl-ref/source/message.cc" ] || die "неожиданная раскладка архива"
echo "$want" > "$stamp"
echo "upstream $(lock version) распакован в $dest"
