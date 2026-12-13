import sys
import json
import shutil
#!/usr/bin/env python3
import argparse
import os
import re
import subprocess
import numpy as np


def parse_time(val: str) -> float:
    parts = [float(p) for p in val.strip().split(":")]
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Invalid time format: {val}")


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def probe_val(args: list[str]) -> str:
    return subprocess.check_output(["ffprobe", "-v", "error"] + args, text=True).strip()


def find_keyframes(path: str, t_start: float, t_end: float) -> list[float]:
    a = max(0.0, t_start - 4.0)
    b = t_end + 4.0
    out = probe_val([
        "-read_intervals", f"{a:.2f}%{b:.2f}",
        "-select_streams", "v:0",
        "-show_entries", "packet=pts_time,flags",
        "-of", "csv=p=0", path,
    ])
    kfs = []
    for line in out.splitlines():
        ps = line.split(",")
        if len(ps) >= 2 and "K" in ps[1]:
            try:
                kfs.append(float(ps[0]))
            except ValueError:
                pass
    return sorted(set(kfs))


def snap_kf(path: str, target: float) -> float:
    if target <= 0.0:
        return 0.0
    kfs = find_keyframes(path, target, target)
    if not kfs:
        return target
    return min(kfs, key=lambda k: abs(k - target))


def parse_srt(path: str):
    def p_t(s: str) -> float:
        h, m, r = s.split(":")
        sec, ms = r.replace(",", ".").split(".")
        return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms) / 1000.0

    txt = open(path, encoding="utf-8", errors="replace").read().strip()
    cues = []
    for b in re.split(r"\r?\n\s*\r?\n", txt):
        lines = b.splitlines()
        if len(lines) >= 2 and "-->" in lines[1]:
            a, c = [x.strip() for x in lines[1].split("-->")]
            cues.append((p_t(a), p_t(c), "\n".join(lines[2:])))
    return cues


