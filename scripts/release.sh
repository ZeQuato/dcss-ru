#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Собрать остальное для релиза: исходники (GPL), ru_data, manifest, SHA256SUMS.
# Ожидает готовые zip в dist/release (package.sh).
source "$(dirname "$0")/common.sh"

out="$ROOT/dist/release"
mkdir -p "$out"
cp "$ROOT/LICENSE" "$out/LICENSE"
tag="$(lock version)-ru$(lock ru_revision)"
stage="$(mktemp -d)"
trap 'rm -rf "${stage:?}"' EXIT

# Полные соответствующие исходники: пропатченное дерево и сам проект.
srcname="dcss-$tag-source"
bash "$ROOT/scripts/prepare.sh" "$stage/$srcname"
mkdir "$stage/$srcname/dcss-ru"
for d in patches engine translations tools scripts launcher glossary docs .github \
         README.md LICENSE upstream.lock; do
    cp -R "$ROOT/$d" "$stage/$srcname/dcss-ru/"
done
tar -C "$stage" --exclude=engine/build --exclude=__pycache__ \
    -cJf "$out/$srcname.tar.xz" "$srcname"

# Данные для режима "только описания": содержимое dat/ без strings.
tree="$stage/$srcname/crawl-ref/source/dat"
for sub in descript database; do
    if [ -d "$tree/$sub/ru" ]; then
        mkdir -p "$stage/data/dat/$sub"
        cp -R "$tree/$sub/ru" "$stage/data/dat/$sub/ru"
    fi
done
"$PYTHON" "$ROOT/tools/mkzip.py" --base "$stage/data" "$out/dcss-$tag-data.zip" dat

previous=()
if [ -n "${DCSS_RU_PREVIOUS_MANIFEST:-}" ]; then
    previous=(--previous "$DCSS_RU_PREVIOUS_MANIFEST")
fi
"$PYTHON" "$ROOT/tools/make_manifest.py" ${previous[@]+"${previous[@]}"} --lock "$ROOT/upstream.lock" \
    --release-dir "$out" --official "$ROOT/launcher/official.json" \
    --out "$out/manifest.json"
sums=""
for f in "$out"/*; do
    if [ "$(basename "$f")" != SHA256SUMS ]; then
        sums+="$(sha256_of "$f")  $(basename "$f")"$'\n'
    fi
done
printf '%s' "$sums" > "$out/SHA256SUMS"
echo "релиз $tag собран в $out"
