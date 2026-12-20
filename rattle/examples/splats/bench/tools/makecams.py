#!/usr/bin/env python3
"""Make orbit cameras (.cams) that look at the content of a .splt scene.

The target is the opacity-weighted median of the Gaussian centres (or --target);
the orbit radius is --dist times the robust scene extent (or --radius).

Usage:
  makecams.py scene.splt out.cams --up 0 -1 0 [--n 4] [--width 1920 --height 1080]
              [--fovy 50] [--dist 1.0] [--elev 20] [--target x y z] [--radius r]
              [--eye x y z ...]   (explicit eyes instead of an orbit; repeatable)
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splatio import make_cam, read_splt, write_cams  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("splt")
    ap.add_argument("out")
    ap.add_argument("--up", type=float, nargs=3, default=(0, 0, 1))
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fovy", type=float, default=50.0)
    ap.add_argument("--dist", type=float, default=1.0, help="orbit radius / scene extent")
    ap.add_argument("--radius", type=float, help="absolute orbit radius")
    ap.add_argument("--elev", type=float, default=20.0, help="elevation in degrees")
    ap.add_argument("--azim0", type=float, default=0.0, help="first azimuth (degrees)")
    ap.add_argument("--target", type=float, nargs=3)
    ap.add_argument("--target-up", type=float, default=0.0,
                    help="shift target along up by this fraction of the extent")
    ap.add_argument("--eye", type=float, nargs=3, action="append")
    ap.add_argument("--bg", type=float, nargs=3, default=(0, 0, 0))
    a = ap.parse_args()

    s = read_splt(a.splt)
    up = np.asarray(a.up, float); up /= np.linalg.norm(up)
    pos = s["pos"].astype(np.float64)
    w = s["opacity"] > 0.5
    core = pos[w] if w.sum() > 100 else pos
    ext = float(np.linalg.norm(np.percentile(core, 95, 0) - np.percentile(core, 5, 0))) / 2
    target = np.asarray(a.target, float) if a.target else np.median(core, 0)
    target = target + a.target_up * ext * up
    R = a.radius if a.radius else a.dist * ext
    # orthonormal basis around up
    e1 = np.cross(up, [1.0, 0, 0])
    if np.linalg.norm(e1) < 1e-3:
        e1 = np.cross(up, [0, 1.0, 0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(up, e1)
    cams = []
    if a.eye:
        for e in a.eye:
            cams.append(make_cam(e, target, a.width, a.height, a.fovy, up, a.bg))
    else:
        el = np.radians(a.elev)
        for i in range(a.n):
            az = np.radians(a.azim0) + 2 * np.pi * i / a.n
            d = np.cos(el) * (np.cos(az) * e1 + np.sin(az) * e2) + np.sin(el) * up
            cams.append(make_cam(target + R * d, target, a.width, a.height, a.fovy, up, a.bg))
    write_cams(a.out, cams)
    print(f"target {target.tolist()} extent {ext:.4g} radius {R:.4g}; wrote {len(cams)} cams")


if __name__ == "__main__":
    main()
