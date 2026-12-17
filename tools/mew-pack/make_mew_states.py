"""Build a multi-state character pack for the buddy from one source GIF.

Usage:  python make_mew_states.py <source.gif> <output_pack_dir> [preview.png]

The source is a short sprite loop on a black background. Most animations here
are made by moving, scaling, flipping and rotating that sprite around a larger
canvas and adding small pixel overlays, so the character roams the whole
frame instead of sitting in one spot. Poses the sprite cannot make (asleep
curled up, face close-ups, lying on its back) come from generated pixel-art
stills of the same pet in art/ (see "generated stills" below).

Firmware constraints this relies on:
  * A state with a single GIF plays once and freezes on its last frame; only
    states with two or more GIFs keep looping and rotating. Every state here
    has at least two.
  * Frames must be full and opaque (no delta frames, no transparency), which
    is why the GIFs are written by write_gif() below rather than by Pillow.
  * At most 32 GIF paths (state entries plus the "tricks" list), file names
    under 32 characters, pack under 1.8 MB.
  * "tricks" (this project's firmware addition): GIFs played once when B is
    held on the home screen, cycling through the list.
"""
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

W, H = 128, 136         # canvas; the screen is 135 wide and the pet area 140 tall
CX, CY = W // 2, H // 2
BG_THRESHOLD = 22       # the source has near-black noise; treat it as background
COLORS = 40

# Playback tempo, in milliseconds per frame, by state. This overrides the delay
# each animation suggests. The source sprite's own tail loop runs at 130 ms a
# frame, so values around that keep the tail at its natural speed; smaller is
# faster. Raise these to calm the character down further.
FRAME_MS = {
    "sleep": 250,
    "idle": 140,
    "busy": 100,
    "attention": 110,
    "celebrate": 115,
    "dizzy": 125,
    "heart": 125,
}

# How the firmware plays a state's GIFs (character.cpp / main.cpp), which the
# lengths below are built around:
#   * It notices the end of a GIF when it decodes the LAST frame. If the state
#     has been on this GIF for under 5 s it restarts straight away, so in a
#     loop the last frame only flashes for a moment. Loops therefore get a copy
#     of their first frame appended (looped() in main), which makes that flash
#     invisible.
#   * Once 5 s have passed, the next end moves on to the state's next GIF,
#     holding the last frame for 0.8 s in between. A GIF that should play only
#     once per turn (a little story with a start and an end) needs
#     (frames - 1) x delay >= 5 s: at idle's 140 ms that is ONCE_FRAMES frames.
#     Shorter ones play twice in a row.
#   * Some states are short one-shots that cut off whatever is playing:
#     heart 2 s (approving a prompt within 5 s), dizzy 2 s (shaking it),
#     celebrate 3 s (levelling up). A cut-off never advances the rotation, so
#     those one-shots always show the state's FIRST GIF, from its first frame.
#     The first GIF of heart and dizzy is therefore exactly 2 s long and the
#     first of celebrate exactly 3 s, so the reaction is complete.
#   * A state with a single GIF plays it once and freezes, so every state
#     here has at least two.
ONCE_FRAMES = 37

# ───────────────────────── sprite ─────────────────────────


class Sprite:
    """Source frames as RGBA, with a cache of scaled / flipped copies.

    The source faces left (head on the left, tail trailing right), so `flip`
    is what makes it face right.
    """

    def __init__(self, path):
        self.base = []
        for f in ImageSequence.Iterator(Image.open(path)):
            a = np.array(f.convert("RGB"))
            solid = a.max(axis=2) >= BG_THRESHOLD
            rgba = np.dstack([a, np.where(solid, 255, 0).astype(np.uint8)])
            rgba[~solid] = 0
            self.base.append(Image.fromarray(rgba, "RGBA"))
        self.n = len(self.base)
        self._cache = {}

    def get(self, i, scale=1.0, flip=False):
        key = (i % self.n, round(scale, 3), flip)
        if key not in self._cache:
            im = self.base[key[0]]
            if flip:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            if key[1] != 1.0:
                size = (max(1, round(im.width * key[1])), max(1, round(im.height * key[1])))
                im = im.resize(size, Image.LANCZOS)
            self._cache[key] = im
        return self._cache[key]


def draw(c, spr, i, x, y, scale=1.0, flip=False, angle=0.0, dim=1.0, tint=None):
    """Paste sprite frame i centred on (x, y) of canvas image c."""
    im = spr.get(i, scale, flip)
    if angle:
        im = im.rotate(angle, resample=Image.BICUBIC, expand=True)
    if dim != 1.0 or tint is not None:
        a = np.array(im).astype(np.float32)
        a[..., :3] *= dim
        if tint is not None:
            a[..., :3] *= np.array(tint, np.float32)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
    c.paste(im, (round(x - im.width / 2), round(y - im.height / 2)), im)


def blank():
    return Image.new("RGB", (W, H), (0, 0, 0))


def finish(c):
    a = np.array(c)
    a[a.max(axis=2) < BG_THRESHOLD] = 0
    return a


# ───────────────────────── pixel overlays ─────────────────────────

def stamp(a, rows, x, y, color, scale=2):
    """Draw a pixel glyph ('#' = ink) with its centre at (x, y) on array a."""
    gw, gh = len(rows[0]) * scale, len(rows) * scale
    x0, y0 = round(x - gw / 2), round(y - gh / 2)
    for r, row in enumerate(rows):
        for col, ch in enumerate(row):
            if ch != "#":
                continue
            xa, ya = max(x0 + col * scale, 0), max(y0 + r * scale, 0)
            xb, yb = min(x0 + (col + 1) * scale, W), min(y0 + (r + 1) * scale, H)
            if xa < xb and ya < yb:
                a[ya:yb, xa:xb] = color


def streak(a, x, y, length, color):
    """Horizontal speed line starting at x, extending `length` px (may be negative)."""
    x0, x1 = sorted((round(x), round(x + length)))
    x0, x1 = max(x0, 0), min(x1, W)
    y = round(y)
    if x0 < x1 and 0 <= y < H - 1:
        a[y:y + 2, x0:x1] = color


