#!/usr/bin/env python3
"""Encode the existing CPU light lab's linear REF image (variant 0)."""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

source, target = map(Path, sys.argv[1:])
raw = source.read_bytes()
w, h, count = struct.unpack_from('<3i', raw)
assert (w, h, count) == (720, 480, 11) and len(raw) == 12 + w*h*count*3*4
frame = np.frombuffer(raw, '<f4', w*h*3, 12).reshape(h, w, 3)
assert np.isfinite(frame).all() and frame.max() > frame.min()
linear = np.maximum(0, frame) * 0.85
tone = np.clip(linear*(2.51*linear+.03)/(linear*(2.43*linear+.59)+.14), 0, 1)
rgb = np.where(tone <= .0031308, 12.92*tone, 1.055*tone**(1/2.4)-.055)
Image.fromarray(np.rint(rgb*255).astype('uint8')).save(target)
