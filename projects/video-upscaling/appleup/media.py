"""ffprobe/ffmpeg helpers: probing, colour handling, raw-frame decode/encode commands."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path

INTERLACED_ORDERS = {"tt", "bb", "tb", "bt"}
STANDARD_RATES = [Fraction(24000, 1001), Fraction(24), Fraction(25), Fraction(30000, 1001), Fraction(30),
                  Fraction(48), Fraction(50), Fraction(60000, 1001), Fraction(60), Fraction(100),
                  Fraction(120000, 1001), Fraction(120)]
# ffprobe colour_space -> swscale matrix name
SWS_MATRIX = {"bt709": "bt709", "smpte170m": "smpte170m", "bt470bg": "bt470", "fcc": "fcc",
              "smpte240m": "smpte240m", "bt2020nc": "bt2020", "bt2020c": "bt2020"}
# Audio codecs QuickTime (.mov) plays when stream-copied; anything else becomes lossless ALAC.
MOV_AUDIO = {"aac", "alac", "mp3", "ac3", "eac3", "pcm_s16le", "pcm_s16be", "pcm_s24le", "pcm_s24be",
             "pcm_s32le", "pcm_s32be", "pcm_f32le", "pcm_f32be"}


def require_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"{tool} not found on PATH")


@dataclass
class VideoInfo:
    path: str
    codec: str
    width: int              # decoded (post-autorotate) storage width
    height: int
    display_width: int      # after SAR, used for output aspect
    display_height: int
    pix_fmt: str
    bit_depth: int
    fps: str                # rational string used for decoding/encoding
    vfr: bool
    interlaced: bool
    field_order: str
    rotation: int
    sar: str
    color_space: str
    color_primaries: str
    color_transfer: str
    color_range: str
    sws_matrix: str
    hdr: bool
    start_time: float
    format_start_time: float
    duration: float
    audio_streams: int
    nb_frames_hint: int | None
    audio_codecs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "VideoInfo":
        return cls(**d)


def _frac(s: str | None) -> Fraction | None:
    if not s or s in ("0/0", "N/A"):
        return None
    try:
        f = Fraction(s)
    except (ValueError, ZeroDivisionError):
        return None
    return f if f > 0 else None


def _snap_rate(rate: Fraction) -> Fraction:
    best = min(STANDARD_RATES, key=lambda r: abs(float(r) - float(rate)))
    return best if abs(float(best) - float(rate)) / float(rate) < 0.005 else rate.limit_denominator(1001)


def _bit_depth(pix_fmt: str) -> int:
    for depth in (16, 14, 12, 10, 9):
        if f"p{depth}" in pix_fmt or f"{depth}le" in pix_fmt or f"{depth}be" in pix_fmt:
            return depth
    return 8


def _rotation(stream: dict) -> int:
    for sd in stream.get("side_data_list", []) or []:
        if "rotation" in sd:
            try:
                return int(round(float(sd["rotation"]))) % 360
            except (TypeError, ValueError):
                pass
    tag = (stream.get("tags") or {}).get("rotate")
    return int(tag) % 360 if tag and tag.lstrip("-").isdigit() else 0


def probe(path: str | Path) -> VideoInfo:
    require_tools()
    path = str(Path(path).expanduser().resolve())
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams",
                          "-show_format", path], check=True, capture_output=True, text=True).stdout
    data = json.loads(out)
    streams = data.get("streams", [])
    videos = [s for s in streams if s.get("codec_type") == "video"
              and not (s.get("disposition") or {}).get("attached_pic")]
    if not videos:
        raise RuntimeError(f"No video stream in {path}")
    v = videos[0]
    fmt = data.get("format", {})

    r_rate = _frac(v.get("r_frame_rate"))
    avg_rate = _frac(v.get("avg_frame_rate"))
    vfr = bool(r_rate and avg_rate and abs(float(r_rate) - float(avg_rate)) / float(avg_rate) > 0.002)
    rate = _snap_rate(avg_rate) if vfr else (r_rate or avg_rate)
    if rate is None:
        raise RuntimeError("Could not determine frame rate")

    rotation = _rotation(v)
    w, h = int(v["width"]), int(v["height"])
    if rotation in (90, 270):
        w, h = h, w
    sar = _frac(v.get("sample_aspect_ratio")) or Fraction(1)
    if rotation in (90, 270):
        sar = 1 / sar
    disp_w, disp_h = (round(w * sar), h) if sar >= 1 else (w, round(h / sar))

    cs = v.get("color_space") or "unknown"
    matrix = SWS_MATRIX.get(cs) or ("bt709" if min(w, h) >= 720 else "smpte170m")
    transfer = v.get("color_transfer") or "unknown"
    field_order = v.get("field_order") or "unknown"
    nb = v.get("nb_frames")
    audio = [s.get("codec_name", "?") for s in streams if s.get("codec_type") == "audio"]
    return VideoInfo(
        path=path, codec=v.get("codec_name", "?"), width=w, height=h,
        display_width=int(disp_w), display_height=int(disp_h),
        pix_fmt=v.get("pix_fmt", "?"), bit_depth=_bit_depth(v.get("pix_fmt", "")),
        fps=f"{rate.numerator}/{rate.denominator}", vfr=vfr,
        interlaced=field_order in INTERLACED_ORDERS, field_order=field_order, rotation=rotation,
        sar=f"{sar.numerator}:{sar.denominator}", color_space=cs,
        color_primaries=v.get("color_primaries") or "unknown", color_transfer=transfer,
        color_range=v.get("color_range") or "unknown", sws_matrix=matrix,
        hdr=transfer in ("smpte2084", "arib-std-b67"),
        start_time=float(v.get("start_time") or 0.0),
        format_start_time=float(fmt.get("start_time") or 0.0),
        duration=float(v.get("duration") or fmt.get("duration") or 0.0),
        audio_streams=len(audio), nb_frames_hint=int(nb) if nb and str(nb).isdigit() else None,
        audio_codecs=audio,
    )


# ---------------------------------------------------------------- decode -----

def decode_filters(info: VideoInfo, deinterlace: str = "off", fps: str | None = None,
                   start_frame: int = 0, end_frame: int | None = None,
                   size: tuple[int, int] | None = None, pix_fmt: str = "rgb48le") -> str:
    """Decode chain shared by the scene pass and the engine, so frame indices always agree."""
    chain = []
    if deinterlace == "frame":
        chain.append("bwdif=mode=send_frame:parity=auto:deint=all")
    elif deinterlace == "field":
        chain.append("bwdif=mode=send_field:parity=auto:deint=all")
    if fps:
        chain.append(f"fps={fps}")
    if start_frame > 0 or end_frame is not None:
        trim = [f"start_frame={start_frame}"] if start_frame > 0 else []
        trim += [f"end_frame={end_frame}"] if end_frame is not None else []
        chain.append(f"trim={':'.join(trim)},setpts=PTS-STARTPTS")
    in_range = "pc" if info.color_range == "pc" else "tv"
    scale = f"scale=in_color_matrix={info.sws_matrix}:in_range={in_range}"
    if size:
        scale = f"scale=w={size[0]}:h={size[1]}:in_color_matrix={info.sws_matrix}:in_range={in_range}"
        scale += ":flags=area"
    else:
        scale += ":flags=accurate_rnd+full_chroma_int+full_chroma_inp"
    chain.append(scale)
    chain.append(f"format={pix_fmt}")
    return ",".join(chain)


def decode_cmd(info: VideoInfo, filters: str, input_args: list[str] | tuple = ()) -> list[str]:
    """``input_args``: input-side options such as ``-ss``/``-t`` for test ranges."""
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *input_args, "-i", info.path,
            "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", filters, "-fps_mode", "passthrough",
            "-f", "rawvideo", "pipe:1"]


# ---------------------------------------------------------------- encode -----

def color_tags(info: VideoInfo) -> dict[str, str]:
    """Output colour tags: the source's, or BT.709 for untagged HD (matching the decode matrix)."""
    hd = info.sws_matrix == "bt709"
    tags = {"range": "tv",
            "colorspace": info.color_space if info.color_space != "unknown" else (
                "bt709" if hd else "smpte170m")}
    if info.color_primaries != "unknown" or hd:
        tags["color_primaries"] = info.color_primaries if info.color_primaries != "unknown" else "bt709"
    if info.color_transfer != "unknown" or hd:
        tags["color_trc"] = info.color_transfer if info.color_transfer != "unknown" else "bt709"
    return tags