Z = ["####", "..#.", ".#..", "####"]
BANG = ["##", "##", "##", "##", "..", "##"]
HEART = [".#.#.", "#####", "#####", ".###.", "..#.."]
SPARK = ["..#..", "..#..", "#####", "..#..", "..#.."]
SPARK_S = [".#.", "###", ".#."]
DROP = [".#.", ".#.", "###", "###", ".#."]
STAR = ["..#..", ".###.", "#####", ".###.", "..#.."]
DOT = ["#"]

BLUE = (150, 190, 255)
YELLOW = (255, 222, 70)
RED = (255, 92, 72)
PINK = (255, 110, 150)
PINK_L = (255, 170, 198)
CREAM = (255, 246, 205)
WHITE = (255, 255, 255)
AQUA = (120, 205, 255)
GREY = (120, 120, 140)
CONFETTI = [(255, 92, 72), (255, 222, 70), (120, 205, 255), (140, 230, 130),
            (255, 150, 220), (190, 150, 255)]

TAU = 2 * math.pi


def shade(color, k):
    return tuple(int(v * k) for v in color)


def tri(t):
    """Triangle wave, period 1, range -1..1, starting at -1."""
    t %= 1.0
    return 4 * t - 1 if t < 0.5 else 3 - 4 * t


def tail(spr, i, *starts):
    """Source frame to show at output frame i, so the tail is not always moving.

    The only thing that changes between source frames is the tail, and the
    loop begins and ends on the same pose. So frame 0 is "tail at rest", and
    one pass through the loop is one swish. This holds the rest pose except
    for a swish beginning at each frame index in `starts`; with no starts the
    tail stays still for the whole animation.
    """
    for s in starts:
        if s <= i < s + spr.n:
            return i - s
    return 0


def confetti(seed, count=26):
    rnd = random.Random(seed)
    return [(rnd.randrange(2, W - 2), rnd.randrange(H), rnd.choice([1, 1, 2]),
             rnd.choice(CONFETTI), rnd.randrange(-3, 4), rnd.choice([2, 2, 3])) for _ in range(count)]


def rain(a, bits, i, n):
    for x, y0, loops, col, drift, size in bits:
        y = (y0 + round(i * H * loops / n)) % H
        xx = (x + round(drift * math.sin(TAU * i / n))) % W
        stamp(a, DOT, xx, y, col, size)


# ───────────────────────── animations ─────────────────────────
# Each returns (frames as RGB arrays, frame delay in ms). `spr.n` is the length
# of the source loop.
#
# The calm states (sleep, idle, dizzy, heart) pick their source frame with
# tail(), so the tail rests and only swishes now and then; the number after
# `i` is the frame the swish starts on. The excited states (busy, attention,
# celebrate) pass the frame counter straight through, which keeps the tail
# lashing the whole time.

def idle_float(spr):
    n = spr.n * 3
    out = []
    for i in range(n):
        c = blank()
        draw(c, spr, tail(spr, i, 10), CX + 5 * math.sin(TAU * i / n),
             CY + 6 + 5 * math.sin(TAU * 2 * i / n))
        out.append(finish(c))
    return out, 120


def idle_figure8(spr):
    n = 30
    out = []
    for i in range(n):
        t = TAU * i / n
        moving_right = math.cos(t) > 0
        c = blank()
        draw(c, spr, tail(spr, i, 10), CX + 28 * math.sin(t), CY + 30 * math.sin(2 * t),
             scale=0.76, flip=moving_right, angle=(-1 if moving_right else 1) * 10 * math.cos(2 * t))
        out.append(finish(c))
    return out, 80


def idle_orbit(spr):
    n = 30
    out = []
    for i in range(n):
        t = TAU * i / n
        near = (math.sin(t) + 1) / 2                     # 1 at the bottom of the ellipse
        c = blank()
        draw(c, spr, tail(spr, i, 3), CX + 30 * math.cos(t), CY - 4 + 22 * math.sin(t),
             scale=0.55 + 0.37 * near, flip=math.sin(t) > 0, dim=0.72 + 0.28 * near)
        out.append(finish(c))
    return out, 85


def idle_cross(spr):
    n = 40
    half = n // 2
    out = []
    for i in range(n):
        c = blank()
        if i < half:                                     # right to left across the top
            k = i / half
            draw(c, spr, tail(spr, i, 5), W + 44 - k * (W + 88), 40 + 8 * math.sin(TAU * k * 1.5),
                 scale=0.8)
        else:                                            # back left to right, lower, fully off at the end
            k = (i - half) / (half - 1)
            draw(c, spr, 0, -44 + k * (W + 88), 94 + 8 * math.sin(TAU * k * 1.5), scale=0.8, flip=True)
        out.append(finish(c))
    return out, 75


def idle_bounce(spr):
    n = 36
    s = 0.7
    rx, ry = CX - 96 * s / 2 - 1, CY - 76 * s / 2 - 1
    out = []
    for i in range(n):
        tx, ty = i / n, 2 * i / n
        c = blank()
        draw(c, spr, 0, CX + rx * tri(tx), CY + ry * tri(ty + 0.25), scale=s, flip=(tx % 1.0) < 0.5)
        out.append(finish(c))
    return out, 75


def idle_zoom(spr):
    n = 24
    out = []
    for i in range(n):
        k = (1 - math.cos(TAU * i / n)) / 2              # 0 → 1 → 0
        c = blank()
        draw(c, spr, tail(spr, i, 7), CX + 3 * math.sin(TAU * i / n), CY + 4 - 6 * k,
             scale=0.42 + 0.9 * k, dim=0.6 + 0.4 * k)
        out.append(finish(c))
    return out, 90


def idle_loop(spr):
    n = 28
    out = []
    for i in range(n):
        t = TAU * i / n
        c = blank()
        # Anticlockwise loop on screen; head (left side) leads along the tangent.
        draw(c, spr, 0, CX + 28 * math.sin(-t), CY + 6 - 28 * math.cos(t),
             scale=0.68, angle=-360 * i / n)
        out.append(finish(c))
    return out, 75


def idle_peek(spr):
    """Glide in, hover and glance back, dart out to the left (gone by the last
    frame, which the firmware holds). ONCE_FRAMES long, so it plays once."""
    n = ONCE_FRAMES
    out = []
    for i in range(n):
        c = blank()
        if i < 9:                                        # glide in from the right
            k = 1 - (1 - i / 9) ** 2
            x = W + 50 - k * (W + 50 - CX)
        elif i < 25:                                     # hover and look around
            x = CX + 3 * math.sin(TAU * (i - 9) / 16)
        else:                                            # dart out to the left
            k = ((i - 25) / 11) ** 2
            x = CX - k * (CX + 60)
        flip = 14 <= i < 19                              # glance back over the shoulder
        draw(c, spr, tail(spr, i, 11), x, CY + 6 + 4 * math.sin(TAU * i / 12), scale=0.9, flip=flip)
        out.append(finish(c))
    return out, 90


