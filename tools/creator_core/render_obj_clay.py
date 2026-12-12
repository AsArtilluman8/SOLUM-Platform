#!/usr/bin/env python3
"""Clay still of an OBJ (v / vn / f a//a) with numpy z-buffer; PNG without external image libs.

    python3 -I tools/creator_core/render_obj_clay.py model.obj out.png [--size 640] [--yaw 35] [--pitch 25]
"""
import argparse, math, struct, zlib
import numpy as np


def load(path):
    v, n, f = [], [], []
    for line in open(path):
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            v.append([float(x) for x in p[1:4]])
        elif p[0] == "vn":
            n.append([float(x) for x in p[1:4]])
        elif p[0] == "f":
            f.append([int(x.split("/")[0]) - 1 for x in p[1:4]])
    return np.array(v), np.array(n), np.array(f, dtype=np.int64)


def png(path, rgb):
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def render(v, n, f, size, yaw, pitch, radius=None, albedo=(0.80, 0.74, 0.66), spec=0.0, shine=32.0):
    """Clay by default; `albedo` + `spec` (Blinn, tinted by albedo) give a plain metal look, e.g. bronze."""
    alb = np.array(albedo, np.float32)
    c = (v.min(0) + v.max(0)) / 2
    r = np.linalg.norm(v - c, axis=1).max() if radius is None else radius
    cy, sy, cp, sp = math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    # Z-up world -> view: rotate about Z (yaw), then tilt (pitch)
    R = np.array([[cy, sy, 0], [-sy * sp, cy * sp, cp], [sy * cp, -cy * cp, sp]])
    pv = (v - c) @ R.T
    nv = n @ R.T
    s = size * 0.42 / r
    X = size / 2 + pv[:, 0] * s
    Y = size / 2 - pv[:, 1] * s
    Z = pv[:, 2]
    img = np.zeros((size, size, 3), np.float32)
    yy = np.linspace(0, 1, size)[:, None]
    img[:] = (np.array([0.10, 0.11, 0.13]) * (1 - yy) + np.array([0.20, 0.21, 0.24]) * yy)[:, None, :]
    zb = np.full((size, size), -1e9, np.float32)
    L1 = np.array([0.45, 0.55, 0.70]); L1 /= np.linalg.norm(L1)
    L2 = np.array([-0.6, 0.2, 0.3]); L2 /= np.linalg.norm(L2)
    H = L1 + np.array([0.0, 0.0, 1.0]); H /= np.linalg.norm(H)  # viewer looks down -Z (larger Z is nearer)
    for a, b, cc in f:
        xs, ys = X[[a, b, cc]], Y[[a, b, cc]]
        x0, x1 = max(int(xs.min()), 0), min(int(xs.max()) + 1, size)
        y0, y1 = max(int(ys.min()), 0), min(int(ys.max()) + 1, size)
        if x0 >= x1 or y0 >= y1:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(d) < 1e-12:
            continue
        w0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
        w1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
        w2 = 1 - w0 - w1
        m = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not m.any():
            continue
        z = w0 * Z[a] + w1 * Z[b] + w2 * Z[cc]
        sub = zb[y0:y1, x0:x1]
        m &= z > sub
        if not m.any():
            continue
        nn = w0[..., None] * nv[a] + w1[..., None] * nv[b] + w2[..., None] * nv[cc]
        nn /= np.linalg.norm(nn, axis=-1, keepdims=True) + 1e-12
        lam = 0.18 + 0.72 * np.clip(nn @ L1, 0, 1) + 0.22 * np.clip(nn @ L2, 0, 1)
        rim = np.clip(1 - np.abs(nn[..., 2]), 0, 1) ** 3 * 0.15
        col = (lam + rim)[..., None] * alb
        if spec:
            col = col + (spec * np.clip(nn @ H, 0, 1) ** shine)[..., None] * (0.35 + 0.65 * alb)
        sub[m] = z[m]
        img[y0:y1, x0:x1][m] = col[m]
    return (np.clip(img, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("obj"); ap.add_argument("png")
    ap.add_argument("--after", help="second OBJ, rendered to the right at the same scale")
    ap.add_argument("--size", type=int, default=640)
    ap.add_argument("--yaw", type=float, default=35); ap.add_argument("--pitch", type=float, default=25)
    ap.add_argument("--up", choices=["y", "z"], default="y", help="model up axis (Anvil/glTF = y)")
    a = ap.parse_args()
    def model(path):
        v, n, f = load(path)
        if a.up == "y":  # Y-up -> renderer's Z-up (proper rotation)
            v, n = v[:, [0, 2, 1]] * [1, -1, 1], n[:, [0, 2, 1]] * [1, -1, 1]
        return v, n, f

    views = [model(a.obj)] + ([model(a.after)] if a.after else [])
    radius = max(np.linalg.norm(v - (v.min(0) + v.max(0)) / 2, axis=1).max() for v, _, _ in views)
    frames = [render(*view, a.size, a.yaw, a.pitch, radius) for view in views]
    if a.after:
        frames.insert(1, np.full((a.size, 4, 3), 27, dtype=np.uint8))
    png(a.png, np.concatenate(frames, axis=1))