def color_filter(info: VideoInfo) -> str:
    """ffmpeg 8 tags the stream from frame properties and ignores -color_primaries/-color_trc
    output options (verified: they came out 'unknown'), so set them in the filter chain."""
    return "setparams=" + ":".join(f"{k}={v}" for k, v in color_tags(info).items())


def color_args(info: VideoInfo) -> list[str]:
    names = {"range": "-color_range", "colorspace": "-colorspace", "color_primaries": "-color_primaries",
             "color_trc": "-color_trc"}
    return [x for k, v in color_tags(info).items() for x in (names[k], v)]


def encode_cmd(info: VideoInfo, width: int, height: int, fps: str, out: Path, crf: int,
               preset: str, x265_params: str) -> list[str]:
    """rgb48le frames on stdin -> x265 10-bit 4:2:0 Matroska segment."""
    to_yuv = (f"scale=out_color_matrix={info.sws_matrix}:out_range=tv:"
              f"flags=accurate_rnd+full_chroma_int,format=yuv420p10le,setsar=1,{color_filter(info)}")
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{width}x{height}", "-framerate", fps,
            "-i", "pipe:0", "-vf", to_yuv, "-c:v", "libx265", "-preset", preset, "-crf", str(crf),
            "-x265-params", x265_params, *color_args(info), "-f", "matroska", str(out)]


def audio_args(info: VideoInfo, container: str, trimmed: bool) -> list[str]:
    """Copy audio untouched where possible. Trimmed ranges are re-encoded losslessly
    (sample-accurate; a stream copy would start at the packet before the cut)."""
    if container == "mkv":
        return ["-c:a", "flac" if trimmed else "copy"]
    if trimmed or any(c not in MOV_AUDIO for c in info.audio_codecs):
        return ["-c:a", "alac"]
    return ["-c:a", "copy"]


def count_frames(path: Path) -> int:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
                          "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(path)],
                         check=True, capture_output=True, text=True).stdout.strip()
    return int(out.split(",")[0])
