"""Snap a generated "pixel art" image back onto its real pixel grid.

Image generators draw pixel art at high resolution with cells that are not
exactly uniform and edges that are slightly soft. This finds the cell size
(from the period of colour edges along each axis), samples each cell's
dominant colour, clears the near-black background to pure black, and writes
the image at its true art resolution.

Usage: snap_pixels.py <in.png> <out.png> [cell_px]
Prints the detected cell size and the output size.
"""
import sys

import numpy as np
from PIL import Image


def edge_signal(a, axis):
    d = np.abs(np.diff(a.astype(np.int32), axis=axis)).sum(axis=2)
    return (d > 40).sum(axis=1 - axis).astype(float)


def period(sig, lo=3.0, hi=40.0):
    """Grid pitch and phase: the LARGEST pitch whose grid lines still account
    for nearly all the colour edges. (Every sub-multiple of the true pitch also
    covers the edges; multiples of it do not.)"""
    pos = np.nonzero(sig)[0] + 0.5                     # an edge sits between two pixels
    w = sig[sig > 0]
    total = w.sum()
    results = []
    for p in np.arange(lo, hi, 0.05):
        tol = max(0.6, 0.12 * p)
        best_cov, best_ph = 0.0, 0.0
        for ph in np.arange(0, p, p / 24):
            d = np.mod(pos - ph, p)
            d = np.minimum(d, p - d)
            cov = w[d <= tol].sum() / total
            if cov > best_cov:
                best_cov, best_ph = cov, ph
        results.append((p, best_cov, best_ph))
    top = max(c for _, c, _ in results)
    ok = [(p, ph) for p, c, ph in results if c >= 0.9 * top]
    return ok[-1]


def snap(img, cell=None):
    a = np.array(img.convert("RGB"))
    if cell:
        px = py = float(cell)
        phx = phy = 0.0
    else:
        px, phx = period(edge_signal(a, 1))
        py, phy = period(edge_signal(a, 0))
    h, w = a.shape[:2]
    xs = np.arange(phx, w - px / 2, px)
    ys = np.arange(phy, h - py / 2, py)
    out = np.zeros((len(ys), len(xs), 3), np.uint8)
    for j, y0 in enumerate(ys):
        for i, x0 in enumerate(xs):
            # sample the middle half of the cell, take the most common colour
            ya, yb = int(y0 + py * 0.25), max(int(y0 + py * 0.75), int(y0 + py * 0.25) + 1)
            xa, xb = int(x0 + px * 0.25), max(int(x0 + px * 0.75), int(x0 + px * 0.25) + 1)
            block = a[ya:yb, xa:xb].reshape(-1, 3)
            q = (block // 8).astype(np.int32)
            keys = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
            vals, counts = np.unique(keys, return_counts=True)
            k = vals[np.argmax(counts)]
            sel = block[keys == k]
            out[j, i] = sel.mean(axis=0).astype(np.uint8)
    out[out.max(axis=2) < 40] = 0
    return Image.fromarray(out), (px, py)


if __name__ == "__main__":
    im = Image.open(sys.argv[1])
    res, (px, py) = snap(im, float(sys.argv[3]) if len(sys.argv) > 3 else None)
    bbox = res.getbbox()
    if bbox:
        res = res.crop(bbox)
    res.save(sys.argv[2])
    print(f"{sys.argv[1]}: {im.size} -> cell {px:.2f}x{py:.2f} -> art {res.size}")