def fmt_srt_t(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def has_subs(path: str) -> bool:
    out = probe_val(["-select_streams", "s", "-show_entries", "stream=index", "-of", "csv=p=0", path])
    return bool(out.strip())


def cmd_cut(args: argparse.Namespace) -> None:
    removes: list[tuple[float, float | None]] = []
    for r in args.remove:
        if "-" not in r:
            raise SystemExit(f"Invalid range '{r}'. Expected START-END (e.g. 50:23-50:37 or 55:51-end).")
        a, b = r.split("-", 1)
        st = parse_time(a)
        en = None if b.strip().lower() in ("end", "eof") else parse_time(b)
        if en is not None and en <= st:
            raise SystemExit(f"Range end must be greater than start: {r}")
        removes.append((st, en))
    removes.sort(key=lambda x: (x[0], float("inf") if x[1] is None else x[1]))

    keeps: list[tuple[float, float | None]] = []
    cur: float | None = 0.0
    for st, en in removes:
        if cur is None:
            break
        if st > cur:
            keeps.append((cur, st))
        if en is None:
            cur = None
        else:
            cur = max(cur, en)
    if cur is not None:
        keeps.append((cur, None))

    sub_cues = []
    if has_subs(args.input):
        run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", args.input, "-map", "0:s:0", "_src.srt"])
        sub_cues = parse_srt("_src.srt")

    temps: list[str] = ["_src.srt", "_out.srt", "_plist.txt"]
    parts: list[str] = []
    out_subs = []
    t_acc = 0.0

    try:
        for k, (st, en) in enumerate(keeps):
            ks = snap_kf(args.input, st)
            ke = snap_kf(args.input, en) if en is not None else None
            seg, vk, ak, pk = f"_seg_{k}.mkv", f"_v_{k}.mkv", f"_a_{k}.mka", f"_part_{k}.mkv"
            temps.extend([seg, vk, ak, pk])
            parts.append(pk)

            print(f"[{k + 1}/{len(keeps)}] Cutting {ks:.2f}s .. {'EOF' if ke is None else f'{ke:.2f}s'}", flush=True)
            if ks == 0.0:
                ss_t = 0.0
                cmd = ["ffmpeg", "-nostdin", "-y", "-v", "warning", "-stats", "-i", args.input]
                if ke is not None:
                    cmd += ["-to", f"{ke + 1.0:.3f}"]
                cmd += ["-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-avoid_negative_ts", "make_zero", seg]
                run(cmd)
            else:
                ss_t = max(0.0, ks - 0.30)
                cmd = ["ffmpeg", "-nostdin", "-y", "-v", "warning", "-stats", "-i", args.input, "-ss", f"{ss_t:.3f}"]
                if ke is not None:
                    cmd += ["-t", f"{(ke - ss_t) + 1.0:.3f}"]
                cmd += ["-map", "0:v:0", "-map", "0:a:0", "-c", "copy", "-avoid_negative_ts", "make_zero", seg]
                run(cmd)

            vs = float(probe_val(["-select_streams", "v:0", "-show_entries", "stream=start_time", "-of", "default=nw=1:nk=1", seg]) or 0.0)
            ks_real = ss_t + vs

            v_cmd = ["ffmpeg", "-nostdin", "-y", "-v", "warning", "-itsoffset", f"{-vs:.6f}", "-i", seg]
            if ke is not None:
                v_cmd += ["-t", f"{max(0.1, ke - ks_real):.6f}"]
            v_cmd += ["-map", "0:v:0", "-c:v", "copy", vk]
            run(v_cmd)

            v_pts_out = probe_val(["-read_intervals", "%+1", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", vk])
            v_off = float(v_pts_out.splitlines()[0]) if v_pts_out else 0.0
            vdur = float(probe_val(["-show_entries", "format=duration", "-of", "default=nw=1:nk=1", vk]))

            a_ss = max(0.0, vs - v_off)
            run([
                "ffmpeg", "-nostdin", "-y", "-v", "warning",
                "-i", seg, "-ss", f"{a_ss:.6f}", "-t", f"{vdur:.6f}",
                "-map", "0:a:0", "-c:a", "copy", ak,
            ])

            run([
                "ffmpeg", "-nostdin", "-y", "-v", "warning",
                "-i", vk, "-i", ak, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", pk,
            ])

            seg_end = ks_real + vdur
            for c_st, c_en, c_txt in sub_cues:
                if c_en > ks_real and c_st < seg_end:
                    ns = max(0.0, c_st - ks_real) + t_acc
                    ne = min(vdur, c_en - ks_real) + t_acc
                    if ne > ns:
                        out_subs.append((ns, ne, c_txt))
            t_acc += vdur

        with open("_plist.txt", "w", encoding="utf-8") as f:
            for p in parts:
                f.write(f"file '{p}'\n")

        if out_subs:
            with open("_out.srt", "w", encoding="utf-8") as f:
                for i, (ns, ne, txt) in enumerate(out_subs, 1):
                    f.write(f"{i}\n{fmt_srt_t(ns)} --> {fmt_srt_t(ne)}\n{txt}\n\n")
            run([
                "ffmpeg", "-nostdin", "-y", "-v", "warning", "-stats",
                "-f", "concat", "-safe", "0", "-i", "_plist.txt", "-i", "_out.srt",
                "-map", "0:v:0", "-map", "0:a:0", "-map", "1:s:0", "-c", "copy",
                "-disposition:a:0", "default", "-disposition:s:0", "default", args.output,
            ])
        else:
            run([
                "ffmpeg", "-nostdin", "-y", "-v", "warning", "-stats",
                "-f", "concat", "-safe", "0", "-i", "_plist.txt",
                "-map", "0", "-c", "copy", "-disposition:a:0", "default", args.output,
            ])
        print(f"Done: {args.output}")
    finally:
        for tmp in temps:
            if os.path.exists(tmp):
                os.remove(tmp)


def cmd_blackdetect(args: argparse.Namespace) -> None:
    p = subprocess.run(
        [
            "ffmpeg", "-nostdin", "-i", args.input,
            "-vf", f"blackdetect=d={args.duration}:pix_th={args.pix_th}",
            "-an", "-sn", "-f", "null", "-",
        ],
        stderr=subprocess.PIPE,
        text=True,
    )
    for line in p.stderr.splitlines():
        if "black_start:" in line:
            print(line.strip())


def cmd_merge(args: argparse.Namespace) -> None:
    try:
        with open("_plist.txt", "w", encoding="utf-8") as f:
            for path in args.inputs:
                safe = path.replace("'", "'\\''")
                f.write(f"file '{safe}'\n")
        run([
            "ffmpeg", "-nostdin", "-y", "-v", "warning", "-stats",
            "-f", "concat", "-safe", "0", "-i", "_plist.txt",
            "-map", "0", "-c", "copy",
            "-metadata:s:a:0", f"language={args.audio_lang}",
            "-metadata:s:a:0", f"title={args.audio_title}",
            "-metadata:s:s:0", f"language={args.sub_lang}",
            "-disposition:a:0", "default", "-disposition:s:0", "default",
            args.output,
        ])
        print(f"Done: {args.output}")
    finally:
        if os.path.exists("_plist.txt"):
            os.remove("_plist.txt")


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
    return x - x.mean()


def read_luma_pts(path: str, ss: float = 0.0, dur: float = 2.0):
    cmd = ["ffmpeg", "-nostdin"]
    if ss > 0:
        cmd += ["-ss", f"{ss:.2f}"]
    cmd += ["-copyts", "-i", path, "-to", f"{ss + dur:.2f}", "-an", "-sn", "-vf", "scale=32:18,format=gray,showinfo", "-f", "rawvideo", "-"]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    pts = [float(m.group(1)) for m in re.finditer(r"pts_time:([0-9.]+)", p.stderr.decode("utf-8", "ignore"))]
    n = min(len(pts), len(p.stdout) // (32 * 18))
    frames = np.frombuffer(p.stdout[:n * 32 * 18], np.uint8).reshape(n, 32 * 18).mean(axis=1)
    return np.array(pts[:n]), frames


def cmd_verify(args: argparse.Namespace) -> None:
    info = probe_val([
        "-show_entries", "format=duration:stream=index,codec_type,codec_name,color_transfer:stream_side_data",
        "-of", "default=nw=1", args.input,
    ])
    print(info)
    dv_ok = "DOVI configuration record" in info

    err = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", args.input, "-map", "0:a:0", "-f", "null", "-"], stderr=subprocess.PIPE, text=True).stderr
    dec_err = len([l for l in err.splitlines() if l.strip()])

    apkt = probe_val(["-select_streams", "a:0", "-show_entries", "packet=pts_time,duration_time", "-of", "csv=p=0", args.input]).splitlines()
    prev_p = prev_d = None
    gaps = 0
    for line in apkt:
        ps = line.split(",")
        if len(ps) < 2:
            continue
        try:
            p_t, d_t = float(ps[0]), float(ps[1])
        except ValueError:
            continue
        if prev_p is not None and (p_t - prev_p < -0.005 or p_t - prev_p > prev_d + 0.15):
            gaps += 1
        prev_p, prev_d = p_t, d_t

    print(f"Summary: DV={'OK' if dv_ok else 'NO'} | dec_err={dec_err} | pts_gaps={gaps}")

    if args.ref:
        mp, mf = read_luma_pts(args.input, args.at, 1.5)
        t_exact = float(mp[0])
        sp, sf = read_luma_pts(args.ref, max(0.0, args.at - 15.0), 30.0)
        k = min(8, len(mf))
        best_v = min(range(len(sf) - k), key=lambda j: float(np.mean(np.abs(sf[j:j + k] - mf[:k]))))
        v_t = float(sp[best_v])

        seg_a = read_pcm(args.input, t_exact, 6.0)
        ref_a = read_pcm(args.ref, max(0.0, v_t - 10.0), 25.0)
        n = 1 << int(np.ceil(np.log2(len(ref_a) + len(seg_a))))
        cc = np.fft.irfft(np.fft.rfft(ref_a, n) * np.conj(np.fft.rfft(seg_a, n)), n)[:len(ref_a) - len(seg_a) + 1]
        cs = np.cumsum(np.insert(ref_a ** 2, 0, 0))
        en = np.sqrt(np.maximum(cs[len(seg_a):] - cs[:-len(seg_a)], 1e-9)) * np.linalg.norm(seg_a)
        a_t = max(0.0, v_t - 10.0) + int(np.argmax(cc / en)) / 8000.0
        print(f"Sync check @ {t_exact:.1f}s: AV_shift={a_t - v_t:+.3f}s")



def cmd_build(args: argparse.Namespace) -> None:
    preset_path = os.path.abspath(args.preset)
    base_dir = os.path.dirname(preset_path)
    with open(preset_path, encoding="utf-8") as f:
        cfg = json.load(f)

    work_dir = cfg.get("work_dir", "build_parts")
    if not os.path.isabs(work_dir):
        work_dir = os.path.join(base_dir, work_dir)
    if not args.dry_run:
        os.makedirs(work_dir, exist_ok=True)

    output_path = cfg["output"]
    if not os.path.isabs(output_path):
        output_path = os.path.join(base_dir, output_path)

    parts = []
    for idx, item in enumerate(cfg.get("sources", []), 1):
        inp = item["input"]
        if not os.path.isabs(inp):
            inp = os.path.join(base_dir, inp)
        ranges = item.get("remove") or []
        if ranges:
            part_name = item.get("output") or f"part_{idx:02d}.mkv"
            part_out = part_name if os.path.isabs(part_name) else os.path.join(work_dir, part_name)
            cmd = [sys.executable, __file__, "cut", "-i", inp, "-o", part_out, "--remove", *ranges]
            print("+", " ".join(cmd))
            if not args.dry_run:
                subprocess.run(cmd, check=True)
            parts.append(part_out)
        else:
            parts.append(inp)

    if len(parts) > 1:
        cmd = [sys.executable, __file__, "merge", *parts, "-o", output_path]
        print("+", " ".join(cmd))
        if not args.dry_run:
            subprocess.run(cmd, check=True)
    elif len(parts) == 1 and parts[0] != output_path:
        print(f"+ copy {parts[0]} -> {output_path}")
        if not args.dry_run:
            shutil.copy2(parts[0], output_path)

    if cfg.get("verify", True):
        cmd = [sys.executable, __file__, "verify", output_path]
        print("+", " ".join(cmd))
        if not args.dry_run:
            subprocess.run(cmd, check=True)

def main() -> None:
    parser = argparse.ArgumentParser(description="Lossless 4K DV/HDR + DTS-HD MA fan-edit CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_cut = sub.add_parser("cut", help="Remove time ranges safely on Open-GOP MKV")
    p_cut.add_argument("-i", "--input", required=True)
    p_cut.add_argument("-o", "--output", required=True)
    p_cut.add_argument("--remove", nargs="+", required=True, help="Ranges to remove, e.g. 50:23-50:37")
    p_cut.set_defaults(func=cmd_cut)

    p_bd = sub.add_parser("blackdetect", help="Find black fade intervals")
    p_bd.add_argument("input")
    p_bd.add_argument("--duration", type=float, default=0.25)
    p_bd.add_argument("--pix-th", type=float, default=0.15)
    p_bd.set_defaults(func=cmd_blackdetect)

    p_merge = sub.add_parser("merge", help="Concatenate multiple MKV files")
    p_merge.add_argument("inputs", nargs="+")
    p_merge.add_argument("-o", "--output", required=True)
    p_merge.add_argument("--audio-lang", default="eng")
    p_merge.add_argument("--audio-title", default="DTS-HD MA 5.1")
    p_merge.add_argument("--sub-lang", default="rus")
    p_merge.set_defaults(func=cmd_merge)

    p_ver = sub.add_parser("verify", help="Verify DV, audio decode, PTS gaps, and optional A/V sync")
    p_ver.add_argument("input")
    p_ver.add_argument("--ref", help="Optional reference MKV for FFT A/V sync check")
    p_ver.add_argument("--at", type=float, default=60.0, help="Timestamp (s) in input for sync check")
    p_ver.set_defaults(func=cmd_verify)

    p_build = sub.add_parser("build", help="Build full fan-edit from a JSON preset")
    p_build.add_argument("preset", help="Path to preset.json")
    p_build.add_argument("--dry-run", action="store_true", help="Print commands without executing")
    p_build.set_defaults(func=cmd_build)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
