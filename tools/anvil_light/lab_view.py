#!/usr/bin/env python3.14
"""Light lab output -> PNG panels with one display exposure per camera (from REF), ACES fit, plus error metrics.
Display exposure: key 0.18 on REF log-average luminance (lab display rule, identical for all variants)."""
import json, sys, struct
import numpy as np
from PIL import Image, ImageDraw
NAMES = ['REF path traced', 'V0 SOLUM now: direct + unshadowed IBL', 'V1 V0 x AO', 'V2 direct + L1 probes', 'V3 L1 probes x AO', 'direct only',
         None, 'V4 direct + DDGI volume', 'V5 DDGI x AO', 'V6 V5 + sky spec x SO', 'V7 V5 + reflection probes x SO']
SHEET = [0, 1, 8, 9, 10, 5] if True else []

def load(p):
    b = open(p, 'rb').read(); W, H, N = struct.unpack_from('<3i', b)
    return np.frombuffer(b, '<f4', W * H * N * 3, 12).reshape(N, H, W, 3)

def lum(x): return x[..., 0] * .2126 + x[..., 1] * .7152 + x[..., 2] * .0722
def aces(x): return np.clip((x * (2.51 * x + .03)) / (x * (2.43 * x + .59) + .14), 0, 1)
def to8(x): return (np.where(x <= .0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - .055) * 255 + .5).clip(0, 255).astype(np.uint8)

def main(src, out_prefix, label):
    """metrics over interior pixels only (sky mask excluded); relative error with a floor of 10 % of the REF median."""
    im = load(src); ref = im[0]; inside = im[6][..., 0] < .5
    L = lum(ref); med = float(np.median(L[inside])); key = np.exp(np.mean(np.log(L[inside] + 1e-3 * med))); ev = .18 / key
    m = {'camera': label, 'display_exposure': float(ev), 'variants': {}}
    tiles = []
    for k, n in enumerate(NAMES):
        if n is None or k >= im.shape[0]: tiles.append(None); continue
        x = im[k] * ev; tiles.append(to8(aces(x)))
        lk = lum(im[k])[inside]; Li = L[inside]; rel = (lk - Li) / (Li + .1 * med)
        m['variants'][n] = dict(mean_lum_ratio=float(lk.mean() / Li.mean()), mean_abs_rel_err=float(np.mean(np.abs(rel))),
                                 p90_abs_rel_err=float(np.percentile(np.abs(rel), 90)))
        Image.fromarray(tiles[-1]).save(f'{out_prefix}_{k}.png')
    H, W = tiles[0].shape[:2]; pad = 22
    sheet = Image.new('RGB', (W * 2, (H + pad) * 3), (16, 16, 16)); d = ImageDraw.Draw(sheet)
    for j, k in enumerate([k for k in SHEET if tiles[k] is not None] if im.shape[0] > 9 else ([0, 1, 3, 7, 8, 5] if im.shape[0] > 7 else [0, 1, 2, 3, 4, 5])):
        t = tiles[k]; x0, y0 = (j % 2) * W, (j // 2) * (H + pad)
        sheet.paste(Image.fromarray(t), (x0, y0 + pad))
        v = m['variants'][NAMES[k]]
        d.text((x0 + 6, y0 + 5), f"{NAMES[k]}   mean x{v['mean_lum_ratio']:.2f}  err {v['mean_abs_rel_err']*100:.0f}%", fill=(230, 230, 230))
    sheet.save(f'{out_prefix}_sheet.png')
    json.dump(m, open(f'{out_prefix}_metrics.json', 'w'), indent=1)
    for n, v in m['variants'].items():
        print(f"  {n:42s} mean x{v['mean_lum_ratio']:.2f}  |err| {v['mean_abs_rel_err']*100:5.1f}%  p90 {v['p90_abs_rel_err']*100:5.1f}%")

if __name__ == '__main__':
    main(*sys.argv[1:4])
