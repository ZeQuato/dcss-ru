#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# prepare.sh <dst>: чистый upstream + патчи + движок + данные.
# При любой неудаче <dst> не создаётся. Переменные для тестов:
#   DCSS_RU_UPSTREAM  каталог с crawl-ref/   (по умолчанию upstream/)
#   DCSS_RU_PATCHES   каталог с series и <версия>/ (по умолчанию patches/)
source "$(dirname "$0")/common.sh"

[ $# -eq 1 ] || die "использование: prepare.sh <dst>"
dst="$1"
upstream="${DCSS_RU_UPSTREAM:-$ROOT/upstream}"
patches="${DCSS_RU_PATCHES:-$ROOT/patches}"
version="$(lock version)"

[ -d "$upstream/crawl-ref/source" ] || die "нет upstream, запустите scripts/fetch-upstream.sh"
[ ! -e "$dst" ] || die "$dst уже существует"
mkdir -p "$(dirname "$dst")"
parent="$(cd "$(dirname "$dst")" && pwd)"
tmp="$(mktemp -d "$parent/.prepare.XXXXXX")"
trap 'rm -rf "${tmp:?}"' EXIT
chmod 755 "$tmp"

cp -R "$upstream/crawl-ref" "$tmp/crawl-ref"

# git apply внутри чужого репозитория молча пропускает файлы, поэтому
# запрещаем git искать репозиторий выше каталога сборки.
export GIT_CEILING_DIRECTORIES="$parent"
while IFS= read -r name || [ -n "$name" ]; do
    name="${name%$'\r'}"
    case "$name" in ''|'#'*) continue ;; esac
    file="$(cd "$patches/$version" && pwd)/$name"
    [ -f "$file" ] || die "нет патча $file"
    # --ignore-whitespace: проекты MSVC в upstream с CRLF, патчи хранятся с LF.
    git -C "$tmp" apply --check --ignore-whitespace "$file" \
        || die "патч $name не применяется к $version, см. docs/ROADMAP.md (перенос)"
    git -C "$tmp" apply --ignore-whitespace "$file"
    while IFS= read -r touched; do
        if cmp -s "$tmp/$touched" "$upstream/$touched"; then
            die "патч $name ничего не изменил в $touched"
        fi
    done < <(sed -n 's#^+++ b/##p' "$file" | tr -d '\r')
    echo "патч: $name"
done < "$patches/series"

src="$tmp/crawl-ref/source"
cp "$ROOT"/engine/ru_*.h "$ROOT"/engine/ru_*.cc "$src/"
"$PYTHON" "$ROOT/tools/build_catalogs.py" --src "$ROOT/translations/ru" --out "$src/dat"
# ASSUMPTION: версия игры (util/release_ver) остаётся чистой "0.35.0", чтобы не
# трогать проверки сохранений; наша ревизия записана отдельно.
printf 'base=%s\nru_revision=%s\n' "$version" "$(lock ru_revision)" > "$src/dat/strings/ru/VERSION"

mv "$tmp" "$dst"
trap - EXIT
echo "готово: $dst"
