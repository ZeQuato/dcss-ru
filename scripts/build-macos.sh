#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# build-macos.sh <tiles|console> [tree]. UNVERIFIED: не запускался.
source "$(dirname "$0")/common.sh"

mode="${1:-}"
case "$mode" in
    tiles) flags="TILES=y COPY_FONTS= PROPORTIONAL_FONT=DejaVuSans.ttf MONOSPACED_FONT=DejaVuSansMono.ttf" ;;
    console) flags="" ;;
    *) die "использование: build-macos.sh <tiles|console> [tree]" ;; esac
tree="${2:-$ROOT/dist/tree-macos-$mode}"
[ -d "$tree" ] || bash "$ROOT/scripts/prepare.sh" "$tree"
# TODO(team): универсальный .app через цели mac-app-* из Makefile, подпись,
# каталог сохранений по умолчанию (сейчас его задаёт лаунчер через -dir).
# shellcheck disable=SC2086
make -C "$tree/crawl-ref/source" -j"$(jobs_count)" $flags
