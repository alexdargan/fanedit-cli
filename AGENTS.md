# AGENTS.md — AI Assistant Guide for fanedit-cli

## Project Overview
`fanedit-cli` is a lossless 4K HEVC (Dolby Vision Profile 8.1 + HDR10), DTS-HD MA 5.1, and SRT subtitle cutting, syncing, merging, and verification CLI built with Python 3.10+, FFmpeg, FFprobe, and NumPy. Designed and tested on Termux (Android aarch64) as well as standard Linux/macOS/Windows environments.

## Repository Map
- `fanedit.py` — main CLI (`cut`, `blackdetect`, `merge`, `verify`, `build`, entry point `fanedit:main`)
- `autosync.py` — lossless DTS-HD MA silence padding and NumPy FFT A/V offset finder
- `presets/jackal-s01/` — example fan-edit preset (`build_s01.py`, `preset.example.json`, `README.md`)
- `pyproject.toml` / `requirements.txt` — packaging (`pip install .`)
- `.github/workflows/ci.yml` — FFmpeg + CLI smoke test

## Critical Engineering Invariants (Do Not Break)
1. **Never move `-ss` before `-i` in `cut`:** Open-GOP 4K HEVC MKV files often have `dts=N/A` on keyframes. Post-input seek (`-ss` after `-i`) combined with `-itsoffset {-vs}` is required to prevent cluster jumpbacks, dropped keyframes, and cumulative A/V drift.
2. **Never split video and audio into separate `concat` pipelines on pre-merged files:** Always cut all streams together (`-map 0 -c copy`) when editing already-merged MKVs, or internal PTS gaps will collapse and desync audio.
3. **Preserve lossless DTS-HD MA (XLL):** Never mix lossy `dca` frames into a DTS-HD MA stream; use digital silence extracted from the same XLL stream (`autosync.py`).
4. **Preserve Dolby Vision RPU & safe SRT muxing:** Verify `dv_profile=8` / `rpu_present_flag=1` and live RPU frames after changes; skip empty `.srt` files rather than muxing 0-byte subtitles.

## How to Help Users
- **Creating a new fan-edit:** Help the user write a JSON preset compatible with `fanedit build preset.json` (see `presets/jackal-s01/preset.example.json`) and test first with `--dry-run`.
- **Verifying edits:** Run `fanedit verify output.mkv` (and `--ref source.mkv --at <sec>` for FFT A/V sync checks).
- **Testing code changes:** Run the FFmpeg smoke test from `.github/workflows/ci.yml` (`cut`, `merge`, `verify`, `build`).
