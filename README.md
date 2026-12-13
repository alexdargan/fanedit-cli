# fanedit-cli

Lossless 4K HEVC (**Dolby Vision Profile 8.1 + HDR10**), **DTS-HD MA 5.1**, and **SRT subtitle** cutting, audio-syncing, merging, and A/V verification CLI built with **FFmpeg**, **Python**, and **NumPy** (`-c copy`, zero re-encoding).

Built and tested entirely on a **OnePlus Ace 6 (Snapdragon 8 Elite)** in **Termux (Android `aarch64`)** — remuxing 4K DV/HDR10 + DTS-HD MA 5.1 at ~170x speed.

## Why this approach?

Cutting Open-GOP 4K HEVC Matroska files (where keyframes often have `dts=N/A`) with naive `ffmpeg -ss ... -c copy` causes cluster jumpbacks, dropped keyframes, or cumulative A/V drift:

1. **Keyframe lookup (`ffprobe`)**: reads `pts_time,flags` on `v:0` (`K` packets) without decoding 4K video.
2. **Post-input seek + `-itsoffset`**: cuts `seg_k.mkv` with `-ss` *after* `-i` (`ks - 0.30s`), reads actual `start_time` (`vs`), shifts video back to `0` via `-itsoffset {-vs}` (never re-cutting video with `-ss`), measures residual B-frame offset `v_off` and exact `vdur`.
3. **Aligned audio & per-part mux**: cuts `DTS-HD MA 5.1` (`0:a:0`) from `seg_k.mkv` at `vs - v_off` for `vdur`, muxes into `part_k.mkv` immediately, and joins via a single `concat` list (preventing cumulative `0.08s` drift per cut and avoiding FLAC HW-decoder drops).
4. **Lossless DTS-HD MA silence padding (`autosync.py`)**: wraps raw `.dts` into `.mka` and pads gaps using `0.50s` digital silence (`rms=0.000000`) extracted from the same DTS-HD MA stream (never mixing lossless XLL with lossy `dca`).
5. **Safe SRT shifting**: shifts cues by each part's real `ks_real = ss_t + vs` and `vdur`, skipping subtitle muxing if no cues remain (avoiding empty 0-byte `.srt` errors).
6. **Verification (`verify`)**: checks `DOVI` metadata, full audio decode (`dec_err`), PTS continuity (`pts_gaps`), and optional real A/V sync offset against a reference MKV via **NumPy FFT cross-correlation** + `32x18` frame matching.

## Requirements

- Python 3.10+
- `numpy`
- `ffmpeg` and `ffprobe` in `PATH`

## Usage

### 1. Cut out unwanted segments (`cut`)

    python3 fanedit.py cut -i input.mkv -o output.mkv --remove 50:23-50:37 57:37-59:35

### 2. Detect black ad-break fades (`blackdetect`)

    python3 fanedit.py blackdetect input.mkv

### 3. Merge multiple MKV parts (`merge`)

    python3 fanedit.py merge part1.mkv part2.mkv part3.mkv -o merged.mkv

### 4. Verify DV, audio decode, PTS gaps, and A/V sync (`verify`)

    python3 fanedit.py verify output.mkv
    python3 fanedit.py verify output.mkv --ref source.mkv --at 900

### 5. Lossless DTS-HD MA sync & silence finder (`autosync.py`)

    python3 autosync.py --ref reference.mkv --audio track.dts --out synced.mka

## Verification Proof (OnePlus Ace 6 / Termux)

Real output on a 1h 31m 38s (`12.91 GB`) 4K Dolby Vision Profile 8.1 + DTS-HD MA 5.1 feature edit:

    index=0
    codec_name=hevc
    codec_type=video
    color_transfer=smpte2084
    side_data_type=DOVI configuration record
    dv_profile=8
    rpu_present_flag=1
    index=1
    codec_name=dts
    codec_type=audio
    index=2
    codec_name=subrip
    codec_type=subtitle
    duration=5498.614000
    Summary: DV=OK | dec_err=1 | pts_gaps=7

## Disclaimer
This repository contains automation code only and does not include or distribute any copyrighted media files.
