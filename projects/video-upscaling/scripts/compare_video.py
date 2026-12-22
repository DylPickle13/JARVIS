#!/usr/bin/env python3
"""Labelled side-by-side comparison video of 2-4 same-size, frame-aligned upscales.

Each side shows the same window of its input, either at 1:1 pixels (--zoom 1) or enlarged
with nearest-neighbour (--zoom 2, 3, ...), so no extra resampling hides or adds detail.
The window can jump at given frame numbers (e.g. at scene cuts) to follow the subject.

  .venv/bin/python scripts/compare_video.py LANCZOS.mov APPLE.mov -o cmp.mp4 \
      --labels "Lanczos" "Apple SR" --size 960x1080 --zoom 1 \
      --window 0:1180,0 --window 193:1980,560

Output: HEVC 10-bit BT.709 (hvc1, plays in QuickTime), audio from the last input as AAC.
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/System/Library/Fonts/Helvetica.ttc"


def parse_window(s: str) -> tuple[int, int, int]:
    frame, xy = s.split(":")
    x, y = xy.split(",")
    return int(frame), int(x) & ~1, int(y) & ~1  # even offsets for 4:2:0


def switch_expr(windows: list[tuple[int, int, int]], idx: int) -> str:
    """Nested if(lt(n,f), a, ...) picking the window active at frame n."""
    expr = str(windows[-1][idx])
    for i in range(len(windows) - 2, -1, -1):
        expr = f"if(lt(n\\,{windows[i + 1][0]})\\,{windows[i][idx]}\\,{expr})"
    return expr


def label_png(path: Path, w: int, h: int, labels: list[str]) -> None:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    panel = w // len(labels)
    size = max(16, min(h // 30, panel // 18))
    font = ImageFont.truetype(FONT, size)
    for i, text in enumerate(labels):
        x0 = i * panel + size // 2
        l, t, r, b = d.textbbox((0, 0), text, font=font)
        pad = size // 3
        d.rounded_rectangle((x0, size // 2, x0 + r - l + 2 * pad, size // 2 + b - t + 2 * pad),
                            radius=pad, fill=(0, 0, 0, 170))
        d.text((x0 + pad - l, size // 2 + pad - t), text, font=font, fill=(255, 255, 255, 255))
    for i in range(1, len(labels)):  # dividers
        d.rectangle((i * panel - 1, 0, i * panel, h), fill=(255, 255, 255, 200))
    img.save(path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="+", help="2-4 videos, left to right")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--labels", nargs="+")
    ap.add_argument("--size", default="960x1080", help="window WxH in input pixels")
    ap.add_argument("--zoom", type=int, default=1, help="nearest-neighbour enlargement")
    ap.add_argument("--window", action="append", default=[], metavar="FRAME:X,Y",
                    help="window top-left from FRAME on (repeatable; first should be 0)")
    ap.add_argument("--crf", type=int, default=14)
    a = ap.parse_args()
    n = len(a.inputs)
    if not 2 <= n <= 4:
        ap.error("need 2-4 inputs")
    labels = a.labels or [Path(p).stem for p in a.inputs]
    if len(labels) != n:
        ap.error("one label per input")

    ww, wh = (int(v) & ~1 for v in a.size.lower().split("x"))
    windows = sorted(parse_window(s) for s in (a.window or ["0:0,0"]))
    xe, ye = switch_expr(windows, 1), switch_expr(windows, 2)
    ow, oh = n * ww * a.zoom, wh * a.zoom
    side = f"crop={ww}:{wh}:{xe}:{ye}:exact=1"
    if a.zoom > 1:
        side += f",scale={ww * a.zoom}:{wh * a.zoom}:flags=neighbor"
    side += ",setsar=1"
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "labels.png"
        label_png(png, ow, oh, labels)
        panels = "".join(f"[{i}:v]{side}[p{i}];" for i in range(n))
        graph = (panels + "".join(f"[p{i}]" for i in range(n)) + f"hstack=inputs={n}[s];"
                 f"[s][{n}:v]overlay=format=auto:shortest=1,format=yuv420p10le,"
                 "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709[v]")
        ins = [x for p in a.inputs for x in ("-i", p)]
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *ins,
               "-loop", "1", "-i", str(png), "-filter_complex", graph, "-map", "[v]", "-map", f"{n - 1}:a?",
               "-shortest", "-c:v", "libx265", "-preset", "medium", "-crf", str(a.crf),
               "-x265-params", "log-level=error", "-tag:v", "hvc1",
               "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
               "-color_range", "tv", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
               a.output]
        subprocess.run(cmd, check=True)
    print(f"Wrote {a.output} ({ow}x{oh})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
