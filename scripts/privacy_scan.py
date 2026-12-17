"""Scan the repository for personal details before it is published.

Built-in checks catch the usual leaks without listing anyone's details here:
home-folder paths (C:\\Users\\<name>, /Users/<name>, /home/<name>),
synced-drive paths, e-mail addresses, Bluetooth addresses and the stick's
own Bluetooth name (Claude-XXXX with real hex digits).

Your own words (user name, device ID, e-mail, ...) go in a list that stays
OUT of the repository: one entry per line, either in the PRIVACY_DENYLIST
environment variable (in CI: a repository secret of that name) or in a file
passed with --denylist. Matching ignores case. Entries shorter than three
characters are ignored, except two-character CJK words (a nickname, say).

Usage:
  python scripts/privacy_scan.py [--denylist ../my-denylist.txt] [path]
Exit code 1 when something is found.
"""
import argparse
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".pio", "node_modules", "__pycache__", ".venv", "release"}
ALLOWED_EMAILS = {"noreply@anthropic.com", "noreply@github.com", "git@github.com", "41898282+github-actions[bot]@users.noreply.github.com"}

GENERIC = [
    ("home folder path", re.compile(r"[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}(?!Public\b|Default\b|<|%|\$|\*|USERNAME\b|you\b|name\b)[^\\/\s\"'<>]+", re.I)),
    ("home folder path", re.compile(r"(?<![\w.])/(?:Users|home)/(?!runner\b|<|\$|\*|you\b|name\b|USERNAME\b)[A-Za-z0-9._-]+")),
    ("synced drive path", re.compile(r"Other computers|My Drive|Google Drive|OneDrive[\\/]", re.I)),
    ("e-mail address", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("Bluetooth address", re.compile(r"\b(?:[0-9A-F]{2}[:-]){5}[0-9A-F]{2}\b", re.I)),
    ("stick Bluetooth name", re.compile(r"\bClaude-(?!XXXX\b)[0-9A-F]{4}\b")),
]


def load_denylist(path):
    words = []
    env = os.environ.get("PRIVACY_DENYLIST", "")
    words += [w.strip() for w in re.split(r"[\r\n]+", env) if w.strip()]
    if path:
        words += [w.strip() for w in Path(path).read_text(encoding="utf-8").splitlines()
                  if w.strip() and not w.lstrip().startswith("#")]
    # Short ASCII words would match everywhere; a two-character CJK name or
    # nickname is specific enough to keep.
    return [w for w in words if len(w) >= 3 or (len(w) == 2 and any(ord(c) > 0x2E7F for c in w))]


def text_of(p):
    b = p.read_bytes()
    try:
        return b.decode("utf-8"), False
    except UnicodeDecodeError:
        return b.decode("latin-1"), True      # binary: still catches embedded paths and names


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=Path(__file__).resolve().parent.parent, type=Path)
    ap.add_argument("--denylist")
    a = ap.parse_args()
    private = load_denylist(a.denylist)
    private_re = [(w, re.compile(re.escape(w), re.I)) for w in private]
    findings = 0
    skipped_caches = set()
    for p in sorted(a.root.rglob("*")):
        parts = p.relative_to(a.root).parts
        if p.is_file() and ("__pycache__" in parts or p.suffix == ".pyc"):
            skipped_caches.add(p.parent.relative_to(a.root).as_posix())
        if not p.is_file() or any(part in SKIP_DIRS for part in parts):
            continue
        rel = p.relative_to(a.root).as_posix()
        for name_hit in [w for w, r in private_re if r.search(rel)]:
            print(f"{rel}: file name contains a private word")
            findings += 1
        text, binary = text_of(p)
        itself = p.resolve() == Path(__file__).resolve()          # its own patterns would match
        for i, line in enumerate(text.splitlines(), 1):
            where = f"{rel}" + ("" if binary else f":{i}")
            for label, rx in GENERIC:
                if itself or (binary and label in ("e-mail address", "Bluetooth address")):
                    continue                                       # random image bytes look like these
                for m in rx.finditer(line):
                    if label == "e-mail address" and m.group(0).lower() in ALLOWED_EMAILS:
                        continue
                    print(f"{where}: {label}: {m.group(0)[:60]}")
                    findings += 1
            for w, rx in private_re:
                if rx.search(line):
                    print(f"{where}: private word (from your denylist)")   # never echo the word itself
                    findings += 1
    for d in sorted(skipped_caches):
        # git ignores these, but they hold absolute paths of this computer:
        # delete them before sharing the folder any other way (zip, copy).
        print(f"note: skipped Python cache {d}/ (holds local paths; delete it before zipping the folder)")
    if findings:
        print(f"\n{findings} finding(s). Remove them, or if one is harmless, change it so it no longer matches.")
        sys.exit(1)
    print(f"privacy scan: nothing found ({len(private)} private words checked)")


if __name__ == "__main__":
    main()
