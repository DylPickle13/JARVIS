#!/usr/bin/env python3
"""Mac-hosted room-audio bridge for Operation JARVIS.

Shared device clients submit audio for ASR, Pi agent responses, and cloned JARVIS-voice TTS.
Active documented transports are Mac USB PowerConf and camera audio; Raspberry
Pi ALSA remains a legacy option. Pi RPC denotes agent software, not Pi hardware.
Historical channel defaults are retained to preserve conversation identity.
"""

from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import os
import re
import sys
import tempfile
import threading
import time
import uuid
import wave
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse


def _find_operation_root(start: Path) -> Path:
    for parent in (start, *start.parents):
        if parent.name == "operation-jarvis" and (parent / "pyproject.toml").exists():
            return parent
    raise RuntimeError(f"Unable to locate operation-jarvis root from {start}")


def _find_project_root(operation_root: Path) -> Path:
    for parent in operation_root.parents:
        if (parent / ".pi").is_dir() and (parent / "projects").is_dir():
            return parent
    raise RuntimeError(f"Unable to locate JARVIS project root from {operation_root}")


OPERATION_ROOT = _find_operation_root(Path(__file__).resolve())
PROJECT_ROOT = _find_project_root(OPERATION_ROOT)
VOICE_ROOT = OPERATION_ROOT / "voice"

if str(OPERATION_ROOT) not in sys.path:
    sys.path.append(str(OPERATION_ROOT))
if str(VOICE_ROOT) not in sys.path:
    sys.path.insert(0, str(VOICE_ROOT))

from room_audio_control import RoomAudioControl, automatic_voice
from room_audio_followup import WakeFollowups
from room_audio_logging import bounded_stderr, RoutineRequestLogGate

from jarvis_shared import env as config  # noqa: E402

config.load_project_env(PROJECT_ROOT / ".env")

from jarvis_shared import pi_rpc  # noqa: E402
import voice_pipeline  # noqa: E402
import voice_lines  # noqa: E402
from phrase_banks import room_banks_from_env  # noqa: E402
from asr_backends import AppleSpeechASRBackend, AppleSpeechASRSettings  # noqa: E402
from voice_commands import STOP_COMMAND, parse_voice_interrupt_command  # noqa: E402
from room_tts_prerender import RoomTTSPrerender  # noqa: E402

LOGGER = config.get_logger("operation_jarvis.room_audio")

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8791
ROUTINE_REQUEST_LOG_GATE = RoutineRequestLogGate(min(
    600.0, config.get_float_env("JARVIS_ROOM_AUDIO_ROUTINE_LOG_INTERVAL", 60.0, minimum=10.0)
))
ROUTINE_REQUESTS = {("GET", "/health"), ("GET", "/control/status"), ("POST", "/client-state")}
ACCESS_LOG_PATHS = {
    "/", "/health", "/control/status", "/turn-result", "/arrival-audio", "/greeting",
    "/client-state", "/control/stop", "/control/arrival", "/wake-followup", "/synthesize",
    "/turn", "/interrupt",
}
DEFAULT_MAX_REQUEST_BYTES = 25 * 1024 * 1024
WATCH_SPEECH_MAX_REQUEST_BYTES = 256 * 1024
WATCH_SPEECH_MAX_TEXT_BYTES = 32 * 1024
DEFAULT_CHANNEL_ID = config.get_str_env("JARVIS_ROOM_AUDIO_CHANNEL_ID", "room-audio")
DEFAULT_CHANNEL_NAME = config.get_str_env("JARVIS_ROOM_AUDIO_CHANNEL_NAME", "raspberry-pi-room-audio")
DEFAULT_TTS_LEADING_SILENCE_MS = config.get_int_env("JARVIS_ROOM_AUDIO_TTS_LEADING_SILENCE_MS", 450, minimum=0)
ASYNC_JOB_TTL_SECONDS = config.get_int_env("JARVIS_ROOM_AUDIO_ASYNC_JOB_TTL_SECONDS", 900, minimum=60)
ASYNC_POLL_AFTER_SECONDS = config.get_float_env("JARVIS_ROOM_AUDIO_ASYNC_POLL_AFTER_SECONDS", 0.25, minimum=0.05)
ROOM_AUDIO_PI_IDLE_NEW_SESSION_SECONDS = config.get_float_env(
    "JARVIS_ROOM_AUDIO_PI_IDLE_NEW_SESSION_SECONDS",
    config.get_float_env("JARVIS_VOICE_PI_IDLE_NEW_SESSION_SECONDS", 15 * 60.0, minimum=0.0),
    minimum=0.0,
)
PROCESSING_ACK_ENABLED = config.get_str_env(
    "JARVIS_ROOM_AUDIO_PROCESSING_ACK_ENABLED",
    config.get_str_env("JARVIS_VOICE_PROCESSING_ACK_ENABLED", "1"),
).lower() not in {"0", "false", "no", "off", ""}
PROCESSING_ACK_TEXT = config.get_str_env(
    "JARVIS_ROOM_AUDIO_PROCESSING_ACK_TEXT",
    config.get_str_env("JARVIS_VOICE_PROCESSING_ACK_TEXT", voice_lines.PROCESSING_ACK),
).strip()
ROOM_GREETING_ENABLED = config.get_str_env("JARVIS_ROOM_AUDIO_GREETING_ENABLED", "1").lower() not in {"0", "false", "no", "off", ""}
# This legacy switch now controls arrival notices only. Connection greetings
# are permanently silent, including saved text overrides in existing endpoints.

WAKE_WORDS = tuple(
    dict.fromkeys(
        word.strip()
        for word in re.split(r"[,;|]", config.get_str_env("JARVIS_ROOM_AUDIO_WAKE_WORD", config.get_str_env("JARVIS_VOICE_WAKE_WORD", "jarvis,arvis,charvis,travis,darvish,charmavis")))
        if word.strip()
    )
)
# Deliberately independent of permissive legacy wake aliases (e.g. "Travis").
VERIFIED_WAKE_PHRASE = "hey jarvis"
# Explicit, time-bounded opt-in: wake candidates may contain private speech.
WAKE_DIAGNOSTICS_UNTIL = config.get_int_env("JARVIS_ROOM_WAKE_DIAGNOSTICS_UNTIL", 0, minimum=0)
WAKE_ACK_TEXT = voice_lines.WAKE_ACK
WAKE_ACK_LEADING_SILENCE_MS = config.get_int_env("JARVIS_ROOM_AUDIO_WAKE_ACK_LEADING_SILENCE_MS", 450, minimum=0)
TURN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{7,127}$")


class RoomAudioTurnCancelled(RuntimeError):
    """Raised when a room-audio job is intentionally cancelled."""


def parse_interrupt_command(transcript: str, *, busy: bool) -> str:
    """Return the shared exact busy-only voice control command."""
    return parse_voice_interrupt_command(transcript, busy=busy)


def _load_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def select_room_greeting(*, arrival: bool = False) -> str:
    """Only an explicitly admitted arrival can speak; connection requests stay silent."""
    if arrival and ROOM_GREETING_ENABLED:
        return voice_lines.ARRIVAL_GREETING
    return ""


def load_room_append_system_prompt() -> str:
    parts = [
        _load_text(PROJECT_ROOT / ".pi" / "APPEND_SYSTEM.md"),
        _load_text(VOICE_ROOT / "APPEND_SYSTEM.md"),
        (
            "You are currently speaking through a room audio endpoint. "
            "The microphone and speaker are in the room, so answer naturally and briefly. "
            "Keep responses suitable for spoken room audio."
        ),
    ]
    return "\n\n".join(part for part in parts if part)


