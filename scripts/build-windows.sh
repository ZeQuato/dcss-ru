#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# build-windows.sh <tiles|console> [tree]. Запускать в MSYS2 MINGW64.
# UNVERIFIED: не запускался.
source "$(dirname "$0")/common.sh"

mode="${1:-}"
case "$mode" in
    tiles) flags="TILES=y COPY_FONTS= PROPORTIONAL_FONT=DejaVuSans.ttf MONOSPACED_FONT=DejaVuSansMono.ttf" ;;
    console) flags="" ;;
    *) die "использование: build-windows.sh <tiles|console> [tree]" ;; esac
tree="${2:-$ROOT/dist/tree-windows-$mode}"
[ -d "$tree" ] || bash "$ROOT/scripts/prepare.sh" "$tree"
# TODO(team): сверить флаги с crawl-ref/INSTALL.md, проверить кросс-сборку
# через CROSSHOST из Linux как замену MSYS2.
# shellcheck disable=SC2086
make -C "$tree/crawl-ref/source" -j"$(jobs_count)" $flags
