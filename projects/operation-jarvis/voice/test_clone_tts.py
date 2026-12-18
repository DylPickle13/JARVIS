"""Offline JARVIS-voice tests: fake Unix-socket daemon, no MLX model, playback or network."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import unittest
from unittest import mock
import wave

VOICE_DIR = Path(__file__).resolve().parent
if str(VOICE_DIR) not in sys.path:
    sys.path.insert(0, str(VOICE_DIR))

import numpy as np

import clone_tts_client
import clone_tts_server
import phrase_banks
import voice_pipeline


def make_wav(seconds: float, rate: int = 22050) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\x01\x00" * int(seconds * rate))
    return buffer.getvalue()


class FakeDaemon:
    """Serves canned replies on a real owner-only Unix socket."""

    def __init__(self, reply):
        self.dir = tempfile.mkdtemp(prefix="jct", dir="/tmp")
        self.path = Path(self.dir) / "t.sock"
        self.reply = reply
        self.requests: list[dict] = []
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(str(self.path))
        self.sock.listen(4)
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                data = b""
                while not data.endswith(b"\n"):
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                request = json.loads(data)
                self.requests.append(request)
                header, body = self.reply(request)
                header = {**header, "bytes": len(body)}
                conn.sendall(json.dumps(header).encode() + b"\n" + body)

    def close(self):
        self.sock.close()
        self.path.unlink(missing_ok=True)
        os.rmdir(self.dir)


class ClientTests(unittest.TestCase):
    def test_synthesize_round_trip_and_validation(self):
        wav = make_wav(2.0)
        daemon = FakeDaemon(lambda req: ({"ok": True}, wav))
        self.addCleanup(daemon.close)
        data = clone_tts_client.synthesize("Good evening, sir. All systems are online.",
                                           socket_path=daemon.path, expected_rate=22050)
        self.assertEqual(data, wav)
        self.assertEqual(daemon.requests[0]["op"], "synthesize")
        with self.assertRaisesRegex(clone_tts_client.CloneTTSError, "sample_rate_mismatch"):
            clone_tts_client.synthesize("Good evening, sir. All systems are online.",
                                        socket_path=daemon.path, expected_rate=24000)

    def test_implausible_durations_are_rejected(self):
        for seconds, text in ((30.0, "Yes sir?"), (0.2, "Certainly, sir. The family room lights are now off.")):
            daemon = FakeDaemon(lambda req, s=seconds: ({"ok": True}, make_wav(s)))
            self.addCleanup(daemon.close)
            with self.subTest(seconds=seconds), \
                    self.assertRaisesRegex(clone_tts_client.CloneTTSError, "implausible_duration"):
                clone_tts_client.synthesize(text, socket_path=daemon.path)

    def test_rejection_and_missing_socket(self):
        daemon = FakeDaemon(lambda req: ({"ok": False, "error": "RuntimeError"}, b""))
        self.addCleanup(daemon.close)
        with self.assertRaisesRegex(clone_tts_client.CloneTTSError, "rejected:RuntimeError"):
            clone_tts_client.synthesize("Hello there, sir.", socket_path=daemon.path)
        with self.assertRaisesRegex(clone_tts_client.CloneTTSError, "socket_missing"):
            clone_tts_client.synthesize("Hello there, sir.", socket_path="/tmp/does-not-exist.sock")

    def test_text_limits(self):
        with self.assertRaisesRegex(clone_tts_client.CloneTTSError, "empty_text"):
            clone_tts_client.synthesize("   ", socket_path="/tmp/x.sock")
        with self.assertRaisesRegex(clone_tts_client.CloneTTSError, "too_long"):
            clone_tts_client.synthesize("a" * 1001, socket_path="/tmp/x.sock")


class ServerHelperTests(unittest.TestCase):
    def test_loudness_match_targets_rms_and_caps_peak(self):
        rate = 22050
        t = np.arange(rate * 2) / rate
        quiet = (0.05 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        out = clone_tts_server.loudness_match(quiet, target_rms_dbfs=-19.0, peak_dbfs=-1.0)
        rms_db = 20 * np.log10(np.sqrt(np.mean(out ** 2)))
        self.assertAlmostEqual(rms_db, -19.0, delta=0.5)
        spiky = quiet.copy()
        spiky[100] = 0.9
        capped = clone_tts_server.loudness_match(spiky, target_rms_dbfs=-10.0, peak_dbfs=-1.0)
        self.assertLessEqual(np.max(np.abs(capped)), 10 ** (-1 / 20) + 1e-6)

    def test_wav_bytes_format(self):
        data = clone_tts_server.wav_bytes(np.zeros(22050, dtype=np.float32) + 0.1, 22050)
        info = clone_tts_client.wav_params(data)
        self.assertEqual((info["channels"], info["width"], info["rate"]), (1, 2, 22050))
        self.assertAlmostEqual(info["seconds"], 1.0)


class PipelineCloneBackendTests(unittest.TestCase):
    def make_pipeline(self, socket_path, **overrides):
        config = voice_pipeline.VoicePipelineConfig(
            tts_backend=voice_pipeline.TTS_BACKEND_CLONE, tts_clone_socket=str(socket_path), **overrides)
        return voice_pipeline.VoicePipeline(config)

    def test_clone_segment_is_written_and_counted(self):
        wav = make_wav(2.0)
        daemon = FakeDaemon(lambda req: ({"ok": True}, wav))
        self.addCleanup(daemon.close)
        pipeline = self.make_pipeline(daemon.path)
        path = pipeline._synthesize_segment("Good evening, sir. All systems are online.")
        self.addCleanup(path.unlink, missing_ok=True)
        self.assertEqual(path.read_bytes(), wav)
        status = pipeline.tts_status()
        self.assertEqual((status["backend"], status["segments"], status["failures"]), ("qwen3-clone", 1, 0))
        self.assertTrue(pipeline.streams_tts_while_llm_generates)

    def test_implausible_output_is_retried_once(self):
        replies = iter([make_wav(30.0), make_wav(2.0)])
        daemon = FakeDaemon(lambda req: ({"ok": True}, next(replies)))
        self.addCleanup(daemon.close)
        pipeline = self.make_pipeline(daemon.path)
        path = pipeline._synthesize_segment("Good evening, sir. All systems are online.")
        self.addCleanup(path.unlink, missing_ok=True)
        self.assertEqual(len(daemon.requests), 2)
        status = pipeline.tts_status()
        self.assertEqual((status["segments"], status["retries"], status["failures"]), (1, 1, 0))

    def test_persistent_bad_output_fails_without_another_voice(self):
        daemon = FakeDaemon(lambda req: ({"ok": True}, make_wav(2.0, rate=24000)))
        self.addCleanup(daemon.close)
        pipeline = self.make_pipeline(daemon.path)
        with self.assertRaisesRegex(voice_pipeline.VoicePipelineError, "sample_rate_mismatch"):
            pipeline._synthesize_segment("Good evening, sir. All systems are online.")
        self.assertEqual(len(daemon.requests), 1, "format errors are not retried")
        self.assertEqual(pipeline.tts_status()["failures"], 1)

    def test_missing_daemon_fails_fast_without_retry(self):
        pipeline = self.make_pipeline("/tmp/jarvis-missing-clone.sock")
        with self.assertRaisesRegex(voice_pipeline.VoicePipelineError, "socket_missing"):
            pipeline._synthesize_segment("Yes sir?")
        self.assertEqual(pipeline.tts_status()["retries"], 0)

    def test_startup_probe_is_non_fatal(self):
        pipeline = self.make_pipeline("/tmp/jarvis-missing-clone.sock", tts_clone_startup_wait_seconds=0)
        with self.assertLogs(voice_pipeline.LOGGER, level="ERROR"):
            pipeline._check_clone_tts()

    def test_only_the_clone_backend_is_accepted(self):
        for backend in ("piper", "kokoro"):
            pipeline = voice_pipeline.VoicePipeline(voice_pipeline.VoicePipelineConfig(tts_backend=backend))
            with self.subTest(backend=backend), self.assertRaises(voice_pipeline.VoicePipelineError):
                pipeline._validate_tts_backend()


class PhraseBankSettingsTests(unittest.TestCase):
    def test_settings_bind_the_clone_voice_identity(self):
        settings = phrase_banks.voice_settings(voice_pipeline.VoicePipelineConfig())
        self.assertEqual(set(settings), set(phrase_banks.SETTINGS))
        self.assertEqual(settings["tts_backend"], voice_pipeline.TTS_BACKEND_CLONE)
        self.assertEqual(settings["tts_clone_model"], clone_tts_client.DEFAULT_MODEL)
        other = voice_pipeline.VoicePipelineConfig(tts_clone_voice="another-reference")
        self.assertNotEqual(phrase_banks.voice_settings(other), settings)


class SecurityWorkerTests(unittest.TestCase):
    def setUp(self):
        security = VOICE_DIR.parent / "security"
        if str(security) not in sys.path:
            sys.path.insert(0, str(security))
        import security_tts
        self.security_tts = security_tts

    def test_segments_respect_sentence_boundaries_and_limit(self):
        text = "Hello, sir. " * 80
        parts = self.security_tts.segments(text)
        self.assertTrue(all(len(part) <= self.security_tts.MAX_SEGMENT_CHARS for part in parts))
        self.assertEqual(" ".join(parts), " ".join(text.split()))
        long_word_run = "word " * 300
        self.assertEqual(" ".join(self.security_tts.segments(long_word_run)), " ".join(long_word_run.split()))

    def test_worker_joins_cloned_segments(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp) / "speech.txt", Path(tmp) / "voice.wav"
            source.write_text("Have a good day, sir. " * 30, encoding="utf-8")
            with mock.patch.object(clone_tts_client, "synthesize", return_value=make_wav(1.0)) as synth:
                self.security_tts.synthesize(source, output)
            self.assertGreater(synth.call_count, 1)
            info = clone_tts_client.wav_params(output.read_bytes())
            self.assertAlmostEqual(info["seconds"], float(synth.call_count), places=2)


if __name__ == "__main__":
    unittest.main()
