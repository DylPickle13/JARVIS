"""Persistent local JARVIS voice-clone TTS daemon (Qwen3-TTS Base via mlx-audio).

Runs in its own environment (see voice/scripts/install-clone-tts.sh) under the
`com.operation-jarvis.voice-clone-tts` LaunchAgent. It is the only JARVIS voice:
room servers, security speech and phrase-bank rendering all use it over an
owner-only Unix socket with the protocol in clone_tts_client.py.

- One model instance, one synthesis at a time; health checks never wait on it.
- Output is 22.05 kHz mono s16 (the format every room, camera and doorbell path
  was validated with) and loudness-matched to about -19 dBFS active RMS.
- Logs contain timings and character counts only, never spoken text.
- No playback, network listeners, or downloads after the first model fetch.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import signal
import socketserver
import stat
import sys
import threading
import time
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clone_tts_client as protocol  # noqa: E402

LOGGER = logging.getLogger("jarvis.clone_tts")
CODEC_HZ = 12.5  # Qwen3-TTS 12 Hz tokenizer frame rate


def loudness_match(audio: np.ndarray, *, target_rms_dbfs: float, peak_dbfs: float) -> np.ndarray:
    """Scale active speech to the target RMS, never letting peaks exceed peak_dbfs."""
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    if audio.size == 0:
        return audio
    frame = 1024
    usable = audio[: audio.size // frame * frame]
    if usable.size:
        energy = np.sqrt(np.mean(usable.reshape(-1, frame) ** 2, axis=1))
        active = energy[energy > 10 ** (-40 / 20)]
    else:
        active = np.array([], dtype=np.float32)
    rms = float(np.sqrt(np.mean(active ** 2))) if active.size else float(np.sqrt(np.mean(audio ** 2)))
    peak = float(np.max(np.abs(audio)))
    if rms <= 0 or peak <= 0:
        return audio
    gain = min(10 ** (target_rms_dbfs / 20) / rms, 10 ** (peak_dbfs / 20) / peak)
    return (audio * gain).astype(np.float32)


def wav_bytes(audio: np.ndarray, sample_rate: int) -> bytes:
    pcm = np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0)
    data = (pcm * 32767.0).astype("<i2").tobytes()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        out.writeframes(data)
    return buffer.getvalue()


def resample(audio: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    if source_rate == target_rate:
        return audio
    from math import gcd
    from scipy.signal import resample_poly
    divisor = gcd(source_rate, target_rate)
    return resample_poly(audio, target_rate // divisor, source_rate // divisor).astype(np.float32)


def private_dir(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise SystemExit(f"state directory must be owner-only: {path}")
    return path


class CloneVoice:
    def __init__(self, args: argparse.Namespace) -> None:
        import mlx.core as mx
        from mlx_audio.tts.utils import load
        from mlx_audio.utils import load_audio

        self.mx = mx
        self.args = args
        mx.set_cache_limit(int(args.cache_limit_mb) * 1024 * 1024)
        started = time.monotonic()
        self.model = load(args.model)
        self.ref_text = Path(args.reference_text).read_text(encoding="utf-8").strip()
        reference = Path(args.reference_audio).read_bytes()
        self.reference_sha256 = hashlib.sha256(reference).hexdigest()
        self.ref_audio = load_audio(str(args.reference_audio), sample_rate=self.model.sample_rate)
        self.lock = threading.Lock()
        self.stats = {"requests": 0, "failures": 0, "audioSeconds": 0.0, "synthSeconds": 0.0}
        LOGGER.info("Loaded %s in %.1fs (native %d Hz -> %d Hz)", args.model,
                    time.monotonic() - started, self.model.sample_rate, args.sample_rate)

    def synthesize(self, text: str) -> tuple[bytes, dict]:
        mx = self.mx
        max_tokens = int(CODEC_HZ * protocol.expected_max_seconds(text)) + 4
        started = time.monotonic()
        with self.lock:
            chunks = []
            try:
                # Streaming decode keeps the transient peak ~3.6 GB instead of ~7.8 GB.
                for result in self.model.generate(
                        text=text, ref_audio=self.ref_audio, ref_text=self.ref_text,
                        max_tokens=max_tokens, stream=True, streaming_interval=0.5):
                    chunks.append(np.array(result.audio, dtype=np.float32).reshape(-1))
            finally:
                mx.clear_cache()
        if not chunks:
            raise RuntimeError("no_audio")
        audio = np.concatenate(chunks)
        audio = resample(audio, self.model.sample_rate, self.args.sample_rate)
        audio = loudness_match(audio, target_rms_dbfs=self.args.target_rms_dbfs, peak_dbfs=self.args.peak_dbfs)
        data = wav_bytes(audio, self.args.sample_rate)
        elapsed = time.monotonic() - started
        seconds = audio.size / self.args.sample_rate
        return data, {"seconds": round(seconds, 3), "synthSeconds": round(elapsed, 3)}

    def health(self) -> dict:
        return {"ok": True, "model": self.args.model, "referenceSha256": self.reference_sha256,
                "sampleRate": self.args.sample_rate, "busy": self.lock.locked(),
                "activeMemoryGB": round(self.mx.get_active_memory() / 1e9, 2),
                "peakMemoryGB": round(self.mx.get_peak_memory() / 1e9, 2), **self.stats}


class Handler(socketserver.StreamRequestHandler):
    timeout = 10

    def _reply(self, header: dict, body: bytes = b"") -> None:
        header = {**header, "bytes": len(body)}
        self.wfile.write(json.dumps(header, separators=(",", ":")).encode("utf-8") + b"\n")
        if body:
            self.wfile.write(body)
        self.wfile.flush()

    def handle(self) -> None:
        voice: CloneVoice = self.server.voice  # type: ignore[attr-defined]
        try:
            line = self.rfile.readline(protocol.MAX_HEADER_BYTES + 1)
            if not line.endswith(b"\n") or len(line) > protocol.MAX_HEADER_BYTES:
                return self._reply({"ok": False, "error": "invalid_request"})
            request = json.loads(line)
            op = request.get("op") if isinstance(request, dict) else None
            if op == "health":
                return self._reply(voice.health())
            if op != "synthesize":
                return self._reply({"ok": False, "error": "unknown_op"})
            text = " ".join(str(request.get("text") or "").split())
            if not text or len(text) > protocol.MAX_TEXT_CHARS:
                return self._reply({"ok": False, "error": "invalid_text"})
            voice.stats["requests"] += 1
            data, info = voice.synthesize(text)
            voice.stats["audioSeconds"] = round(voice.stats["audioSeconds"] + info["seconds"], 3)
            voice.stats["synthSeconds"] = round(voice.stats["synthSeconds"] + info["synthSeconds"], 3)
            LOGGER.info("synth chars=%d audio=%.2fs took=%.2fs", len(text), info["seconds"], info["synthSeconds"])
            self._reply({"ok": True, "sampleRate": voice.args.sample_rate, **info}, data)
        except (BrokenPipeError, ConnectionResetError):
            LOGGER.warning("client disconnected before the reply was sent")
        except Exception as exc:  # report a type only; never echo request text
            voice.stats["failures"] += 1
            LOGGER.exception("synthesis failed")
            try:
                self._reply({"ok": False, "error": type(exc).__name__})
            except OSError:
                pass


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--state-dir", type=Path, default=protocol.DEFAULT_STATE_DIR)
    parser.add_argument("--socket", type=Path, default=None)
    parser.add_argument("--model", default=protocol.DEFAULT_MODEL)
    parser.add_argument("--reference-audio", type=Path, default=None)
    parser.add_argument("--reference-text", type=Path, default=None)
    parser.add_argument("--sample-rate", type=int, default=22050, help="output WAV rate expected by all consumers")
    parser.add_argument("--target-rms-dbfs", type=float, default=-19.0)
    parser.add_argument("--peak-dbfs", type=float, default=-1.0)
    parser.add_argument("--cache-limit-mb", type=int, default=512)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    os.umask(0o077)
    state = private_dir(args.state_dir)
    args.socket = args.socket or state / "tts.sock"
    args.reference_audio = args.reference_audio or state / "reference.wav"
    args.reference_text = args.reference_text or state / "reference.txt"

    voice = CloneVoice(args)
    voice.synthesize("Systems online, sir.")  # silent warm-up; nothing is played
    voice.mx.reset_peak_memory()

    args.socket.unlink(missing_ok=True)
    server = Server(str(args.socket), Handler)
    os.chmod(args.socket, 0o600)
    server.voice = voice  # type: ignore[attr-defined]

    def stop(_signum, _frame):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    LOGGER.info("Listening on %s", args.socket)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
        args.socket.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
