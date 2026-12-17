"""Simulate how the firmware draws a pack GIF on the clock face.

Mirrors gifDrawCb in character.cpp: the old 2:1 peek path and the new 4:3
fold path, working on palette indices exactly as the firmware does, then
lays the result out like drawClock (portrait 135x240, landscape 240x135).

Usage: sim_clock.py <pack_dir> <out.png>
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageSequence

PEEK_TOP, CLOCK_TOP = 70, 104


def rgb565(c):
    return ((int(c[0]) >> 3) << 11) | ((int(c[1]) >> 2) << 5) | (int(c[2]) >> 3)


def load(path):
    # Read the global colour table straight from the file, then map each
    # decoded frame back to indices by exact colour (Pillow re-palettises
    # frames after the first, so its own indices can't be trusted).
    raw = Path(path).read_bytes()
    n = 1 << ((raw[10] & 7) + 1)
    pal = np.frombuffer(raw[13:13 + 3 * n], np.uint8).reshape(-1, 3)
    lut = {}
    for i, c in enumerate(pal):
        lut.setdefault(tuple(int(v) for v in c), i)
    frames = []
    for f in ImageSequence.Iterator(Image.open(path)):
        a = np.array(f.convert("RGB"))
        key = (a[..., 0].astype(np.int32) << 16) | (a[..., 1].astype(np.int32) << 8) | a[..., 2]
        ix = np.zeros(key.shape, np.uint8)
        for (r, g, b), i in lut.items():
            ix[key == ((r << 16) | (g << 8) | b)] = i
        frames.append(ix)
    return pal, frames


def draw_half(dst, pal, ix, gx, gy, clip):
    h, w = ix.shape
    for sy in range(0, h, 2):
        y = gy + (sy >> 1)
        if y < 0 or y >= clip:
            continue
        for i in range(w >> 1):
            x = gx + i
            if 0 <= x < dst.shape[1]:
                dst[y, x] = pal[ix[sy, i << 1]]


def draw_34(dst, pal, ix, gx, gy, clip, fold=True):
    h, w = ix.shape
    bg = np.array([rgb565(c) == 0 for c in pal])
    kept = np.zeros(192, bool)
    for sy in range(h):
        phase = sy & 3
        if phase == 3 and not fold:
            continue
        y = gy + sy - (sy >> 2) - (1 if phase == 3 else 0)
        if y < 0 or y >= clip:
            continue
        for i in range(w):
            if (i & 3) == 3:
                continue
            ox = i - (i >> 2)
            idx = ix[sy, i]
            if fold and (i & 3) == 2 and i + 1 < w and bg[idx]:
                idx = ix[sy, i + 1]
            x = gx + ox
            if not (0 <= x < dst.shape[1]):
                continue
            if phase == 3:
                if kept[ox] and not bg[idx]:
                    dst[y, x] = pal[idx]
            else:
                if phase == 2:
                    kept[ox] = bg[idx]
                dst[y, x] = pal[idx]


FONT = ImageFont.load_default()


def text(img, s, cx, cy, size, color):
    """Approximate the firmware's 6x8 font at an integer size, centred."""
    w, h = 6 * len(s), 8
    t = Image.new("L", (w, h), 0)
    ImageDraw.Draw(t).text((0, -2), s, fill=255, font=FONT)
    t = t.resize((w * size, h * size), Image.NEAREST)
    a = np.array(t) > 128
    x0, y0 = cx - a.shape[1] // 2, cy - a.shape[0] // 2
    region = img[y0:y0 + a.shape[0], x0:x0 + a.shape[1]]
    region[a[:region.shape[0], :region.shape[1]]] = color


def portrait(pal, ix, new):
    scr = np.zeros((240, 135, 3), np.uint8)
    h, w = ix.shape
    if new:
        ow, oh = w - w // 4, h - h // 4
        draw_34(scr, pal, ix, (135 - ow) // 2, (CLOCK_TOP - oh) // 2, CLOCK_TOP)
    else:
        ow, oh = w // 2, h // 2
        draw_half(scr, pal, ix, (135 - ow) // 2, (PEEK_TOP - oh) // 2, PEEK_TOP)
    text(scr, "01:07", 67, 140, 4, (255, 255, 255))
    text(scr, ":42", 67, 175, 2, (144, 144, 144))
    text(scr, "Nov 29", 67, 200, 1, (144, 144, 144))
    return scr


def landscape(pal, ix, new):
    scr = np.zeros((135, 240, 3), np.uint8)
    h, w = ix.shape
    if new:
        ow, oh = w - w // 4, h - h // 4
        draw_34(scr, pal, ix, 57 - ow // 2, 67 - oh // 2, 135)
    else:
        draw_half(scr, pal, ix, 57 - w // 4, 45 - h // 4, PEEK_TOP)
    text(scr, "01:07", 170, 42, 3, (255, 255, 255))
    text(scr, "42", 170, 72, 2, (144, 144, 144))
    text(scr, "Sun Nov 29", 170, 102, 2, (144, 144, 144))
    return scr


def frame_border(a, k=3):
    a = np.kron(a, np.ones((k, k, 1), np.uint8))
    return np.pad(a, ((6, 6), (6, 6), (0, 0)), constant_values=70)


def main():
    pack, out = Path(sys.argv[1]), Path(sys.argv[2])
    picks = [("sleep_0.gif", 4), ("heart_0.gif", 12), ("heart_1.gif", 3), ("idle_1.gif", 14)]
    rows_p, rows_l = [], []
    for name, fi in picks:
        pal, frames = load(pack / name)
        ix = frames[fi]
        bgidx = ix[0, 0]
        print(f"{name}: {ix.shape[1]}x{ix.shape[0]}, corner index {bgidx} rgb {tuple(pal[bgidx])} "
              f"rgb565 {rgb565(pal[bgidx])}, black-as-565 entries: "
              f"{[int(i) for i in range(len(pal)) if rgb565(pal[i]) == 0 and i <= ix.max()]}")
        rows_p.append(np.concatenate([frame_border(portrait(pal, ix, False)),
                                      frame_border(portrait(pal, ix, True))], axis=1))
        rows_l.append(np.concatenate([frame_border(landscape(pal, ix, False)),
                                      frame_border(landscape(pal, ix, True))], axis=1))
    top = np.concatenate(rows_p, axis=1)
    bottom = np.concatenate([np.concatenate(rows_l[:2], axis=1), np.concatenate(rows_l[2:], axis=1)], axis=0)
    wmax = max(top.shape[1], bottom.shape[1])
    pad = lambda a: np.pad(a, ((0, 0), (0, wmax - a.shape[1]), (0, 0)))
    Image.fromarray(np.concatenate([pad(top), pad(bottom)], axis=0)).save(out)
    print("saved", out, top.shape, bottom.shape)


if __name__ == "__main__":
    main()
