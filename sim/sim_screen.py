"""Re-creates the StickS3 screen (135x240) as a crisp video, following the
firmware's drawing rules, for when filming the tiny LCD looks bad.

Everything shown comes from the real device assets and code paths:
  - the character pack GIFs (default: firmware/characters/mew, the files
    that go on the device)
  - the 6x8 GLCD font, extracted from a firmware build (glcdfont.json)
  - layout, colours (RGB565), toast / approval / clock drawing, GIF placement,
    the 4:3 clock-face downscale and the playback rules (5 s dwell, 0.8 s hold,
    one-shots, tricks) as in firmware/src/main.cpp and character.cpp
  - tones with the firmware's / BuddyPing's frequencies and timings

Usage:
  python sim_screen.py timeline.json out.mp4 [--scale 8] [--fps 30] [--shell]
                       [--pack path/to/character] [--still seconds]
The timeline format is described in README.md next to this script.
"""
import datetime, json, subprocess, sys, wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                             # repository root
PACK = ROOT / "firmware" / "characters" / "mew"
if "--pack" in sys.argv[:-1]:                  # read here: the manifest loads at import
    PACK = Path(sys.argv[sys.argv.index("--pack") + 1])
W, H, CX = 135, 240, 67
DWELL_MS, HOLD_MS = 5000, 800                  # VARIANT_DWELL_MS, ANIM_PAUSE_MS
CHAR_CLOCK_TOP = 104

