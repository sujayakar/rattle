#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Regression scenes: inputs on which a renderer has been outside its contract, and tame variants.

They were all tame when written. `Tame` (model/specs/Tame.antt) has since gained `Modest`
(|scale|·fx, fy ≤ 2¹⁵ and |pos|·fx, fy, |shift|·fx, fy ≤ 2²³), which needle, loud, dim and far
fail; UNTAME lists them. `check` runs each tame scene as is, and each untame one twice: as is,
where the demo must refuse it, and with the demo's `--untamed`, where its pixels are still checked
against the bytes the spec allows, as a robustness test outside every contract.

needle, loud and dim have no tame variant: their mechanism is m.x as a plain f64 sum, off by up to
2⁻⁵²·|pos|, and an end-on needle that turns that into α through scale·fx/z². With |pos| ≤ 4096
and scale·fx ≤ 2¹⁵ the same construction moves α by about 10⁻⁷ (a trial with fx = 8, scale·fx =
2¹⁵ and pos 2²⁰, outside Tame, gave 3·10⁻⁵; at 4096 that is 256 times less), inside even plain's
ε = 10⁻⁶. far's mechanism has the tame variant farmodest.

Each scene is one Gaussian and one 64 x 64 camera, given here bit for bit (f32), with the bytes
that `picture (strict tolerance)` allows at a few pixels. The allowed bytes were computed by an
exact evaluator of the spec (rational arithmetic, exp and sqrt to 80 digits; see
plain/NOTES.md, "Conditioning"), for both tolerances in use: 1/1000000 (plain) and 1/1000 (fast).

  tile    a thin splat whose last tile the reference's tile range misses; pixel (48, 32) is
          2.1 pixels from its centre, alpha 0.105.
  eye     a camera whose rotation is a rotation only to within 1/1024, and a Gaussian at its eye
          -Rᵀt; the spec's view direction is Rᵀm, which is well defined.
  needle  the end-on needle: m.x is 1.1e-10 after 4096 - 4096 cancels, and an f64 rounding of
          m.x by 2⁻⁴¹ moves alpha by 2 % (plain/NOTES.md, top).
  loud    the needle with colour 1156 and background -672, so that its alpha error of 1.9e-3
          (more than fast's tolerance) moves the light by 3.5 while the spec allows 1.8. fast's
          `render` hands a negative background to plain; the demo runs fast's stages directly.
  dim     the needle of plain/NOTES.md's alpha error 3.0e-3 with background 0 and colour 2.28, so
          that fast's `render` itself (no fallback) draws it: with m as a plain f64 sum, fast
          gives 162 at (31, 32), where 159..161 is allowed at 1/1000.
  far     a side-on needle (scale 2875) whose centre is 4.1e7 pixels left of the picture and
          2.7e7 below it, crossing it; colour 0.79 on background 0.032, so fast's `render` itself
          draws it. fast chooses the vectors a splat reaches by f32 arithmetic on the centre line
          (raster.rt, `draw_all`): x - x0 and s dy are each 4e7, and their f32 sum is 3.5 pixels
          off, so fast leaves out the vectors of (48, 8), alpha 0.55, and draws the background.
  farmodest  far's mechanism as far as `Modest` lets it go: a side-on needle with scale·fx just
          under 2¹⁵, whose centre is 1.3·10⁵ pixels from the picture (fast's far route, `far` ≥
          256), crossing it with alpha up to 0.46. A `Modest` splat reaches at most about
          2¹⁵/0.2·√(2 ln 255) ≈ 5.5·10⁵ pixels, so a centre 4·10⁷ pixels off, as in far, can no
          longer reach the picture; at 1.3·10⁵ the f32 line is off by about 2⁻⁶ pixel, not 3.5.
  bright  a wide Gaussian (alpha 0.99, colour 1/2) over a background of 4.5, above the 4 that
          fast's `develop` is proved for: `render` hands it to plain (`declines`).
  edge    the same with background 3.99, just below 4, which fast's `render` draws itself.

usage:
  cex.py write DIR                     write DIR/NAME.splt and DIR/NAME.cams
  cex.py check DEMO RENDERER [DIR]     run `DEMO RENDERER NAME.splt NAME.cams 0 out.ppm 1` on each
                                       scene and check the named pixels (exit 1 on a miss)
RENDERER is plain (tolerance 1/1000000) or fast (1/1000); --tolerance 6 or 3 overrides it.
"""
import os
import struct
import subprocess
import sys
import tempfile


def f(bits):
    return struct.unpack("<f", struct.pack("<I", bits))[0]


IDENTITY = ((0x3F800000, 0, 0), (0, 0x3F800000, 0), (0, 0, 0x3F800000))

# name: (degree, camera, gaussian, {pixel: {exponent of tolerance: (lowest, highest) byte}})
# camera: w, h, (fx, fy, cx, cy), rows of R, t, background; gaussian: pos, scale, rot, opacity,
# sh coefficients. All as f32 bit patterns.
SCENES = {
    "tile": (
        0,
        (64, 64, (0x42800000, 0x42800000, 0x42000000, 0x42020000), IDENTITY, (0, 0, 0), (0, 0, 0)),
        ((0x40100000, 0, 0x41200000), (0x3E03F07B, 0, 0), (0x3F800000, 0, 0, 0), 0x3F800000,
         [(0x3FE2DFC5, 0x3FE2DFC5, 0x3FE2DFC5)]),
        {(48, 32): {6: (26, 27), 3: (26, 28)}},
    ),
    "eye": (
        1,
        (64, 64, (0x42800000, 0x42800000, 0x42000000, 0x42000000),
         ((0x3F800000, 0, 0), (0, 0x3F800000, 0), (0, 0, 0x3F800800)), (0, 0, 0xC5000000), (0, 0, 0)),
        ((0, 0, 0x45000800), (0x3C23D70A, 0x3C23D70A, 0x3C23D70A), (0x3F800000, 0, 0, 0), 0x3F800000,
         [(0, 0, 0)] * 4),
        {(31, 31): {6: (89, 90), 3: (89, 91)}},
    ),
    "needle": (
        0,
        (64, 64, (0x47800000, 0x47800000, 0x42000000, 0x42000000),
         ((0, 0x3F7FFFFF, 0x39F91000), (0, 0, 0x3F800000), (0x3F800000, 0, 0)), (0xC5800000, 0xBF0390C0, 0),
         (0, 0, 0)),
        ((0x3E500000, 0x45800000, 0x3F0390C0), (0x45800000, 0, 0), (0x3F800000, 0, 0, 0), 0x3F800000,
         [(0x43680000, 0x43680000, 0x43680000)]),
        {(34, 31): {6: (241, 242), 3: (224, 255)}, (34, 32): {6: (241, 242), 3: (224, 255)}},
    ),
    "loud": (
        0,
        (64, 64, (0x47800000, 0x47800000, 0x4200DF35, 0x41FBFADA),
         ((0, 0x3F7FFFFF, 0x39F91000), (0, 0, 0x3F800000), (0x3F800000, 0, 0)), (0xC5800000, 0xBF0390C0, 0),
         (0xC427FCF3, 0xC427FCF3, 0xC427FCF3)),
        ((0x3E4FF000, 0x45800000, 0x3F0390C0), (0x45800000, 0, 0), (0x3F7FFFFC, 0, 0, 0), 0x3F800000,
         [(0x45800000, 0x45800000, 0x45800000)]),
        {(33, 31): {6: (0, 0), 3: (0, 0)}, (33, 32): {6: (0, 0), 3: (0, 0)}},
    ),
    "dim": (
        0,
        (64, 64, (0x47800000, 0x47800000, 0x41FD9B18, 0x4201F0B2),
         ((0x37793445, 0x3F7FFFFF, 0x3A5B632D), (0, 0, 0x3F800000), (0x3F800000, 0, 0)), (0xC5800000, 0xBE955C7E, 0),
         (0, 0, 0)),
        ((0x3E4E5604, 0x45800000, 0x3E955C7E), (0x45800000, 0, 0), (0x3F800000, 0, 0, 0), 0x3F800000,
         [(0x408CE1DF, 0x408CE1DF, 0x408CE1DF)]),
        {(31, 32): {6: (160, 161), 3: (159, 161)}, (30, 32): {6: (13, 14), 3: (12, 15)}},
    ),
    "far": (
        0,
        (64, 64, (0x462B50FC, 0x462B50FC, 0x42074A2A, 0x4174356B),
         ((0xBF7712A0, 0xBE8607DA, 0), (0x3E8607DA, 0xBF7712A0, 0), (0, 0, 0x3F800000)), (0xC428C5D3, 0x43DEE1CC, 0),
         (0x3D04FFEE, 0x3D04FFEE, 0x3D04FFEE)),
        ((0x44400F67, 0xC37D7EB2, 0x3EBA8599), (0x4533A8DB, 0, 0), (0x3F7CC19A, 0, 0, 0xBE227E83), 0x3F3B3197,
         [(0x3F842D6A, 0x3F842D6A, 0x3F842D6A)]),
        {(48, 8): {6: (114, 115), 3: (113, 116)}, (49, 8): {6: (46, 47), 3: (46, 48)}},
    ),
    "farmodest": (
        0,
        (64, 64, (0x46C4F33B, 0x46C4F33B, 0x426B2813, 0x4215FD95),
         ((0x3F03B447, 0xBF5B85B0, 0), (0x3F5B85B0, 0x3F03B447, 0), (0, 0, 0x3F800000)), (0x3DF4BF8A, 0x3F045A73, 0),
         (0x3E278151, 0x3E278151, 0x3E278151)),
        ((0x3F013BC9, 0x3E276E1D, 0x3E8A5F12), (0x3FA6608D, 0, 0), (0x3F7CDE88, 0, 0, 0x3E1FA818), 0x3F24641D,
         [(0x3FC7CD39, 0x3FC7CD39, 0x3FC7CD39)]),
        {(39, 7): {6: (132, 133), 3: (132, 134)}, (42, 26): {6: (45, 46), 3: (45, 47)}},
    ),
    "bright": (
        0,
        (64, 64, (0x42800000, 0x42800000, 0x42000000, 0x42000000), IDENTITY, (0, 0, 0),
         (0x40900000, 0x40900000, 0x40900000)),
        ((0, 0, 0x41200000), (0x42C80000, 0x42C80000, 0x42C80000), (0x3F800000, 0, 0, 0), 0x3F800000,
         [(0, 0, 0)]),
        {(32, 32): {6: (137, 138), 3: (136, 140)}, (5, 60): {6: (137, 138), 3: (136, 140)}},
    ),
    "edge": (
        0,
        (64, 64, (0x42800000, 0x42800000, 0x42000000, 0x42000000), IDENTITY, (0, 0, 0),
         (0x407F5C29, 0x407F5C29, 0x407F5C29)),
        ((0, 0, 0x41200000), (0x42C80000, 0x42C80000, 0x42C80000), (0x3F800000, 0, 0, 0), 0x3F800000,
         [(0, 0, 0)]),
        {(32, 32): {6: (136, 137), 3: (135, 138)}, (5, 60): {6: (136, 137), 3: (135, 138)}},
    ),
}


# The scenes that fail `plain::check` under the current `Tame`, all by `Modest`: needle, loud
# and dim have |pos|·fx = 2²⁸ and |scale|·fx = 2²⁸; far has |scale|·fx ≈ 3.1·10⁷.
UNTAME = {"needle", "loud", "dim", "far"}


def write(directory):
    os.makedirs(directory, exist_ok=True)
    for name, (degree, cam, g, _) in SCENES.items():
        w, h, (fx, fy, cx, cy), rows, t, bg = cam
        with open(os.path.join(directory, name + ".cams"), "wb") as out:
            out.write(b"CAMS0001" + struct.pack("<I", 1) + struct.pack("<II", w, h))
            out.write(struct.pack("<4f", f(fx), f(fy), f(cx), f(cy)))
            for row, ti in zip(rows, t):
                out.write(struct.pack("<4f", *(f(x) for x in row), f(ti)))
            out.write(struct.pack("<3f", *(f(x) for x in bg)))
        pos, scale, rot, opacity, sh = g
        assert len(sh) == (degree + 1) ** 2
        vals = [f(x) for x in list(pos) + list(scale) + list(rot) + [opacity]]
        for c in sh:
            vals += [f(x) for x in c]
        with open(os.path.join(directory, name + ".splt"), "wb") as out:
            out.write(b"SPLT0001" + struct.pack("<II", 1, degree))
            out.write(struct.pack("<%df" % len(vals), *vals))


def read_ppm(path):
    data = open(path, "rb").read()
    head = data.split(maxsplit=4)
    assert head[0] == b"P6"
    w, h = int(head[1]), int(head[2])
    return w, data[len(data) - 3 * w * h:]


def check(demo, renderer, directory, exponent):
    write(directory)
    misses = 0
    for name, (_, _, _, pixels) in SCENES.items():
        out = os.path.join(directory, "%s_%s.ppm" % (name, renderer))
        files = [os.path.join(directory, name + ".splt"), os.path.join(directory, name + ".cams"), "0", out, "1"]
        run = subprocess.run([demo, renderer] + files, capture_output=True)
        untame = name in UNTAME
        if untame:
            refused = run.returncode == 2 and b"isn't tame" in run.stderr
            misses += not refused
            print("%-7s %s: untame, %s" % (name, renderer, "refused  ok" if refused else
                                           "NOT REFUSED (exit %d)  MISS" % run.returncode))
            run = subprocess.run([demo, "--untamed", renderer] + files, capture_output=True)
        if run.returncode != 0:
            print("%-7s %s exited with %d" % (name, renderer, run.returncode))
            misses += 1
            continue
        w, rgb = read_ppm(out)
        for (px, py), allowed in pixels.items():
            low, high = allowed[exponent]
            got = tuple(rgb[3 * (py * w + px):3 * (py * w + px) + 3])
            ok = all(low <= b <= high for b in got)
            misses += not ok
            print("%-7s (%d, %d) %s%s: %s, allowed %d..%d at 1e-%d  %s"
                  % (name, px, py, renderer, " --untamed" if untame else "", got, low, high, exponent,
                     "ok" if ok else "MISS"))
    return misses


def main():
    args = sys.argv[1:]
    exponent = None
    if "--tolerance" in args:
        i = args.index("--tolerance")
        exponent = int(args[i + 1])
        del args[i:i + 2]
    if len(args) == 2 and args[0] == "write":
        write(args[1])
        return 0
    if len(args) in (3, 4) and args[0] == "check":
        demo, renderer = args[1], args[2]
        if exponent is None:
            exponent = {"plain": 6, "fast": 3}[renderer]
        directory = args[3] if len(args) == 4 else tempfile.mkdtemp(prefix="cex")
        misses = check(demo, renderer, directory, exponent)
        print("%d miss(es)" % misses)
        return 1 if misses else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
