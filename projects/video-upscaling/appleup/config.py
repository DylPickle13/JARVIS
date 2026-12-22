"""Paths and defaults.

Heavy data (engine binary, jobs/segments, outputs) lives OUTSIDE the JARVIS repo so the
nightly Restic backup of ``projects/`` never picks up gigabytes of video.
Override with ``APPLEUP_HOME``; ``APPLEUP_BIN`` overrides the engine binary path.
"""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
SWIFT_SOURCE = PROJECT_DIR / "tools" / "applesr.swift"


def data_root() -> Path:
    return Path(os.environ.get("APPLEUP_HOME", Path.home() / "Movies" / "video-upscaling")).expanduser()


def jobs_dir() -> Path:
    return data_root() / "jobs"


def outputs_dir() -> Path:
    return data_root() / "outputs"


def engine_bin() -> Path:
    return Path(os.environ.get("APPLEUP_BIN") or data_root() / "bin" / "applesr").expanduser()


# Measured on mac-mini-64 (M4 Pro, 20-core GPU), 1920x1080 -> 3840x2160, GPU otherwise idle.
MEASURED_SEC_PER_FRAME = 0.70

DEFAULTS = {
    "segment_seconds": 20,  # encoded segment length (resume granularity)
    # Frames re-run (not output) before a resumed mid-shot segment so Apple's temporal state
    # matches an uninterrupted run: measured 40 dB cold, 54 dB @8, run-to-run floor (56.5) @30.
    "warmup": 30,
    "cut_threshold": 24.0,  # scene-cut score threshold (0-255 scale)
    "cut_persist": 2,       # change must persist this many extra frames (strobe guard)
    "scale": 2.0,           # output = scale x display size (1080p -> 2160p)
    "crf": 16,
    "preset": "slow",
    "x265_params": "aq-mode=3:no-sao=1:log-level=error",
    "container": "mov",     # mov: plays in QuickTime (hvc1); mkv: copies any audio codec
}
