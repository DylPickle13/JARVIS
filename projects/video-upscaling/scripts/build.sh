#!/bin/bash
# Builds the Apple VideoToolbox super-resolution filter (tools/applesr.swift) into the data
# root (default ~/Movies/video-upscaling/bin/applesr), outside the backed-up project tree.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${APPLEUP_HOME:-$HOME/Movies/video-upscaling}/bin"
mkdir -p "$OUT"
xcrun swiftc -Ounchecked -wmo -target arm64-apple-macos26.0 \
    -framework VideoToolbox -framework CoreVideo -framework CoreMedia \
    -o "$OUT/applesr" tools/applesr.swift
echo "Built $OUT/applesr"
