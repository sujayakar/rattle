"""Readers/writers for the shared .splt / .cams / .ppm formats (little-endian).

.splt : b'SPLT0001', u32 N, u32 D, N x f32 records:
        pos[3] scale[3] (activated) rot[4] (w,x,y,z, normalized)
        opacity (activated) sh[(D+1)^2][3] (coefficient-major)
.cams : b'CAMS0001', u32 count, per camera: u32 w, u32 h,
        f32 fx fy cx cy, f32 view[12] (3x4 row-major world->camera), f32 bg[3]
"""
import struct
import numpy as np

SPLT_MAGIC = b"SPLT0001"
CAMS_MAGIC = b"CAMS0001"


def splt_record_floats(D):
    return 3 + 3 + 4 + 1 + 3 * (D + 1) ** 2


def write_splt(path, pos, scale, rot, opacity, sh):
    """pos (N,3) scale (N,3) rot (N,4) wxyz, opacity (N,), sh (N,K,3)."""
    N = pos.shape[0]
    K = sh.shape[1]
    D = int(round(K ** 0.5)) - 1
    assert (D + 1) ** 2 == K and 0 <= D <= 3
    rot = rot / np.linalg.norm(rot, axis=1, keepdims=True)
    rec = np.concatenate(
        [pos, scale, rot, opacity.reshape(N, 1), sh.reshape(N, K * 3)], axis=1
    ).astype("<f4")
    with open(path, "wb") as f:
        f.write(SPLT_MAGIC)
        f.write(struct.pack("<II", N, D))
        f.write(rec.tobytes())


def read_splt(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == SPLT_MAGIC, "bad magic"
    N, D = struct.unpack_from("<II", data, 8)
    R = splt_record_floats(D)
    a = np.frombuffer(data, dtype="<f4", count=N * R, offset=16).reshape(N, R)
    K = (D + 1) ** 2
    return dict(
        N=N, D=D, pos=a[:, 0:3], scale=a[:, 3:6], rot=a[:, 6:10],
        opacity=a[:, 10], sh=a[:, 11:].reshape(N, K, 3),
    )


def write_cams(path, cams):
    """cams: list of dict(width,height,fx,fy,cx,cy,view(3x4),bg(3))."""
    with open(path, "wb") as f:
        f.write(CAMS_MAGIC)
        f.write(struct.pack("<I", len(cams)))
        for c in cams:
            f.write(struct.pack("<II", int(c["width"]), int(c["height"])))
            f.write(struct.pack("<4f", c["fx"], c["fy"], c["cx"], c["cy"]))
            f.write(np.asarray(c["view"], dtype="<f4").reshape(12).tobytes())
            f.write(np.asarray(c.get("bg", (0, 0, 0)), dtype="<f4").reshape(3).tobytes())


def read_cams(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == CAMS_MAGIC, "bad magic"
    (n,) = struct.unpack_from("<I", data, 8)
    off = 12
    cams = []
    for _ in range(n):
        w, h = struct.unpack_from("<II", data, off); off += 8
        fx, fy, cx, cy = struct.unpack_from("<4f", data, off); off += 16
        view = np.frombuffer(data, "<f4", 12, off).reshape(3, 4).copy(); off += 48
        bg = np.frombuffer(data, "<f4", 3, off).copy(); off += 12
        cams.append(dict(width=w, height=h, fx=fx, fy=fy, cx=cx, cy=cy, view=view, bg=bg))
    return cams


def look_at(eye, target, up=(0, 0, 1)):
    """World->camera 3x4 [R|t], COLMAP convention (x right, y down, +z forward)."""
    eye = np.asarray(eye, float); target = np.asarray(target, float)
    up = np.asarray(up, float)
    z = target - eye; z /= np.linalg.norm(z)
    y = -(up - np.dot(up, z) * z)
    if np.linalg.norm(y) < 1e-8:
        y = np.cross(z, [1.0, 0, 0])
    y /= np.linalg.norm(y)
    x = np.cross(y, z)
    R = np.stack([x, y, z])
    t = -R @ eye
    return np.concatenate([R, t[:, None]], axis=1)


def make_cam(eye, target, width, height, fovy_deg=50.0, up=(0, 0, 1), bg=(0, 0, 0)):
    fy = height / (2 * np.tan(np.radians(fovy_deg) / 2))
    return dict(width=width, height=height, fx=fy, fy=fy, cx=width / 2.0,
                cy=height / 2.0, view=look_at(eye, target, up), bg=bg)


def read_ppm(path):
    with open(path, "rb") as f:
        data = f.read()
    # parse header tokens (P6, w, h, maxval) allowing comments
    toks = []
    i = 0
    while len(toks) < 4:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b"#":
            while data[i:i + 1] not in (b"\n", b""):
                i += 1
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        toks.append(data[i:j]); i = j
    i += 1
    assert toks[0] == b"P6", "only binary P6 supported"
    w, h, mx = int(toks[1]), int(toks[2]), int(toks[3])
    assert mx == 255
    return np.frombuffer(data, np.uint8, w * h * 3, i).reshape(h, w, 3)


def write_ppm(path, img):
    img = np.asarray(img, np.uint8)
    h, w, _ = img.shape
    with open(path, "wb") as f:
        f.write(b"P6\n%d %d\n255\n" % (w, h))
        f.write(img.tobytes())
