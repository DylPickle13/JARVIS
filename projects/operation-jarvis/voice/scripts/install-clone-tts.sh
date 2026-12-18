#!/usr/bin/env bash
# Provision the JARVIS voice-clone TTS daemon. Does not start or restart services.
#
#   install-clone-tts.sh --reference-audio clip.wav --reference-text clip.txt
#
# Creates an owner-only state directory, a pinned Python 3.12 MLX environment,
# copies the private reference clip/transcript, pre-downloads the model and writes
# the LaunchAgent. Activate it afterwards with launchctl bootstrap (see README).
set -euo pipefail
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo 'Apple Silicon macOS required' >&2; exit 1; }
command -v uv >/dev/null || { echo 'uv is required (brew install uv)' >&2; exit 1; }

VOICE="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$HOME/Library/Application Support/JARVIS/voice-clone"
LABEL=com.operation-jarvis.voice-clone-tts
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
MODEL=mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit
REF_AUDIO=""; REF_TEXT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --reference-audio) REF_AUDIO="$2"; shift 2;;
    --reference-text) REF_TEXT="$2"; shift 2;;
    --model) MODEL="$2"; shift 2;;
    *) echo "unknown argument: $1" >&2; exit 2;;
  esac
done

umask 077
mkdir -p "$STATE/logs"
chmod 700 "$STATE" "$STATE/logs"

if [[ -n "$REF_AUDIO" ]]; then
  [[ -n "$REF_TEXT" ]] || { echo '--reference-text is required with --reference-audio' >&2; exit 2; }
  ffmpeg -v error -y -i "$REF_AUDIO" -ac 1 -ar 24000 -sample_fmt s16 "$STATE/reference.wav"
  cp "$REF_TEXT" "$STATE/reference.txt"
  chmod 600 "$STATE/reference.wav" "$STATE/reference.txt"
fi
[[ -s "$STATE/reference.wav" && -s "$STATE/reference.txt" ]] || { echo 'reference clip/transcript missing' >&2; exit 1; }

if [[ ! -x "$STATE/.venv/bin/python" ]]; then
  uv venv -q -p 3.12 "$STATE/.venv"
fi
VIRTUAL_ENV="$STATE/.venv" uv pip install -q -r "$VOICE/requirements-clone-tts.txt"
"$STATE/.venv/bin/python" -c "from huggingface_hub import snapshot_download as d; d('$MODEL')" >/dev/null

"$STATE/.venv/bin/python" - "$PLIST" "$LABEL" "$STATE" "$VOICE" "$MODEL" <<'EOF'
import plistlib, sys
from pathlib import Path
plist, label, state, voice, model = sys.argv[1:]
definition = {
    'Label': label,
    'ProgramArguments': [f'{state}/.venv/bin/python', f'{voice}/clone_tts_server.py',
                         '--state-dir', state, '--model', model],
    'EnvironmentVariables': {'PYTHONUNBUFFERED': '1', 'HF_HUB_OFFLINE': '1',
                             'PATH': '/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin'},
    'WorkingDirectory': state,
    'RunAtLoad': True, 'KeepAlive': True, 'ThrottleInterval': 10, 'ExitTimeOut': 10,
    'ProcessType': 'Interactive', 'Umask': 63,
    'StandardOutPath': f'{state}/logs/server.out.log',
    'StandardErrorPath': f'{state}/logs/server.err.log',
}
Path(plist).write_bytes(plistlib.dumps(definition))
print(f'Wrote {plist}')
EOF

cat <<EOF
Provisioned $STATE (not started). To activate:
  launchctl bootstrap "gui/\$(id -u)" "$PLIST"
Then restart the room-audio servers (JARVIS_VOICE_TTS_BACKEND=qwen3-clone is the only backend).
EOF
