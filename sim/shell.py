"""A front view of the StickS3 around the simulated screen, for a 1080x1920
vertical video.

Layout from M5Stack's product photos and the real footage: a 48 x 24 mm body
(2:1), matte charcoal plastic with rounded edges; the black screen window
near the top, about two thirds of the body width; the blue KEY1 pill under the
screen; a small blue KEY2 on the right side and the power button on the left
side, both just peeking out past the edge in a front view. No logos and no
LED (the firmware's "LED" pin on the StickS3 is a USB data line).
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

CANVAS = (1080, 1920)
SCALE = 4                                   # device pixel -> 4x4 video pixels
SCREEN = (135 * SCALE, 240 * SCALE)         # 540 x 960
BEZEL = 14
BODY_W = 860                                # window / body ~ 0.66, body 2:1
BODY_H = 1720
RADIUS = 104
WINDOW_TOP = 140                            # from the body's top edge
BUTTON = (320, 72)                          # KEY1 pill
BUTTON_GAP = 250                            # window bottom -> KEY1 centre

rng = np.random.default_rng(7)


def _vgrad(size, top, bottom):
    w, h = size
    t = np.linspace(0, 1, h)[:, None, None]
    a = np.array(top, float) * (1 - t) + np.array(bottom, float) * t
    return np.repeat(a, w, axis=1)


def _rrect_mask(size, box, r, blur=0):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rounded_rectangle(box, r, fill=255)
    if blur: m = m.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(m, float) / 255


def _over(img, mask, color, alpha=1.0):
    """Paint `color` over float image `img` through `mask` (0..1)."""
    a = (mask * alpha)[..., None]
    img[:] = img * (1 - a) + np.array(color, float) * a


def make(ss=2):
    """Returns (background frame as HxWx3 uint8, (x, y) of the screen's top-left)."""
    W, H = CANVAS[0] * ss, CANVAS[1] * ss
    img = _vgrad((W, H), (236, 232, 227), (210, 203, 195))           # soft studio backdrop

    bx0 = (CANVAS[0] - BODY_W) // 2 * ss
    by0 = (CANVAS[1] - BODY_H) // 2 * ss
    bx1, by1, r = bx0 + BODY_W * ss, by0 + BODY_H * ss, RADIUS * ss
    body_box = (bx0, by0, bx1, by1)

    # contact shadow and a wider soft shadow
    _over(img, _rrect_mask((W, H), (bx0 + 30 * ss, by0 + 60 * ss, bx1 - 30 * ss, by1 + 40 * ss), r, 60 * ss), (70, 60, 52), 0.55)
    _over(img, _rrect_mask((W, H), (bx0 + 20 * ss, by1 - 40 * ss, bx1 - 20 * ss, by1 + 14 * ss), r, 14 * ss), (40, 34, 30), 0.45)

    # side buttons peeking out: KEY2 (blue) on the right, power on the left
    k2y = (CANVAS[1] - BODY_H) // 2 + WINDOW_TOP + SCREEN[1] + 2 * BEZEL + BUTTON_GAP - 40
    pwy = (CANVAS[1] + BODY_H) // 2 - 330
    for (x0, y0, x1, y1, col) in [
        (bx1 - 6 * ss, (k2y - 58) * ss, bx1 + 7 * ss, (k2y + 58) * ss, (36, 120, 210)),
        (bx0 - 7 * ss, (pwy - 48) * ss, bx0 + 6 * ss, (pwy + 48) * ss, (58, 60, 64)),
    ]:
        _over(img, _rrect_mask((W, H), (x0, y0, x1, y1), 6 * ss, 1 * ss), col)

    # body: charcoal matte plastic, pillow shading toward the rounded edges,
    # light from the top left (highlight rim there, darker rim bottom right)
    m = _rrect_mask((W, H), body_box, r, 0.7 * ss)
    base = _vgrad((W, H), (92, 94, 99), (70, 72, 77))
    pillow = _rrect_mask((W, H), (bx0 + 10 * ss, by0 + 10 * ss, bx1 - 10 * ss, by1 - 10 * ss), r, 26 * ss)
    base *= (0.80 + 0.20 * pillow)[..., None]
    gx = np.linspace(1.05, 0.95, W)[None, :, None]
    base *= gx
    img[:] = img * (1 - m[..., None]) + base * m[..., None]
    inner = _rrect_mask((W, H), body_box, r)
    hl = np.clip(inner - np.roll(np.roll(inner, 5 * ss, 0), 5 * ss, 1), 0, 1)
    sh = np.clip(inner - np.roll(np.roll(inner, -5 * ss, 0), -5 * ss, 1), 0, 1)
    hl = np.asarray(Image.fromarray((hl * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3 * ss)), float) / 255
    sh = np.asarray(Image.fromarray((sh * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4 * ss)), float) / 255
    _over(img, hl * inner, (190, 192, 198), 0.55)
    _over(img, sh * inner, (30, 31, 34), 0.55)

    # screen window: black glass, hairline edge, faint inner shadow
    sw, shh = SCREEN
    wx0 = (CANVAS[0] - (sw + 2 * BEZEL)) // 2
    wy0 = (CANVAS[1] - BODY_H) // 2 + WINDOW_TOP
    wx1, wy1 = wx0 + sw + 2 * BEZEL, wy0 + shh + 2 * BEZEL
    wbox = (wx0 * ss, wy0 * ss, wx1 * ss, wy1 * ss)
    _over(img, _rrect_mask((W, H), (wbox[0] - 3 * ss, wbox[1] - 3 * ss, wbox[2] + 3 * ss, wbox[3] + 3 * ss), 30 * ss, 1 * ss), (48, 49, 53))
    _over(img, _rrect_mask((W, H), wbox, 26 * ss, 0.6 * ss), (6, 6, 8))
    edge = _rrect_mask((W, H), wbox, 26 * ss) - _rrect_mask((W, H), (wbox[0] + 2 * ss, wbox[1] + 2 * ss, wbox[2] - 2 * ss, wbox[3] - 2 * ss), 24 * ss)
    _over(img, np.clip(edge, 0, 1), (40, 42, 46), 0.9)

    # KEY1: blue pill sitting in a slightly darker recess
    cy = wy1 + BUTTON_GAP
    pw, ph = BUTTON
    px0, py0 = (CANVAS[0] - pw) // 2, cy - ph // 2
    _over(img, _rrect_mask((W, H), ((px0 - 8) * ss, (py0 - 8) * ss, (px0 + pw + 8) * ss, (py0 + ph + 8) * ss), (ph // 2 + 8) * ss, 2 * ss), (44, 45, 49))
    key = _rrect_mask((W, H), (px0 * ss, py0 * ss, (px0 + pw) * ss, (py0 + ph) * ss), ph // 2 * ss, 0.6 * ss)
    blue = _vgrad((W, H), (66, 152, 234), (30, 110, 200))
    img[:] = img * (1 - key[..., None]) + blue * key[..., None]
    _over(img, _rrect_mask((W, H), ((px0 + 22) * ss, (py0 + 6) * ss, (px0 + pw - 22) * ss, (py0 + 18) * ss), 8 * ss, 4 * ss), (150, 200, 245), 0.35)

    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize(CANVAS, Image.LANCZOS)
    a = np.asarray(out, float)
    # fine grain on the plastic only (not the glass or the backdrop)
    bm = _rrect_mask(CANVAS, ((CANVAS[0] - BODY_W) // 2, (CANVAS[1] - BODY_H) // 2,
                              (CANVAS[0] + BODY_W) // 2, (CANVAS[1] + BODY_H) // 2), RADIUS)
    wm = _rrect_mask(CANVAS, (wx0 - 4, wy0 - 4, wx1 + 4, wy1 + 4), 30)
    grain = rng.normal(0, 2.4, a.shape[:2])[..., None]
    a += grain * (bm * (1 - wm))[..., None]
    return np.clip(a, 0, 255).astype(np.uint8), (wx0 + BEZEL, wy0 + BEZEL)


if __name__ == "__main__":
    import sys
    base, pos = make()
    Image.fromarray(base).save(sys.argv[1] if len(sys.argv) > 1 else "shell_preview.png")
    print("screen at", pos)
