#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Benno1512 – Node-Router
#
# Builds the AppImage inside an Ubuntu 24.04 container (podman), so it needs
# only glibc 2.39 no matter how new the build machine is. The container works
# on a copy of the repository; the result lands in build/.
#
#   ./build_appimage_container.sh   result: build/Node-Router-<version>-x86_64.AppImage
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "$DIR/build"
command -v podman >/dev/null || { echo "podman is missing (sudo apt install podman)" >&2; exit 1; }
podman run --rm -v "$DIR:/src:ro,z" -v "$DIR/build:/out:z" docker.io/library/ubuntu:24.04 bash -euo pipefail -c '
  export DEBIAN_FRONTEND=noninteractive
  echo "== Packages (container)"
  apt-get update -qq
  # binutils/file: PyInstaller; the libraries are what Qt needs and gets bundled
  apt-get install -y -qq --no-install-recommends python3 python3-venv libpython3.12 binutils file curl ca-certificates \
    libgl1 libegl1 libfontconfig1 libdbus-1-3 libglib2.0-0 libgtk-3-0 libatomic1 \
    libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
    libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xkb1 libxcb-xinerama0 libx11-xcb1 \
    libwayland-client0 libwayland-cursor0 libwayland-egl1 >/dev/null
  mkdir /work && cd /src && tar --exclude=./build --exclude=./.venv --exclude=./config.json -cf - . | tar -xf - -C /work
  cd /work && ./build_appimage.sh
  cp build/*.AppImage /out/
'
ls -lh "$DIR"/build/*.AppImage
