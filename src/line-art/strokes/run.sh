#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
root=../../build/strokes
if [[ $(basename "$(realpath ../..)") == src ]]; then root=../../../build/strokes; fi
mkdir -p "$root"
root=$(realpath "$root")
repo="$root/InvolutionStrokeVectorization-main"
rev=bba3ae3f874659893d0b62572d181d633ce4c3fe
if [[ ! -d "$repo" ]]; then
    curl -fsSL --retry 3 "https://codeload.github.com/verven/InvolutionStrokeVectorization/zip/$rev" -o "$root/inv.zip"
    unzip -q "$root/inv.zip" -d "$root"
    mv "$root/InvolutionStrokeVectorization-$rev" "$repo"
fi
unzip -z "$root/inv.zip" | grep -q "$rev"
for name in centerline intersection;do
    f="${name}_checkpoint.pt"
    if [[ ! -f "$repo/main/$f" ]];then
        curl -fsSL --retry 3 "https://igl.ethz.ch/projects/involution-stroke-vectorization/$f" -o "$repo/main/$f.part"
        mv "$repo/main/$f.part" "$repo/main/$f"
    fi
done
(cd "$repo/main"; sha256sum -c - <<'HASH'
42b0d0f03c6b2ae493561d1f322f59c1ed1c29fdb849a5d729921a61aaba28e3  centerline_checkpoint.pt
cbee29e61aa90b5d29e15f7cadbfbf6c47ed32dffa201a4b3b121a4ae4cd452b  intersection_checkpoint.pt
HASH
)
if [[ $# == 0 ]];then set -- yae 8676015 9344357 9775430 12595683 12399251 8653296 photo;fi
OPENBLAS_NUM_THREADS=1 python predict.py "$@"
python export.py
python package.py
