#!/usr/bin/env bash
# Downloads everything the GUI needs into gui/.deps. Nothing is installed
# system-wide; delete gui/.deps to undo it. Safe to run again.
set -euo pipefail

QMK_VERSION=0.35.2
TOOLCHAIN_VERSION=v15.2.0-1
TOOLCHAIN_NAME=qmk_toolchains-gcc15.2.0-host_linuxX64
TOOLCHAIN_SHA256=6b136919e3526f3f373e91f7d011a006e968a3169262d33cf6efa3e6c605c3ca

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
deps="$here/.deps"
mkdir -p "$deps"

if [[ "$(uname -sm)" != "Linux x86_64" ]]; then
    echo "This setup script only knows the Linux x86_64 compiler." >&2
    exit 1
fi

if [[ ! -f "$deps/qmk_firmware/.krk-ready-1" ]]; then
    echo "==> QMK firmware $QMK_VERSION"
    rm -rf "$deps/qmk_firmware"
    git -c advice.detachedHead=false clone --quiet --depth 1 --branch "$QMK_VERSION" \
        https://github.com/qmk/qmk_firmware.git "$deps/qmk_firmware"
    git -C "$deps/qmk_firmware" submodule --quiet update --init --depth 1 --recommend-shallow \
        lib/chibios lib/chibios-contrib lib/pico-sdk lib/printf lib/lufa
    touch "$deps/qmk_firmware/.krk-ready-1"
fi

echo "==> Python venv"
[[ -x "$deps/venv/bin/python" ]] || python3 -m venv "$deps/venv"
"$deps/venv/bin/pip" install --quiet --disable-pip-version-check \
    -r "$deps/qmk_firmware/requirements.txt" qmk PySide6-Essentials

if [[ ! -x "$deps/toolchain/bin/arm-none-eabi-gcc" ]]; then
    echo "==> ARM compiler"
    archive="$deps/toolchain.tar.zst"
    curl --fail --location --silent --show-error --output "$archive" \
        "https://github.com/qmk/qmk_toolchains/releases/download/$TOOLCHAIN_VERSION/$TOOLCHAIN_NAME.tar.zst"
    echo "$TOOLCHAIN_SHA256  $archive" | sha256sum --check --quiet
    rm -rf "$deps/toolchain" "$deps/toolchain.new"
    mkdir "$deps/toolchain.new"
    tar --extract --zstd --file "$archive" --directory "$deps/toolchain.new" --strip-components 1
    mv "$deps/toolchain.new" "$deps/toolchain"
    rm "$archive"
fi

"$deps/toolchain/bin/arm-none-eabi-gcc" --version | head -1
echo "==> Ready. Start the GUI with: $here/krkeys"
