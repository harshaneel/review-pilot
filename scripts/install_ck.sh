#!/usr/bin/env bash

set -euo pipefail

if command -v ck >/dev/null 2>&1; then
  echo "ck is already installed: $(command -v ck)"
  exit 0
fi

echo "ck not found. Attempting installation..."

if command -v cargo >/dev/null 2>&1; then
  cargo install ck-search
elif command -v npm >/dev/null 2>&1; then
  npm install -g @beaconbay/ck-search
else
  echo "No supported package manager found (cargo or npm)." >&2
  echo "Install ck manually: https://github.com/nickarino/ck-search" >&2
  exit 1
fi

if command -v ck >/dev/null 2>&1; then
  echo "ck installed successfully: $(command -v ck)"
else
  echo "Installation completed but 'ck' is still not in PATH." >&2
  echo "Please restart your shell or set ck_bin in config.yaml." >&2
  exit 1
fi
