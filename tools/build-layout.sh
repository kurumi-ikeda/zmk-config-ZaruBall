#!/usr/bin/env bash
# Usage: bash tools/build-layout.sh PATH_TO_WEST_WORKSPACE
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd -P)
workspace=$(cd "$1" && pwd -P)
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
# Build both shared images against the unmodified config first.
build ZaruBall-v3x-left-common 'ZaruBall_left rgbled_adapter' no
build settings_reset 'settings_reset' no

# Apply Windows JIS conversion only to the right side's temporary copy.
python3 "$repo/tools/generate_jis.py" --source "$repo/config/ZaruBall.keymap" --output "$out/generated-jis.keymap" --by-profile
cp "$out/generated-jis.keymap" "$cfg/ZaruBall.keymap"
build ZaruBall-v3x-right-ProfileLayout 'ZaruBall_right rgbled_adapter' yes
final_config="$out/ZaruBall-v3x-right-ProfileLayout/zephyr/.config"
grep -Fx 'CONFIG_ZMK_SPLIT_ROLE_CENTRAL=y' "$final_config"
grep -Fx 'CONFIG_ZMK_SPLIT_BLE_CENTRAL_PERIPHERALS=1' "$final_config"
grep -Fx 'CONFIG_BT_MAX_CONN=11' "$final_config"
grep -Fx 'CONFIG_BT_MAX_PAIRED=11' "$final_config"
grep -q 'zaruball,behavior-host-route' "$out/ZaruBall-v3x-right-ProfileLayout/zephyr/zephyr.dts"
(cd "$out/firmware" && sha256sum -- *.uf2 > SHA256SUMS)
printf 'Firmware: %s/firmware\n' "$out"
