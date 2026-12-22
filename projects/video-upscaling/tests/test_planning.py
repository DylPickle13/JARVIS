"""Pure-logic tests: segment plan, warm-up, decode/audio args, cut detection (numpy only)."""
import unittest

import numpy as np

from appleup.media import VideoInfo, audio_args, decode_filters
from appleup.plan import plan_segments, validate, warmup_start
from appleup.runner import _groups
from appleup.scenes import detect_cuts_from_frames


class Segments(unittest.TestCase):
    def test_partition_and_snap_to_cuts(self):
        total, cuts = 5000, [37, 38, 1180, 2290, 4999, 7000]
        segs = plan_segments(total, cuts, 1200)
        validate(total, segs)
        starts = [s.frame0 for s in segs]
        self.assertIn(1180, starts)       # within a quarter segment of 1200: snapped
        self.assertIn(2290, starts)       # next target 2380, cut 90 away: snapped
        self.assertNotIn(37, starts)
        for s in segs[:-1]:
            self.assertLessEqual(s.frame1 - s.frame0, 1200 + 300)

    def test_tail_is_merged_and_tiny_inputs(self):
        segs = plan_segments(1290, [], 1200)
        self.assertEqual([(s.frame0, s.frame1) for s in segs], [(0, 1290)])
        validate(3, plan_segments(3, [1, 2], 1))
        validate(1, plan_segments(1, [], 600))
        with self.assertRaises(ValueError):
            plan_segments(0, [], 10)

    def test_warmup_never_crosses_a_cut(self):
        self.assertEqual(warmup_start(1000, [], 30), 970)
        self.assertEqual(warmup_start(1000, [990], 30), 990)
        self.assertEqual(warmup_start(1000, [1000], 30), 1000)   # segment starts a shot
        self.assertEqual(warmup_start(10, [], 30), 0)

    def test_groups_split_on_gaps(self):
        segs = plan_segments(100, [], 10)
        pending = [segs[i] for i in (2, 3, 4, 7, 9)]
        self.assertEqual([[s.index for s in g] for g in _groups(pending)], [[2, 3, 4], [7], [9]])


def _info(**kw):
    base = dict(path="/x.mov", codec="h264", width=1920, height=1080, display_width=1920, display_height=1080,
                pix_fmt="yuv420p", bit_depth=8, fps="60/1", vfr=False, interlaced=False, field_order="progressive",
                rotation=0, sar="1:1", color_space="bt709", color_primaries="bt709", color_transfer="bt709",
                color_range="tv", sws_matrix="bt709", hdr=False, start_time=0.0, format_start_time=0.0,
                duration=10.0, audio_streams=1, nb_frames_hint=None, audio_codecs=["aac"])
    base.update(kw)
    return VideoInfo(**base)


class Media(unittest.TestCase):
    def test_decode_trim(self):
        self.assertNotIn("trim", decode_filters(_info()))
        self.assertIn("trim=start_frame=5:end_frame=9,setpts", decode_filters(_info(), start_frame=5, end_frame=9))
        self.assertIn("trim=end_frame=9,", decode_filters(_info(), end_frame=9))

    def test_audio_args(self):
        self.assertEqual(audio_args(_info(), "mov", False), ["-c:a", "copy"])
        self.assertEqual(audio_args(_info(), "mov", True), ["-c:a", "alac"])
        self.assertEqual(audio_args(_info(audio_codecs=["opus"]), "mov", False), ["-c:a", "alac"])
        self.assertEqual(audio_args(_info(audio_codecs=["opus"]), "mkv", False), ["-c:a", "copy"])
        self.assertEqual(audio_args(_info(), "mkv", True), ["-c:a", "flac"])


def _frame(v, rgb=(1, 1, 1)):
    return np.clip(np.full((72, 128, 3), v, np.float32) * np.array(rgb, np.float32), 0, 255).astype(np.uint8)


class Cuts(unittest.TestCase):
    def test_hard_cut_detected(self):
        frames = [_frame(40)] * 10 + [_frame(160, (1, .5, .2))] * 10
        self.assertEqual(detect_cuts_from_frames(frames, 24, 2).cuts, [10])

    def test_strobe_is_not_a_cut(self):
        frames = [_frame(40)] * 10 + [_frame(250)] + [_frame(40)] * 10
        self.assertEqual(detect_cuts_from_frames(frames, 24, 2).cuts, [])
        frames = [_frame(40)] * 10 + [_frame(250)] * 2 + [_frame(40)] * 10
        self.assertEqual(detect_cuts_from_frames(frames, 24, 2).cuts, [])

    def test_cut_near_end_uses_short_lookahead(self):
        frames = [_frame(40)] * 10 + [_frame(200)] * 2
        self.assertEqual(detect_cuts_from_frames(frames, 24, 2).cuts, [10])

    def test_total_frames(self):
        self.assertEqual(detect_cuts_from_frames([_frame(1)] * 7, 24, 2).total_frames, 7)


if __name__ == "__main__":
    unittest.main()
