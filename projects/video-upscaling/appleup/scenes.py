"""Scene-cut detection tuned for concert footage.

Apple's super-resolution is temporal: each frame is refined using the previous source frame
and the previous output. Carrying that state across a hard cut can ghost one shot into the
next, so the engine restarts it at every cut. Strobes and lighting hits, however, are NOT
cuts: the frame after the flash looks like the frame before.

Rule: a cut at frame i needs a large change between i-1 and i that PERSISTS for the next
``persist`` frames (i-1 vs i+1, i+2 ... all differ) AND is new relative to the ``persist``
frames before i-1 (so the frame after a flash, which matches the pre-flash frames, is not a
cut either). Over-detection is cheap (one frame without temporal help); missed cuts risk
ghosting, so the threshold errs low and cut lists are editable (plan.json / --cuts).
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass

import numpy as np

from .media import VideoInfo, decode_cmd, decode_filters

THUMB = (128, 72)


def _ycc(rgb: np.ndarray) -> np.ndarray:
    f = rgb.astype(np.float32)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return np.stack([y, (b - y) * 0.5389, (r - y) * 0.6350], axis=-1)


def frame_distance(a: np.ndarray, b: np.ndarray) -> float:
    """Mean abs luma diff + half the mean abs chroma diff, 0-255 scale."""
    d = np.abs(a - b).mean(axis=(0, 1))
    return float(d[0] + 0.5 * (d[1] + d[2]))


@dataclass
class CutResult:
    total_frames: int
    cuts: list[int]
    scores: dict[int, float]


def detect_cuts_from_frames(frames, threshold: float, persist: int = 2, min_gap: int = 1,
                            persist_ratio: float = 0.75) -> CutResult:
    """``frames``: iterable of small RGB uint8 arrays. Streaming, O(persist) memory."""
    buf: dict[int, np.ndarray] = {}
    cuts: list[int] = []
    scores: dict[int, float] = {}
    soft = threshold * persist_ratio

    def decide(i: int, last: int) -> None:
        prev, cur = buf[i - 1], buf[i]
        d0 = frame_distance(prev, cur)
        if d0 < threshold:
            return
        for j in range(i + 1, min(i + persist, last) + 1):
            if frame_distance(prev, buf[j]) < soft:
                return  # change did not persist: flash/strobe start
        for j in range(max(0, i - 1 - persist), i - 1):
            if frame_distance(buf[j], cur) < soft:
                return  # matches pre-flash frames: flash/strobe end
        if cuts and i - cuts[-1] < min_gap:
            return
        cuts.append(i)
        scores[i] = round(d0, 2)

    total = 0
    for idx, rgb in enumerate(frames):
        total = idx + 1
        buf[idx] = _ycc(rgb)
        if idx - persist >= 1:
            decide(idx - persist, idx)
        buf.pop(idx - 2 * persist - 1, None)
    for i in range(max(1, total - persist), total):  # tail: shorter lookahead
        decide(i, total - 1)
    return CutResult(total, cuts, scores)


def iter_thumbnails(info: VideoInfo, deinterlace: str, fps: str | None, input_args=()):
    w, h = THUMB
    filters = decode_filters(info, deinterlace, fps, size=(w, h), pix_fmt="rgb24")
    proc = subprocess.Popen(decode_cmd(info, filters, input_args), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    n = w * h * 3
    try:
        while True:
            buf = proc.stdout.read(n)
            if not buf:
                break
            if len(buf) != n:
                raise RuntimeError("Truncated thumbnail frame")
            yield np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 3)
    finally:
        if proc.poll() is None:
            proc.kill()
        rc = proc.wait()
        err = proc.stderr.read().decode(errors="replace")
        proc.stdout.close()
        proc.stderr.close()
        if rc not in (0, -9):
            raise RuntimeError(f"Thumbnail decode failed: {err}")


def detect_cuts(info: VideoInfo, deinterlace: str, fps: str | None, threshold: float,
                persist: int, input_args=()) -> CutResult:
    return detect_cuts_from_frames(iter_thumbnails(info, deinterlace, fps, input_args), threshold, persist)
