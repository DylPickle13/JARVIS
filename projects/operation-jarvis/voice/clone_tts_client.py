"""Stdlib-only client and wire protocol for the local JARVIS voice-clone TTS daemon.

The daemon (`clone_tts_server.py`) runs in its own MLX environment and listens on
an owner-only Unix socket. One request per connection:

    -> {"op": "synthesize", "text": "..."}\n
    <- {"ok": true, "bytes": N, ...}\n  followed by N bytes of 16-bit mono PCM WAV
    -> {"op": "health"}\n
    <- {"ok": true, ...}\n

No networking, playback, or model loading happens here.
"""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import socket
import stat
import wave

DEFAULT_STATE_DIR = Path.home() / "Library/Application Support/JARVIS/voice-clone"
DEFAULT_SOCKET = DEFAULT_STATE_DIR / "tts.sock"
DEFAULT_MODEL = "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-8bit"
MAX_TEXT_CHARS = 1000
MAX_HEADER_BYTES = 64 * 1024
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
MAX_SECONDS = 90.0


class CloneTTSError(RuntimeError):
    """Daemon unavailable, rejected the request, or returned unusable audio."""


def expected_max_seconds(text: str) -> float:
    """Generous ceiling for natural speech; longer output indicates a runaway decode."""
    return min(MAX_SECONDS, 2.5 + len(text) * 0.16)


def expected_min_seconds(text: str) -> float:
    """Floor below which the model almost certainly dropped words."""
    return 0.0 if len(text) < 12 else len(text) * 0.022


def _check_socket(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError as exc:
        raise CloneTTSError("clone_tts_socket_missing") from exc
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
        raise CloneTTSError("clone_tts_socket_untrusted")


def _read_exact(sock: socket.socket, size: int, pending: bytes) -> bytes:
    data = bytearray(pending[:size])
    while len(data) < size:
        chunk = sock.recv(min(1024 * 1024, size - len(data)))
        if not chunk:
            raise CloneTTSError("clone_tts_truncated_response")
        data += chunk
    return bytes(data)


def request(payload: dict, *, socket_path: Path | str = DEFAULT_SOCKET, timeout: float = 20.0,
            connect_timeout: float = 1.0) -> tuple[dict, bytes]:
    path = Path(socket_path)
    _check_socket(path)
    pending = bytearray()
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(connect_timeout)
        try:
            sock.connect(str(path))
            sock.settimeout(timeout)
            sock.sendall(json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n")
            header_line = bytearray()
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    raise CloneTTSError("clone_tts_connection_closed")
                newline = chunk.find(b"\n")
                if newline >= 0:
                    header_line += chunk[:newline]
                    pending += chunk[newline + 1:]
                    break
                header_line += chunk
                if len(header_line) > MAX_HEADER_BYTES:
                    raise CloneTTSError("clone_tts_header_too_large")
            try:
                header = json.loads(header_line)
            except ValueError as exc:
                raise CloneTTSError("clone_tts_invalid_header") from exc
            if not isinstance(header, dict):
                raise CloneTTSError("clone_tts_invalid_header")
            if header.get("ok") is not True:
                raise CloneTTSError(f"clone_tts_rejected:{str(header.get('error') or 'unknown')[:80]}")
            size = header.get("bytes", 0)
            if type(size) is not int or not 0 <= size <= MAX_RESPONSE_BYTES:
                raise CloneTTSError("clone_tts_invalid_size")
            body = _read_exact(sock, size, bytes(pending)) if size else b""
        except socket.timeout as exc:
            raise CloneTTSError("clone_tts_timeout") from exc
        except OSError as exc:
            raise CloneTTSError(f"clone_tts_unavailable:{type(exc).__name__}") from exc
    return header, body


def wav_params(data: bytes) -> dict:
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            channels, width, rate, frames, compression, _ = wav.getparams()
            pcm = wav.readframes(frames)
    except (EOFError, wave.Error) as exc:
        raise CloneTTSError("clone_tts_invalid_wav") from exc
    if (channels != 1 or width != 2 or compression != "NONE" or rate <= 0 or frames <= 0
            or len(pcm) != frames * channels * width):
        raise CloneTTSError("clone_tts_invalid_wav")
    return {"channels": channels, "width": width, "rate": rate, "seconds": frames / rate}


def synthesize(text: str, *, socket_path: Path | str = DEFAULT_SOCKET, timeout: float = 20.0,
               expected_rate: int | None = None) -> bytes:
    text = " ".join((text or "").split())
    if not text:
        raise CloneTTSError("clone_tts_empty_text")
    if len(text) > MAX_TEXT_CHARS:
        raise CloneTTSError("clone_tts_text_too_long")
    _header, body = request({"op": "synthesize", "text": text}, socket_path=socket_path, timeout=timeout)
    info = wav_params(body)
    if expected_rate is not None and info["rate"] != expected_rate:
        raise CloneTTSError("clone_tts_sample_rate_mismatch")
    if not expected_min_seconds(text) <= info["seconds"] <= expected_max_seconds(text):
        raise CloneTTSError("clone_tts_implausible_duration")
    return body


def health(*, socket_path: Path | str = DEFAULT_SOCKET, timeout: float = 2.0) -> dict:
    header, _body = request({"op": "health"}, socket_path=socket_path, timeout=timeout)
    return header
