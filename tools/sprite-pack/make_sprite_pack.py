"""Build a full character pack from ONE animated sprite (no extra art), using
the animations of ../mew-pack/make_mew_states.py that only move, scale and
flip the sprite.

Usage: make_sprite_pack.py <source.gif> <out_dir> <name> <body #RRGGBB> [scale]
The source may have a transparent background; it is put on black, cropped,
and scaled up with nearest-neighbour so the pixels stay crisp. That
intermediate sprite is written next to the source as <name>_base.gif.
Old .gif and .json files in <out_dir> are deleted first.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mew-pack"))
import make_mew_states as m  # noqa: E402


def to_black_gif(src, dst, scale):
    frames, boxes = [], []
    im = Image.open(src)
    for f in ImageSequence.Iterator(im):
        rgba = f.convert("RGBA")
        a = np.array(rgba)
        opaque = a[..., 3] > 0
        rgb = a[..., :3].astype(np.int16)
        # keep dark outlines visible: the generator treats max(rgb) < 22 as background
        mx = rgb.max(axis=2)
        lift = opaque & (mx < 34)
        rgb[lift] = rgb[lift] + (34 - mx[lift])[:, None]
        rgb[~opaque] = 0
        frames.append(rgb.astype(np.uint8))
        ys, xs = np.nonzero(opaque)
        boxes.append((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
    out = []
    for rgb in frames:
        c = Image.fromarray(rgb[y0:y1, x0:x1], "RGB")
        c = c.resize((round(c.width * scale), round(c.height * scale)), Image.NEAREST)
        out.append(c)
    dur = im.info.get("duration", 80)
    out[0].save(dst, save_all=True, append_images=out[1:], duration=dur, loop=0)
    return out[0].size, len(out)


def main():
    src, out_dir, name, body = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4]
    scale = float(sys.argv[5]) if len(sys.argv) > 5 else 2.0
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*"):
        if old.suffix in (".gif", ".json"):
            old.unlink()
    base = Path(src).with_name(f"{name}_base.gif")
    size, n = to_black_gif(src, base, scale)
    print(f"base sprite {size}, {n} frames")
    spr = m.Sprite(base)

    def looped(anim):
        frames, delay, *opt = anim
        return (frames + [frames[0].copy()], delay, *opt)

    teleport = (*m.hello_teleport(spr), 64)
    peek = (*m.idle_peek(spr), 64)
    plan = {
        "sleep": [looped((*m.sleep_drift(spr, False), 64)), looped((*m.sleep_drift(spr, True), 64))],
        "idle": [looped(m.idle_float(spr)), looped(m.idle_figure8(spr)), looped(m.idle_orbit(spr)),
                 m.idle_cross(spr), teleport, looped(m.idle_zoom(spr)), peek,
                 looped(m.idle_bounce(spr)), looped(m.idle_loop(spr))],
        "busy": [looped(m.busy_dash(spr)), looped(m.busy_zigzag(spr)), looped(m.busy_spin(spr))],
        "attention": [looped(m.attention_rush(spr)), looped(m.attention_hop(spr))],
        "celebrate": [looped(m.celebrate_loop(spr, 7, n=26)), looped(m.celebrate_arcs(spr, 19)),
                      looped(m.celebrate_twirl(spr, 3))],
        "dizzy": [looped(m.dizzy_shaken(spr)), looped(m.dizzy_wobble(spr))],
        "heart": [looped(m.heart_pulse(spr, n=16)), looped(m.heart_circle(spr))],
    }
    trick_order = [peek, teleport]
    tricks = [None] * len(trick_order)
    states, total = {}, 0
    for state, variants in plan.items():
        states[state] = []
        for k, variant in enumerate(variants):
            frames, delay, *opt = variant
            delay = m.FRAME_MS.get(state, delay)
            fn = f"{state}_{k}.gif"
            total += m.write_gif(out_dir / fn, frames, delay, *opt)
            states[state].append(fn)
            for j, t in enumerate(trick_order):
                if variant is t and tricks[j] is None:
                    tricks[j] = fn
    manifest = {"name": name,
                "colors": {"body": body, "bg": "#000000", "text": "#FFFFFF", "textDim": "#909090", "ink": "#000000"},
                "states": states, "tricks": tricks}
    text = json.dumps(manifest, indent=2) + "\n"
    (out_dir / "manifest.json").write_text(text, encoding="utf-8")
    count = sum(len(v) for v in states.values())
    print(f"{name}: {count} GIFs, tricks {tricks}, {(total + len(text)) / 1024:.0f} KB")
    assert count + len(tricks) <= 32 and total < 1_800_000


if __name__ == "__main__":
    main()
