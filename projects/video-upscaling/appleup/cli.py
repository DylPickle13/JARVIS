"""Command-line interface: ``bin/appleup <command>``."""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from .config import DEFAULTS, SWIFT_SOURCE, data_root, engine_bin, jobs_dir


def _job_path(arg: str) -> Path:
    p = Path(arg).expanduser()
    return p if p.is_dir() else jobs_dir() / arg


def _size(s: str) -> tuple[int, int]:
    w, h = s.lower().split("x")
    return int(w), int(h)


def add_job_opts(p: argparse.ArgumentParser, planning: bool = True) -> None:
    s = p.add_argument_group("source")
    s.add_argument("--start", type=float, help="test range start (seconds)")
    s.add_argument("--duration", type=float, help="test range length (seconds)")
    s.add_argument("--deinterlace", choices=["off", "frame", "field"], default="off")
    if planning:
        s.add_argument("--allow-interlaced", action="store_true")
        s.add_argument("--cut-threshold", type=float, default=DEFAULTS["cut_threshold"])
        s.add_argument("--cut-persist", type=int, default=DEFAULTS["cut_persist"])
        s.add_argument("--cuts", dest="cuts_file", help="file with cut frame numbers (overrides detection)")
    o = p.add_argument_group("output")
    o.add_argument("--scale", type=float, default=DEFAULTS["scale"], help="x display size (default 2)")
    o.add_argument("--target", type=_size, help="explicit WxH, e.g. 3840x2160 (max 4x the source)")
    o.add_argument("--crf", type=int, default=DEFAULTS["crf"])
    o.add_argument("--preset", default=DEFAULTS["preset"])
    o.add_argument("--x265-params", default=DEFAULTS["x265_params"])
    o.add_argument("--container", choices=["mov", "mkv"], default=DEFAULTS["container"],
                   help="mov plays in QuickTime (default); mkv copies any audio codec untouched")
    if planning:
        o.add_argument("--segment-seconds", type=float, default=DEFAULTS["segment_seconds"])
        o.add_argument("--warmup", type=int, default=DEFAULTS["warmup"],
                       help="frames re-run before a resumed mid-shot segment (temporal state)")
        p.add_argument("--name", help="job name (default: input file stem)")


def opts_from(a: argparse.Namespace):
    from .runner import JobOptions
    keys = JobOptions.__dataclass_fields__
    return JobOptions(**{k: v for k, v in vars(a).items() if k in keys})


def cmd_doctor(a) -> int:
    from .runner import engine_check
    ok = True
    print(f"data root: {data_root()}")
    mac = platform.mac_ver()[0]
    good = bool(mac) and int(mac.split(".")[0]) >= 26
    print(f"macOS {mac or '?'}: {'ok' if good else 'Apple SR needs macOS 26+'}")
    ok &= good
    for tool in ("ffmpeg", "ffprobe"):
        print(f"{tool}: {shutil.which(tool) or 'MISSING'}")
        ok &= bool(shutil.which(tool))
    if shutil.which("ffmpeg"):
        enc = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        print(f"libx265: {'yes' if 'libx265' in enc else 'MISSING'}")
        ok &= "libx265" in enc
    try:
        import numpy
        print(f"numpy {numpy.__version__}")
    except ImportError:
        print("numpy: MISSING; run scripts/setup.sh")
        ok = False
    exe = engine_bin()
    if exe.exists():
        stale = SWIFT_SOURCE.stat().st_mtime > exe.stat().st_mtime
        print(f"engine: {exe}{' (STALE: source is newer; run scripts/build.sh)' if stale else ''}")
        ok &= not stale
    good, msg = engine_check(1920, 1080, 3840, 2160)
    print(f"engine check: {msg}")
    ok &= good
    try:
        root = data_root() if data_root().exists() else Path.home()
        print(f"free disk: {shutil.disk_usage(root).free / 1e9:.0f} GB")
    except OSError:
        pass
    return 0 if ok else 1


