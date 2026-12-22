# video-upscaling

1080p → 4K upscaling of concert videos with **Apple's built-in VideoToolbox super-resolution**
(`VTSuperResolutionScaler`: machine-learning, 4×, temporal), run locally on `mac-mini-64`
(M4 Pro, macOS 26+). Free, no third-party model weights; the ~66 MB model is managed by macOS.

## Why Apple's model (tested 2026-12-04 on `Ten Words Test.mov`, first 10.23 s)

| | Speed (M4 Pro) | 1 h of 60 fps | Consistency with source* | Fine detail vs Lanczos |
| --- | --- | --- | --- | --- |
| Lanczos (plain resize) | real time | minutes | 50.1 dB | 1.0× |
| BasicVSR++ c128 (open model, removed) | 41 s/frame | ~100 days | 50.0 dB | 1.2× |
| **Apple VT SR (this project)** | **0.70 s/frame** | **~2 days** | 37.5 dB | **2.0×** |

\* Each 4K output Lanczos-downscaled back to 1080p and compared with the source (luma, bias removed).

Apple's output looked best (crispest, cleanest) and is the only practical option of the
three. Trade-off, knowingly accepted: it partly redraws edges and textures (e.g. knit
patterns), cleans noise, dims highlights slightly and shifts flat tones, so it's less
literally faithful than a plain resize. Nothing invented outright was seen (faces, text
intact). This is *not* MetalFX spatial scaling (`fx-upscale`), which is a non-ML
game upscaler.

## Setup (done)

```bash
cd ~/JARVIS/projects/video-upscaling
scripts/setup.sh    # venv (numpy, pillow) + build tools/applesr.swift + Apple model + doctor
bin/appleup doctor  # macOS, ffmpeg/libx265, engine binary (stale check), model status
```

## Usage

```bash
A=bin/appleup; SRC=~/Movies/concert.mp4
$A probe "$SRC"                                     # interlaced? VFR? HDR? colour tags?
$A upscale "$SRC"                                   # plan + run + finalize -> outputs/<name>.apple-2160p.mov
```

Long files, step by step (Ctrl-C/TERM safe; re-running `run` resumes at the next unfinished segment):

```bash
$A plan "$SRC" --name concert                       # scene pass, segment plan, time estimate
(nohup $A run concert > /dev/null 2>&1 &)           # background; progress in jobs/concert/run.log
$A status concert                                   # frames done, s/frame, ETA
$A finalize concert                                 # concat + source audio -> outputs/concert.apple-2160p.mov
$A finalize concert --partial -o preview.mov        # leading finished segments only
```

Try a section first: `--start 120 --duration 30` (pick dark, strobe-heavy, fast-moving
footage). A/B tools: `$A baseline "$SRC" --start 120 --duration 30` (Lanczos with identical
encode), `$A compare A.mov B.mov --at 5 --crop 1280x720+1280+720` (PNG), and
`.venv/bin/python scripts/compare_video.py A.mov B.mov -o cmp.mp4 --labels Lanczos Apple
--size 960x1080 --zoom 2 --window 0:X,Y` (labelled side-by-side video, 1:1 or nearest-neighbour zoom).

Options: `--target 3840x2160` or `--scale 2` (default 2× display size, max 4× source);
`--container mov|mkv` (mov default: plays in QuickTime, `hvc1`; non-QuickTime audio becomes
lossless ALAC. mkv: any audio copied untouched); `--crf 16 --preset slow`;
`--deinterlace field|frame`; `--cuts FILE`; `--segment-seconds 20`; `--warmup 30`.

## Speed and disk (measured)

- Engine 0.70 s/frame; end-to-end 0.75–0.8 s/frame (x265 `slow` at 4K costs 0.59 s/frame
  of CPU in parallel). 1 h of 60 fps ≈ 46 h; 30 fps ≈ 23 h. Busy oMLX on the GPU: ~1.3× slower.
- Output ≈ 5 MB per second of video at CRF 16 → ~18 GB per hour. Finalize needs the same
  again (segments + final); delete `jobs/<name>/` afterwards.

## Pipeline

1. **Probe**: rotation, SAR, VFR, interlacing, bit depth, colour matrix/range, HDR. Refuses
   interlaced input unless `--deinterlace`. Apple accepts video frames up to 1920×1080.
2. **Scene pass** (128×72 thumbnails, same decode chain so frame indices match): a cut needs
   a large change that persists ≥2 frames and doesn't match the pre-change frames, so
   strobes and flashes aren't cuts. Stored in `plan.json`.
3. **Segments** (~20 s, the resume unit) snap to a nearby cut when there is one.
4. **Decode** (ffmpeg) → 16-bit RGB with explicit source matrix/range.
5. **Engine** (`tools/applesr.swift`, built to `~/Movies/video-upscaling/bin/applesr`):
   Apple SR 4× (half-float RGBA, previous frame + previous output as temporal context;
   state reset at every cut) → antialiased Lanczos-3 to the target (8K never leaves the
   engine) → 16-bit RGB. Each frame is drained in its own autorelease pool for multi-day runs.
6. **Encode** per segment: x265 10-bit 4:2:0, CRF 16, `slow`, `aq-mode=3` (bits to dark
   scenes), `no-sao` (keeps texture). Colour tags set via `setparams` (ffmpeg 8 ignores
   `-color_primaries/-color_trc` output options). A finished segment's encoder flushes in
   the background while the next one is fed, so the GPU doesn't wait.
7. **Finalize**: concat (stream copy), source audio/metadata/chapters, A/V offset preserved,
   frame count verified, provenance JSON next to the output.

**Resume warm-up:** temporal state runs straight through segment boundaries; only a resumed
run starting mid-shot re-runs up to `--warmup` (30) earlier frames without output. Measured
vs an uninterrupted run: cold restart 40 dB on the first frame, 8 frames 54 dB, 30 frames at
the run-to-run noise floor (~56.5 dB; Apple's GPU output isn't bit-deterministic).

## Layout

- Code (this folder, backed up): `appleup/` package, `bin/appleup`, `tools/applesr.swift`,
  `scripts/` (`setup.sh`, `build.sh`, `compare_video.py`), `tests/`. `.venv/` excluded by name.
- Data (not backed up): `~/Movies/video-upscaling/` (`APPLEUP_HOME` overrides): `bin/applesr`,
  `jobs/<name>/` (`plan.json`, `segments/`, `run.log`, `engine.log`, `progress.json`), `outputs/`.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -t .   # 13 tests, ~25 s
```

Segment/warm-up/cut logic, decode/audio args, the Swift resampler vs a numpy reference
(`applesr --bypass`, ≤1 LSB), `--discard`, and a real end-to-end job on a synthetic clip
(plan → partial run → partial finalize → mid-shot resume with warm-up → finalize; checks
frames, size, 10-bit, `hvc1`, BT.709 tags, audio, and content vs source on both sides of a cut).

## Not yet verified

- Real concert lighting: dark scenes, haze, strobes, LED walls, crowds (cut threshold, noise cleanup).
- HDR (iPhone HLG/PQ) and interlaced sources end-to-end.
- A full multi-hour run (memory over days; the autorelease pool is the guard).