def idle_trail(spr):
    """Figure-eight with fading afterimages trailing behind."""
    n = 30
    out = []

    def pos(j):
        t = TAU * j / n
        return CX + 30 * math.sin(t), CY + 28 * math.sin(2 * t), math.cos(t) > 0

    for i in range(n):
        c = blank()
        for k, dim in ((3, 0.22), (2, 0.36), (1, 0.55)):
            x, y, right = pos(i - k * 1.6)
            draw(c, spr, i - k, x, y, scale=0.66, flip=right, dim=dim, tint=(1.0, 0.85, 1.15))
        x, y, right = pos(i)
        draw(c, spr, i, x, y, scale=0.66, flip=right)
        out.append(finish(c))
    return out, 80


def idle_teleport(spr):
    """Blink out with a sparkle and reappear somewhere else, three times."""
    spots = [(40, 44, False), (88, 96, True), (62, 70, False)]
    per = 12
    n = per * len(spots)
    out = []
    for i in range(n):
        x, y, flip = spots[i // per]
        k = i % per
        if k < 2:
            scale = 0.25 + 0.3 * k                       # popping in
        elif k >= per - 2:
            scale = 0.25 + 0.3 * (per - 1 - k)           # popping out
        else:
            scale = 0.82
        c = blank()
        draw(c, spr, tail(spr, i, 2 * per + 1), x, y + 3 * math.sin(TAU * k / per), scale=scale,
             flip=flip)
        a = finish(c)
        if k < 2 or k >= per - 2:
            stamp(a, SPARK, x, y, WHITE, 3 if k in (0, per - 1) else 2)
            for dx, dy in ((-16, -10), (14, -14), (18, 10), (-12, 14)):
                stamp(a, SPARK_S, x + dx, y + dy, CREAM, 1)
        out.append(a)
    return out, 90


def idle_trio(spr):
    """Three small copies chasing each other around an ellipse."""
    n = 30
    out = []
    for i in range(n):
        items = []
        for k in range(3):
            t = TAU * (i / n + k / 3)
            near = (math.sin(t) + 1) / 2
            items.append((near, CX + 38 * math.cos(t), CY + 2 + 30 * math.sin(t), math.sin(t) > 0, k))
        c = blank()
        for near, x, y, flip, k in sorted(items):        # far ones first
            draw(c, spr, i + 3 * k, x, y, scale=0.36 + 0.2 * near, flip=flip, dim=0.65 + 0.35 * near)
        out.append(finish(c))
    return out, 85


def sleep_drift(spr, mirror, sway_at=None):
    """Drifting asleep. The tail is still unless `sway_at` names the frame
    where one slow half-swish (out and back) begins."""
    n = 20
    order = [0, 1, 2, 3, 4, 4, 3, 2, 1, 0]
    sgn = -1 if mirror else 1
    out = []
    for i in range(n):
        t = TAU * i / n
        x, y = CX - sgn * 6 + sgn * 12 * math.cos(t), CY + 14 + 9 * math.sin(t)
        swaying = sway_at is not None and sway_at <= i < sway_at + len(order)
        c = blank()
        draw(c, spr, order[i - sway_at] if swaying else 0, x, y, scale=0.85, flip=mirror, dim=0.46,
             tint=(0.92, 0.95, 1.14), angle=sgn * 6 * math.sin(t))
        a = finish(c)
        hx, hy = x - sgn * 24, y - 16                    # roughly above the head
        for k in range(3):
            p = (i / n + k / 3) % 1.0
            stamp(a, Z, hx - sgn * (4 + p * 20), hy - 8 - p * 34, shade(BLUE, 1 - 0.6 * p),
                  1 + round(2 * p))
        out.append(a)
    return out, 210


# ───────────────────────── generated stills ─────────────────────────
# art/*.png: pixel-art stills of the same pet made with Gemini's image model
# (Nano Banana) and snapped back onto their pixel grid (one file pixel = one
# art pixel, black = background). The close-up faces share one framing, so
# they can be swapped frame to frame.

ART = Path(__file__).with_name("art")
PSY = (205, 150, 255)          # psychic sparkle colour


def load_art(name):
    a = np.array(Image.open(ART / name).convert("RGB"))
    return np.dstack([a, np.where(a.max(axis=2) >= 40, 255, 0).astype(np.uint8)])


def bust_frames():
    """Close-up expressions, flipped to face left like the sprite. (art/ also
    has face_look_side.png and face_o.png; they are left out so the eyes and
    mouth stay still.)"""
    names = {"look": "face_look.png", "blink": "face_blink.png", "happy": "face_happy.png"}
    return {k: np.ascontiguousarray(load_art(v)[:, ::-1]) for k, v in names.items()}


def whiten(im, w):
    """Blend an RGBA image towards white (a teleport flash)."""
    if w <= 0:
        return im
    a = np.array(im).astype(np.float32)
    a[..., :3] = a[..., :3] * (1 - w) + 255 * w
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def put_art(c, arr, scale, cx, cy, flash=0.0):
    """Paste an RGBA art array (or image) centred on (cx, cy): integer scales
    stay crisp, others are resampled smoothly."""
    im = arr if isinstance(arr, Image.Image) else Image.fromarray(arr, "RGBA")
    if abs(scale - round(scale)) < 1e-6:
        k = int(round(scale))
        im = im.resize((im.width * k, im.height * k), Image.NEAREST)
    else:
        big = im.resize((im.width * 4, im.height * 4), Image.NEAREST)
        im = big.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)
    im = whiten(im, flash)
    c.paste(im, (round(cx - im.width / 2), round(cy - im.height / 2)), im)


def sparkle(a, cx, cy, radius, count, phase, k=1.0, size=2):
    for j in range(count):
        t = TAU * (j / count + phase)
        stamp(a, SPARK_S, cx + radius * math.cos(t), cy + radius * math.sin(t), shade(PSY, k), size)


