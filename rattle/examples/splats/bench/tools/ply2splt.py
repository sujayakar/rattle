#!/usr/bin/env python3
"""Convert trained 3DGS scenes (.ply/.splat/.sog/.spz) to .splt.

Supported inputs (by extension):
  .ply    Inria format (x y z, f_dc_0..2, f_rest_*, opacity, scale_0..2, rot_0..3).
          Applies activations: scale=exp(s), opacity=sigmoid(o), rot normalised.
          f_rest is stored channel-major in the .ply ([r: k=1..K-1][g: ...][b: ...]);
          it is transposed to the coefficient-major layout of .splt.
  .splat  antimatter15 32-byte records (pos f32x3, scale f32x3 linear, rgba u8x4,
          rot u8x4 (w,x,y,z) as (q*128+128)). DC colour only -> D=0; the colour is
          stored as SH DC: sh0 = (rgb - 0.5)/C0, opacity = a/255.

  .sog    PlayCanvas SOG v2 (zip of lossless WebP textures + meta.json, as written by
          splat-transform; decoding follows splat-transform src/lib/readers/read-sog.ts).
          Quantised (16-bit log-encoded means, 256-entry codebooks for scale/DC, SH via a
          palette of centroids). Needs Pillow with WebP.
  .spz    Niantic SPZ v2/v3 (gzip). Decoding follows splat-transform read-spz.ts.
          Note: files with the 'antialiased' flag were trained for Mip-Splatting-style
          rendering; they are converted as-is (a warning is printed).

Options: --max-sh D (truncate SH degree), --crop N (keep the N most opaque*largest, for
quick tests), --stats (print footprint/opacity statistics).
Usage: ply2splt.py in.ply out.splt [--max-sh 3]
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splatio import write_splt  # noqa: E402

SH_C0 = 0.28209479177387814

PLY_TYPES = {
    "char": "i1", "uchar": "u1", "short": "i2", "ushort": "u2", "int": "i4", "uint": "u4",
    "float": "f4", "double": "f8", "int8": "i1", "uint8": "u1", "int16": "i2",
    "uint16": "u2", "int32": "i4", "uint32": "u4", "float32": "f4", "float64": "f8",
}


def read_ply_vertices(path):
    with open(path, "rb") as f:
        header = []
        while True:
            line = f.readline()
            if not line:
                raise ValueError("unterminated ply header")
            line = line.decode("ascii", "replace").strip()
            header.append(line)
            if line == "end_header":
                break
        fmt = None
        n = None
        props = []
        cur = None
        for h in header:
            t = h.split()
            if not t:
                continue
            if t[0] == "format":
                fmt = t[1]
            elif t[0] == "element":
                cur = t[1]
                if cur == "vertex":
                    n = int(t[2])
            elif t[0] == "property" and cur == "vertex":
                if t[1] == "list":
                    raise ValueError("list properties in vertex element unsupported")
                props.append((t[2], PLY_TYPES[t[1]]))
        if fmt != "binary_little_endian":
            raise ValueError(f"unsupported ply format {fmt}")
        dt = np.dtype([(name, "<" + ty) for name, ty in props])
        data = np.fromfile(f, dtype=dt, count=n)
    return data


def from_ply(path, max_sh):
    v = read_ply_vertices(path)
    names = v.dtype.names
    N = len(v)
    pos = np.stack([v["x"], v["y"], v["z"]], 1).astype(np.float64)
    rest = sorted([n for n in names if n.startswith("f_rest_")], key=lambda s: int(s[7:]))
    K = len(rest) // 3 + 1
    D = int(round(K ** 0.5)) - 1
    assert (D + 1) ** 2 == K, f"odd f_rest count {len(rest)}"
    sh = np.zeros((N, K, 3))
    sh[:, 0, :] = np.stack([v["f_dc_0"], v["f_dc_1"], v["f_dc_2"]], 1)
    if K > 1:
        r = np.stack([v[n] for n in rest], 1).reshape(N, 3, K - 1)  # channel-major
        sh[:, 1:, :] = r.transpose(0, 2, 1)
    if max_sh is not None and max_sh < D:
        D = max_sh
        sh = sh[:, : (D + 1) ** 2, :]
    scale = np.exp(np.stack([v["scale_0"], v["scale_1"], v["scale_2"]], 1).astype(np.float64))
    opa = 1.0 / (1.0 + np.exp(-v["opacity"].astype(np.float64)))
    rot = np.stack([v["rot_0"], v["rot_1"], v["rot_2"], v["rot_3"]], 1).astype(np.float64)
    rn = np.linalg.norm(rot, axis=1, keepdims=True)
    bad = (rn[:, 0] == 0) | ~np.isfinite(rn[:, 0])
    rot[bad] = [1, 0, 0, 0]
    rn[bad] = 1
    rot /= rn
    return pos, scale, rot, opa, sh


def from_splat(path):
    raw = np.fromfile(path, dtype=np.uint8)
    assert raw.size % 32 == 0
    N = raw.size // 32
    rec = raw.reshape(N, 32)
    f = rec[:, :24].copy().view("<f4").reshape(N, 6)
    pos = f[:, 0:3].astype(np.float64)
    scale = f[:, 3:6].astype(np.float64)
    rgba = rec[:, 24:28].astype(np.float64) / 255.0
    rot = (rec[:, 28:32].astype(np.float64) - 128.0) / 128.0
    rot /= np.maximum(np.linalg.norm(rot, axis=1, keepdims=True), 1e-12)
    sh = ((rgba[:, :3] - 0.5) / SH_C0)[:, None, :]
    return pos, scale, rot, rgba[:, 3], sh


def from_sog(path):
    import io
    import json
    import zipfile
    from PIL import Image
    z = zipfile.ZipFile(path)
    meta = json.loads(z.read("meta.json"))
    if meta.get("version") != 2:
        raise ValueError(f"only SOG v2 supported, got {meta.get('version')}")
    N = meta["count"]

    def tex(name):
        im = Image.open(io.BytesIO(z.read(name)))
        im.load()
        a = np.asarray(im.convert("RGBA"), dtype=np.uint8).reshape(-1, 4)
        return a

    lo = tex(meta["means"]["files"][0])[:N].astype(np.float64)
    hi = tex(meta["means"]["files"][1])[:N].astype(np.float64)
    mins = np.array(meta["means"]["mins"]); maxs = np.array(meta["means"]["maxs"])
    rng = np.where(maxs - mins == 0, 1.0, maxs - mins)
    v = (lo[:, :3] + 256.0 * hi[:, :3]) / 65535.0
    lv = mins + rng * v
    pos = np.sign(lv) * (np.exp(np.abs(lv)) - 1.0)

    q = tex(meta["quats"]["files"][0])[:N]
    a = ((q[:, :3].astype(np.float64) / 255.0) * 2 - 1) / np.sqrt(2)
    tag = q[:, 3].astype(int)
    rot = np.zeros((N, 4))
    qidx = np.array([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]])
    mc = np.clip(tag - 252, 0, 3)
    rows = np.arange(N)
    for j in range(3):
        rot[rows, qidx[mc, j]] = a[:, j]
    rot[rows, mc] = np.sqrt(np.maximum(0.0, 1 - (a ** 2).sum(1)))
    rot[(tag < 252) | (tag > 255)] = [1, 0, 0, 0]

    scb = np.array(meta["scales"]["codebook"])
    sc = tex(meta["scales"]["files"][0])[:N]
    scale = np.exp(scb[sc[:, :3]])

    ccb = np.array(meta["sh0"]["codebook"])
    c0 = tex(meta["sh0"]["files"][0])[:N]
    dc = ccb[c0[:, :3]]
    opa = c0[:, 3].astype(np.float64) / 255.0

    bands = (meta.get("shN") or {}).get("bands", 0) or 0
    K = (bands + 1) ** 2
    sh = np.zeros((N, K, 3))
    sh[:, 0, :] = dc
    if bands:
        nco = K - 1
        shcb = np.array(meta["shN"]["codebook"])
        cen = np.asarray(Image.open(io.BytesIO(z.read(meta["shN"]["files"][0]))).convert("RGBA"),
                         dtype=np.uint8)
        cH, cW = cen.shape[:2]
        lab = tex(meta["shN"]["files"][1])[:N].astype(np.int64)
        label = lab[:, 0] | (lab[:, 1] << 8)
        okl = label < meta["shN"]["count"]
        cy = label // 64
        cxb = (label % 64) * nco
        for j in range(nco):
            cx = cxb + j
            ok = okl & (cy < cH) & (cx < cW)
            t = cen[np.where(ok, cy, 0), np.where(ok, cx, 0)][:, :3]
            sh[:, 1 + j, :] = np.where(ok[:, None], shcb[t], 0.0)
    return pos, scale, rot, opa, sh


def from_spz(path):
    import gzip
    import struct
    data = open(path, "rb").read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    magic, version, N, D, fb, flags, _ = struct.unpack_from("<IIIBBBB", data, 0)
    if magic != 0x5053474E or version not in (2, 3):
        raise ValueError(f"unsupported spz (version {version})")
    if flags & 1:
        print("warning: spz 'antialiased' flag set (trained with Mip-Splatting-style filter)")
    off = 16
    def take(nbytes):
        nonlocal off
        b = np.frombuffer(data, np.uint8, nbytes, off); off += nbytes
        return b
    p = take(N * 9).reshape(N, 3, 3).astype(np.int64)
    pv = p[:, :, 0] | (p[:, :, 1] << 8) | (p[:, :, 2] << 16)
    pv = np.where(pv & 0x800000, pv - (1 << 24), pv)
    pos = pv.astype(np.float64) / (1 << fb)
    opa = take(N).astype(np.float64) / 255.0
    col = take(N * 3).reshape(N, 3).astype(np.float64)
    dc = (col / 255.0 - 0.5) / 0.15
    scale = np.exp(take(N * 3).reshape(N, 3).astype(np.float64) / 16.0 - 10.0)
    if version == 2:
        r = take(N * 3).reshape(N, 3).astype(np.float64) / 127.5 - 1.0
        w = np.sqrt(np.maximum(0.0, 1 - (r ** 2).sum(1)))
        rot = np.concatenate([w[:, None], r], 1)
    else:
        packed = take(N * 4).copy().view("<u4").astype(np.int64)
        largest = packed >> 30
        qq = np.zeros((N, 4))
        sumsq = np.zeros(N)
        pk = packed.copy()
        for j in range(3, -1, -1):
            m = largest != j
            mag = pk & 511
            neg = (pk >> 9) & 1
            v = np.sqrt(0.5) * mag / 511.0
            v = np.where(neg == 1, -v, v)
            qq[m, j] = v[m]
            sumsq[m] += v[m] ** 2
            pk = np.where(m, pk >> 10, pk)
        qq[np.arange(N), largest] = np.sqrt(np.maximum(0, 1 - sumsq))
        rot = np.stack([qq[:, 3], qq[:, 0], qq[:, 1], qq[:, 2]], 1)
    K = (D + 1) ** 2
    sh = np.zeros((N, K, 3))
    sh[:, 0, :] = dc
    if D > 0:
        rest = take(N * (K - 1) * 3).reshape(N, K - 1, 3).astype(np.float64)
        sh[:, 1:, :] = (rest - 128.0) / 128.0
    return pos, scale, rot, opa, sh


def stats(pos, scale, rot, opa, sh):
    print(f"N={len(pos)}  SH coeffs={sh.shape[1]}")
    print("bbox min", pos.min(0), "max", pos.max(0))
    q = np.percentile(pos, [1, 50, 99], axis=0)
    print("pos p1/p50/p99", q.tolist())
    smax = scale.max(1)
    print("max-scale percentiles p10/50/90/99:", np.percentile(smax, [10, 50, 90, 99]).tolist())
    print("opacity percentiles p10/50/90:", np.percentile(opa, [10, 50, 90]).tolist(),
          " frac<0.1:", float((opa < 0.1).mean()), " frac>0.9:", float((opa > 0.9).mean()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--max-sh", type=int)
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    ext = os.path.splitext(a.inp)[1].lower()
    if ext == ".ply":
        g = from_ply(a.inp, a.max_sh)
    elif ext == ".splat":
        g = from_splat(a.inp)
    elif ext == ".sog":
        g = from_sog(a.inp)
    elif ext == ".spz":
        g = from_spz(a.inp)
    else:
        sys.exit("unsupported input " + ext)
    if a.max_sh is not None and ext != ".ply":
        K = (a.max_sh + 1) ** 2
        g = g[:4] + (g[4][:, :K, :],)
    ok = np.all(np.isfinite(g[0]), 1) & np.all(np.isfinite(g[1]), 1) & np.isfinite(g[3])
    if not ok.all():
        print(f"dropping {int((~ok).sum())} non-finite Gaussians")
        g = tuple(x[ok] for x in g)
    if a.stats:
        stats(*g)
    write_splt(a.out, *g)
    print(f"wrote {a.out}: N={len(g[0])} D={int(round(g[4].shape[1] ** 0.5)) - 1}")


if __name__ == "__main__":
    main()