def cmd_model(a) -> int:
    from .runner import engine_check
    good, msg = engine_check(1920, 1080, 3840, 2160, download=a.download)
    print(msg)
    return 0 if good else 1


def cmd_probe(a) -> int:
    from .media import probe
    from .runner import JobOptions, warnings_for
    info = probe(a.input)
    print(json.dumps(info.to_dict(), indent=1))
    for w in warnings_for(info, JobOptions()):
        print(f"[warn] {w}")
    return 0


def cmd_plan(a) -> int:
    from .runner import create_plan
    create_plan(a.input, opts_from(a), overwrite=a.replan)
    return 0


def cmd_run(a) -> int:
    from .runner import run
    done = run(_job_path(a.job), a.max_segments, a.nice)
    return 0 if done or a.max_segments else 2


def cmd_finalize(a) -> int:
    from .runner import finalize
    finalize(_job_path(a.job), a.output, a.partial)
    return 0


def cmd_upscale(a) -> int:
    from .runner import create_plan, finalize, run
    job = create_plan(a.input, opts_from(a), overwrite=a.replan)
    if run(job, None, a.nice):
        finalize(job, a.output)
        return 0
    return 2


def cmd_status(a) -> int:
    from .runner import status
    print(json.dumps(status(_job_path(a.job)), indent=1))
    return 0


def cmd_baseline(a) -> int:
    from .runner import baseline
    baseline(a.input, a.output, opts_from(a))
    return 0


def cmd_compare(a) -> int:
    from .runner import compare
    compare(a.inputs, a.at, a.output, a.crop)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="appleup",
                                description="1080p -> 4K upscaling with Apple VideoToolbox super-resolution")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="check macOS, ffmpeg/x265, engine binary and Apple's model").set_defaults(
        func=cmd_doctor)

    m = sub.add_parser("model", help="show (or --download) Apple's super-resolution model")
    m.add_argument("--download", action="store_true")
    m.set_defaults(func=cmd_model)

    pr = sub.add_parser("probe", help="inspect a source video")
    pr.add_argument("input")
    pr.set_defaults(func=cmd_probe)

    pl = sub.add_parser("plan", help="probe + scene pass + segment plan (no upscaling)")
    pl.add_argument("input")
    pl.add_argument("--replan", action="store_true", help="discard an existing job of the same name")
    add_job_opts(pl)
    pl.set_defaults(func=cmd_plan)

    r = sub.add_parser("run", help="process pending segments of a job (Ctrl-C safe, resumable)")
    r.add_argument("job")
    r.add_argument("--max-segments", type=int, help="stop after N segments (benchmarking)")
    r.add_argument("--nice", type=int, default=10)
    r.set_defaults(func=cmd_run)

    f = sub.add_parser("finalize", help="concat segments + source audio")
    f.add_argument("job")
    f.add_argument("-o", "--output")
    f.add_argument("--partial", action="store_true",
                   help="finalize only the leading finished segments (audio trimmed to match)")
    f.set_defaults(func=cmd_finalize)

    u = sub.add_parser("upscale", help="plan + run + finalize")
    u.add_argument("input")
    u.add_argument("-o", "--output")
    u.add_argument("--replan", action="store_true")
    u.add_argument("--nice", type=int, default=10)
    add_job_opts(u)
    u.set_defaults(func=cmd_upscale)

    st = sub.add_parser("status", help="job progress")
    st.add_argument("job")
    st.set_defaults(func=cmd_status)

    b = sub.add_parser("baseline", help="Lanczos upscale with identical encode settings (A/B reference)")
    b.add_argument("input")
    b.add_argument("-o", "--output")
    add_job_opts(b, planning=False)
    b.set_defaults(func=cmd_baseline)

    c = sub.add_parser("compare", help="side-by-side PNG of 2-4 videos at a timestamp")
    c.add_argument("inputs", nargs="+")
    c.add_argument("--at", type=float, required=True, help="seconds")
    c.add_argument("--crop", help="WxH+X+Y in the first input's pixels (100%% crop)")
    c.add_argument("-o", "--output")
    c.set_defaults(func=cmd_compare)

    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
