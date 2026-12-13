#!/usr/bin/env python3
import argparse
import os
import subprocess
import sys

FANEDIT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "fanedit.py"))

EP_CUTS = [
    ("S01E01", "_tmp_e01_a.mkv", [
        "09:01-10:37", "12:40-13:21", "21:01-22:10", "22:57-25:25", "28:04-34:50",
        "36:20-37:05", "38:38-41:24", "42:10-43:34", "46:01-50:42", "51:28-53:26",
        "53:48-54:04", "54:22-54:52", "55:03-55:20", "55:51-end",
    ]),
    ("S01E02", "_tmp_e02.mkv", [
        "00:00-14:22", "16:26-22:04", "22:21-26:22", "26:35-26:40", "27:22-34:08",
        "35:15-40:52", "46:28-46:58", "47:18-50:00", "50:54-end",
    ]),
    ("S01E02", "_tmp_e02_epilogue.mkv", ["00:00-02:15", "03:13-end"]),
    ("S01E03", "_tmp_e03.mkv", ["00:00-07:24", "10:51-12:17", "12:57-37:09", "37:47-41:03", "43:52-44:04", "46:42-end"]),
    ("S01E04", "_tmp_e04.mkv", ["00:00-02:44", "06:57-11:42", "12:08-end"]),
    ("S01E05", "_tmp_e05.mkv", ["00:00-07:05", "09:48-14:29", "15:43-18:30", "21:48-22:23", "23:01-27:45", "29:47-31:07", "33:26-end"]),
    ("S01E06", "_tmp_e06.mkv", ["00:00-41:40", "41:52-end"]),
    ("S01E07", "_tmp_e07.mkv", ["00:00-19:53", "23:59-30:19", "30:42-36:48", "37:19-40:02", "40:16-40:26", "40:40-40:57", "41:46-41:56", "42:01-42:28", "43:19-end"]),
    ("S01E09", "_tmp_e09.mkv", ["00:00-07:41", "08:01-35:32", "38:22-39:01", "46:17-end"]),
    ("S01E10", "_tmp_e10.mkv", ["00:00-01:28", "01:57-02:02", "04:29-34:40", "35:40-end"]),
]

def run(cmd: list[str], cwd: str) -> None:
    subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, check=True)

def main() -> None:
    ap = argparse.ArgumentParser(description="Build The Day of the Jackal S01 feature fan-edit (lossless 4K DV + DTS-HD MA)")
    ap.add_argument("--dir", required=True, help="Directory with S01E01_4K_SYNCED.mkv .. S01E10_4K_SYNCED.mkv")
    ap.add_argument("-o", "--out", default="Jackal_S01_MERGED_FINAL3.mkv")
    args = ap.parse_args()
    wd = os.path.abspath(args.dir)

    needed = sorted({ep for ep, _, _ in EP_CUTS})
    for ep in needed:
        p = os.path.join(wd, f"{ep}_4K_SYNCED.mkv")
        if not os.path.exists(p):
            raise SystemExit(f"Missing synced episode: {p}")

    temps = []
    try:
        for ep, out_name, rem in EP_CUTS:
            temps.append(out_name)
            run([sys.executable, FANEDIT, "cut", "-i", f"{ep}_4K_SYNCED.mkv", "-o", out_name, "--remove", *rem], wd)

        temps.append("_tmp_e01.mkv")
        run([sys.executable, FANEDIT, "cut", "-i", "_tmp_e01_a.mkv", "-o", "_tmp_e01.mkv", "--remove", "29:17-29:28"], wd)

        merge_list = ["_tmp_e01.mkv", "_tmp_e02.mkv", "_tmp_e03.mkv", "_tmp_e04.mkv", "_tmp_e05.mkv", "_tmp_e06.mkv", "_tmp_e07.mkv", "_tmp_e09.mkv", "_tmp_e10.mkv", "_tmp_e02_epilogue.mkv"]
        temps.extend(["_tmp_m0.mkv", "_tmp_m1.mkv", "_tmp_m2.mkv", "_tmp_m3.mkv", "_tmp_sub.srt"])
        run([sys.executable, FANEDIT, "merge", *merge_list, "-o", "_tmp_m0.mkv"], wd)
        run([sys.executable, FANEDIT, "cut", "-i", "_tmp_m0.mkv", "-o", "_tmp_m1.mkv", "--remove", "50:23-50:37"], wd)
        run([sys.executable, FANEDIT, "cut", "-i", "_tmp_m1.mkv", "-o", "_tmp_m2.mkv", "--remove", "57:37-59:35"], wd)
        run([sys.executable, FANEDIT, "cut", "-i", "_tmp_m2.mkv", "-o", "_tmp_m3.mkv", "--remove", "46:01-46:58"], wd)

        sub_p = os.path.join(wd, "_tmp_sub.srt")
        run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", "_tmp_m3.mkv", "-map", "0:s:0", "_tmp_sub.srt"], wd)
        srt_txt = open(sub_p, encoding="utf-8-sig").read().replace("Я надо", "Мне надо")
        open(sub_p, "w", encoding="utf-8").write(srt_txt)

        run([
            "ffmpeg", "-nostdin", "-y", "-v", "error", "-i", "_tmp_m3.mkv", "-i", "_tmp_sub.srt",
            "-map", "0:v:0", "-map", "0:a:0", "-map", "1:s:0", "-c", "copy",
            "-metadata:s:a:0", "language=eng", "-metadata:s:a:0", "title=DTS-HD MA 5.1",
            "-metadata:s:s:0", "language=rus", "-disposition:a:0", "default", "-disposition:s:0", "default", args.out
        ], wd)
        run([sys.executable, FANEDIT, "verify", args.out], wd)
    finally:
        for tf in temps:
            tp = os.path.join(wd, tf)
            if os.path.exists(tp):
                os.remove(tp)

if __name__ == "__main__":
    main()
