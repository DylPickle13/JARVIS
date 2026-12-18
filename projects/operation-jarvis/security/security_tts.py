"""Private-file JARVIS voice worker for security speech, using the local voice-clone daemon.

Usage: security_tts.py <text_path> <output_wav>
Stdlib only. No camera access, network calls, playback, or voice-pipeline startup.
The daemon (voice/clone_tts_server.py) must be running; there is no second voice.
"""
from pathlib import Path
import io
import re
import sys
import wave

# Keep each request short enough for natural prosody and a bounded timeout.
MAX_SEGMENT_CHARS = 400


def segments(text):
    text = ' '.join(text.split())
    parts, current = [], ''
    for sentence in re.split(r'(?<=[.!?])\s+', text):
        while len(sentence) > MAX_SEGMENT_CHARS:
            cut = sentence.rfind(' ', 0, MAX_SEGMENT_CHARS)
            cut = cut if cut > 0 else MAX_SEGMENT_CHARS
            if current:
                parts.append(current)
                current = ''
            parts.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        candidate = f'{current} {sentence}'.strip()
        if len(candidate) <= MAX_SEGMENT_CHARS:
            current = candidate
        else:
            parts.append(current)
            current = sentence
    if current:
        parts.append(current)
    return [part for part in parts if part]


def synthesize(text_path, output_path):
    voice = Path(__file__).resolve().parent.parent / 'voice'
    if str(voice) not in sys.path:
        sys.path.append(str(voice))
    import clone_tts_client

    text = Path(text_path).read_text(encoding='utf-8')
    params, frames = None, []
    for part in segments(text):
        data = clone_tts_client.synthesize(part, timeout=min(60.0, 6.0 + len(part) * 0.06))
        with wave.open(io.BytesIO(data), 'rb') as wav:
            current = wav.getparams()[:3]
            if params is not None and current != params:
                raise ValueError('mismatched_segments')
            params = current
            frames.append(wav.readframes(wav.getnframes()))
    if params is None:
        raise ValueError('empty_text')
    with wave.open(str(output_path), 'wb') as out:
        out.setnchannels(params[0])
        out.setsampwidth(params[1])
        out.setframerate(params[2])
        out.writeframes(b''.join(frames))


if __name__ == '__main__':
    try:
        synthesize(*sys.argv[1:])
    except Exception:
        print('jarvis_voice_unavailable', file=sys.stderr)
        raise SystemExit(2)
