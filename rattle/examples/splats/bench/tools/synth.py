#!/usr/bin/env python3
"""Generate a seeded synthetic 3DGS scene (.splt) plus orbit cameras (.cams).

The scene mimics the statistics of trained 3DGS captures: most Gaussians sit
on surfaces (a ground plane, a few blobby objects, a far background shell),
scales are log-normal and mostly flat (one axis much smaller), opacities are
bimodal (many nearly opaque, many faint), and a small fraction are large
"floaters"/background blobs that cover many tiles.

Example:
  synth.py --n 20000 --sh 3 --width 640 --height 360 --out scenes/synth_small
  -> scenes/synth_small.splt, scenes/synth_small.cams
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splatio import make_cam, write_cams, write_splt  # noqa: E402

SH_C0 = 0.28209479177387814


def random_quats(rng, n):
    q = rng.normal(size=(n, 4))
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    q[q[:, 0] < 0] *= -1
    return q


def quat_from_normal(normals):
    """Quaternion (w,x,y,z) rotating local z onto `normals`."""
    z = np.array([0.0, 0.0, 1.0])
    v = np.cross(z, normals)
    w = 1.0 + normals @ z
    q = np.concatenate([w[:, None], v], axis=1)
    bad = w < 1e-6
    q[bad] = [0.0, 1.0, 0.0, 0.0]
    return q / np.linalg.norm(q, axis=1, keepdims=True)


def compose(q1, q2):
    w1, x1, y1, z1 = q1.T
    w2, x2, y2, z2 = q2.T
    return np.stack([
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
    ], axis=1)


def generate(n, sh_degree, seed, frac_big=0.01, frac_transparent=0.35,
             frac_aniso=0.6, radius=5.0):
    rng = np.random.default_rng(seed)
    # Allocation over structures.
    n_ground = int(0.35 * n)
    n_bg = int(0.15 * n)
    n_free = int(0.02 * n)
    n_obj = n - n_ground - n_bg - n_free

    pos, normal = [], []
    # Ground plane z=0, disc of given radius, with some texture height.
    r = radius * np.sqrt(rng.random(n_ground))
    th = rng.random(n_ground) * 2 * np.pi
    p = np.stack([r * np.cos(th), r * np.sin(th), 0.02 * rng.normal(size=n_ground)], 1)
    pos.append(p); normal.append(np.tile([0.0, 0.0, 1.0], (n_ground, 1)))
    # Objects: blobby spheres / ellipsoids sitting on the ground.
    n_objects = 7
    centers = np.stack([
        rng.uniform(-0.55, 0.55, n_objects) * radius,
        rng.uniform(-0.55, 0.55, n_objects) * radius,
        np.zeros(n_objects)], 1)
    radii = rng.uniform(0.4, 1.3, (n_objects, 3)) * radius / 5.0
    centers[:, 2] = radii[:, 2]
    which = rng.integers(0, n_objects, n_obj)
    d = rng.normal(size=(n_obj, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    # bumpy surface
    bump = 1.0 + 0.08 * np.sin(5 * d[:, 0]) * np.cos(7 * d[:, 1])
    p = centers[which] + d * radii[which] * bump[:, None]
    nrm = d / radii[which]; nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    pos.append(p); normal.append(nrm)
    # Background shell (far, large-ish Gaussians, like distant scenery).
    d = rng.normal(size=(n_bg, 3)); d[:, 2] = np.abs(d[:, 2]) * 0.5
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    p = d * radius * rng.uniform(3.0, 4.0, (n_bg, 1))
    pos.append(p); normal.append(-d)
    # Free-floating volume Gaussians (fog / floaters).
    p = rng.uniform(-1, 1, (n_free, 3)) * radius * np.array([0.8, 0.8, 0.4])
    p[:, 2] += 0.4 * radius
    d = rng.normal(size=(n_free, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    pos.append(p); normal.append(d)

    pos = np.concatenate(pos); normal = np.concatenate(normal)
    group = np.concatenate([np.zeros(n_ground), np.ones(n_obj), 2 * np.ones(n_bg),
                            3 * np.ones(n_free)]).astype(int)

    # Scales: base spacing ~ sqrt(area / count), log-normal spread.
    area = np.pi * radius ** 2 + 4 * np.pi * (radius / 5.0) ** 2 * n_objects
    spacing = np.sqrt(area / n)
    s = 0.5 * spacing * np.exp(rng.normal(0.0, 0.5, (n, 3)))
    s[group == 2] *= 6.0  # distant scenery is coarser
    s[group == 3] *= 0.5
    aniso = rng.random(n) < frac_aniso
    s[aniso, 2] *= np.exp(rng.uniform(np.log(0.02), np.log(0.3), aniso.sum()))  # flat discs
    needle = rng.random(n) < 0.01
    s[needle, 0] *= rng.uniform(2, 5, needle.sum())  # elongated needles
    big = rng.random(n) < frac_big
    s[big] *= rng.uniform(3, 8, (big.sum(), 1))
    tiny = rng.random(n) < 0.1
    s[tiny] *= 0.1  # sub-pixel ones exercise the +0.3 dilation

    # Rotations: align local z with surface normal, random spin; free ones random.
    spin = rng.random(n) * 2 * np.pi
    qspin = np.stack([np.cos(spin / 2), 0 * spin, 0 * spin, np.sin(spin / 2)], 1)
    rot = compose(quat_from_normal(normal), qspin)
    rand_rot = (group == 3) | (rng.random(n) < 0.1)
    rot[rand_rot] = random_quats(rng, rand_rot.sum())

    # Opacity: bimodal like trained scenes.
    opa = np.where(rng.random(n) < frac_transparent,
                   rng.beta(0.6, 4.0, n), rng.beta(6.0, 0.7, n))
    opa[group == 3] *= 0.3
    opa = np.clip(opa, 0.0, 1.0)

    # Colors: per-structure palette + noise, encoded as SH DC.
    palette = rng.random((n_objects + 3, 3))
    base = np.empty((n, 3))
    base[group == 0] = [0.35, 0.45, 0.25]
    obj_idx = np.nonzero(group == 1)[0]
    base[obj_idx] = palette[which]
    base[group == 2] = [0.55, 0.65, 0.85]
    base[group == 3] = [0.9, 0.9, 0.9]
    # spatial texture so images have structure at all scales
    tex = (np.sin(3.1 * pos[:, 0]) * np.sin(2.3 * pos[:, 1]) * np.sin(4.7 * pos[:, 2] + 1.0)
           + 0.5 * np.sin(17.0 * pos[:, 0] + 11.0 * pos[:, 1]))
    col = np.clip(base * (1.0 + 0.35 * tex[:, None]) + 0.06 * rng.normal(size=(n, 3)), 0, 1)
    K = (sh_degree + 1) ** 2
    sh = np.zeros((n, K, 3))
    sh[:, 0, :] = (col - 0.5) / SH_C0
    if K > 1:
        # view-dependent terms, decaying with band; a few strongly specular.
        amp = np.where(rng.random(n) < 0.1, 0.6, 0.12)
        for k in range(1, K):
            band = int(np.floor(np.sqrt(k)))
            sh[:, k, :] = rng.normal(size=(n, 3)) * (amp / band)[:, None]
    return pos, s, rot, opa, sh


def orbit_cams(n_cams, width, height, radius, seed, fovy=50.0, bg=(0.0, 0.0, 0.0)):
    rng = np.random.default_rng(seed + 1)
    cams = []
    for i in range(n_cams):
        a = 2 * np.pi * i / n_cams + 0.3
        dist = radius * rng.uniform(1.6, 2.2)
        elev = rng.uniform(0.25, 0.55) * radius
        eye = np.array([dist * np.cos(a), dist * np.sin(a), elev + 0.4 * radius * (i % 2)])
        target = np.array([0.0, 0.0, 0.15 * radius])
        cams.append(make_cam(eye, target, width, height, fovy, (0, 0, 1), bg))
    # one close-up camera inside the scene (many large on-screen footprints)
    eye = np.array([0.9 * radius, 0.2 * radius, 0.25 * radius])
    cams.append(make_cam(eye, [0, 0, 0.2 * radius], width, height, 70.0, (0, 0, 1), bg))
    return cams


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--sh", type=int, default=3, choices=[0, 1, 2, 3])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=360)
    ap.add_argument("--cams", type=int, default=4, help="orbit cameras (+1 close-up)")
    ap.add_argument("--big", type=float, default=0.01, help="fraction of big Gaussians")
    ap.add_argument("--transparent", type=float, default=0.35)
    ap.add_argument("--aniso", type=float, default=0.6)
    ap.add_argument("--bg", type=float, nargs=3, default=(0.0, 0.0, 0.0))
    ap.add_argument("--out", required=True, help="output prefix (adds .splt/.cams)")
    a = ap.parse_args()
    radius = 5.0
    pos, s, rot, opa, sh = generate(a.n, a.sh, a.seed, a.big, a.transparent, a.aniso, radius)
    write_splt(a.out + ".splt", pos, s, rot, opa, sh)
    write_cams(a.out + ".cams", orbit_cams(a.cams, a.width, a.height, radius, a.seed,
                                           bg=tuple(a.bg)))
    print(f"wrote {a.out}.splt (N={a.n}, D={a.sh}) and {a.out}.cams ({a.cams + 1} cams)")


if __name__ == "__main__":
    main()
