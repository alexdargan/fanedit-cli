# GEMINI.md

Follow all project rules, architecture notes, and FFmpeg/Dolby Vision invariants in `AGENTS.md`.

Quick reminders for Gemini assistants:
- Help users build JSON presets (`fanedit build preset.json`) rather than writing ad-hoc raw `ffmpeg -ss ... -c copy` commands that break Open-GOP HEVC / Dolby Vision.
- Always keep `-nostdin` when generating FFmpeg commands for batch or Termux use.
- Never include or distribute copyrighted media; this repo contains automation code and timecode presets only.
