#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# build-linux.sh <tiles|console> [каталог подготовленного дерева]
source "$(dirname "$0")/common.sh"

mode="${1:-}"
case "$mode" in
    tiles) flags="TILES=y PROPORTIONAL_FONT=DejaVuSans.ttf MONOSPACED_FONT=DejaVuSansMono.ttf" ;;
    console) flags="" ;;
    *) die "использование: build-linux.sh <tiles|console> [tree]" ;;
esac
tree="${2:-$ROOT/dist/tree-linux-$mode}"
[ -d "$tree" ] || bash "$ROOT/scripts/prepare.sh" "$tree"
# Свой каталог по умолчанию: без лаунчера игра тоже не тронет ~/.crawl.
# shellcheck disable=SC2086
make -C "$tree/crawl-ref/source" -j"$(jobs_count)" $flags SAVEDIR='~/.crawl-ru'
echo "собрано: $tree/crawl-ref/source/crawl"
