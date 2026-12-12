#!/usr/bin/env python3
"""Text view of a rendered frame (stdlib only): for executors that only see the check log, not the PNG.
Prints exactly 15 lines (the director keeps the last 15 lines of a check log): 2 stat lines, a 12-row luminance
thumbnail with a hue letter per cell, and a verdict. Exits 1 only when the frame is broken (NaN magenta, flat, black),
never on taste: looks are judged by people on the frame itself.
Stats address the open water remarks (docs/systems/water.md): warmth = too golden water, clip = too bright glint,
foam = share of bright low-saturation pixels in the lower half (water/shore), blotch = how clumped that foam is.
usage: frame_digest.py frame.png [cols rows]"""
import struct, sys, zlib


def read_png(path):
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"not a PNG: {path}")
    pos, idat, w = 8, [], 0
    while pos < len(data):
        n, typ = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if typ == b"IHDR":
            w, h, depth, ctype, _, _, inter = struct.unpack(">IIBBBBB", body)
            if depth != 8 or ctype not in (2, 6) or inter:
                raise SystemExit(f"unsupported PNG (depth {depth}, color {ctype}, interlace {inter})")
            bpp = 3 if ctype == 2 else 4
        elif typ == b"IDAT":
            idat.append(body)
        pos += 12 + n
    raw, stride = zlib.decompress(b"".join(idat)), w * bpp
    px, prev = bytearray(), bytearray(stride)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b, c = prev[i], prev[i - bpp] if i >= bpp else 0
            if f == 1: line[i] = (line[i] + a) & 255
            elif f == 2: line[i] = (line[i] + b) & 255
            elif f == 3: line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        px += line if bpp == 3 else bytes(v for i, v in enumerate(line) if i % 4 != 3)
        prev = line
    return w, h, px


def hue_letter(r, g, b):
    mx, mn = max(r, g, b), min(r, g, b)
    if mx < 24: return "k"
    if mx - mn < 0.12 * mx: return "w" if mx > 200 else "g"
    if mx == r: return "o" if g > b + 0.25 * (mx - mn) else "r"   # orange/gold vs red/magenta
    if mx == g: return "y" if r > b else "G"
    return "c" if g > r else "b"


def main():
    path = sys.argv[1]
    cols, rows = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (48, 12)
    w, h, px = read_png(path)
    n = w * h
    lum = [0.0] * n
    s = [0, 0, 0]; clip = mag = 0
    lo = dict(n=0, r=0, g=0, b=0, clip=0, foam=0)
    foam_rows = []
    for y in range(h):
        fr = 0
        for x in range(w):
            i = (y * w + x) * 3; r, g, b = px[i], px[i + 1], px[i + 2]
            l = 0.2126 * r + 0.7152 * g + 0.0722 * b; lum[y * w + x] = l
            s[0] += r; s[1] += g; s[2] += b
            if max(r, g, b) >= 250: clip += 1
            if r == 255 and g == 0 and b == 255: mag += 1
            if y >= h // 2:
                lo["n"] += 1; lo["r"] += r; lo["g"] += g; lo["b"] += b
                if max(r, g, b) >= 250: lo["clip"] += 1
                mx, mn = max(r, g, b), min(r, g, b)
                if mx > 190 and mx - mn < 0.12 * mx: lo["foam"] += 1; fr += 1
        if y >= h // 2: foam_rows.append(fr)
    mean = sum(lum) / n
    std = (sum((v - mean) ** 2 for v in lum) / n) ** 0.5
    ln = max(1, lo["n"]); lr, lg, lb = lo["r"] / ln, lo["g"] / ln, lo["b"] / ln
    warmth = (lr - lb) / max(1.0, lr + lg + lb)
    foam = lo["foam"] / ln
    # blotch: foam concentrated in few rows/cells (patchy) vs spread (streaks/lines); 0 = even, 1 = one clump
    cells = [0] * 64
    for y in range(h // 2, h):
        for x in range(w):
            i = (y * w + x) * 3; r, g, b = px[i], px[i + 1], px[i + 2]
            mx, mn = max(r, g, b), min(r, g, b)
            if mx > 190 and mx - mn < 0.12 * mx:
                cells[min(7, (y - h // 2) * 8 // max(1, h - h // 2)) * 8 + x * 8 // w] += 1
    tot = sum(cells)
    blotch = (sum(c * c for c in cells) / (tot * tot) * 64 - 1) / 63 if tot else 0.0
    print(f"frame {path} {w}x{h}: mean sRGB {s[0]/n:.0f},{s[1]/n:.0f},{s[2]/n:.0f} luma {mean:.0f} std {std:.0f} "
          f"clip {100*clip/n:.2f}% nan {100*mag/n:.3f}%")
    print(f"lower half (water/shore): sRGB {lr:.0f},{lg:.0f},{lb:.0f} warmth {warmth:+.3f} clip {100*lo['clip']/ln:.2f}% "
          f"foam {100*foam:.2f}% blotch {blotch:.2f}")
    ramp = " .:-=+*#%@"
    for ry in range(rows):
        y0, y1 = ry * h // rows, max(ry * h // rows + 1, (ry + 1) * h // rows)
        out = []
        for cx in range(cols):
            x0, x1 = cx * w // cols, max(cx * w // cols + 1, (cx + 1) * w // cols)
            t = r = g = b = 0; k = 0
            for y in range(y0, y1, max(1, (y1 - y0) // 4)):
                for x in range(x0, x1, max(1, (x1 - x0) // 4)):
                    i = (y * w + x) * 3; r += px[i]; g += px[i + 1]; b += px[i + 2]; t += lum[y * w + x]; k += 1
            out.append(ramp[min(9, int(t / k / 25.6))] + hue_letter(r / k, g / k, b / k))
        print("|" + "".join(out) + "|")
    bad = []
    if mag > 0.001 * n: bad.append("NaN pixels")
    if std < 2.0: bad.append("flat frame")
    if mean < 3.0: bad.append("black frame")
    print("verdict: " + ("BROKEN " + ", ".join(bad) if bad else "frame rendered; judge the look on the PNG"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
