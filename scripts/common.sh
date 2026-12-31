# SPDX-License-Identifier: GPL-2.0-or-later
# Общие функции скриптов. Подключается через source.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"

die() { echo "ошибка: $*" >&2; exit 1; }

lock() {
    local v
    v="$(sed -n "s/^$1=//p" "$ROOT/upstream.lock" | tr -d '\r')"
    [ -n "$v" ] || die "в upstream.lock нет ключа $1"
    printf '%s' "$v"
}

sha256_of() {
    if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1
    else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

jobs_count() { nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 2; }
