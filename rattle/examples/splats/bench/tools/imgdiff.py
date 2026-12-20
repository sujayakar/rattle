#!/usr/bin/env python3
"""Compare two binary PPM images.

Prints: max abs byte diff, mean abs diff, PSNR (dB, 8-bit), number of pixels
with any channel differing, and the number differing by more than --tol.
Exit code: 0 if max diff <= --max and PSNR >= --psnr (and sizes match), else 1.

Usage: imgdiff.py a.ppm b.ppm [--max 255] [--psnr 0] [--tol 1] [--heat out.ppm] [--json]
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splatio import read_ppm, write_ppm  # noqa: E402


def compare(a, b, tol=1):
    if a.shape != b.shape:
        return None
    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
    mse = float(np.mean(d.astype(np.float64) ** 2))
    pix = d.max(axis=2)
    return dict(
        max=int(d.max()),
        mean=float(d.mean()),
        psnr=float("inf") if mse == 0 else 10 * math.log10(255.0 ** 2 / mse),
        diff_pixels=int((pix > 0).sum()),
        over_tol_pixels=int((pix > tol).sum()),
        pixels=int(pix.size),
    ), d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--max", type=int, default=255, help="fail if max abs diff exceeds this")
    ap.add_argument("--psnr", type=float, default=0.0, help="fail if PSNR below this")
    ap.add_argument("--tol", type=int, default=1, help="count pixels differing by more than this")
    ap.add_argument("--heat", help="write |a-b|*16 as a PPM")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    A, B = read_ppm(a.a), read_ppm(a.b)
    r = compare(A, B, a.tol)
    if r is None:
        print(f"size mismatch: {A.shape} vs {B.shape}")
        return 1
    res, d = r
    ok = res["max"] <= a.max and res["psnr"] >= a.psnr
    res["ok"] = ok
    if a.heat:
        write_ppm(a.heat, np.clip(d * 16, 0, 255).astype(np.uint8))
    if a.json:
        print(json.dumps(res))
    else:
        print("max %d  mean %.4f  psnr %.2f dB  diff_px %d  >tol_px %d  of %d  %s" % (
            res["max"], res["mean"], res["psnr"], res["diff_pixels"], res["over_tol_pixels"],
            res["pixels"], "OK" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
