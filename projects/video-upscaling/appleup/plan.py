"""Temporal planning: frames -> encoded segments (the resume unit)."""
from __future__ import annotations

import bisect
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Segment:
    index: int
    frame0: int  # first frame
    frame1: int  # end (exclusive)

    def to_dict(self) -> dict:
        return asdict(self)


def clean_cuts(total: int, cuts: list[int]) -> list[int]:
    return sorted({c for c in cuts if 0 < c < total})


def plan_segments(total: int, cuts: list[int], segment_frames: int) -> list[Segment]:
    """~``segment_frames`` per segment. A boundary snaps to a cut within a quarter segment,
    so most segments start a new shot and a resume there needs no warm-up."""
    if total <= 0:
        raise ValueError("No frames")
    n = max(1, segment_frames)
    q = n // 4
    cuts = clean_cuts(total, cuts)
    bounds = [0]
    while total - bounds[-1] > n + q:
        target = bounds[-1] + n
        lo, hi = bisect.bisect_left(cuts, target - q), bisect.bisect_right(cuts, target + q)
        near = [c for c in cuts[lo:hi] if c > bounds[-1]]
        bounds.append(min(near, key=lambda c: (abs(c - target), c)) if near else target)
    bounds.append(total)
    return [Segment(i, a, b) for i, (a, b) in enumerate(zip(bounds, bounds[1:]))]


def warmup_start(frame0: int, cuts: list[int], warmup: int) -> int:
    """First frame to feed the engine so ``frame0`` gets the same temporal state as in an
    uninterrupted run: up to ``warmup`` earlier frames, never before the shot's start."""
    shot_start = max([0] + [c for c in cuts if c <= frame0])
    return max(shot_start, frame0 - max(0, warmup))


def validate(total: int, segments: list[Segment]) -> None:
    assert segments and segments[0].frame0 == 0, "segments must start at frame 0"
    for i, (a, b) in enumerate(zip(segments, segments[1:])):
        assert a.frame1 == b.frame0, f"gap/overlap at frame {a.frame1}"
    for i, s in enumerate(segments):
        assert s.index == i and s.frame1 > s.frame0, s
    assert segments[-1].frame1 == total, f"segments cover {segments[-1].frame1} of {total} frames"
