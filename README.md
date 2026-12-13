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

## Installation

    pip install .

After installation, `fanedit` is available globally (or run directly via `python3 fanedit.py`).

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

### 6. Build from a JSON preset (`build`)

    fanedit build presets/jackal-s01/preset.example.json
    fanedit build preset.json --dry-run

## Verification Proof (OnePlus Ace 6 / Termux)

Real `ffprobe` + live `RPU` + `MediaInfo` output on the final `1 h 31 min` (`12.0 GiB`, `18.8 Mb/s`) feature edit:

    === FFPROBE ===
    index=0 | hevc (Main 10), 3840x2160, yuv420p10le, 25/1 fps, bt2020 / smpte2084
    DOVI configuration record: dv_profile=8, rpu_present_flag=1, bl_present_flag=1, dv_bl_signal_compatibility_id=1
    index=1 | dts (DTS-HD MA), 48000 Hz, 6 channels (5.1(side))
    index=2 | subrip (UTF-8, Russian)
    duration=5498.614000 | size=12911610134 | bit_rate=18785257
    Summary: DV=OK | dec_err=1 | pts_gaps=7

    === LIVE RPU FRAMES (Start / Mid / End) ===
    @ 100.000000s  -> Dolby Vision RPU Data + Dolby Vision Metadata + Mastering display + CLL
    @ 2699.178000s -> Dolby Vision RPU Data + Dolby Vision Metadata + Mastering display + CLL
    @ 5398.614000s -> Dolby Vision RPU Data + Dolby Vision Metadata + Mastering display + CLL

    === MEDIAINFO ===
    Video : HEVC, Main 10@L5@Main, 3840x2160, 10 bits, BT.2020 PQ
            Dolby Vision, Version 1.0, Profile 8.1, dvhe.08.07, BL+RPU, HDR10 compatible
    Audio : DTS XLL (DTS-HD Master Audio), 6 channels, 48.0 kHz, 24 bits, Lossless
    Text  : UTF-8 (S_TEXT/UTF8), Russian, Default: Yes

### Playback & MediaInfo Screenshots (MX Player / mpvEx)

<img src="assets/proof_0a_sniper_hw.png" width="360" alt="Night Sniper Scene (HW)">
<img src="assets/proof_0b_car_hw.png" width="360" alt="Car Scene (HW)"><br>
<img src="assets/proof_0c_portrait.png" width="360" alt="Close-up HDR Frame">
<img src="assets/proof_1_night_hw.png" width="360" alt="1:16:15 Night HDR (HW)">
<img src="assets/proof_1_night_clean.png" width="360" alt="1:16:15 Night HDR (HW)"><br>
<img src="assets/proof_2_day_hw.png" width="360" alt="1:19:39 Daylight Scene (HW)">
<img src="assets/proof_3_finale_hw.png" width="360" alt="1:31:20 Finale (HW)"><br><br>
<img src="assets/proof_4_mediainfo_video.png" width="48%" alt="MediaInfo Video (Dolby Vision / HDR10)"> <img src="assets/proof_5_mediainfo_audio.png" width="48%" alt="MediaInfo Audio (DTS-HD MA 5.1)">



## Disclaimer
This repository contains automation code only and does not include or distribute any copyrighted media files.