def hearts_over(frames, hearts):
    """Overlay rising hearts: (born frame, x, y, size). They shrink away
    rather than fade, since a dimmed pink reads as brown on black. The last
    frame stays clear: the firmware holds it for 0.8 s before the next
    animation, and a heart frozen in mid-air there looks stuck."""
    for i, a in enumerate(frames[:-1]):
        for born, hx, hy, size in hearts:
            age = i - born
            if 0 <= age < 10:
                stamp(a, HEART, hx + 3 * math.sin(age * 0.9 + hx), hy - 2.5 * age,
                      (255, 120, 170), size - (1 if age >= 6 else 0))
    return frames


def sleep_art():
    """Asleep, curled up in the air (generated still, at 2x so the pixels stay
    crisp). It stays put and breathes: it floats up one pixel for about 1.75 s
    of every 4 s. One Z drifts up beside the head on each breath. 32 frames =
    two breaths; both sleep GIFs use it, so the switch between them is
    invisible and the hold at the switch falls on a resting breath."""
    n, per = 32, 16
    pose = load_art("sleep_curled.png")
    tone = np.array((0.94, 0.94, 0.98), np.float32)
    pose[..., :3] = np.clip(pose[..., :3] * tone, 0, 255).astype(np.uint8)
    pw, ph = pose.shape[1] * 2, pose.shape[0] * 2
    cx, cy = W // 2 + 8, H - ph // 2 - 8
    out = []
    for i in range(n):
        up = 1 if 4 <= i % per < 11 else 0
        c = blank()
        put_art(c, pose, 2, cx, cy - up)
        a = finish(c)
        for e in (5, 5 + per):
            age = (i - e) % n
            if age >= 26:
                continue
            q = age / 26
            k = 1.0 if q < 0.6 else 1 - (q - 0.6) / 0.4 * 0.7
            stamp(a, Z, cx - pw / 2 + 2 - 16 * q + 2 * math.sin(q * 6), cy - ph / 2 + 22 - 26 * q,
                  shade(BLUE, k), 2 + round(q))
        out.append(a)
    return out, 250


