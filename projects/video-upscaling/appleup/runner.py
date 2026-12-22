"""Jobs: plan -> run (resumable, segment by segment) -> finalize (concat + audio).

Data path of a run: ffmpeg decode (16-bit RGB) -> applesr (Apple SR 4x, Lanczos-3 to the
target size) -> Python routes the output frames into one x265 encoder per segment, written as
``seg_N.mkv.part`` and renamed when complete. Temporal state runs straight through segment
boundaries; only a resumed run that starts mid-shot needs a short warm-up.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from . import __version__
from .config import DEFAULTS, MEASURED_SEC_PER_FRAME, engine_bin, jobs_dir, outputs_dir
from .media import (VideoInfo, audio_args, color_args, color_filter, count_frames, decode_cmd, decode_filters,
                    encode_cmd, probe)
from .plan import Segment, plan_segments, validate, warmup_start

PLAN_VERSION = 2


@dataclass
class JobOptions:
    name: str | None = None
    segment_seconds: float = DEFAULTS["segment_seconds"]
    warmup: int = DEFAULTS["warmup"]
    cut_threshold: float = DEFAULTS["cut_threshold"]
    cut_persist: int = DEFAULTS["cut_persist"]
    cuts_file: str | None = None
    deinterlace: str = "off"          # off | frame | field
    allow_interlaced: bool = False
    scale: float = DEFAULTS["scale"]
    target: tuple[int, int] | None = None
    crf: int = DEFAULTS["crf"]
    preset: str = DEFAULTS["preset"]
    x265_params: str = DEFAULTS["x265_params"]
    container: str = DEFAULTS["container"]
    start: float | None = None
    duration: float | None = None


def log(job_dir: Path | None, msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    if job_dir:
        with (job_dir / "run.log").open("a") as f:
            f.write(line + "\n")


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-")[:80] or "job"


def _hours(sec: float) -> str:
    return f"{sec / 60:.0f} min" if sec < 5400 else f"{sec / 3600:.1f} h"


def range_args(plan: dict) -> list[str]:
    args = []
    if plan.get("start") is not None:
        args += ["-ss", f"{plan['start']:.6f}"]
    if plan.get("duration") is not None:
        args += ["-t", f"{plan['duration']:.6f}"]
    return args


def output_size(info: VideoInfo, opts: JobOptions) -> tuple[int, int]:
    if opts.target:
        return opts.target
    return _even(info.display_width * opts.scale), _even(info.display_height * opts.scale)


def warnings_for(info: VideoInfo, opts: JobOptions) -> list[str]:
    w = []
    if info.interlaced and opts.deinterlace == "off":
        w.append(f"Source is interlaced ({info.field_order}); use --deinterlace field (motion-faithful, "
                 "doubles frames) or frame.")
    if info.vfr:
        w.append(f"Variable frame rate; normalised to CFR {info.fps} during decode.")
    if info.hdr:
        w.append(f"HDR ({info.color_transfer}): Apple's model expects SDR and clips to [0,1]; processed "
                 "in the signal domain with tags preserved (Dolby Vision RPU dropped). Test a range first.")
    if info.color_space == "unknown":
        w.append(f"Untagged colour matrix; assuming {info.sws_matrix}.")
    if info.width > 1920 or info.height > 1080:
        w.append("Apple SR accepts video frames up to 1920x1080 only.")
    return w


def engine_check(w: int, h: int, ow: int, oh: int, download: bool = False) -> tuple[bool, str]:
    """Runs ``applesr --check``: binary present, size supported, model installed."""
    exe = engine_bin()
    if not exe.exists():
        return False, f"engine not built ({exe}); run scripts/build.sh"
    cmd = [str(exe), "--check", "--size", f"{w}x{h}", "--out", f"{ow}x{oh}"]
    r = subprocess.run(cmd + (["--download-model"] if download else []), capture_output=True, text=True)
    lines = r.stderr.strip().splitlines()
    msg = lines[-1] if lines else f"exit {r.returncode}"
    if "--download-model" in msg:
        msg += " (bin/appleup model --download)"
    return r.returncode == 0, msg


def create_plan(src: str, opts: JobOptions, overwrite: bool = False) -> Path:
    from .scenes import detect_cuts, iter_thumbnails

    info = probe(src)
    for msg in warnings_for(info, opts):
        print(f"[warn] {msg}")
    if info.interlaced and opts.deinterlace == "off" and not opts.allow_interlaced:
        raise SystemExit("Refusing interlaced source without --deinterlace (or --allow-interlaced).")
    out_w, out_h = output_size(info, opts)
    ok, msg = engine_check(info.width, info.height, out_w, out_h)
    if not ok:
        raise SystemExit(f"Engine check failed: {msg}")

    base = Fraction(info.fps)
    enc_fps = base * 2 if opts.deinterlace == "field" else base
    fps_filter = f"{enc_fps.numerator}/{enc_fps.denominator}" if info.vfr else None

    name = _slug(opts.name or Path(src).stem)
    job = jobs_dir() / name
    if (job / "plan.json").exists() and not overwrite:
        raise SystemExit(f"Job exists: {job} (use --replan to discard it)")
    if job.exists() and overwrite:
        shutil.rmtree(job)
    (job / "segments").mkdir(parents=True, exist_ok=True)

    plan: dict = {"version": PLAN_VERSION, "appleup": __version__,
                  "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "source": info.path,
                  "source_stat": _stat(info.path), "probe": info.to_dict(),
                  "start": opts.start, "duration": opts.duration}
    log(job, f"Scene pass: {info.path}")
    t0 = time.time()
    if opts.cuts_file:
        cuts = _read_cuts(opts.cuts_file)
        total = sum(1 for _ in iter_thumbnails(info, opts.deinterlace, fps_filter, range_args(plan)))
        scores = {}
    else:
        res = detect_cuts(info, opts.deinterlace, fps_filter, opts.cut_threshold, opts.cut_persist,
                          range_args(plan))
        cuts, total, scores = res.cuts, res.total_frames, res.scores
    log(job, f"Scene pass done in {time.time() - t0:.0f}s: {total} frames, {len(cuts)} cuts")

    segments = plan_segments(total, cuts, max(1, round(float(enc_fps) * opts.segment_seconds)))
    validate(total, segments)

    expected = None
    dur = opts.duration or (info.duration - (opts.start or 0))
    if dur and dur > 0:
        expected = round(dur * float(enc_fps))
        if abs(expected - total) > max(3, 0.02 * expected):
            print(f"[warn] decoded {total} frames but duration x fps suggests ~{expected}; check fps/deinterlace")

    plan.update({
        "options": {k: (list(v) if isinstance(v, tuple) else v) for k, v in opts.__dict__.items()},
        "engine": msg,
        "decode": {"deinterlace": opts.deinterlace, "fps_filter": fps_filter,
                   "width": info.width, "height": info.height},
        "encode": {"fps": f"{enc_fps.numerator}/{enc_fps.denominator}", "width": out_w, "height": out_h,
                   "crf": opts.crf, "preset": opts.preset, "x265_params": opts.x265_params,
                   "container": opts.container},
        "frames": total, "expected_frames": expected,
        "cuts": cuts, "cut_scores": {str(k): v for k, v in scores.items()},
        "segments": [s.to_dict() for s in segments],
    })
    (job / "plan.json").write_text(json.dumps(plan, indent=1) + "\n")
    log(job, f"Plan: {total} frames, {len(cuts)} cuts, {len(segments)} segments -> {out_w}x{out_h} "
             f"@ {plan['encode']['fps']}; est. {_hours(total * MEASURED_SEC_PER_FRAME)} with an idle GPU")
    return job


def _stat(path: str) -> dict:
    st = os.stat(path)
    return {"size": st.st_size, "mtime": int(st.st_mtime)}


def _read_cuts(path: str) -> list[int]:
    text = Path(path).read_text()
    try:
        data = json.loads(text)
        return sorted(int(x) for x in (data["cuts"] if isinstance(data, dict) else data))
    except json.JSONDecodeError:
        return sorted(int(t) for t in re.findall(r"\d+", text))


def load_plan(job: Path) -> dict:
    p = job / "plan.json"
    if not p.exists():
        raise SystemExit(f"No plan.json in {job}")
    plan = json.loads(p.read_text())
    if plan.get("version") != PLAN_VERSION:
        raise SystemExit("Plan version mismatch; re-plan")
    return plan


def seg_path(job: Path, index: int) -> Path:
    return job / "segments" / f"seg_{index:05d}.mkv"


def status(job: Path) -> dict:
    plan = load_plan(job)
    segs = [Segment(**s) for s in plan["segments"]]
    done = [s for s in segs if seg_path(job, s.index).exists()]
    prog = job / "progress.json"
    return {"job": str(job), "segments_done": len(done), "segments_total": len(segs),
            "frames_done": sum(s.frame1 - s.frame0 for s in done), "frames_total": plan["frames"],
            "progress": json.loads(prog.read_text()) if prog.exists() else None}


# ------------------------------------------------------------------- run -----

def run(job: Path, max_segments: int | None = None, nice: int = 10) -> bool:
    """Process pending segments. Returns True when all segments exist."""
    plan = load_plan(job)
    if _stat(plan["source"]) != plan["source_stat"]:
        raise SystemExit("Source file changed since planning; re-plan.")
    if not engine_bin().exists():
        raise SystemExit(f"Engine not built ({engine_bin()}); run scripts/build.sh")
    with (job / ".lock").open("w") as lock_f:
        try:
            fcntl.flock(lock_f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another run holds this job's lock.")
        return _run_locked(job, plan, max_segments, nice)


def _raise_interrupt(signum, frame):
    raise KeyboardInterrupt


class _Progress:
    def __init__(self, job: Path, total: int):
        self.job, self.total, self.done, self.t0 = job, total, 0, time.time()

    def tick(self, seg: int) -> None:
        self.done += 1
        if self.done % 30 == 0:
            self.write(seg)

    def write(self, seg: int) -> tuple[float, float]:
        spf = (time.time() - self.t0) / max(self.done, 1)
        eta = spf * (self.total - self.done)
        (self.job / "progress.json").write_text(json.dumps({
            "segment": seg, "frames_done_this_run": self.done, "frames_pending_this_run": self.total,
            "sec_per_frame": round(spf, 3), "eta_hours": round(eta / 3600, 2),
            "updated": time.strftime("%Y-%m-%d %H:%M:%S")}, indent=1))
        return spf, eta


def _groups(pending: list[Segment]) -> list[list[Segment]]:
    """Contiguous runs of pending segments (one decode/engine pipeline each)."""
    out: list[list[Segment]] = []
    for s in pending:
        if out and out[-1][-1].frame1 == s.frame0:
            out[-1].append(s)
        else:
            out.append([s])
    return out


def _run_locked(job: Path, plan: dict, max_segments: int | None, nice: int) -> bool:
    signal.signal(signal.SIGTERM, _raise_interrupt)  # TERM = clean abort like Ctrl-C
    if nice:
        try:
            os.nice(nice)  # inherited by decoder/engine/encoders; the GPU work is unaffected
        except OSError:
            pass
    caff = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())]) if shutil.which("caffeinate") else None

    segs = [Segment(**s) for s in plan["segments"]]
    pending = [s for s in segs if not seg_path(job, s.index).exists()]
    if max_segments:
        pending = pending[:max_segments]
    try:
        if not pending:
            log(job, "All segments already encoded.")
            return True
        for p in (job / "segments").glob("*.part"):
            p.unlink()
        prog = _Progress(job, sum(s.frame1 - s.frame0 for s in pending))
        log(job, f"{len(pending)} segments pending ({prog.total} frames, "
                 f"est. {_hours(prog.total * MEASURED_SEC_PER_FRAME)})")
        info = VideoInfo.from_dict(plan["probe"])
        for group in _groups(pending):
            _process(job, plan, info, group, prog, len(segs))
    except KeyboardInterrupt:
        log(job, "Interrupted; completed segments are kept. Re-run to resume.")
        return False
    finally:
        if caff and caff.poll() is None:
            caff.terminate()
            caff.wait()
    return all(seg_path(job, s.index).exists() for s in segs)


def _read_exact(f, mv: memoryview) -> bool:
    got = 0
    while got < len(mv):
        n = f.readinto(mv[got:])
        if not n:
            if got == 0:
                return False
            raise RuntimeError(f"Truncated frame from engine ({got}/{len(mv)} bytes)")
        got += n
    return True


def _stop(p: subprocess.Popen, hard: bool = False) -> None:
    if p.poll() is None:
        if hard:
            p.kill()
        else:
            p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def _process(job: Path, plan: dict, info: VideoInfo, group: list[Segment], prog: _Progress,
             n_segs: int) -> None:
    enc, dec, o = plan["encode"], plan["decode"], plan["options"]
    w, h, ow, oh = dec["width"], dec["height"], enc["width"], enc["height"]
    f0, f1 = group[0].frame0, group[-1].frame1
    w0 = warmup_start(f0, plan["cuts"], o["warmup"])
    if w0 < f0:
        log(job, f"Resuming mid-shot at frame {f0}: {f0 - w0} warm-up frames (not output)")
    filters = decode_filters(info, dec["deinterlace"], dec["fps_filter"], w0, f1)
    cuts = [str(c - w0) for c in plan["cuts"] if w0 < c < f1]
    engine = [str(engine_bin()), "--size", f"{w}x{h}", "--out", f"{ow}x{oh}", "--fps", enc["fps"],
              "--cuts", ",".join(cuts), "--discard", str(f0 - w0)]
    mv = memoryview(bytearray(ow * oh * 6))
    # A segment's encoder flushes its lookahead (~0.6 s/frame of 4K x265 'slow') in the
    # background while the next segment is already being fed, so the GPU never waits on it.
    closing: list[tuple[subprocess.Popen, Path, Path, Segment]] = []

    def reap(block: bool) -> None:
        for item in list(closing):
            e, part, final, seg = item
            if block:
                e.wait()
            if e.poll() is None:
                continue
            closing.remove(item)
            if e.returncode != 0:
                part.unlink(missing_ok=True)
                raise RuntimeError(f"Encoder failed for segment {seg.index}; see {job}/engine.log")
            part.replace(final)
            spf, eta = prog.write(seg.index)
            log(job, f"Segment {seg.index + 1}/{n_segs} done ({prog.done}/{prog.total} frames this run, "
                     f"{spf:.2f} s/frame, ETA {_hours(eta)})")

    with (job / "engine.log").open("ab") as elog:
        d = subprocess.Popen(decode_cmd(info, filters, range_args(plan)), stdout=subprocess.PIPE, stderr=elog)
        s = subprocess.Popen(engine, stdin=d.stdout, stdout=subprocess.PIPE, stderr=elog, bufsize=0)
        d.stdout.close()
        try:
            for seg in group:
                final = seg_path(job, seg.index)
                part = final.with_name(final.name + ".part")
                e = subprocess.Popen(encode_cmd(info, ow, oh, enc["fps"], part, enc["crf"], enc["preset"],
                                                enc["x265_params"]), stdin=subprocess.PIPE, stderr=elog)
                try:
                    for _ in range(seg.frame1 - seg.frame0):
                        if not _read_exact(s.stdout, mv):
                            raise RuntimeError(f"Engine stopped early in segment {seg.index}; see {job}/engine.log")
                        e.stdin.write(mv)
                        prog.tick(seg.index)
                        reap(block=False)
                    e.stdin.close()
                except BaseException:
                    _stop(e, hard=True)
                    part.unlink(missing_ok=True)
                    raise
                reap(block=True)  # at most one encoder flushing at a time
                closing.append((e, part, final, seg))
            if s.stdout.read(1):
                raise RuntimeError("Engine produced more frames than planned")
            if s.wait() != 0 or d.wait() != 0:
                raise RuntimeError(f"Decoder/engine failed ({d.returncode}/{s.returncode}); see {job}/engine.log")
            reap(block=True)
        finally:
            for e, part, _, _ in closing:  # interrupted while flushing: discard
                _stop(e, hard=True)
                part.unlink(missing_ok=True)
            for p in (s, d):
                _stop(p)
            s.stdout.close()


# -------------------------------------------------------------- finalize -----

def finalize(job: Path, output: str | None = None, partial: bool = False) -> Path:
    plan = load_plan(job)
    segs = [Segment(**s) for s in plan["segments"]]
    missing = [s.index for s in segs if not seg_path(job, s.index).exists()]
    trimmed = plan.get("start") is not None
    if missing and partial:
        # Leading run of finished segments only; audio is trimmed to match.
        segs = [s for s in segs if s.index < missing[0]]
        if not segs:
            raise SystemExit("No leading segments finished yet.")
        frames = segs[-1].frame1
        dur = frames / float(Fraction(plan["encode"]["fps"]))
        if plan.get("duration") is not None:
            dur = min(dur, plan["duration"])
        plan = {**plan, "frames": frames, "duration": dur}
        trimmed = True
    elif missing:
        raise SystemExit(f"{len(missing)} segments missing (first: {missing[0]}); run first, or use --partial.")
    total = sum(count_frames(seg_path(job, s.index)) for s in segs)
    if total != plan["frames"]:
        raise SystemExit(f"Encoded {total} frames but plan has {plan['frames']}")
    info = VideoInfo.from_dict(plan["probe"])
    container = plan["encode"]["container"]
    oh = plan["encode"]["height"]
    out = Path(output).expanduser() if output else outputs_dir() / f"{job.name}.apple-{oh}p.{container}"
    out.parent.mkdir(parents=True, exist_ok=True)
    lst = job / "concat.txt"
    lst.write_text("".join(f"file '{seg_path(job, s.index)}'\n" for s in segs))
    offset = 0.0 if plan.get("start") is not None else max(0.0, info.start_time - info.format_start_time)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    if offset > 0.0005:
        cmd += ["-itsoffset", f"{offset:.6f}"]
    cmd += ["-f", "concat", "-safe", "0", "-i", str(lst), *range_args(plan), "-i", plan["source"],
            "-map", "0:v:0", "-map", "1:a?", "-c", "copy", *audio_args(info, container, trimmed),
            "-map_metadata", "1", "-map_chapters", "1"]
    if container == "mov":
        cmd += ["-tag:v", "hvc1", "-movflags", "+faststart"]
    subprocess.run(cmd + [str(out)], check=True)
    meta = {"output": str(out), "source": plan["source"], "range": [plan.get("start"), plan.get("duration")],
            "engine": f"VideoToolbox VTSuperResolutionScaler 4x + Lanczos-3 ({plan.get('engine', '')})",
            "options": plan["options"], "encode": plan["encode"], "frames": plan["frames"],
            "cuts": len(plan["cuts"]), "appleup": plan["appleup"]}
    out.with_name(out.name + ".json").write_text(json.dumps(meta, indent=1) + "\n")
    print(f"Wrote {out}")
    return out


# -------------------------------------------------------------- A/B tools -----

def baseline(src: str, out: str | None, opts: JobOptions) -> Path:
    """Plain Lanczos upscale with identical encoder settings, for A/B comparison."""
    info = probe(src)
    w, h = output_size(info, opts)
    chain = []
    if opts.deinterlace != "off":
        chain.append(f"bwdif=mode={'send_field' if opts.deinterlace == 'field' else 'send_frame'}")
    chain.append(f"scale={w}:{h}:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix={info.sws_matrix}"
                 f":out_color_matrix={info.sws_matrix}:out_range=tv,format=yuv420p10le,setsar=1,{color_filter(info)}")
    rng = {"start": opts.start, "duration": opts.duration}
    rng_s = "" if opts.start is None else "-" + _slug(f"{opts.start:g}s+{opts.duration or 0:g}s")
    dest = (Path(out).expanduser() if out
            else outputs_dir() / f"{_slug(Path(src).stem)}.lanczos{rng_s}.{opts.container}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *range_args(rng), "-i", info.path,
           "-map", "0:v:0", "-map", "0:a?", "-vf", ",".join(chain), "-c:v", "libx265", "-preset", opts.preset,
           "-crf", str(opts.crf), "-x265-params", opts.x265_params, *color_args(info),
           *audio_args(info, opts.container, opts.start is not None)]
    if opts.container == "mov":
        cmd += ["-tag:v", "hvc1", "-movflags", "+faststart"]
    subprocess.run(cmd + [str(dest)], check=True)
    print(f"Wrote {dest}")
    return dest


def compare(inputs: list[str], at: float, out: str | None, crop: str | None = None) -> Path:
    """Side-by-side PNG of the same timestamp; inputs scaled (Lanczos) to the first one's size."""
    if not 2 <= len(inputs) <= 4:
        raise SystemExit("compare takes 2-4 inputs")
    # "file@12.5" = that input's clock is offset: use (at + 12.5) for it.
    offsets = []
    for i, p in enumerate(inputs):
        m = re.fullmatch(r"(.+)@(-?[\d.]+)", p)
        if m and not Path(p).exists():
            inputs[i] = m.group(1)
            offsets.append(float(m.group(2)))
        else:
            offsets.append(0.0)
    first = probe(inputs[0])
    W, H = first.width, first.height
    cw, ch, cx, cy = W, H, 0, 0
    if crop:
        m = re.fullmatch(r"(\d+)x(\d+)\+(\d+)\+(\d+)", crop)
        if not m:
            raise SystemExit("--crop format: WxH+X+Y (in first input's pixels)")
        cw, ch, cx, cy = map(int, m.groups())
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    for p, off in zip(inputs, offsets):
        cmd += ["-ss", f"{at + off:.3f}", "-i", p]
    parts = [f"[{i}:v]scale={W}:{H}:flags=lanczos,setsar=1,crop={cw}:{ch}:{cx}:{cy}[v{i}]"
             for i in range(len(inputs))]
    stack = "".join(f"[v{i}]" for i in range(len(inputs)))
    fc = ";".join(parts) + f";{stack}hstack=inputs={len(inputs)}"
    dest = Path(out).expanduser() if out else outputs_dir() / f"compare-{int(time.time())}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd + ["-filter_complex", fc, "-frames:v", "1", str(dest)], check=True)
    print(f"Wrote {dest}  (left->right: {', '.join(Path(p).name for p in inputs)})")
    return dest


if __name__ == "__main__":  # pragma: no cover
    sys.exit("use: python -m appleup")
