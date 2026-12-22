#!/usr/bin/env bash
# One-time setup: small venv (.venv is excluded from JARVIS backups by name), build the
# Swift engine into the data root, and download Apple's super-resolution model (~66 MB,
# managed by macOS).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE"
command -v uv >/dev/null || { echo "uv required: brew install uv" >&2; exit 1; }
command -v ffmpeg >/dev/null || { echo "ffmpeg required: brew install ffmpeg" >&2; exit 1; }
[[ -d .venv ]] || uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
scripts/build.sh
bin/appleup model --download
bin/appleup doctor