def rgb565(rgb):
    """What the panel shows for a colour after the 16-bit conversion."""
    r, g, b = rgb
    r5, g6, b5 = r >> 3, g >> 2, b >> 3
    return ((r5 * 255 + 15) // 31, (g6 * 255 + 31) // 63, (b5 * 255 + 15) // 31)

def c565(v):
    return rgb565((((v >> 11) & 31) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3))

def hexcol(s):
    return rgb565(tuple(int(s[i:i + 2], 16) for i in (1, 3, 5)))

MANIFEST = json.loads((PACK / "manifest.json").read_text(encoding="utf-8"))
PAL = {k: hexcol(v) for k, v in MANIFEST["colors"].items()}
HOT, GREEN = c565(0xFA20), c565(0x07E0)
FONT = json.loads((HERE / "glcdfont.json").read_text())

# Tones (Hz) per agent, as in BuddyPing.DefaultNotes; Claude's are the firmware's.
NOTES = {
    ("codex", "ask"): [1047, 1047], ("codex", "done"): [1319, 1760],
    ("antigravity", "ask"): [1397, 1397, 1397], ("antigravity", "done"): [1175, 1568, 2349],
    ("workbuddy", "ask"): [880, 880, 880], ("workbuddy", "done"): [1047, 1319, 1568, 2093],
}
DEFAULT_NOTES = {"ask": [1047, 1047], "done": [1319, 1760]}


# ---------------------------------------------------------------- drawing

class Screen:
    def __init__(self):
        self.px = np.zeros((H, W, 3), np.uint8)

    def fill_rect(self, x, y, w, h, col):
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if x1 > x0 and y1 > y0:
            self.px[y0:y1, x0:x1] = col

    def char(self, x, y, ch, fg, bg, s=1):
        code = ord(ch) if ord(ch) < 256 else ord("?")
        for col in range(6):
            bits = FONT[code * 5 + col] if col < 5 else 0
            for row in range(8):
                on = bits >> row & 1
                if on or bg is not None:
                    self.fill_rect(x + col * s, y + row * s, s, s, fg if on else bg)

    def text(self, x, y, s, fg, bg=None, size=1):
        for ch in s:
            self.char(x, y, ch, fg, bg, size)
            x += 6 * size
        return x

    def text_mc(self, cx, cy, s, fg, bg=None, size=1):
        """drawString with MC_DATUM (centre)."""
        self.text(cx - len(s) * 6 * size // 2, cy - 8 * size // 2, s, fg, bg, size)


def wrap_into(text, max_rows, width):
    """Port of wrapInto(): word wrap with a one-space continuation indent."""
    out, row, col, cur = [], 0, 0, ""
    words = text.split(" ")
    for w in [w for w in words if w]:
        need = (1 if col > 0 else 0) + len(w)
        if col + need > width:
            out.append(cur); row += 1
            if row >= max_rows: return out
            cur, col = " ", 1
        if col > 1 or (col == 1 and cur[0] != " "):
            cur += " "; col += 1
        while len(w) > width - col:
            take = width - col
            cur += w[:take]; w = w[take:]
            out.append(cur); row += 1
            if row >= max_rows: return out
            cur, col = " ", 1
        cur += w; col += len(w)
    if col > 0 and row < max_rows: out.append(cur)
    return out


# ---------------------------------------------------------------- GIFs

class Gif:
    cache = {}

    def __init__(self, name):
        im = Image.open(PACK / name)
        self.frames, self.durs = [], []
        for fr in ImageSequence.Iterator(im):
            a = np.asarray(fr.convert("RGB"), np.uint8).copy()
            a[..., 0] = ((a[..., 0] >> 3).astype(np.int32) * 255 + 15) // 31
            a[..., 1] = ((a[..., 1] >> 2).astype(np.int32) * 255 + 31) // 63
            a[..., 2] = ((a[..., 2] >> 3).astype(np.int32) * 255 + 15) // 31
            self.frames.append(a)
            self.durs.append(max(20, fr.info.get("duration", 100)))
        self.h, self.w = self.frames[0].shape[:2]
        self._clock = {}

    @classmethod
    def get(cls, name):
        if name not in cls.cache: cls.cache[name] = Gif(name)
        return cls.cache[name]

    def clock_frame(self, i):
        """4:3 downscale with the firmware's fold rule (rows/cols 4k+3 fold into 4k+2)."""
        if i in self._clock: return self._clock[i]
        src = self.frames[i]
        bg = np.array(PAL["bg"], np.uint8)
        isbg = np.all(src == bg, axis=2)
        ow, oh = self.w - self.w // 4, self.h - self.h // 4
        out = np.zeros((oh, ow, 3), np.uint8); out[:] = bg
        kept = np.ones(ow, bool)
        for y in range(self.h):
            ph = y & 3
            oy = y - (y >> 2) - (1 if ph == 3 else 0)
            for x in range(self.w):
                if (x & 3) == 3: continue
                ox = x - (x >> 2)
                pix, pb = src[y, x], isbg[y, x]
                if (x & 3) == 2 and x + 1 < self.w and pb:
                    pix, pb = src[y, x + 1], isbg[y, x + 1]
                if ph == 3:
                    if kept[ox] and not pb: out[oy, ox] = pix
                else:
                    if ph == 2: kept[ox] = pb
                    out[oy, ox] = pix
        self._clock[i] = out
        return out


# ---------------------------------------------------------------- playback

class Player:
    """A state's GIF rotation, played like character.cpp: the end of a GIF is
    noticed when its last frame is drawn; under 5 s the GIF restarts at once,
    after that the last frame is held 0.8 s and the next variant opens.
    A trick plays once, holds its last frame 0.8 s, then the state resumes."""

    def __init__(self):
        self.rot = {s: 0 for s in MANIFEST["states"]}
        self.state, self.gif, self.trick = None, None, False
        self.next_trick = 0

    def open(self, name, t):
        self.gif = Gif.get(name)
        self.fi, self.frame_end, self.variant_start, self.hold_until = 0, t + self.gif.durs[0], t, None

    def set_state(self, s, t, force=False):
        if s == self.state and not force: return
        self.state, self.trick = s, False
        self.open(MANIFEST["states"][s][self.rot[s]], t)

    def restart(self, t):                       # characterInvalidate: same GIF from frame 0
        if self.trick: self.trick = False
        self.set_state(self.state, t, force=True)

    def play_trick(self, name, t):
        # A timeline written for another pack may name a file this pack lacks:
        # then play this pack's own "tricks" in turn, as the firmware does.
        if not name or not (PACK / name).exists():
            tricks = MANIFEST.get("tricks") or []
            if not tricks: return
            name = tricks[self.next_trick % len(tricks)]
            self.next_trick += 1
        self.trick = True
        self.open(name, t)

    def tick(self, t):
        lst = MANIFEST["states"][self.state]
        while True:
            if self.hold_until is not None:
                if t < self.hold_until: return
                T, self.hold_until = self.hold_until, None
                if self.trick:
                    self.set_state(self.state, T, force=True)
                else:
                    self.rot[self.state] = (self.rot[self.state] + 1) % len(lst)
                    self.open(lst[self.rot[self.state]], T)
                continue
            if t < self.frame_end: return
            T = self.frame_end
            self.fi += 1
            last = len(self.gif.frames) - 1
            if self.fi < last:
                self.frame_end = T + self.gif.durs[self.fi]
                continue
            self.fi = last                      # last frame drawn: end noticed now
            if self.trick or T - self.variant_start >= DWELL_MS:
                self.hold_until = T + HOLD_MS
            else:
                self.fi, self.frame_end = 0, T + 16 + self.gif.durs[0]


def clock_state(dt, now_ms):
    """Time-of-day schedule of the charging clock face (main.cpp)."""
    h, dow = dt.hour, (dt.weekday() + 1) % 7    # 0 = Sunday, as on the device
    weekend, friday = dow in (0, 6), dow == 5
    n = int(now_ms)
    if 1 <= h < 7: return "sleep"
    if weekend: return "heart" if n // 8000 % 6 == 0 else "sleep"
    if h < 9: return "idle" if n // 6000 % 4 == 0 else "sleep"
    if h == 12: return "heart" if n // 5000 % 3 == 0 else "idle"
    if friday and h >= 15: return "celebrate" if n // 4000 % 3 == 0 else "idle"
    if h >= 22 or h == 0: return "dizzy" if n // 7000 % 3 == 0 else "sleep"
    return "sleep" if n // 10000 % 5 == 0 else "idle"


# ---------------------------------------------------------------- timeline

def notes_for(ev):
    k = (ev.get("from", "").lower(), ev["kind"])
    return ev.get("notes") or NOTES.get(k) or DEFAULT_NOTES[ev["kind"]]

def tones(events):
    """(start_ms, Hz, length_ms) for every sound the timeline makes."""
    out = []
    for ev in events:
        t = ev["t"] * 1000
        d = ev["do"]
        if d == "ping":
            ns = notes_for(ev)
            out += [(t + 150 * i, f, 140 if i == len(ns) - 1 else 90) for i, f in enumerate(ns)]
        elif d == "claude_ask": out.append((t, 1200, 80))
        elif d == "approve":    out.append((t, 2400, 60))
        elif d == "claude_done": out += [(t, 1568, 90), (t + 110, 2093, 140)]
        elif d == "trick":      out.append((t, 2000, 50))
    return out

def write_wav(path, tone_list, length_ms, rate=44100):
    n = int(length_ms / 1000 * rate) + rate
    buf = np.zeros(n, np.float64)
    for start, f, dur in tone_list:
        i0, m = int(start / 1000 * rate), int(dur / 1000 * rate)
        tt = np.arange(m) / rate
        # buzzer-like: square wave from its first odd harmonics, short fades
        w = sum(np.sin(2 * np.pi * f * k * tt) / k for k in (1, 3, 5, 7))
        fade = np.minimum(1, np.minimum(np.arange(m), m - np.arange(m)) / (0.004 * rate))
        seg = buf[i0:i0 + m]
        seg += 0.22 * w[:len(seg)] * fade[:len(seg)]
    pcm = (np.clip(buf, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- the device

class Device:
    def __init__(self, events):
        self.events = sorted(events, key=lambda e: e["t"])
        self.ei = 0
        self.scr, self.player = Screen(), Player()
        self.base, self.oneshot, self.toast, self.prompt = "idle", None, None, None
        self.msg, self.lines, self.clock, self.was_clocking = "", [], None, False
        self.player.set_state("idle", 0)

    def heart(self, T):
        if self.oneshot is None or T >= self.oneshot[1]:
            self.oneshot = ("heart", T + 2000)

    def apply(self, ev):
        T, d = ev["t"] * 1000, ev["do"]
        if d == "state":
            if "rot" in ev: self.player.rot[ev["state"]] = ev["rot"]
            self.base = ev["state"]
            if ev.get("restart", True): self.player.set_state(ev["state"], T, force=True)
        elif d == "ping":
            ask = ev["kind"] == "ask"
            self.toast = dict(ask=ask, frm=ev.get("from", "Agent")[:15], text=ev.get("text", "")[:43],
                              until=T + (12000 if ask else 6000))
            if not ask and not self.prompt: self.heart(T)
        elif d == "claude_ask":
            self.prompt = dict(tool=ev.get("tool", "Bash")[:19], hint=ev.get("hint", "")[:43], at=T, sent=False, clear=None)
        elif d == "approve" and self.prompt:
            self.prompt["sent"], self.prompt["clear"] = True, T + ev.get("clear_after", 0.6) * 1000
            if T - self.prompt["at"] < 5000: self.oneshot = ("heart", T + 2000)
        elif d == "trick":
            self.player.play_trick(ev["gif"], T)
        elif d == "shake":
            self.oneshot = ("dizzy", T + 2000)
        elif d == "msg":
            self.msg, self.lines = ev.get("text", ""), ev.get("lines", [])
        elif d == "clock":
            self.clock = (datetime.datetime.fromisoformat(ev["datetime"]), T) if ev.get("on", True) else None

    def step(self, t):
        while self.ei < len(self.events) and self.events[self.ei]["t"] * 1000 <= t:
            self.apply(self.events[self.ei]); self.ei += 1
        if self.prompt and self.prompt["clear"] is not None and t >= self.prompt["clear"]: self.prompt = None
        if self.toast and t >= self.toast["until"]: self.toast = None
        if self.oneshot and t >= self.oneshot[1]: self.oneshot = None
        base = "attention" if self.prompt else self.base
        active = self.oneshot[0] if self.oneshot else base
        clocking = self.clock is not None and not self.toast and not self.prompt
        if clocking != self.was_clocking:       # scale change: the GIF reopens from frame 0
            self.was_clocking = clocking
            self.player.restart(t)
        now_dt = None
        if clocking:
            dt0, t0 = self.clock
            now_dt = dt0 + datetime.timedelta(milliseconds=t - t0)
            active = clock_state(now_dt, t)
        if not self.player.trick or active != self.player.state:
            self.player.set_state(active, t)
        self.player.tick(t)
        self.draw(t, clocking, now_dt)
        return self.scr.px

    def draw(self, t, clocking, now_dt):
        s, p = self.scr, PAL
        s.px[:] = p["bg"]
        g = self.player.gif
        if clocking:
            fr = g.clock_frame(self.player.fi)
            x, y = (W - fr.shape[1]) // 2, (CHAR_CLOCK_TOP - fr.shape[0]) // 2
            s.px[y:y + fr.shape[0], x:x + fr.shape[1]] = fr
            s.fill_rect(0, CHAR_CLOCK_TOP, W, H - CHAR_CLOCK_TOP, p["bg"])
            mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[now_dt.month - 1]
            s.text_mc(CX, 140, f"{now_dt.hour:02d}:{now_dt.minute:02d}", p["text"], p["bg"], 4)
            s.text_mc(CX, 175, f":{now_dt.second:02d}", p["textDim"], p["bg"], 2)
            s.text_mc(CX, 200, f"{mon} {now_dt.day:02d}", p["textDim"], p["bg"], 1)
            return
        fr = g.frames[self.player.fi]
        x, y = (W - g.w) // 2, (140 - g.h) // 2
        s.px[y:y + g.h, x:x + g.w] = fr
        if self.prompt:
            self.draw_approval(t); return
        area = 3 * 8 + 4
        s.fill_rect(0, H - area, W, area, p["bg"])
        if self.lines:
            shown = self.lines[-3:]
            for i, ln in enumerate(shown):
                s.text(4, H - area + 2 + i * 8, ln[:21], p["text"] if i == len(shown) - 1 else p["textDim"], p["bg"])
        elif self.msg:
            s.text(4, H - 8 - 2, self.msg[:23], p["text"], p["bg"])
        if self.toast:
            tt, y0 = self.toast, H - area + 2
            s.fill_rect(0, H - area, W, area, p["bg"])
            xx = s.text(4, y0, tt["frm"], p["body"], p["bg"])
            s.text(xx, y0, " needs you" if tt["ask"] else " is done", p["text"], p["bg"])
            for i, row in enumerate(wrap_into(tt["text"], 2, 21)):
                s.text(4, y0 + (i + 1) * 8, row, p["textDim"], p["bg"])

    def draw_approval(self, t):
        s, p, pr = self.scr, PAL, self.prompt
        area = 78
        s.fill_rect(0, H - area, W, area, p["bg"])
        s.fill_rect(0, H - area, W, 1, p["textDim"])
        waited = int((t - pr["at"]) / 1000)
        s.text(4, H - area + 4, f"approve? {waited}s", HOT if waited >= 10 else p["textDim"], p["bg"])
        big = len(pr["tool"]) <= 10
        s.text(4, H - area + (14 if big else 18), pr["tool"], p["text"], p["bg"], 2 if big else 1)
        s.text(4, H - area + 34, pr["hint"][:21], p["textDim"], p["bg"])
        if len(pr["hint"]) > 21: s.text(4, H - area + 42, pr["hint"][21:42], p["textDim"], p["bg"])
        if pr["sent"]:
            s.text(4, H - 12, "sent...", p["textDim"], p["bg"])
        else:
            s.text(4, H - 12, "A: approve", GREEN, p["bg"])
            s.text(W - 48, H - 12, "B: deny", HOT, p["bg"])


# ---------------------------------------------------------------- main

def main():
    import imageio_ffmpeg
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Chinese file names on a GBK console
    args = sys.argv[1:]
    def opt(name, default):
        if name in args:
            i = args.index(name); v = args[i + 1]; del args[i:i + 2]; return type(default)(v)
        return default
    scale, fps, still = opt("--scale", 8), opt("--fps", 30), opt("--still", -1.0)
    opt("--pack", "")                           # already applied at the top
    with_shell = "--shell" in args
    if with_shell: args.remove("--shell")
    tl_path, out = Path(args[0]), Path(args[1])
    events = json.loads(tl_path.read_text(encoding="utf-8"))
    end = next((e["t"] for e in events if e["do"] == "end"), max(e["t"] for e in events) + 3)
    dev = Device(events)

    if with_shell:                              # the screen inside a drawn StickS3 front
        sys.path.insert(0, str(HERE))
        import shell
        base, (sx, sy) = shell.make()
        scale, size = shell.SCALE, shell.CANVAS
        def compose(px):
            f = base.copy()
            f[sy:sy + H * scale, sx:sx + W * scale] = np.repeat(np.repeat(px, scale, 0), scale, 1)
            return f
    else:
        size = (W * scale, H * scale)
        def compose(px):
            return np.repeat(np.repeat(px, scale, 0), scale, 1)

    if still >= 0:                              # one PNG at time `still` (seconds)
        for i in range(int(still * fps) + 1): px = dev.step(i * 1000 / fps)
        Image.fromarray(compose(px)).save(out)
        return
    if out.suffix.lower() == ".gif":            # silent GIF; repeated frames merged into one
        frames, durs = [], []
        for i in range(int(end * fps)):
            px = compose(dev.step(i * 1000 / fps))
            if frames and np.array_equal(px, frames[-1]):
                durs[-1] += 1000 / fps
            else:
                frames.append(px); durs.append(1000 / fps)
        ims = [Image.fromarray(f).convert("P", palette=Image.ADAPTIVE, colors=128) for f in frames]
        ims[0].save(out, save_all=True, append_images=ims[1:], duration=[round(d) for d in durs],
                    loop=0, optimize=True, disposal=1)
        print(f"{out}: {end:.1f} s, {size[0]}x{size[1]}, {len(ims)} distinct frames")
        return
    wav = out.with_suffix(".wav")
    write_wav(wav, tones(events), end * 1000)
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-",
           "-i", str(wav), "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(end * fps)):
        ff.stdin.write(compose(dev.step(i * 1000 / fps)).tobytes())
    ff.stdin.close(); ff.wait()
    wav.unlink()
    print(f"{out}: {end:.1f} s, {size[0]}x{size[1]}, {fps} fps")


if __name__ == "__main__":
    main()