def normalize_wake_words(transcript: str) -> str:
    normalizer = getattr(voice_pipeline, "normalize_voice_transcript_wake_words", None)
    if callable(normalizer):
        return str(normalizer(transcript)).strip()
    return transcript.strip()


def has_verified_wake_phrase(transcript: str) -> bool:
    """Accept exact consecutive wake words anywhere, ignoring case/punctuation.

    Preceding speech is unrestricted, including quoted mentions. Acoustic wake
    detection remains independent; spelling aliases and substrings do not match.
    """
    words = re.findall(r"[^\W_]+", transcript.casefold(), flags=re.UNICODE)
    return any(first == "hey" and second == "jarvis"
               for first, second in zip(words, words[1:]))


def is_followup_cancellation(transcript: str) -> bool:
    """Exact whole-utterance cancellation only while taking the follow-up request."""
    words = re.findall(r"[^\W_]+", transcript.casefold(), flags=re.UNICODE)
    return words in (["never", "mind"], ["nevermind"])


def is_loopback_address(raw: str) -> bool:
    try:
        return ipaddress.ip_address(raw).is_loopback
    except ValueError:
        return False


def validate_watch_speech_text(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("text is required")
    text = value.strip()
    if not text:
        raise ValueError("text is empty")
    if len(text.encode("utf-8")) > WATCH_SPEECH_MAX_TEXT_BYTES:
        raise ValueError("text exceeds the Watch speech limit")
    return text


def combine_wavs(paths: list[Path], *, leading_silence_ms: int | None = None) -> bytes:
    if not paths:
        raise RuntimeError("No TTS audio paths were produced.")

    with wave.open(str(paths[0]), "rb") as first:
        channels = first.getnchannels()
        sample_width = first.getsampwidth()
        frame_rate = first.getframerate()
        comp_type = first.getcomptype()
        comp_name = first.getcompname()
        frame_blocks = [first.readframes(first.getnframes())]

    for path in paths[1:]:
        with wave.open(str(path), "rb") as handle:
            if (
                handle.getnchannels() != channels
                or handle.getsampwidth() != sample_width
                or handle.getframerate() != frame_rate
                or handle.getcomptype() != comp_type
            ):
                raise RuntimeError(f"Cannot concatenate WAVs with mismatched parameters: {path}")
            frame_blocks.append(handle.readframes(handle.getnframes()))

    effective_leading_silence_ms = DEFAULT_TTS_LEADING_SILENCE_MS if leading_silence_ms is None else max(0, leading_silence_ms)
    leading_silence_frames = int(frame_rate * effective_leading_silence_ms / 1000)
    leading_silence = b"\x00" * leading_silence_frames * channels * sample_width

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        combined_path = Path(tmp.name)
    try:
        with wave.open(str(combined_path), "wb") as out:
            out.setnchannels(channels)
            out.setsampwidth(sample_width)
            out.setframerate(frame_rate)
            out.setcomptype(comp_type, comp_name)
            if leading_silence:
                out.writeframes(leading_silence)
            for frame_block in frame_blocks:
                out.writeframes(frame_block)
        return combined_path.read_bytes()
    finally:
        combined_path.unlink(missing_ok=True)


class RoomAudioBridge:
    def __init__(self) -> None:
        model = config.get_str_env(
            "JARVIS_ROOM_AUDIO_PI_MODEL",
            config.get_str_env("JARVIS_PI_MODEL", ""),
        )
        thinking = config.get_str_env("JARVIS_ROOM_AUDIO_PI_THINKING", pi_rpc.JARVIS_PI_THINKING)
        self.conversation_session_id = 10 if os.environ.get("JARVIS_ROOM_AUDIO_SHARED_SESSION") == "10" else None
        if self.conversation_session_id == 10:
            from shared_room_session import SharedRoomSession
            self._session = SharedRoomSession(PROJECT_ROOT)
        else:
            self._session = pi_rpc.PiRpcSession(
                model=model,
                thinking=thinking,
                append_system_prompt=load_room_append_system_prompt(),
                context_id=DEFAULT_CHANNEL_ID,
                context_name=DEFAULT_CHANNEL_NAME,
            )
        # The server returns a single final WAV to the Pi client, so do not stream
        # TTS chunks here. Room-specific ASR routing selects Apple Speech for
        # turns and Apple Dictation for interruption without changing other
        # consumers of the neutral voice pipeline.
        pipeline_config = voice_pipeline.VoicePipelineConfig(stream_tts=False)
        pipeline_config = replace(
            pipeline_config,
            processing_ack_enabled=PROCESSING_ACK_ENABLED,
            processing_ack_text=PROCESSING_ACK_TEXT,
            asr_backend=config.get_str_env("JARVIS_ROOM_AUDIO_ASR_BACKEND", pipeline_config.asr_backend),
            asr_fallback_backend=config.get_str_env(
                "JARVIS_ROOM_AUDIO_ASR_FALLBACK_BACKEND",
                config.get_str_env("JARVIS_ROOM_AUDIO_ASR_FALLBACK", pipeline_config.asr_fallback_backend),
            ),
            interrupt_asr_backend=config.get_str_env(
                "JARVIS_ROOM_AUDIO_INTERRUPT_ASR_BACKEND",
                pipeline_config.interrupt_asr_backend,
            ),
            interrupt_asr_fallback_backend=config.get_str_env(
                "JARVIS_ROOM_AUDIO_INTERRUPT_ASR_FALLBACK_BACKEND",
                pipeline_config.interrupt_asr_fallback_backend,
            ),
        )
        self._phrase_banks = room_banks_from_env(pipeline_config,
            wake_padding=WAKE_ACK_LEADING_SILENCE_MS, padding=DEFAULT_TTS_LEADING_SILENCE_MS)
        self._pipeline = voice_pipeline.VoicePipeline(pipeline_config, response_callback=self._run_pi_response)
        if self._phrase_banks is not None:
            self._pipeline.processing_ack_provider = self._processing_ack_path
        self._tts_prerender_enabled = self.conversation_session_id == 10 and config.get_str_env(
            'JARVIS_ROOM_AUDIO_TTS_PRERENDER', '1'
        ).lower() not in {'0', 'false', 'no', 'off', ''}
        # Independent, local-only verification with no wake-word hints or fallback.
        # Keep ordinary command ASR and busy-only stop ASR unchanged.
        self._wake_verifier = AppleSpeechASRBackend(AppleSpeechASRSettings(
            helper_path=Path(pipeline_config.apple_asr_helper_path),
            locale=pipeline_config.apple_asr_locale,
            engine="dictation",
            timeout_seconds=pipeline_config.apple_asr_timeout_seconds,
            contextual_strings=(),
        ))
        self._lock = threading.Lock()
        self._active_pi_turn_lock = threading.Lock()
        self._active_pi_turn_id = ""
        self._jobs_lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self.control = RoomAudioControl()
        self._ack_lock = threading.Lock()
        self._ack_audio_b64: str | None = None
        self._wake_ack_audio_b64: str | None = None
        self._failure_notice_audio_b64: dict[str, str] = {}
        self._followups = WakeFollowups()
        self._model = model
        self._thinking = thinking

    @property
    def model(self) -> str:
        return self._model

    @property
    def thinking(self) -> str:
        return self._thinking

    @property
    def asr_status(self) -> dict[str, Any]:
        return self._pipeline.asr_status()

    def tts_status(self) -> dict[str, Any]:
        status = getattr(self._pipeline, 'tts_status', None)
        return status() if callable(status) else {}

    def warm_up(self) -> None:
        self._wake_verifier.warm_up()
        self._pipeline.warm_up()

    def close(self) -> None:
        self._session.stop()

    def _start_new_session_if_idle(self) -> None:
        if ROOM_AUDIO_PI_IDLE_NEW_SESSION_SECONDS <= 0:
            return
        idle_for = self._session.seconds_since_last_activity()
        idle_detail = f"{idle_for:.0f}s" if idle_for is not None else "unknown"
        try:
            started = self._session.start_new_session_if_idle(ROOM_AUDIO_PI_IDLE_NEW_SESSION_SECONDS)
        except Exception:
            LOGGER.warning(
                "Failed to start fresh room-audio Pi session after %s idle; restarting Pi RPC process",
                idle_detail,
                exc_info=True,
            )
            self._session.stop()
            return
        if started:
            LOGGER.info("Started fresh room-audio Pi session after %s idle", idle_detail)

    def _run_pi_response(self, transcript: str, on_delta: Any, turn_context: object | None) -> str:
        prompt = normalize_wake_words(transcript).strip()
        text_parts: list[str] = []
        context = turn_context if isinstance(turn_context, dict) else {}
        turn_id = str(context.get("turnId") or "")
        cancel_event = context.get("cancelEvent")

        def raise_if_cancelled() -> None:
            if isinstance(cancel_event, threading.Event) and cancel_event.is_set():
                raise RoomAudioTurnCancelled(f"Room audio turn {turn_id or '<unknown>'} was cancelled.")

        def handle_event(event: dict[str, Any]) -> None:
            if event.get("type") != "message_update":
                return
            message_event = event.get("assistantMessageEvent")
            if not isinstance(message_event, dict):
                return
            if message_event.get("type") != "text_delta":
                return
            delta = str(message_event.get("delta") or "")
            if not delta:
                return
            text_parts.append(delta)
            if on_delta is not None:
                on_delta(delta)

        # Keep one persistent Pi session for room audio, but serialize turns so a
        # second HTTP request cannot steer or corrupt the current spoken reply.
        with self._lock:
            raise_if_cancelled()
            self._start_new_session_if_idle()
            with self._active_pi_turn_lock:
                self._active_pi_turn_id = turn_id
            try:
                raise_if_cancelled()
                prerender = context.get('ttsPrerender')
                options = {'on_candidate': prerender.on_candidate} if prerender is not None else {}
                self._session.run_prompt(prompt, on_event=handle_event,
                    timeout_seconds=pi_rpc.PI_CODING_AGENT_RPC_TIMEOUT_SECONDS, **options)
                raise_if_cancelled()
            finally:
                with self._active_pi_turn_lock:
                    if self._active_pi_turn_id == turn_id:
                        self._active_pi_turn_id = ""
        return "".join(text_parts).strip()

    def _synthesize_processing_ack(self) -> str:
        if not PROCESSING_ACK_ENABLED or not PROCESSING_ACK_TEXT:
            return ""
        with self._ack_lock:
            if self._ack_audio_b64 is not None:
                return self._ack_audio_b64
            ack_path: Path | None = None
            try:
                ack_path = self._pipeline.synthesize_notice(PROCESSING_ACK_TEXT)
                self._ack_audio_b64 = base64.b64encode(combine_wavs([ack_path])).decode("ascii")
                return self._ack_audio_b64
            finally:
                if ack_path is not None:
                    ack_path.unlink(missing_ok=True)

    def _synthesize_wake_ack(self) -> str:
        with self._ack_lock:
            if self._wake_ack_audio_b64 is None:
                path = self._pipeline.synthesize_notice(WAKE_ACK_TEXT)
                try:
                    # Even USB playback can clip the first syllable while the speaker wakes.
                    self._wake_ack_audio_b64 = base64.b64encode(
                        combine_wavs([path], leading_silence_ms=WAKE_ACK_LEADING_SILENCE_MS)
                    ).decode("ascii")
                finally:
                    path.unlink(missing_ok=True)
            return self._wake_ack_audio_b64

    def _announcement(self, event: str, key: str) -> tuple[str, str]:
        if event == 'processing' and (not PROCESSING_ACK_ENABLED or not PROCESSING_ACK_TEXT.strip()):
            return '', ''
        banks = getattr(self, '_phrase_banks', None)
        if banks is not None and (event != 'processing' or PROCESSING_ACK_TEXT == voice_lines.PROCESSING_ACK):
            clip = banks.choose(event, key)
            return (clip.text, banks.audio[clip.id]) if clip is not None else ('', '')
        if event == 'wake':
            return WAKE_ACK_TEXT, self._synthesize_wake_ack()
        return PROCESSING_ACK_TEXT, self._synthesize_processing_ack()

    def _processing_ack_path(self, key: str) -> Path | None:
        if not PROCESSING_ACK_ENABLED or not PROCESSING_ACK_TEXT.strip():
            return None
        banks = getattr(self, '_phrase_banks', None)
        if banks is not None and PROCESSING_ACK_TEXT == voice_lines.PROCESSING_ACK:
            clip = banks.choose('processing', key)
            return clip.temporary() if clip is not None else None
        return self._pipeline.synthesize_notice(PROCESSING_ACK_TEXT)

    def phrase_bank_status(self) -> dict[str, Any]:
        banks = getattr(self, '_phrase_banks', None)
        result = banks.status() if banks is not None else {'enabled': False}
        result['processingOverride'] = PROCESSING_ACK_TEXT != voice_lines.PROCESSING_ACK
        return result

    def warm_processing_ack(self) -> None:
        # Bundle construction already validated/preloaded all bank recordings.
        # Warm-up must never reserve an entry or advance a shuffled bag.
        if getattr(self, '_phrase_banks', None) is None:
            self._synthesize_wake_ack()
        if (PROCESSING_ACK_ENABLED and PROCESSING_ACK_TEXT
                and (getattr(self, '_phrase_banks', None) is None
                     or PROCESSING_ACK_TEXT != voice_lines.PROCESSING_ACK)):
            self._synthesize_processing_ack()

    def _failure_notice_b64(self, text: str) -> str:
        cached = getattr(self, '_failure_notice_audio_b64', {}).get(text)
        if cached:
            return cached
        notice_path = self._pipeline.synthesize_notice(text)
        try:
            return base64.b64encode(combine_wavs([notice_path])).decode("ascii")
        finally:
            notice_path.unlink(missing_ok=True)

    def warm_failure_notices(self) -> None:
        """Pre-render fixed failure notices once the voice daemon is up, so they
        remain speakable if synthesis later fails. There is no second voice."""
        self._pipeline._check_clone_tts()
        for text in (voice_lines.REQUEST_FAILURE, voice_lines.RENDER_FAILURE):
            if text not in self._failure_notice_audio_b64:
                self._failure_notice_audio_b64[text] = self._failure_notice_b64(text)

    def synthesize_greeting(self, *, arrival: bool = False, request_key: str = '') -> dict[str, Any]:
        greeting_text = select_room_greeting(arrival=arrival)
        if not greeting_text:
            return {
                "ok": True,
                "greetingEnabled": False,
                "greetingText": "",
                "audioWavBase64": "",
                "audioContentType": "",
            }

        banks = getattr(self, '_phrase_banks', None)
        if banks is not None:
            if not request_key:
                raise ValueError('arrival request ID required')
            clip = banks.choose('arrival', request_key)
            return {'ok': True, 'greetingEnabled': clip is not None,
                    'greetingText': clip.text if clip is not None else '',
                    'audioWavBase64': banks.audio[clip.id] if clip is not None else '',
                    'audioContentType': 'audio/wav' if clip is not None else '',
                    'model': self.model, 'thinking': self.thinking}
        greeting_path: Path | None = None
        try:
            greeting_path = self._pipeline.synthesize_notice(greeting_text)
            audio_bytes = combine_wavs([greeting_path])
            return {
                "ok": True,
                "greetingEnabled": True,
                "greetingText": greeting_text,
                "audioWavBase64": base64.b64encode(audio_bytes).decode("ascii"),
                "audioContentType": "audio/wav",
                "model": self.model,
                "thinking": self.thinking,
            }
        finally:
            if greeting_path is not None:
                greeting_path.unlink(missing_ok=True)

    def synthesize_watch_speech(self, text: str) -> bytes:
        audio_paths: list[Path] = []
        try:
            audio_paths = self._pipeline.synthesize_text(validate_watch_speech_text(text))
            # Bluetooth wake-up padding belongs only to the room speaker. The
            # Watch has already activated its local audio route before playback.
            return combine_wavs(audio_paths, leading_silence_ms=0)
        finally:
            for path in audio_paths:
                try:
                    path.unlink(missing_ok=True)
                except Exception:
                    LOGGER.debug("Failed to remove temporary Watch speech file %s", path, exc_info=True)

    def _synthesize_accepted_turn(
        self,
        wav_path: Path,
        *,
        transcript: str,
        input_seconds: float,
        asr_seconds: float,
        started_at: float,
        include_ack: bool,
        turn_id: str = "",
        cancel_event: threading.Event | None = None,
        on_reply_ready: Callable[[], None] | None = None,
    ) -> dict[str, Any]:
        ack_path: Path | None = None
        audio_paths: list[Path] = []
        prerender: RoomTTSPrerender | None = None

        def raise_if_cancelled() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise RoomAudioTurnCancelled(f"Room audio turn {turn_id or '<unknown>'} was cancelled.")

        try:
            raise_if_cancelled()
            if include_ack and PROCESSING_ACK_ENABLED and PROCESSING_ACK_TEXT:
                try:
                    ack_path = self._processing_ack_path('turn:' + (turn_id or uuid.uuid4().hex))
                except Exception:
                    LOGGER.warning("Failed to synthesize room-audio processing acknowledgement", exc_info=True)

            if getattr(self, '_tts_prerender_enabled', False):
                prerender = RoomTTSPrerender(self._pipeline, cancel_event=cancel_event,
                    check_cancelled=raise_if_cancelled)
            context = {"turnId": turn_id, "cancelEvent": cancel_event}
            synthesis_options = {}
            if prerender is not None:
                context['ttsPrerender'] = prerender
                synthesis_options['final_synthesis'] = prerender.commit
            result = self._pipeline.synthesize_turn(
                wav_path,
                None,
                context,
                transcript=transcript,
                input_seconds=input_seconds,
                asr_seconds=asr_seconds,
                started_at=started_at,
                on_reply_ready=on_reply_ready,
                **synthesis_options,
            )
            # Take ownership before the cancellation check so every committed
            # WAV is removed even when stop races final-answer confirmation.
            audio_paths = ([ack_path] if ack_path is not None else []) + list(result.audio_paths)
            raise_if_cancelled()
            audio_bytes = combine_wavs(audio_paths)
            raise_if_cancelled()
            return {
                "ok": True,
                "accepted": True,
                "pending": False,
                "transcript": transcript,
                "normalizedTranscript": normalize_wake_words(transcript),
                "replyText": result.reply_text,
                "audioWavBase64": base64.b64encode(audio_bytes).decode("ascii"),
                "audioContentType": "audio/wav",
                "inputSeconds": result.input_seconds,
                "asrSeconds": result.asr_seconds,
                "llmSeconds": result.llm_seconds,
                "ttsSeconds": result.tts_seconds,
                "ttsPrerender": prerender.stats() if prerender is not None else None,
                "totalSeconds": result.total_seconds,
                "model": self.model,
                "thinking": self.thinking,
            }
        finally:
            if prerender is not None:
                prerender.close()
            paths_to_remove = list(audio_paths)
            if ack_path is not None and ack_path not in paths_to_remove:
                paths_to_remove.append(ack_path)
            for path in paths_to_remove:
                try:
                    path.unlink(missing_ok=True)
                except Exception:
                    LOGGER.debug("Failed to remove temporary room TTS file %s", path, exc_info=True)

    def _prune_jobs_locked(self) -> None:
        cutoff = time.monotonic() - ASYNC_JOB_TTL_SECONDS
        for turn_id, job in list(self._jobs.items()):
            # Keep active turns, and allow the full polling TTL after completion.
            # Older/cancelled entries retain a safe timestamp fallback.
            if job.get("pending", False):
                continue
            finished = job.get("completedMonotonic",
                               job.get("cancelledMonotonic", job.get("createdMonotonic", 0.0)))
            if float(finished) < cutoff:
                self._jobs.pop(turn_id, None)

    def prune_completed_jobs(self) -> None:
        """Release expired response/audio payloads without touching active turns."""
        with self._jobs_lock:
            self._prune_jobs_locked()

    @staticmethod
    def _cancelled_turn_response(
        turn_id: str,
        transcript: str,
        *,
        input_seconds: float = 0.0,
        asr_seconds: float = 0.0,
        started_at: float | None = None,
    ) -> dict[str, Any]:
        return {
            "ok": True,
            "accepted": True,
            "pending": False,
            "status": "cancelled",
            "turnId": turn_id,
            "transcript": transcript,
            "normalizedTranscript": normalize_wake_words(transcript),
            "replyText": "",
            "audioWavBase64": "",
            "audioContentType": "",
            "inputSeconds": input_seconds,
            "asrSeconds": asr_seconds,
            "totalSeconds": time.monotonic() - started_at if started_at is not None else 0.0,
        }

    def _finish_async_turn(
        self,
        turn_id: str,
        wav_path: Path,
        transcript: str,
        input_seconds: float,
        asr_seconds: float,
        started_at: float,
        cancel_event: threading.Event,
    ) -> None:
        reply_ready = False

        def mark_reply_ready() -> None:
            nonlocal reply_ready
            reply_ready = True

        try:
            response = self._synthesize_accepted_turn(
                wav_path,
                transcript=transcript,
                input_seconds=input_seconds,
                asr_seconds=asr_seconds,
                started_at=started_at,
                include_ack=False,
                turn_id=turn_id,
                cancel_event=cancel_event,
                on_reply_ready=mark_reply_ready,
            )
            response.update({"turnId": turn_id, "status": "done"})
        except (RoomAudioTurnCancelled, pi_rpc.PiRpcCancelledError):
            LOGGER.info("Room audio turn cancelled: %s", turn_id)
            response = self._cancelled_turn_response(
                turn_id,
                transcript,
                input_seconds=input_seconds,
                asr_seconds=asr_seconds,
                started_at=started_at,
            )
        except Exception as exc:
            if cancel_event.is_set():
                LOGGER.info("Room audio turn ended after cancellation: %s", turn_id)
                response = self._cancelled_turn_response(
                    turn_id,
                    transcript,
                    input_seconds=input_seconds,
                    asr_seconds=asr_seconds,
                    started_at=started_at,
                )
            else:
                LOGGER.exception("Room audio async turn failed: %s", turn_id)
                error_audio_b64 = ""
                try:
                    error_audio_b64 = self._failure_notice_b64(
                        voice_lines.RENDER_FAILURE if reply_ready else voice_lines.REQUEST_FAILURE
                    )
                except Exception:
                    LOGGER.warning("Failed to synthesize room-audio error notice", exc_info=True)
                response = {
                    "ok": False,
                    "accepted": True,
                    "pending": False,
                    "status": "error",
                    "turnId": turn_id,
                    "transcript": transcript,
                    "normalizedTranscript": normalize_wake_words(transcript),
                    "error": str(exc),
                    "audioWavBase64": error_audio_b64,
                    "audioContentType": "audio/wav" if error_audio_b64 else "",
                    "inputSeconds": input_seconds,
                    "asrSeconds": asr_seconds,
                    "totalSeconds": time.monotonic() - started_at,
                }
        finally:
            wav_path.unlink(missing_ok=True)

        if cancel_event.is_set() and response.get("status") != "cancelled":
            response = self._cancelled_turn_response(
                turn_id,
                transcript,
                input_seconds=input_seconds,
                asr_seconds=asr_seconds,
                started_at=started_at,
            )

        with self._jobs_lock:
            self._prune_jobs_locked()
            job = self._jobs.get(turn_id)
            if job is not None:
                job.update(
                    {
                        "status": response.get("status", "done"),
                        "pending": False,
                        "response": response,
                        "completedMonotonic": time.monotonic(),
                    }
                )

    def get_turn_result(self, turn_id: str) -> dict[str, Any] | None:
        with self._jobs_lock:
            self._prune_jobs_locked()
            job = self._jobs.get(turn_id)
            if job is None:
                return None
            if job.get("pending"):
                return {
                    "ok": True,
                    "accepted": True,
                    "pending": True,
                    "status": job.get("status", "running"),
                    "turnId": turn_id,
                    "transcript": job.get("transcript", ""),
                    "normalizedTranscript": job.get("normalizedTranscript", ""),
                    "elapsedSeconds": time.monotonic() - float(job.get("startedMonotonic", time.monotonic())),
                    "pollAfterSeconds": ASYNC_POLL_AFTER_SECONDS,
                }
            response = job.get("response")
            return dict(response) if isinstance(response, dict) else None

    def cancel_turn(self, turn_id: str) -> dict[str, Any] | None:
        followups = getattr(self, "_followups", None)
        if followups is not None:
            followups.revoke_turn(turn_id)
        with self._jobs_lock:
            self._prune_jobs_locked()
            job = self._jobs.get(turn_id)
            if job is None:
                return None
            cancel_event = job.get("cancelEvent")
            if not isinstance(cancel_event, threading.Event):
                return None
            cancel_event.set()
            transcript = str(job.get("transcript") or "")
            response = self._cancelled_turn_response(turn_id, transcript)
            job.update(
                {
                    "status": "cancelled",
                    "pending": False,
                    "response": response,
                    "cancelledMonotonic": time.monotonic(),
                }
            )

        with self._active_pi_turn_lock:
            active_pi_turn = self._active_pi_turn_id == turn_id
        abort_sent = False
        if active_pi_turn:
            abort_sent = bool(self._session.abort_active())

            # Cover the narrow race where cancellation lands after the callback
            # claims the turn but immediately before run_prompt marks it active.
            def retry_abort() -> None:
                time.sleep(0.1)
                with self._active_pi_turn_lock:
                    still_active = self._active_pi_turn_id == turn_id
                if still_active and cancel_event.is_set():
                    self._session.abort_active()

            threading.Thread(target=retry_abort, name=f"room-audio-abort-{turn_id[:8]}", daemon=True).start()

        return {
            "turnFound": True,
            "status": "cancelled",
            "generationWasActive": active_pi_turn,
            "abortSent": abort_sent,
        }

    def handle_interrupt_wav(self, turn_id: str, wav_path: Path, *, client_busy: bool) -> dict[str, Any]:
        with self._jobs_lock:
            self._prune_jobs_locked()
            turn_found = turn_id in self._jobs
        followups = getattr(self, "_followups", None)
        turn_found = turn_found or bool(followups is not None and followups.has_turn(turn_id))
        if not turn_found:
            return {
                "ok": False,
                "recognized": False,
                "command": "",
                "turnId": turn_id,
                "turnFound": False,
                "error": "turn not found",
            }
        if not client_busy:
            return {
                "ok": True,
                "recognized": False,
                "command": "",
                "turnId": turn_id,
                "turnFound": True,
                "status": "ignored",
                "reason": "voice adapter is not busy",
            }

        transcript, input_seconds, asr_seconds = self._pipeline.transcribe_audio(wav_path, purpose="interrupt")
        command = parse_interrupt_command(transcript, busy=client_busy)
        cancellation = self.cancel_turn(turn_id) if command == STOP_COMMAND else None
        return {
            "ok": True,
            "recognized": command == STOP_COMMAND,
            "command": command,
            "turnId": turn_id,
            "turnFound": True,
            "transcript": transcript,
            "inputSeconds": input_seconds,
            "asrSeconds": asr_seconds,
            "generationWasActive": bool(cancellation and cancellation.get("generationWasActive")),
            "abortSent": bool(cancellation and cancellation.get("abortSent")),
            "status": "cancelled" if command == STOP_COMMAND else "ignored",
        }

    @staticmethod
    def _wake_rejection(reason: str, started: float) -> dict[str, Any]:
        return {"ok": True, "accepted": False, "pending": False, "status": "rejected",
                "reason": reason, "ackText": "", "audioWavBase64": "", "audioContentType": "",
                "totalSeconds": time.monotonic() - started}

    def _authorize_room_turn(
        self, wav_path: Path, *, started: float, client_key: str,
        wake_ticket: str, requested_turn_id: str, followup_supported: bool,
    ) -> dict[str, Any] | None:
        # Only a claimed, single-use server ticket authorizes command execution.
        if wake_ticket:
            if not self._followups.consume(wake_ticket, client_key):
                return self._wake_rejection("invalid_wake_authorization", started)
            return None
        verification_started = time.monotonic()
        try:
            transcript = self._wake_verifier.transcribe(wav_path)
            verified = has_verified_wake_phrase(transcript)
            if time.time() < WAKE_DIAGNOSTICS_UNTIL:
                LOGGER.info("Room wake diagnostic: turn=%s transcript=%r accepted=%s",
                            requested_turn_id, transcript[:240], verified)
            reason = "wake_phrase_not_verified"
        except Exception:
            verified = False
            reason = "wake_verification_unavailable"
        LOGGER.info("Room wake verification: accepted=%s reason=%s seconds=%.3f",
                    verified, "verified" if verified else reason,
                    time.monotonic() - verification_started)
        if not verified:
            return self._wake_rejection(reason, started)
        if not followup_supported or not client_key or not requested_turn_id:
            return self._wake_rejection("two_part_client_required", started)
        # No command ASR, processing ack, job, or LLM for the initial wake clip,
        # even when it contains extra words. The user speaks the request next.
        control = getattr(self, 'control', None)
        if ((control is not None and control.is_cancelled(requested_turn_id))
                or self._followups.has_turn(requested_turn_id)):
            return self._wake_rejection('wake_cancelled_or_duplicate', started)
        ack_text, audio = self._announcement('wake', requested_turn_id)
        if not audio:
            return self._wake_rejection('wake_ack_unavailable_or_duplicate', started)
        ticket = self._followups.issue(client_key, requested_turn_id)
        control = getattr(self, "control", None)
        if control is not None and control.is_cancelled(requested_turn_id):
            self._followups.revoke_turn(requested_turn_id)
            return self._wake_rejection("wake_cancelled", started)
        return {"ok": True, "accepted": True, "pending": False, "status": "awaiting_command",
                "turnId": requested_turn_id, "wakeTicket": ticket,
                "listenSeconds": self._followups.start_seconds,
                "ackText": ack_text, "audioWavBase64": audio, "audioContentType": "audio/wav",
                "totalSeconds": time.monotonic() - started}

    def handle_wav_async_ack(
        self,
        wav_path: Path,
        *,
        require_wake_word: bool = True,
        requested_turn_id: str = "",
        client_key: str = "",
        wake_ticket: str = "",
        followup_supported: bool = False,
    ) -> dict[str, Any]:
        started = time.monotonic()
        rejection = self._authorize_room_turn(wav_path, started=started, client_key=client_key,
            wake_ticket=wake_ticket, requested_turn_id=requested_turn_id, followup_supported=followup_supported)
        if rejection is not None:
            return rejection
        transcript, input_seconds, asr_seconds = self._pipeline.transcribe_audio(wav_path)
        # No acknowledgement or generation for an exact "never mind" request.
        if is_followup_cancellation(transcript):
            return {"ok": True, "accepted": False, "pending": False, "status": "cancelled",
                    "audioWavBase64": "", "ackText": ""}

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as job_tmp:
            job_tmp.write(wav_path.read_bytes())
            job_wav_path = Path(job_tmp.name)

        turn_id = requested_turn_id or uuid.uuid4().hex
        cancel_event = threading.Event()
        with self._jobs_lock:
            self._prune_jobs_locked()
            if turn_id in self._jobs:
                job_wav_path.unlink(missing_ok=True)
                raise ValueError(f"turn already exists: {turn_id}")
            self._jobs[turn_id] = {
                "status": "running",
                "pending": True,
                "transcript": transcript,
                "normalizedTranscript": normalize_wake_words(transcript),
                "createdMonotonic": time.monotonic(),
                "startedMonotonic": started,
                "cancelEvent": cancel_event,
            }

        # Cancellation may arrive while upload/ASR/ack synthesis is in flight.
        control = getattr(self, "control", None)
        if control is not None and control.is_cancelled(turn_id):
            cancel_event.set()
        ack_text, ack_audio_b64 = '', ''
        if not cancel_event.is_set():
            try:
                ack_text, ack_audio_b64 = self._announcement('processing', 'turn:' + turn_id)
            except Exception:
                LOGGER.warning('Failed to prepare room acknowledgement', exc_info=True)
        if cancel_event.is_set() or (control is not None and control.is_cancelled(turn_id)):
            cancel_event.set()
            ack_text, ack_audio_b64 = '', ''
        threading.Thread(
            target=self._finish_async_turn,
            args=(turn_id, job_wav_path, transcript, input_seconds, asr_seconds, started, cancel_event),
            name=f"room-audio-turn-{turn_id[:8]}",
            daemon=True,
        ).start()

        return {
            "ok": True,
            "accepted": True,
            "pending": True,
            "status": "running",
            "turnId": turn_id,
            "transcript": transcript,
            "normalizedTranscript": normalize_wake_words(transcript),
            "ackText": ack_text if ack_audio_b64 else "",
            "audioWavBase64": ack_audio_b64,
            "audioContentType": "audio/wav" if ack_audio_b64 else "",
            "inputSeconds": input_seconds,
            "asrSeconds": asr_seconds,
            "totalSeconds": time.monotonic() - started,
            "pollAfterSeconds": ASYNC_POLL_AFTER_SECONDS,
            "model": self.model,
            "thinking": self.thinking,
        }

    def handle_wav(self, wav_path: Path, *, require_wake_word: bool = True,
                   client_key: str = "", wake_ticket: str = "", requested_turn_id: str = "",
                   followup_supported: bool = False) -> dict[str, Any]:
        started = time.monotonic()
        rejection = self._authorize_room_turn(wav_path, started=started, client_key=client_key,
            wake_ticket=wake_ticket, requested_turn_id=requested_turn_id, followup_supported=followup_supported)
        if rejection is not None:
            return rejection
        transcript, input_seconds, asr_seconds = self._pipeline.transcribe_audio(wav_path)
        # No acknowledgement or generation for an exact "never mind" request.
        if is_followup_cancellation(transcript):
            return {"ok": True, "accepted": False, "pending": False, "status": "cancelled",
                    "audioWavBase64": "", "ackText": ""}

        return self._synthesize_accepted_turn(
            wav_path,
            transcript=transcript,
            input_seconds=input_seconds,
            asr_seconds=asr_seconds,
            started_at=started,
            include_ack=PROCESSING_ACK_ENABLED,
            turn_id=requested_turn_id,
        )


class RoomAudioHTTPServer(ThreadingHTTPServer):
    bridge: RoomAudioBridge
    token: str
    max_request_bytes: int

    def service_actions(self) -> None:
        # serve_forever runs this even with no HTTP requests (default 0.5 s).
        # Reuse its housekeeping lane rather than adding a timer/worker thread.
        super().service_actions()
        prune = getattr(getattr(self, "bridge", None), "prune_completed_jobs", None)
        if prune is not None:
            prune()


class RoomAudioHandler(BaseHTTPRequestHandler):
    server: RoomAudioHTTPServer

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003 - stdlib signature
        LOGGER.info("%s - %s", self.address_string(), fmt % args)

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        # Keep query values, arbitrary paths and request bodies out of access logs.
        try:
            path = urlparse(getattr(self, "path", "/other")).path.rstrip("/") or "/"
        except ValueError:
            path = "/other"
        command = getattr(self, "command", None)
        method = command if command in {"GET", "POST", "HEAD", "OPTIONS", "PUT", "PATCH", "DELETE", "CONNECT", "TRACE"} else "OTHER"
        try:
            status = int(code)
        except (TypeError, ValueError):
            status = 0
        suppressed = 0
        if 200 <= status < 300 and (method, path) in ROUTINE_REQUESTS:
            should_log, suppressed = ROUTINE_REQUEST_LOG_GATE.record(self.address_string(), f"{method} {path}")
            if not should_log:
                return
        route = path if path in ACCESS_LOG_PATHS else "/other"
        LOGGER.info("HTTP %s %s status=%s%s", method, route, status or "unknown",
                    f" suppressed={suppressed}" if suppressed else "")

    def _send_json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        self.send_response(status.value)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_audio(self, body: bytes) -> None:
        try:
            self.send_response(HTTPStatus.OK.value)
            self.send_header("content-type", "audio/wav")
            self.send_header("content-length", str(len(body)))
            self.send_header("cache-control", "no-store")
            self.send_header("x-content-type-options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _authorized(self) -> bool:
        token = self.server.token
        if not token:
            return True
        return self.headers.get("x-jarvis-room-token", "") == token

    def do_GET(self) -> None:  # noqa: N802 - stdlib method name
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        if path == "/control/status":
            if not is_loopback_address(self.client_address[0]):
                self._send_json({"ok": False, "error": "forbidden"}, HTTPStatus.FORBIDDEN)
                return
            self._send_json(self.server.bridge.control.status())
            return
        if path == "/turn-result":
            if not self._authorized():
                self._send_json({"ok": False, "error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return
            turn_id = (parse_qs(parsed.query).get("id") or [""])[0].strip()
            if not turn_id:
                self._send_json({"ok": False, "error": "id is required"}, HTTPStatus.BAD_REQUEST)
                return
            response = self.server.bridge.get_turn_result(turn_id)
            if response is None:
                self._send_json({"ok": False, "error": "turn not found", "turnId": turn_id}, HTTPStatus.NOT_FOUND)
                return
            self._send_json(response)
            return
        if path == '/arrival-audio':
            if not (is_loopback_address(self.client_address[0]) and self.server.token and self._authorized()):
                self._send_json({'ok': False}, HTTPStatus.FORBIDDEN)
                return
            try:
                request_key = self.headers.get('x-jarvis-arrival-id', '')
                if request_key and not TURN_ID_PATTERN.fullmatch(request_key):
                    raise ValueError('invalid arrival request ID')
                gate = automatic_voice.current()
                revision = self.headers.get('x-jarvis-voice-policy', '')
                if not revision and gate is not None and gate.revision == 'legacy':
                    revision = 'legacy'
                if not automatic_voice.admitted('computer-arrival', revision):
                    self._send_json({'ok': False}, HTTPStatus.CONFLICT)
                    return
                options = {'request_key': request_key} if request_key else {}
                response = self.server.bridge.synthesize_greeting(arrival=True, **options)
                if not automatic_voice.admitted('computer-arrival', revision):
                    self._send_json({'ok': False}, HTTPStatus.CONFLICT)
                    return
                self._send_json({**response, 'automaticVoiceRevision': revision})
            except Exception:
                self._send_json({'ok': False}, HTTPStatus.SERVICE_UNAVAILABLE)
            return
        if path == "/greeting":
            if not self._authorized():
                self._send_json({"ok": False, "error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return
            try:
                self._send_json(self.server.bridge.synthesize_greeting())
            except Exception as exc:
                LOGGER.exception("Room audio greeting failed")
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        if path not in {"/", "/health"}:
            self._send_json({"ok": False, "error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        self._send_json(
            {
                "ok": True,
                "service": "operation-jarvis-room-audio",
                "wakeWords": [VERIFIED_WAKE_PHRASE],
                "transcriptWakeCheckEnabled": True,
                "conversationMode": "two-part",
                "wakeAckText": WAKE_ACK_TEXT,
                "wakeAckLeadingSilenceMs": WAKE_ACK_LEADING_SILENCE_MS,
                "followupStartSeconds": WakeFollowups.start_seconds,
                "wakeVerification": {
                    "backend": "apple-dictation",
                    "phrase": VERIFIED_WAKE_PHRASE,
                    "match": "exact-phrase-anywhere",
                    "failClosed": True,
                    "contextualHints": False,
                },
                "model": self.server.bridge.model,
                "conversationSessionID": getattr(self.server.bridge, "conversation_session_id", None),
                "thinking": self.server.bridge.thinking,
                "asr": self.server.bridge.asr_status,
                "ttsLeadingSilenceMs": DEFAULT_TTS_LEADING_SILENCE_MS,
                "ttsPrerenderEnabled": getattr(self.server.bridge, '_tts_prerender_enabled', False),
                "tts": self.server.bridge.tts_status(),
                "processingAckEnabled": PROCESSING_ACK_ENABLED,
                "processingAckText": PROCESSING_ACK_TEXT if PROCESSING_ACK_ENABLED else "",
                "greetingSupported": False,
                "greetingEnabled": False,
                "greetingTextOverride": False,
                "phraseBanks": self.server.bridge.phrase_bank_status(),
                "arrivalGreetingSupported": True,
                "arrivalGreetingEnabled": ROOM_GREETING_ENABLED,
                "asyncAckSupported": True,
                "asyncPollAfterSeconds": ASYNC_POLL_AFTER_SECONDS,
                "interruptSupported": True,
                "interruptRequiresClientBusy": True,
                "interruptCommand": STOP_COMMAND,
            }
        )

    def _handle_watch_speech(self) -> None:
        # This endpoint accepts private final-response text only from terminald
        # on the same Mac. LAN room clients cannot turn it into arbitrary TTS.
        if not is_loopback_address(self.client_address[0]):
            self._send_json({"ok": False, "error": "forbidden"}, HTTPStatus.FORBIDDEN)
            return
        try:
            content_length = int(self.headers.get("content-length", "0"))
        except ValueError:
            content_length = 0
        if content_length <= 0 or content_length > WATCH_SPEECH_MAX_REQUEST_BYTES:
            self._send_json({"ok": False, "error": "invalid request size"}, HTTPStatus.BAD_REQUEST)
            return
        try:
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            text = validate_watch_speech_text(payload.get("text") if isinstance(payload, dict) else None)
            self._send_audio(self.server.bridge.synthesize_watch_speech(text))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            LOGGER.exception("Watch speech synthesis failed")
            self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.SERVICE_UNAVAILABLE)

    def _handle_control(self, path: str) -> None:
        allowed = (is_loopback_address(self.client_address[0]) if path == "/control/stop"
                   else bool(self.server.token) and self._authorized())
        if not allowed:
            self._send_json({"ok": False, "error": "forbidden"}, HTTPStatus.FORBIDDEN)
            return
        try:
            length = int(self.headers.get("content-length", "0"))
            if not 0 < length <= 1024: raise ValueError("invalid size")
            payload = json.loads(self.rfile.read(length))
            if path == "/client-state":
                result = self.server.bridge.control.report(payload)
                turn = result.get("cancelTurnID")
                if turn: self.server.bridge.cancel_turn(turn)
            else:
                if not isinstance(payload, dict) or set(payload) != {"turnID"}: raise ValueError("invalid stop")
                result = self.server.bridge.control.stop(payload["turnID"])
                self.server.bridge.cancel_turn(payload["turnID"])
            self._send_json(result)
        except (ValueError, TypeError):
            self._send_json({"ok": False, "error": "invalid or superseded request"}, HTTPStatus.CONFLICT)

    def _followup_client_key(self, payload: dict[str, Any]) -> str:
        client_id = payload.get("clientID", "")
        if not isinstance(client_id, str) or TURN_ID_PATTERN.fullmatch(client_id) is None:
            return ""
        return self.client_address[0] + "/" + client_id

    def _handle_wake_followup(self) -> None:
        if not self._authorized():
            self._send_json({"ok": False, "error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
            return
        try:
            size = int(self.headers.get("content-length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("invalid size")
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError("invalid payload")
            client = self._followup_client_key(payload)
            ticket, action = payload.get("wakeTicket"), payload.get("action")
            if not client or not isinstance(ticket, str) or len(ticket) > 128 or action not in {"ready", "claim", "cancel"}:
                raise ValueError("invalid followup request")
            accepted = self.server.bridge._followups.transition(ticket, client, action)
            self._send_json({"ok": accepted, "listenSeconds": WakeFollowups.start_seconds},
                            HTTPStatus.OK if accepted else HTTPStatus.CONFLICT)
        except (ValueError, TypeError):
            self._send_json({"ok": False, "error": "invalid followup request"}, HTTPStatus.BAD_REQUEST)

    def do_POST(self) -> None:  # noqa: N802 - stdlib method name
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path == '/control/arrival':
            if not (is_loopback_address(self.client_address[0]) and self.server.token and self._authorized()):
                self._send_json({'ok': False}, HTTPStatus.FORBIDDEN)
                return
            try:
                length = int(self.headers.get('content-length', '0'))
                if not 2 <= length <= 256:
                    raise ValueError('invalid arrival')
                payload = json.loads(self.rfile.read(length))
                gate = automatic_voice.current()
                if payload == {} and gate is not None and gate.revision == 'legacy':
                    revision = 'legacy'
                elif (type(payload) is dict and set(payload) == {'policyRevision'}
                        and type(payload['policyRevision']) is str):
                    revision = payload['policyRevision']
                else:
                    raise ValueError('invalid arrival')
                self._send_json(self.server.bridge.control.request_arrival(revision))
            except ValueError:
                self._send_json({'ok': False}, HTTPStatus.BAD_REQUEST)
            return
        if path == "/wake-followup":
            self._handle_wake_followup()
            return
        if path in {"/client-state", "/control/stop"}:
            self._handle_control(path)
            return
        if path == "/synthesize":
            self._handle_watch_speech()
            return
        if path not in {"/turn", "/interrupt"}:
            self._send_json({"ok": False, "error": "not found"}, HTTPStatus.NOT_FOUND)
            return
        if not self._authorized():
            self._send_json({"ok": False, "error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
            return

        try:
            content_length = int(self.headers.get("content-length", "0"))
        except ValueError:
            content_length = 0
        if content_length <= 0:
            self._send_json({"ok": False, "error": "empty request"}, HTTPStatus.BAD_REQUEST)
            return
        if content_length > self.server.max_request_bytes:
            self._send_json({"ok": False, "error": "request too large"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return

        try:
            payload = json.loads(self.rfile.read(content_length).decode("utf-8"))
            audio_b64 = payload.get("audioWavBase64") or payload.get("audio_wav_b64")
            if not isinstance(audio_b64, str) or not audio_b64.strip():
                raise ValueError("audioWavBase64 is required")
            audio_bytes = base64.b64decode(audio_b64, validate=True)
            require_wake_word = bool(payload.get("requireWakeWord", payload.get("require_wake_word", True)))
            async_ack = bool(payload.get("asyncAck", payload.get("async_ack", False)))
            requested_turn_id = str(payload.get("turnId") or payload.get("turn_id") or "").strip()
            client_busy = payload.get("clientBusy", payload.get("client_busy", False)) is True
            client_key = self._followup_client_key(payload)
            wake_ticket = payload.get("wakeTicket", "")
            if not isinstance(wake_ticket, str) or len(wake_ticket) > 128:
                raise ValueError("invalid wake authorization")
            followup_supported = payload.get("wakeFollowupSupported") is True
            if requested_turn_id and TURN_ID_PATTERN.fullmatch(requested_turn_id) is None:
                raise ValueError("turnId must be 8-128 letters, digits, underscores, or hyphens")
            if path == "/interrupt" and not requested_turn_id:
                raise ValueError("turnId is required for interruption")
        except Exception as exc:
            self._send_json({"ok": False, "error": f"bad request: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp.write(audio_bytes)
            wav_path = Path(tmp.name)

        try:
            if path == "/interrupt":
                response = self.server.bridge.handle_interrupt_wav(
                    requested_turn_id,
                    wav_path,
                    client_busy=client_busy,
                )
            elif async_ack:
                response = self.server.bridge.handle_wav_async_ack(
                    wav_path,
                    require_wake_word=require_wake_word,
                    requested_turn_id=requested_turn_id,
                    client_key=client_key, wake_ticket=wake_ticket, followup_supported=followup_supported,
                )
            else:
                response = self.server.bridge.handle_wav(wav_path, require_wake_word=require_wake_word,
                    requested_turn_id=requested_turn_id, client_key=client_key,
                    wake_ticket=wake_ticket, followup_supported=followup_supported)
            self._send_json(response)
        except voice_pipeline.VoicePipelineNoOutputError as exc:
            if path == "/interrupt":
                self._send_json(
                    {
                        "ok": True,
                        "recognized": False,
                        "command": "",
                        "turnId": requested_turn_id,
                        "status": "ignored",
                        "reason": str(exc),
                    }
                )
            else:
                self._send_json({"ok": True, "accepted": False, "reason": str(exc)})
        except ValueError as exc:
            self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            LOGGER.exception("Room audio %s failed", "interrupt" if path == "/interrupt" else "turn")
            self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
        finally:
            wav_path.unlink(missing_ok=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=config.get_str_env("JARVIS_ROOM_AUDIO_HOST", DEFAULT_HOST))
    parser.add_argument("--port", type=int, default=config.get_int_env("JARVIS_ROOM_AUDIO_PORT", DEFAULT_PORT, minimum=1))
    parser.add_argument("--token", default=config.get_str_env("JARVIS_ROOM_AUDIO_TOKEN", ""), help="Optional x-jarvis-room-token value")
    parser.add_argument("--max-request-bytes", type=int, default=config.get_int_env("JARVIS_ROOM_AUDIO_MAX_REQUEST_BYTES", DEFAULT_MAX_REQUEST_BYTES, minimum=1))
    parser.add_argument("--warm-up", action="store_true", help="Validate/preload ASR and TTS before serving")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    default_log_file = PROJECT_ROOT / ".pi/runtime/room-audio-logs" / f"server-{args.port}.log"
    log_file = Path(config.get_str_env("JARVIS_ROOM_AUDIO_LOG_FILE") or str(default_log_file))
    max_bytes = min(16 * 1024 * 1024, config.get_int_env(
        "JARVIS_ROOM_AUDIO_LOG_MAX_BYTES", 1024 * 1024, minimum=64 * 1024,
    ))
    backup_count = min(10, config.get_int_env("JARVIS_ROOM_AUDIO_LOG_BACKUP_COUNT", 3, minimum=1))
    with bounded_stderr(log_file, max_bytes=max_bytes, backup_count=backup_count):
        return _serve(args)


def _serve(args: argparse.Namespace) -> int:
    bridge = RoomAudioBridge()
    try:
        bridge.warm_processing_ack()
    except Exception:
        LOGGER.warning("Failed to warm room-audio processing acknowledgement", exc_info=True)
    if args.warm_up:
        LOGGER.info("Warming up room-audio pipeline...")
        bridge.warm_up()

    def _warm_failure_notices() -> None:
        try:
            bridge.warm_failure_notices()
        except Exception:
            LOGGER.warning("Failed to pre-render room-audio failure notices", exc_info=True)

    threading.Thread(target=_warm_failure_notices, name="room-audio-failure-notices", daemon=True).start()
    server = RoomAudioHTTPServer((args.host, args.port), RoomAudioHandler)
    server.bridge = bridge
    server.token = args.token.strip()
    server.max_request_bytes = args.max_request_bytes
    LOGGER.info("Operation JARVIS room-audio server listening on http://%s:%s", args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOGGER.info("Room-audio server stopping")
    finally:
        bridge.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