def hello_peek():
    """Close-up from below: the face pops up from the bottom edge until its
    shoulders rest on it (generated bust at 2x) and holds still, looking up,
    blinking once (eyes and mouth otherwise stay as they are), then beams and
    bounces with hearts popping, and ducks back down. ONCE_FRAMES (37) frames,
    so it plays once per turn rather than twice in a row."""
    b = bust_frames()
    bh = b["look"].shape[0] * 2
    rest = H - bh / 2                                     # shoulders on the bottom edge
    keys = []                                             # (expression, dx, centre y)
    for k in range(6):                                    # pop up, slowing at the top
        t = (k + 1) / 6
        keys.append(("look", 0, H + bh / 2 - (H + bh / 2 - (rest - 4)) * (1 - (1 - t) ** 3)))
    keys.append(("look", 0, rest))
    for k in range(16):
        keys.append(("blink" if k == 6 else "look", 0, rest))
    hearts = []
    for k in range(8):
        keys.append(("happy", 0, rest - (0, 3, 4, 3, 0, 3, 4, 3)[k]))
        if k in (1, 4, 7):
            hearts.append((len(keys) - 1, (10, 118, 104)[k // 3], (44, 56, 14)[k // 3], 3))
    for k in range(5):                                    # duck back down
        t = (k + 1) / 5
        keys.append(("happy", 0, rest + (bh + 4) * t * t))
    keys.append((None, 0, 0))
    frames = []
    for e, dx, y in keys:
        c = blank()
        if e:
            put_art(c, b[e], 2, W // 2 + dx, y)
        frames.append(finish(c))
    return hearts_over(frames, hearts), 140


def _blink_in_out(stay):
    """Teleport timing: sparkles, white flash fading, `stay` normal frames,
    then flash, a flicker off, a brighter flash, sparkles. (kind, flash)."""
    return ([("spark", 0), ("show", 0.75), ("show", 0.35)] + [("show", 0.0)] * stay
            + [("show", 0.5), ("off", 0), ("show", 0.85), ("spark_out", 0)])


def hello_teleport(spr):
    """Teleporting: the pet itself (the original sprite) simply jumps from one
    spot on the screen to another, deliberately without effects, staying
    about 1.4 s at each and swishing its tail once, facing either way.
    4 spots x 10 frames."""
    spots = [(46, 48, False), (84, 98, True), (80, 50, True), (44, 94, False)]
    frames = []
    for x, y, flip in spots:
        for k in range(10):
            c = blank()
            im = spr.get(tail(spr, k, 1), 0.85, flip)
            c.paste(im, (round(x - im.width / 2), round(y - im.height / 2)), im)
            frames.append(finish(c))
    return frames, 140


def hello_roll():
    """Giggling: the pet appears in a psychic bubble in the middle of the
    screen, lying on its back with its feet in the air and its paws to its
    mouth, rocks gently while hearts pop up, then the bubble closes round it
    and it dissolves into stardust. The pose and the bubble frames are
    Gemini's (art/roll_*.png, all on one grid); the timing follows its
    suggestion, with the last fading frame held twice as long. ONCE_FRAMES
    (37) frames, so it plays once per turn; the rocking ends level just
    before the bubble closes, and the last heart is gone by then."""
    names = ["roll_in_1", "roll_in_2"] + ["roll_happy"] * 31 + ["roll_out_1", "roll_out_2", "roll_out_2", None]
    art = {n: load_art(n + ".png") for n in set(names) if n}
    x, y = W // 2, H // 2 + 2
    frames, hearts = [], []
    for k, n in enumerate(names):
        c = blank()
        if n:
            dy = round(2 * math.sin((k - 2) * math.pi / 3)) if n == "roll_happy" else 0
            put_art(c, art[n], 1, x, y - dy)
        frames.append(finish(c))
        if k in (5, 11, 17, 23):
            hearts.append((k, x + (-30, 26, -22, 30)[(k - 5) // 6], y - 32, 2))
    return hearts_over(frames, hearts), 140


# ───────────────────────── tricks (hold B) ─────────────────────────
# Played once on request (firmware: hold B on the home screen), not part of
# any state, so they need not follow the 5 s rule. Each starts and ends on an
# empty screen. Ideas, keyframes (art/trick_*.png, each set on one grid) and
# choreography are Gemini's; the code does the movement and the overlays.
# Anchor offsets (paws, eyes, tail tip, head) are measured on the art, in
# pixels from the centre of the keyframe.

NOTE = ["..##.", "..#.#", "..#..", "..#..", "###..", "###.."]


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_in(t):
    return t ** 3


def ring(a, cx, cy, r, color):
    """A 1-px circle outline on array a."""
    yy, xx = np.ogrid[:H, :W]
    a[np.abs(np.hypot(xx - cx, yy - cy) - r) < 0.7] = color


def art_set(prefix, n):
    return {k: load_art(f"{prefix}_{k}.png") for k in range(1, n + 1)}


def compose(behind, art, x, y, flip=False):
    """One frame: effects drawn by behind(a) go under the keyframe at (x, y)."""
    a = np.zeros((H, W, 3), np.uint8)
    if behind:
        behind(a)
    c = Image.fromarray(a)
    if art is not None:
        put_art(c, np.ascontiguousarray(art[:, ::-1]) if flip else art, 1, x, y)
    return finish(c)


def trick_psychic(paws=(-17, -6), body=10):
    """Eyes closed, paws cupped, motes of energy drifting in; eyes flash, the
    paws push out round an orb and rings and sparks burst out; a happy
    giggle while the sparkles drift down; off the top. 30 frames. `paws` is
    where the orb is; the keyframes have the tail on the right, so they are
    drawn `body` px right of centre to put Mew itself in the middle."""
    art = art_set("trick_psychic", 3)
    h = max(v.shape[0] for v in art.values())
    cx, cy, top = W // 2 + body, H // 2 + 4, -h / 2 - 2
    rnd = random.Random(5)
    motes = [(rnd.uniform(0, TAU), rnd.uniform(28, 42)) for _ in range(6)]
    burst = [TAU * j / 8 + 0.2 for j in range(8)]
    frames = []
    for i in range(30):
        key, x, y = None, cx, cy
        if i < 5:                                            # glide down
            key, y = 1, top + (cy - top) * ease_out((i + 1) / 5)
        elif i < 11:                                         # gather, quivering
            key, x = 1, cx + ((1 if i % 2 else -1) if i >= 7 else 0)
        elif i < 17:                                         # burst
            key, y = 2, cy - 4 + (i % 2)
        elif i < 24:                                         # giggle
            key, y = 3, cy - 4 + round(2 * math.sin((i - 17) * math.pi / 3.5))
        elif i < 29:                                         # float off the top
            key, y = 3, cy - 4 + (top - (cy - 4)) * ease_in((i - 23) / 5)
        px, py = x + paws[0], y + paws[1]

        def behind(a, i=i, px=px, py=py):
            if 5 <= i < 11:
                q = (i - 5) / 6
                for j, (ang, r0) in enumerate(motes):
                    r = r0 * (1 - q)
                    stamp(a, DOT, px + r * math.cos(ang + q), py + r * math.sin(ang + q),
                          PSY if j % 2 else AQUA, 2)
            if 11 <= i < 17:
                k = i - 11
                for lag, col in ((0, PINK_L), (2, AQUA)):
                    r = 8 + 9 * (k - lag)
                    if r > 6:
                        ring(a, px, py, r, col)
        a = compose(behind, art[key] if key else None, x, y)
        if 11 <= i < 17:                                     # sparks fly out, over everything
            k = i - 11
            for j, ang in enumerate(burst):
                r = 14 + 8 * k
                stamp(a, SPARK if k < 3 else SPARK_S, px + r * math.cos(ang), py + 0.85 * r * math.sin(ang),
                      CREAM if j % 2 else AQUA, 1)
        elif 17 <= i < 29:                                   # and drift down, twinkling
            k = i - 17
            for j, ang in enumerate(burst):
                sx, sy = cx + paws[0] + 58 * math.cos(ang), cy + paws[1] + 46 * math.sin(ang) + 2 * k
                stamp(a, SPARK_S if (k + j) % 2 else DOT, sx, sy, CREAM if j % 2 else AQUA, 1)
        frames.append(a)
    return frames, 140


def trick_wave(paw=(-28, -26), head=(-9, -17), body=10):
    """Drifts down, waves one raised paw back and forth with hearts popping
    by it, beams, then glides off to the right. 30 frames. (Gemini's first
    pick here was catching its own tail, but in every drawing the tail
    wrapped round the body, which does not read well at this size.)"""
    art = art_set("trick_wave", 3)
    h = max(v.shape[0] for v in art.values())
    w = max(v.shape[1] for v in art.values())
    cx, cy, top = W // 2 + body, H // 2 + 4, -h / 2 - 2
    frames, hearts = [], []
    for i in range(30):
        key, x, y = None, cx, cy
        if i < 5:                                            # drift down
            key, y = 1, top + (cy - top) * ease_out((i + 1) / 5)
        elif i < 17:                                         # three waves
            key, y = (1, 1, 2, 2)[(i - 5) % 4], cy + ((i - 5) // 2) % 2
        elif i < 24:                                         # beam
            key, y = 3, cy + round(1.5 * math.sin((i - 17) * math.pi / 2))
        elif i < 29:                                         # off to the right, rising
            q = ease_in((i - 23) / 5)
            key, x, y = 3, cx + (W - cx + w / 2 + 4) * q, cy - 10 * q
        a = compose(None, art[key] if key else None, x, y)
        if i in (7, 11, 15):
            hearts.append((i, x + paw[0] + (0, -4, 3)[(i - 7) // 4], y + paw[1], 2))
        if i == 18:
            hearts.append((i, x + head[0] + 14, y + head[1] - 6, 3))
        frames.append(a)
    return hearts_over(frames, hearts), 140


def trick_sing(head=(-13, -17), body=11):
    """Drifts down, hums and sways to the beat (mirrored for the second
    verse) with notes rising beside its head, a little bounce, off the top.
    30 frames. The keyframes have the tail on the right, so they are drawn
    `body` px off centre (the other way when mirrored) to centre Mew."""
    art = art_set("trick_sing", 3)
    h = max(v.shape[0] for v in art.values())
    cx, cy, top = W // 2 + body, H // 2 + 4, -h / 2 - 2
    rnd = random.Random(11)
    notes = []                                               # (born, x, y, colour)
    frames = []
    for i in range(30):
        key, x, y, flip = None, cx, cy, False
        if i < 5:
            key, y = 1, top + (cy - top) * ease_out((i + 1) / 5)
        elif i < 21:                                         # two verses of two beats
            k = i - 5
            flip = k >= 8
            key = (2, 2, 3, 3)[k % 4]
            dx = -4 * math.cos(math.pi * k / 4)
            x = (W // 2 - body if flip else cx) + dx
            y = cy + 2 - 4 * (dx / 4) ** 2
            if k % 3 == 1:
                hx = x + (-head[0] if flip else head[0])
                side = -1 if (k // 4) % 2 else 1
                notes.append((i, hx + side * rnd.randint(16, 22), y + head[1],
                              rnd.choice([PINK_L, AQUA, CREAM])))
        elif i < 24:
            key, y = 1, cy + (0, -2, 0)[i - 21]
        elif i < 29:
            key, y = 1, cy + (top - cy) * ease_in((i - 23) / 5)
        a = compose(None, art[key] if key else None, x, y, flip)
        if i < 29:
            for born, nx, ny, col in notes:
                age = i - born
                if 0 <= age < 9:
                    stamp(a, NOTE, nx + 2 * math.sin(age * 1.1), ny - 3 * age, col, 2 if age < 6 else 1)
        frames.append(a)
    return frames, 140


def busy_dash(spr):
    """Dashes left and right, bobbing. (No speed lines behind it: at this
    size they looked like stray pixels.)"""
    n = 16
    out = []
    for i in range(n):
        k = tri(i / n)                                   # -1 → 1 → -1
        going_right = (i % n) < n // 2
        x, y = CX + 32 * k, CY + 6 * math.sin(TAU * 2 * i / n)
        c = blank()
        draw(c, spr, i * 2, x, y, scale=0.72, flip=going_right)
        out.append(finish(c))
    return out, 60


def busy_zigzag(spr):
    n = 20
    out = []
    for i in range(n):
        x = CX + 30 * tri(i / n)
        y = CY + 28 * tri(3 * i / n + 0.25)
        going_right = (i % n) < n // 2
        c = blank()
        draw(c, spr, i * 2, x, y, scale=0.68, flip=going_right)
        a = finish(c)
        for k in range(3):                               # sweat flung off behind
            p = (i / 5 + k / 3) % 1.0
            stamp(a, DROP, x + (-1 if going_right else 1) * (20 + 14 * p), y - 14 + 16 * p * p, AQUA, 1)
        out.append(a)
    return out, 60


def busy_spin(spr):
    n = 18
    out = []
    for i in range(n):
        t = TAU * i / n
        c = blank()
        draw(c, spr, i * 2, CX + 30 * math.cos(t), CY + 6 + 24 * math.sin(t), scale=0.62,
             flip=math.sin(t) > 0)
        a = finish(c)
        for k in range(3):                               # "working" dots in the middle
            lit = (i // 3) % 3 == k
            stamp(a, DOT, CX - 10 + 10 * k, CY + 6, WHITE if lit else (95, 95, 110), 4)
        out.append(a)
    return out, 60


def attention_rush(spr):
    n = 14
    out = []
    for i in range(n):
        k = abs(math.sin(math.pi * i / 7))               # two lunges at the viewer
        c = blank()
        draw(c, spr, i, CX + 2 * (-1) ** i, CY + 14 - 4 * k, scale=0.66 + 0.6 * k)
        a = finish(c)
        if i % 4 < 3:
            col = RED if (i // 2) % 2 else YELLOW
            stamp(a, BANG, 18, 20, col, 4)
            stamp(a, BANG, W - 18, 20, col, 4)
        out.append(a)
    return out, 85


def attention_hop(spr):
    n = 16
    out = []
    for i in range(n):
        k = tri(i / n)
        hop = abs(math.sin(math.pi * i / 4))
        going_right = i < n // 2
        c = blank()
        draw(c, spr, i, CX + 28 * k, CY + 30 - 34 * hop, scale=0.74, flip=going_right)
        a = finish(c)
        if i % 4 < 3:
            col = YELLOW if (i // 2) % 2 else RED
            for bx in (CX - 22, CX, CX + 22):
                stamp(a, BANG, bx, 16, col, 3)
        out.append(a)
    return out, 80


def celebrate_loop(spr, seed, n=28):
    """One loop-the-loop in confetti. At n=26 and 115 ms it is the 3 s
    level-up reaction."""
    bits = confetti(seed)
    out = []
    for i in range(n):
        t = TAU * i / n
        a = np.zeros((H, W, 3), np.uint8)
        rain(a, bits, i, n)
        c = Image.fromarray(a)
        draw(c, spr, i, CX + 28 * math.sin(t), CY + 6 - 28 * math.cos(t), scale=0.68,
             flip=True, angle=360 * i / n)
        out.append(finish(c))
    return out, 70


def celebrate_arcs(spr, seed):
    n = 30
    bits = confetti(seed)
    out = []
    for i in range(n):
        k = tri(i / n)
        hop = abs(math.sin(math.pi * 3 * i / n))          # three leaps each way
        going_right = i < n // 2
        a = np.zeros((H, W, 3), np.uint8)
        rain(a, bits, i, n)
        c = Image.fromarray(a)
        draw(c, spr, i, CX + 30 * k, CY + 34 - 52 * hop, scale=0.72, flip=going_right,
             angle=(-1 if going_right else 1) * 14 * math.cos(math.pi * 3 * i / n))
        out.append(finish(c))
    return out, 75


def celebrate_twirl(spr, seed):
    n = 24
    rnd = random.Random(seed)
    sparks = [(rnd.randrange(10, W - 10), rnd.randrange(10, H - 10), rnd.random()) for _ in range(9)]
    out = []
    for i in range(n):
        k = (1 - math.cos(TAU * i / n)) / 2
        c = blank()
        draw(c, spr, i, CX, CY + 4, scale=0.6 + 0.55 * k, angle=360 * i / n)
        a = finish(c)
        for x, y, ph in sparks:
            p = (i / n * 2 + ph) % 1.0
            if p < 0.5:
                stamp(a, SPARK if p < 0.3 else SPARK_S, x, y, YELLOW if ph < 0.5 else CREAM, 2 if p < 0.2 else 1)
        out.append(a)
    return out, 75


def dizzy_spiral(spr):
    n = 30
    out = []
    for i in range(n):
        t = TAU * i / n
        r = 14 + 20 * (1 - math.cos(t)) / 2               # radius breathes in and out
        x, y = CX + r * math.cos(2 * t), CY + 6 + r * 0.8 * math.sin(2 * t)
        c = blank()
        draw(c, spr, tail(spr, i, 10), x, y, scale=0.7, angle=30 * math.sin(2 * t),
             flip=math.sin(2 * t) > 0)
        a = finish(c)
        for k in range(3):
            th = 2 * t + TAU * k / 3
            stamp(a, STAR, x + 22 * math.cos(th * 1.5), y - 22 + 6 * math.sin(th * 1.5),
                  YELLOW if math.sin(th * 1.5) > -0.3 else shade(YELLOW, 0.6), 2)
        out.append(a)
    return out, 80


def dizzy_shaken(spr):
    """The 2 s reaction to being shaken: reeling about the middle of the
    screen with stars circling overhead. 16 frames at 125 ms; a closed loop,
    so it also works on the clock face, where dizzy lasts longer."""
    n = 16
    out = []
    for i in range(n):
        t = TAU * i / n
        x, y = CX + 12 * math.sin(t), CY + 10 + 4 * math.sin(2 * t)
        c = blank()
        draw(c, spr, 0, x, y, scale=0.82, angle=22 * math.sin(2 * t), flip=math.cos(t) > 0)
        a = finish(c)
        for k in range(4):
            th = -2 * t + TAU * k / 4
            front = math.sin(th) > 0
            stamp(a, STAR, x + 24 * math.cos(th), y - 32 + 6 * math.sin(th),
                  YELLOW if front else shade(YELLOW, 0.55), 2 if front else 1)
        out.append(a)
    return out, 125


def dizzy_wobble(spr):
    n = 24
    out = []
    for i in range(n):
        t = TAU * i / n
        x, y = CX + 30 * math.sin(t), CY + 8 + 10 * math.sin(2 * t + 0.6)
        c = blank()
        draw(c, spr, 0, x, y, scale=0.8, angle=28 * math.sin(2 * t), flip=math.cos(t) > 0)
        a = finish(c)
        for k in range(4):
            th = -3 * t + TAU * k / 4
            front = math.sin(th) > 0
            stamp(a, STAR, x + 26 * math.cos(th), y - 30 + 7 * math.sin(th),
                  YELLOW if front else shade(YELLOW, 0.55), 2 if front else 1)
        out.append(a)
    return out, 85


def heart_circle(spr):
    n = 30
    out = []

    def pos(j):
        t = TAU * j / n
        return CX + 30 * math.cos(t), CY + 6 + 24 * math.sin(t)

    for i in range(n):
        a = np.zeros((H, W, 3), np.uint8)
        for k in range(1, 8):                             # hearts left behind on the path
            hx, hy = pos(i - k * 2.6)
            stamp(a, HEART, hx, hy - 4 - k, PINK if k < 4 else PINK_L, 3 if k < 3 else (2 if k < 6 else 1))
        c = Image.fromarray(a)
        x, y = pos(i)
        draw(c, spr, tail(spr, i, 10), x, y, scale=0.66, flip=math.sin(TAU * i / n) > 0)
        out.append(finish(c))
    return out, 80


def heart_pulse(spr, n=20):
    """Big heart beating twice over the pet, small hearts rising at the sides.
    At n=16 and 125 ms it is exactly the 2 s approval reaction."""
    out = []
    for i in range(n):
        beat = max(0.0, math.sin(TAU * 2 * i / n)) ** 2    # two beats per loop
        c = blank()
        draw(c, spr, tail(spr, i, 5), CX + 2, CY + 22, scale=0.9 + 0.14 * beat)
        a = finish(c)
        stamp(a, HEART, CX, 26 - 4 * beat, PINK, 5 if beat > 0.3 else 4)
        for k in range(6):                                # small hearts rising at the sides
            p = (i / n + k / 6) % 1.0
            side = -1 if k % 2 else 1
            stamp(a, HEART, CX + side * (40 + 8 * math.sin(TAU * p + k)), H - 10 - p * (H - 24),
                  PINK_L if p > 0.5 else PINK, 2 if p < 0.6 else 1)
        out.append(a)
    return out, 90


# ───────────────────────── GIF writer ─────────────────────────

def lzw(indices, min_code_size):
    clear, eoi = 1 << min_code_size, (1 << min_code_size) + 1
    out, buf, nbits = bytearray(), 0, 0
    size = min_code_size + 1
    table = {bytes([i]): i for i in range(clear)}
    nxt = eoi + 1

    def emit(code):
        nonlocal buf, nbits
        buf |= code << nbits
        nbits += size
        while nbits >= 8:
            out.append(buf & 0xFF)
            buf >>= 8
            nbits -= 8

    emit(clear)
    w = b""
    for b in indices:
        wb = w + bytes([b])
        if wb in table:
            w = wb
            continue
        emit(table[w])
        if nxt < 4096:
            table[wb] = nxt
            nxt += 1
            if nxt > (1 << size) and size < 12:
                size += 1
        else:
            emit(clear)
            table = {bytes([i]): i for i in range(clear)}
            nxt, size = eoi + 1, min_code_size + 1
        w = bytes([b])
    if w:
        emit(table[w])
    emit(eoi)
    if nbits:
        out.append(buf & 0xFF)
    return bytes(out)


def write_gif(path, frames, delay_ms, colors=COLORS):
    """Full-frame, opaque, global-palette GIF89a, verified by decoding it back."""
    strip = Image.fromarray(np.concatenate(frames, axis=1))
    pal_img = strip.quantize(colors=colors, method=Image.MEDIANCUT, dither=Image.NONE)
    palette = np.array(pal_img.getpalette()[:768], np.uint8).reshape(-1, 3)
    indexed = [np.asarray(Image.fromarray(f).quantize(palette=pal_img, dither=Image.NONE), np.uint8)
               for f in frames]
    bits = max(2, math.ceil(math.log2(max(int(ix.max()) for ix in indexed) + 1)))
    table = palette[:1 << bits].tobytes().ljust(3 * (1 << bits), b"\0")
    out = bytearray(b"GIF89a")
    out += W.to_bytes(2, "little") + H.to_bytes(2, "little")
    out += bytes([0x80 | 0x70 | (bits - 1), 0, 0]) + table
    out += b"\x21\xFF\x0BNETSCAPE2.0\x03\x01\x00\x00\x00"
    cs = max(2, round(delay_ms / 10))
    for ix in indexed:
        out += b"\x21\xF9\x04\x04" + cs.to_bytes(2, "little") + b"\x00\x00"
        out += b"\x2C\x00\x00\x00\x00" + W.to_bytes(2, "little") + H.to_bytes(2, "little") + b"\x00"
        data = lzw(ix.tobytes(), bits)
        out += bytes([bits])
        for o in range(0, len(data), 255):
            chunk = data[o:o + 255]
            out += bytes([len(chunk)]) + chunk
        out += b"\x00"
    out += b"\x3B"
    Path(path).write_bytes(out)

    chk = Image.open(path)
    assert chk.size == (W, H) and chk.n_frames == len(frames), f"{path}: frame count / size mismatch"
    for i, f in enumerate(ImageSequence.Iterator(chk)):
        assert np.array_equal(np.array(f.convert("RGB")), palette[indexed[i]]), \
            f"{path}: frame {i} does not round-trip"
    return len(out)


# ───────────────────────── build ─────────────────────────

def main():
    src_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    preview = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*"):
        if old.suffix in (".gif", ".json"):
            old.unlink()

    spr = Sprite(src_path)

    def looped(anim):
        """A closed loop: append a copy of the first frame, which is the one
        the firmware only flashes (see the timing notes at the top)."""
        frames, delay, *opt = anim
        return (frames + [frames[0].copy()], delay, *opt)

    # The third number, where given, is the palette size: the blue eyes,
    # blush, hearts and sparkles are a small share of the pixels and get
    # merged into the pinks with the default 40 colours.
    # Sleep: the curled-up still. The state needs two GIFs to keep looping, so
    # both are the same animation and the switch is invisible (sleep_drift,
    # the older drifting sleep, is kept above but unused).
    sleep = looped((*sleep_art(), 64))
    # The three little stories play once per turn; spread them through idle
    # so they do not come one after another.
    peek = (*hello_peek(), 96)
    teleport = (*hello_teleport(spr), 64)
    roll = (*hello_roll(), 96)
    plan = {
        "sleep": [sleep, sleep],
        # idle_trio and idle_trail are left out on purpose: both put several
        # copies of the character on screen, which reads as a glitch. The old
        # sparkle teleport (idle_teleport) is replaced by the plain one.
        "idle": [looped(idle_float(spr)), looped(idle_figure8(spr)), peek,
                 looped(idle_orbit(spr)), idle_cross(spr), teleport,
                 looped(idle_zoom(spr)), idle_peek(spr), looped(idle_bounce(spr)),
                 roll, looped(idle_loop(spr))],
        "busy": [looped(busy_dash(spr)), looped(busy_zigzag(spr)), looped(busy_spin(spr))],
        "attention": [looped(attention_rush(spr)), looped(attention_hop(spr))],
        # First GIF of celebrate, dizzy and heart = their one-shot reaction.
        "celebrate": [looped(celebrate_loop(spr, 7, n=26)), looped(celebrate_arcs(spr, 19)),
                      looped(celebrate_twirl(spr, 3))],
        "dizzy": [looped(dizzy_shaken(spr)), looped(dizzy_wobble(spr))],
        "heart": [looped(heart_pulse(spr, n=16)), looped(heart_circle(spr))],
    }

    # Tricks: played once when B is held on the home screen (this project's
    # firmware; the original firmware ignores the list), cycling in this order.
    # The three idle stories are reused by name; the trick-only ones get
    # their own files. Every entry, reused or not, takes one of the
    # firmware's 32 path slots.
    extra = {
        "trick_psychic.gif": (*trick_psychic(), 96),
        "trick_wave.gif": (*trick_wave(), 96),
        "trick_sing.gif": (*trick_sing(), 96),
    }
    trick_order = [peek, "trick_psychic.gif", roll, "trick_wave.gif", teleport, "trick_sing.gif"]
    tricks = [t if isinstance(t, str) else None for t in trick_order]

    states, total, rows = {}, 0, []
    for state, variants in plan.items():
        states[state] = []
        for k, variant in enumerate(variants):
            frames, delay, *opt = variant                         # opt: palette size
            delay = FRAME_MS.get(state, delay)
            name = f"{state}_{k}.gif"
            size = write_gif(out_dir / name, frames, delay, *opt)
            total += size
            states[state].append(name)
            for j, t in enumerate(trick_order):
                if variant is t and tricks[j] is None:
                    tricks[j] = name
            run = (len(frames) - 1) * delay                        # until the firmware sees the end
            plays = 1 if run >= 5000 else math.ceil(5000 / run)
            print(f"{name:16} {len(frames):3} frames x {delay:3} ms = {run/1000:4.2f}s, "
                  f"plays {plays}x per turn  {size/1024:6.1f} KB")
            picks = [frames[round(j * (len(frames) - 1) / 7)] for j in range(8)]
            rows.append(np.concatenate(picks, axis=1))

    for name, (frames, delay, *opt) in extra.items():
        size = write_gif(out_dir / name, frames, delay, *opt)
        total += size
        print(f"{name:16} {len(frames):3} frames x {delay:3} ms = {len(frames) * delay / 1000:4.2f}s, "
              f"trick only          {size/1024:6.1f} KB")
        picks = [frames[round(j * (len(frames) - 1) / 7)] for j in range(8)]
        rows.append(np.concatenate(picks, axis=1))

    manifest = {
        "name": "mew",
        "colors": {"body": "#EBA9C3", "bg": "#000000", "text": "#FFFFFF",
                   "textDim": "#909090", "ink": "#000000"},
        "states": states,
        "tricks": tricks,
    }
    assert None not in tricks
    text = json.dumps(manifest, indent=2) + "\n"
    (out_dir / "manifest.json").write_text(text, encoding="utf-8")
    total += len(text)
    count = sum(len(v) for v in states.values())
    print(f"\n{count} state GIFs + {len(tricks)} trick entries (firmware max 32 paths), "
          f"{count + len(extra)} files, tricks {tricks}, pack total {total/1024:.0f} KB (upload limit 1757 KB)")
    assert count + len(tricks) <= 32 and total < 1_800_000

    if preview:
        Image.fromarray(np.concatenate(rows, axis=0)).save(preview)


if __name__ == "__main__":
    main()
