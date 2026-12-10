#!/usr/bin/env bash
# Usage: bash tools/build-layout.sh PATH_TO_WEST_WORKSPACE [all|us|jis]
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd -P)
workspace=$(cd "$1" && pwd -P)
mode=${2:-all}
case "$mode" in all|us|jis) ;; *) echo "Pass all, us, or jis" >&2; exit 2 ;; esac
test -d "$workspace/.west" && test -d "$workspace/zmk/app"
out=$(mktemp -d "$workspace/zaruball-layouts.XXXXXX")
mkdir "$out/firmware"
printf 'Build output: %s\n' "$out"
cd "$workspace"
export CMAKE_BUILD_PARALLEL_LEVEL=4
cfg="$out/config"
cp -R "$repo/config" "$cfg"
board=seeeduino_xiao_ble
build() {
  local name="$1" shield="$2" studio="$3"
  local -a opts=() cmake=()
  if [[ "$studio" == yes ]]; then
    opts=(-S studio-rpc-usb-uart)
    cmake=(-DCONFIG_ZMK_STUDIO=y)
  fi
  west build -s "$workspace/zmk/app" -d "$out/$name" -b "$board" "${opts[@]}" -- \
    "-DSHIELD=$shield" "-DZMK_CONFIG=$cfg" "-DZMK_EXTRA_MODULES=$repo" "${cmake[@]}"
  cp "$out/$name/zephyr/zmk.uf2" "$out/firmware/$name.uf2"
}
if [[ "$mode" == all || "$mode" == us ]]; then
  build ZaruBall-v3x-left-common 'ZaruBall_left rgbled_adapter' no
  build ZaruBall-v3x-right-US 'ZaruBall_right rgbled_adapter' yes
fi
if [[ "$mode" == all || "$mode" == jis ]]; then
  # Route generated text to a fresh path, then replace only the temp copy.
  python3 "$repo/tools/generate_jis.py" --source "$repo/config/ZaruBall.keymap" --output "$out/generated-jis.keymap"
  cp "$out/generated-jis.keymap" "$cfg/ZaruBall.keymap"
  build ZaruBall-v3x-right-JIS 'ZaruBall_right rgbled_adapter' yes
fi
(cd "$out/firmware" && sha256sum -- *.uf2 > SHA256SUMS)
printf 'Firmware: %s/firmware\n' "$out"
