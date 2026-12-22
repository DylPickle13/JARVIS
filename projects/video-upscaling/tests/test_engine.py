"""Engine tests: the Swift resampler (model bypassed) and a real end-to-end job.

Skipped when the engine binary is not built (scripts/build.sh) or, for the end-to-end test,
when Apple's model is unavailable.
"""
import json
import math
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from appleup.config import engine_bin

BIN = engine_bin()


def lanczos_matrix(n_in: int, n_out: int, a: int = 3) -> np.ndarray:
    """Reference for the Swift kernel: pixel-centre aligned, antialiased, row-normalised."""
    scale = n_in / n_out
    ss = max(scale, 1.0)
    W = np.zeros((n_out, n_in))
    for i in range(n_out):
        c = (i + 0.5) * scale
        lo, hi = max(math.floor(c - a * ss), 0), min(math.ceil(c + a * ss), n_in)
        x = (np.arange(lo, hi) + 0.5 - c) / ss
        w = np.where(np.abs(x) < a, np.sinc(x) * np.sinc(x / a), 0.0)
        W[i, lo:hi] = w / w.sum()
    return W


@unittest.skipUnless(BIN.exists(), "engine not built")
class Resampler(unittest.TestCase):
    def test_bypass_matches_reference(self):
        w, h, ow, oh = 64, 48, 200, 150
        rng = np.random.default_rng(1)
        frames = rng.integers(0, 65536, (2, h, w, 3), dtype=np.uint16)
        out = subprocess.run([str(BIN), "--bypass", "--size", f"{w}x{h}", "--out", f"{ow}x{oh}"],
                             input=frames.astype("<u2").tobytes(), capture_output=True, check=True).stdout
        got = np.frombuffer(out, "<u2").reshape(2, oh, ow, 3).astype(np.int64)
        Wx, Wy = lanczos_matrix(4 * w, ow), lanczos_matrix(4 * h, oh)
        for t in range(2):
            src = (frames[t] / 65535).astype(np.float16).astype(np.float64)  # engine input is fp16
            hr = src.repeat(4, axis=0).repeat(4, axis=1)
            ref = np.einsum("oy,yxc,px->opc", Wy, hr, Wx)
            ref = np.round(np.clip(ref, 0, 1) * 65535).astype(np.int64)
            self.assertLessEqual(np.abs(got[t] - ref).max(), 1)

    def test_discard_drops_leading_frames(self):
        frames = np.zeros((5, 8, 8, 3), np.uint16)
        out = subprocess.run([str(BIN), "--bypass", "--size", "8x8", "--out", "16x16", "--discard", "3"],
                             input=frames.tobytes(), capture_output=True, check=True).stdout
        self.assertEqual(len(out), 2 * 16 * 16 * 3 * 2)


def _engine_ready() -> bool:
    if not BIN.exists() or not shutil.which("ffmpeg"):
        return False
    return subprocess.run([str(BIN), "--check", "--size", "640x360", "--out", "1280x720"],
                          capture_output=True).returncode == 0


def _probe(path, entries, stream="v:0"):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-count_packets", "-show_entries",
                          entries, "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _gray(path, n, size=None):
    vf = f"select=eq(n\\,{n})" + (f",scale={size}:flags=lanczos" if size else "") + ",format=gray"
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", vf, "-frames:v", "1", "-f", "rawvideo",
                          "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.uint8).astype(np.float64)


@unittest.skipUnless(_engine_ready(), "engine or Apple model unavailable")
class EndToEnd(unittest.TestCase):
    """plan -> partial run -> partial finalize -> resume (warm-up) -> finalize, real model."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = {k: os.environ.get(k) for k in ("APPLEUP_HOME", "APPLEUP_BIN")}
        os.environ["APPLEUP_BIN"] = str(BIN)
        os.environ["APPLEUP_HOME"] = self.tmp.name
        self.src = Path(self.tmp.name) / "src.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=1.5",
                        "-f", "lavfi", "-i", "smptebars=s=640x360:r=30:d=1.5", "-f", "lavfi",
                        "-i", "sine=frequency=440:duration=3", "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]",
                        "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                        "-shortest", str(self.src)], check=True)

    def tearDown(self):
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_job(self):
        from appleup.runner import JobOptions, create_plan, finalize, run, seg_path
        job = create_plan(str(self.src), JobOptions(name="e2e", segment_seconds=0.5, warmup=10,
                                                    target=(1280, 720), preset="ultrafast"))
        plan = json.loads((job / "plan.json").read_text())
        self.assertEqual(plan["frames"], 90)
        self.assertEqual(plan["cuts"], [45])
        self.assertIn(45, [s["frame0"] for s in plan["segments"]])

        self.assertFalse(run(job, max_segments=2, nice=0))
        self.assertTrue(seg_path(job, 1).exists() and not seg_path(job, 2).exists())
        part = finalize(job, str(Path(self.tmp.name) / "partial.mov"), partial=True)
        self.assertEqual(int(_probe(part, "stream=nb_read_packets")["streams"][0]["nb_read_packets"]), 30)
        self.assertEqual(_probe(part, "stream=codec_name", "a:0")["streams"][0]["codec_name"], "alac")

        self.assertTrue(run(job, nice=0))
        self.assertIn("10 warm-up frames", (job / "run.log").read_text())
        out = finalize(job)
        v = _probe(out, "stream=width,height,pix_fmt,codec_tag_string,color_primaries,nb_read_packets")["streams"][0]
        self.assertEqual((v["width"], v["height"], v["pix_fmt"]), (1280, 720, "yuv420p10le"))
        self.assertEqual((v["codec_tag_string"], v["color_primaries"]), ("hvc1", "bt709"))
        self.assertEqual(int(v["nb_read_packets"]), 90)
        self.assertEqual(_probe(out, "stream=codec_name", "a:0")["streams"][0]["codec_name"], "aac")
        for n in (5, 40, 50, 89):  # both shots, incl. right after the cut and after the resume point
            d = _gray(out, n, "640:360") - _gray(self.src, n)
            self.assertGreater(10 * np.log10(255 ** 2 / np.mean(d ** 2)), 25, f"frame {n}")


if __name__ == "__main__":
    unittest.main()
