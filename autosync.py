#!/usr/bin/env python3
import argparse
import os
import subprocess
import numpy as np


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def read_pcm(path: str, ss: float = 0.0, dur: float | None = None, sr: int = 8000) -> np.ndarray:
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if ss > 0:
        fast = max(0.0, ss - 2.0)
        if fast > 0:
            cmd += ["-ss", f"{fast:.3f}"]
        cmd += ["-i", path]
        if ss - fast > 0:
            cmd += ["-ss", f"{ss - fast:.3f}"]
    else:
        cmd += ["-i", path]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-vn", "-sn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout, np.float32).astype(np.float64)
    return x


def find_digital_silence(mka_path: str, sr: int = 8000, win_s: float = 0.50) -> float:
    pcm = read_pcm(mka_path, 0.0, 600.0, sr=sr)
    w = int(win_s * sr)
    for i in range(0, max(1, len(pcm) - w), int(0.1 * sr)):
        rms = float(np.sqrt(np.mean(pcm[i:i + w] ** 2)))
        if rms < 1e-6:
            return i / sr
    raise RuntimeError("No pure digital silence block found in first 600s")


def fft_offset(ref_pcm: np.ndarray, seg_pcm: np.ndarray, sr: int = 8000) -> float:
    r = ref_pcm - ref_pcm.mean()
    s = seg_pcm - seg_pcm.mean()
    n = 1 << int(np.ceil(np.log2(len(r) + len(s))))
    cc = np.fft.irfft(np.fft.rfft(r, n) * np.conj(np.fft.rfft(s, n)), n)[:len(r) - len(s) + 1]
    cs = np.cumsum(np.insert(r ** 2, 0, 0))
    en = np.sqrt(np.maximum(cs[len(s):] - cs[:-len(s)], 1e-9)) * np.linalg.norm(s)
    return int(np.argmax(cc / en)) / sr


def main() -> None:
    parser = argparse.ArgumentParser(description="Lossless DTS-HD MA silence finder & FFT sync tool")
    parser.add_argument("--ref", required=True, help="Reference video/audio file")
    parser.add_argument("--audio", required=True, help="Target .dts or .mka audio track")
    parser.add_argument("--out", required=True, help="Output synced .mka file")
    parser.add_argument("--probe-at", type=float, default=60.0, help="Timestamp (s) to measure initial offset")
    args = parser.parse_args()

    src_mka = "_tmp_src.mka"
    sil_mka = "_tmp_sil.mka"
    temps = [src_mka, sil_mka, "_tmp_sync.txt"]
    try:
        if args.audio.lower().endswith(".dts"):
            print("Wrapping .dts into indexed .mka...", flush=True)
            run(["ffmpeg", "-nostdin", "-y", "-v", "warning", "-i", args.audio, "-c:a", "copy", src_mka])
        else:
            src_mka = args.audio

        sil_t = find_digital_silence(src_mka)
        print(f"Found DTS-HD MA digital silence (rms=0.000000) at {sil_t:.2f}s", flush=True)
        run(["ffmpeg", "-nostdin", "-y", "-v", "warning", "-i", src_mka, "-ss", f"{sil_t:.3f}", "-t", "0.500", "-c:a", "copy", sil_mka])

        ref_pcm = read_pcm(args.ref, max(0.0, args.probe_at - 15.0), 40.0)
        seg_pcm = read_pcm(src_mka, args.probe_at, 10.0)
        match_in_ref = max(0.0, args.probe_at - 15.0) + fft_offset(ref_pcm, seg_pcm)
        shift = match_in_ref - args.probe_at
        print(f"Detected offset @ {args.probe_at:.1f}s: {shift:+.3f}s", flush=True)

        if shift > 0.05:
            n_sil = int(round(shift / 0.5))
            with open("_tmp_sync.txt", "w", encoding="utf-8") as f:
                for _ in range(n_sil):
                    f.write(f"file '{sil_mka}'\n")
                f.write(f"file '{src_mka}'\n")
            run(["ffmpeg", "-nostdin", "-y", "-v", "warning", "-f", "concat", "-safe", "0", "-i", "_tmp_sync.txt", "-c:a", "copy", args.out])
        elif shift < -0.05:
            run(["ffmpeg", "-nostdin", "-y", "-v", "warning", "-i", src_mka, "-ss", f"{-shift:.3f}", "-c:a", "copy", args.out])
        else:
            run(["ffmpeg", "-nostdin", "-y", "-v", "warning", "-i", src_mka, "-c:a", "copy", args.out])
        print(f"Done: {args.out}")
    finally:
        for tmp in temps:
            if tmp != args.audio and os.path.exists(tmp):
                os.remove(tmp)


if __name__ == "__main__":
    main()
