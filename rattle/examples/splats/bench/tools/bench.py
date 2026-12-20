#!/usr/bin/env python3
"""Benchmark driver (see ../run_bench.sh for the usual entry point).

For every scene/camera: make sure the refsplat reference image exists, run every
renderer (common CLI: PROG scene.splt cams.cams CAM out.ppm REPEAT) with all threads
and with one thread, parse "<name>: total best X ms median Y ms" from stderr, compare
the image with the reference, and print a markdown table (also written as CSV/MD).

Threads are controlled through OMP_NUM_THREADS and THREADS (both are set).
"""
import argparse
import csv
import os
import re
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from imgdiff import compare  # noqa: E402
from splatio import read_ppm  # noqa: E402

TOTAL_RE = re.compile(r"total\s+best\s+([\d.]+) ms\s+median\s+([\d.]+) ms")
STAGE_RE = re.compile(r"^\S+:\s+(\S+)\s+best\s+([\d.]+) ms\s+median\s+([\d.]+) ms", re.M)


def ncams(path):
    with open(path, "rb") as f:
        return struct.unpack_from("<I", f.read(12), 8)[0]


def run(cmd, env, timeout):
    t = time.time()
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stderr, time.time() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/home/user/splat-work")
    ap.add_argument("--scenes", nargs="*", default=[
        "synth_small", "synth_big", "bicycle", "knock-community-hall", "hornedlizard",
        "saint-germain-villas"])
    ap.add_argument("--cams", default="0,1", help="camera indices, or 'all'")
    ap.add_argument("--repeat", type=int, default=7)
    ap.add_argument("--slow-repeat", type=int, default=3)
    ap.add_argument("--threads", default="4,1")
    ap.add_argument("--timeout", type=float, default=1800)
    ap.add_argument("--invocations", type=int, default=2,
                    help="process invocations per non-slow system (lowest median kept)")
    ap.add_argument("--no-pin", action="store_true",
                    help="do not pin 1-thread runs to CPU 0 with taskset")
    ap.add_argument("--out", default=None, help="prefix for .csv/.md results")
    ap.add_argument("systems", nargs="+",
                    help="NAME=PATH[:slow] renderer binaries following the common CLI")
    a = ap.parse_args()

    W = a.work
    refbin = os.path.join(W, "bin", "refsplat")
    outdir = os.path.join(W, "bench_out")
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(os.path.join(W, "refs"), exist_ok=True)
    systems = []
    for s in a.systems:
        name, path = s.split("=", 1)
        slow = path.endswith(":slow")
        if slow:
            path = path[:-5]
        systems.append((name, os.path.abspath(path), slow))
    threads = [int(t) for t in a.threads.split(",")]
    rows = []
    hdr = ["scene", "cam", "system", "threads", "best_ms", "median_ms", "max_err", "mean_err",
           "psnr", "px_gt1", "load1", "stages"]
    print("| " + " | ".join(hdr) + " |")
    print("|" + "---|" * len(hdr))
    sys.stdout.flush()
    for sc in a.scenes:
        splt = os.path.join(W, "scenes", sc + ".splt")
        cams = os.path.join(W, "scenes", sc + ".cams")
        if not os.path.exists(splt):
            print(f"# missing scene {sc}", file=sys.stderr)
            continue
        cl = range(ncams(cams)) if a.cams == "all" else [int(c) for c in a.cams.split(",")]
        for c in cl:
            if c >= ncams(cams):
                continue
            ref = os.path.join(W, "refs", f"{sc}_{c}.ppm")
            if not os.path.exists(ref):
                rc, err, _ = run([refbin, splt, cams, str(c), ref], os.environ.copy(), a.timeout)
                open(ref[:-4] + ".log", "w").write(err)
            R = read_ppm(ref)
            for name, path, slow in systems:
                for th in threads:
                    env = os.environ.copy()
                    env["OMP_NUM_THREADS"] = str(th)
                    env["THREADS"] = str(th)
                    out = os.path.join(outdir, f"{sc}_{c}_{name}_{th}.ppm")
                    rep = a.slow_repeat if slow else a.repeat
                    load1 = "%.2f" % os.getloadavg()[0]
                    cmd = [path, splt, cams, str(c), out, str(rep)]
                    if th == 1 and not a.no_pin:
                        # some systems spawn hardware_concurrency() threads regardless
                        cmd = ["taskset", "-c", "0"] + cmd
                    # Fast systems are invoked several times and the invocation with the lowest
                    # median is kept: other tenants of this 4-vCPU VM come and go.
                    best = None
                    for _ in range(1 if slow else a.invocations):
                        try:
                            rc, err, _ = run(cmd, env, a.timeout)
                        except subprocess.TimeoutExpired:
                            rc, err = -1, "timeout"
                        m = TOTAL_RE.search(err)
                        if rc == 0 and m and (best is None or float(m.group(2)) < best[0]):
                            best = (float(m.group(2)), rc, err)
                        if best is None:
                            best = (float("inf"), rc, err)
                    _, rc, err = best
                    m = TOTAL_RE.search(err)
                    if rc != 0 or not m:
                        row = [sc, c, name, th, "FAIL", "", "", "", "", "", load1,
                               err.strip()[-200:].replace("\n", " ")]
                    else:
                        stages = ";".join(f"{n}={md}" for n, b, md in STAGE_RE.findall(err)
                                          if n != "total")
                        r = compare(read_ppm(out), R)
                        if r is None:
                            e = ["size", "", "", ""]
                        else:
                            d = r[0]
                            e = [d["max"], "%.4f" % d["mean"], "%.2f" % d["psnr"],
                                 d["over_tol_pixels"]]
                        row = [sc, c, name, th, m.group(1), m.group(2)] + e + [load1, stages]
                    rows.append(row)
                    print("| " + " | ".join(str(x) for x in row) + " |")
                    sys.stdout.flush()
    if a.out:
        with open(a.out + ".csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(hdr)
            w.writerows(rows)
        with open(a.out + ".md", "w") as f:
            f.write("| " + " | ".join(hdr) + " |\n|" + "---|" * len(hdr) + "\n")
            for r in rows:
                f.write("| " + " | ".join(str(x) for x in r) + " |\n")


if __name__ == "__main__":
    main()
