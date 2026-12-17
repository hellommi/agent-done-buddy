"""Flash the StickS3 from a folder of release files, then read back and compare.

The firmware uses one of the USB data pins, so while it runs the PC cannot
flash it over USB. Put the stick in download mode first: connect it with a
data cable, hold the side power button 2-5 s until the green light inside
blinks fast, then let go (the screen goes dark). This script waits for that.

Usage:
  pip install "esptool>=5"       # the dashed command names below need esptool 5
  python scripts/flash.py RELEASE_DIR            # firmware + character pack
  python scripts/flash.py RELEASE_DIR --pack-only
  python scripts/flash.py RELEASE_DIR --pack-only --pack pikachu
  python scripts/flash.py RELEASE_DIR --first-time

RELEASE_DIR holds the files from a GitHub release or the CI artifact:
  firmware.bin (0x10000), littlefs.bin (0x210000), and for --first-time also
  bootloader.bin (0x0), partitions.bin (0x8000), boot_app0.bin (0xe000).
The stick holds one character at a time. littlefs.bin is the Mew pack;
--pack pikachu (eevee, gengar) writes littlefs-pikachu.bin there instead.
--first-time is for a stick that has never run this firmware (for example
straight from the factory): it also writes the bootloader and partition
table. Settings, stats and Bluetooth pairing live in a separate area (NVS)
that none of these writes touch.
"""
import argparse
import hashlib
import subprocess
import sys
import time
from pathlib import Path

PARTS = {                      # file -> address (partition table: no_ota.csv)
    "bootloader.bin": 0x0,
    "partitions.bin": 0x8000,
    "boot_app0.bin": 0xE000,
    "firmware.bin": 0x10000,
    "littlefs.bin": 0x210000,
}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def find_port():
    """The Espressif USB port (VID 0x303A), whatever COM number it got."""
    from serial.tools import list_ports
    ports = [p.device for p in list_ports.comports() if p.vid == 0x303A]
    return ports[0] if ports else None


def esptool(port, *args, timeout=400):
    r = subprocess.run([sys.executable, "-m", "esptool", "--chip", "esp32s3", "--port", port, *args],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout + r.stderr


def wait_download_mode(minutes):
    end = time.time() + minutes * 60
    while time.time() < end:
        port = find_port()
        if port:
            code, out = esptool(port, "--before", "no-reset", "--after", "no-reset", "read-mac", timeout=30)
            if code == 0 and "MAC" in out:
                log("download mode found on", port)
                return port
        time.sleep(2)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("release_dir", type=Path)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--pack-only", action="store_true", help="only the character pack (littlefs.bin)")
    g.add_argument("--firmware-only", action="store_true", help="only firmware.bin")
    g.add_argument("--first-time", action="store_true", help="also bootloader, partition table, boot_app0")
    ap.add_argument("--pack", default="mew",
                    help="character pack: mew (littlefs.bin, default) or e.g. pikachu (littlefs-pikachu.bin)")
    ap.add_argument("--wait-min", type=float, default=20, help="minutes to wait for download mode")
    a = ap.parse_args()

    if a.pack_only:
        names = ["littlefs.bin"]
    elif a.firmware_only:
        names = ["firmware.bin"]
    elif a.first_time:
        names = list(PARTS)
    else:
        names = ["firmware.bin", "littlefs.bin"]
    pack_file = "littlefs.bin" if a.pack.lower() == "mew" else f"littlefs-{a.pack.lower()}.bin"
    parts = [(PARTS[n], a.release_dir / (pack_file if n == "littlefs.bin" else n)) for n in names]
    missing = [str(p) for _, p in parts if not p.exists()]
    if missing:
        sys.exit("missing: " + ", ".join(missing))

    log(f"waiting up to {a.wait_min:g} min for download mode ...")
    port = wait_download_mode(a.wait_min)
    if not port:
        sys.exit("no stick in download mode found")

    args = []
    for addr, p in parts:
        args += [hex(addr), str(p)]
    code, out = esptool(port, "--before", "no-reset", "--after", "no-reset", "write-flash",
                        "--flash-mode", "keep", "--flash-freq", "keep", "--flash-size", "keep", *args)
    log("write:", "ok" if code == 0 else "FAILED")
    if code != 0:
        print(out)
        sys.exit(2)

    ok = True
    for addr, p in parts:
        rb = p.with_name(p.stem + ".readback")
        code, out = esptool(port, "--before", "no-reset", "--after", "no-reset", "read-flash",
                            hex(addr), hex(p.stat().st_size), str(rb))
        same = code == 0 and sha(rb) == sha(p)
        rb.unlink(missing_ok=True)
        log(f"read back {p.name} at {hex(addr)}: {'same' if same else 'DIFFERENT'}")
        ok = ok and same

    esptool(port, "--before", "no-reset", "--after", "watchdog-reset", "read-mac", timeout=60)
    log("restarting the stick")
    if not ok:
        sys.exit(3)


if __name__ == "__main__":
    main()
