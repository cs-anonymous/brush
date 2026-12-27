#!/usr/bin/env bash
# Usage: bash run.sh [folder of optional JPGs]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cache="$here/../../build/line-art-models"
mkdir -p "$cache"
python -m pip download -q --no-deps --only-binary=:all: controlnet-aux==0.0.10 -d "$cache"
# Only load network definitions. The detectors' unused utility imports pull in other models.
for pair in lineart:fine lineart_anime:anime; do
  unzip -p "$cache"/controlnet_aux-0.0.10-py3-none-any.whl "controlnet_aux/${pair%:*}/__init__.py" |
    sed '/^from \.\.util import/d' > "$cache/detector_${pair#*:}.py"
done
for f in netG.pth sk_model.pth; do
  if [[ ! -f "$cache/$f" ]]; then
    curl -fLsS --retry 2 "https://huggingface.co/lllyasviel/Annotators/resolve/982e7edaec38759d914a963c48c4726685de7d96/$f" -o "$cache/$f.part"
    mv "$cache/$f.part" "$cache/$f"
  fi
done
PYTHONPATH="$cache:$here/../brush" python "$here/compare.py" "$cache" "${1:-$here/inputs}" "$here/results"
