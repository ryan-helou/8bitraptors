#!/usr/bin/env python3
"""Free disk space safely (2026-11-29: the disk filled up mid-refill; 2026-11-30: a blanket clean deleted two fixed renders
that were waiting to be queued). Deletes only things that can be rebuilt and that nothing is waiting on:
  - out/*.mp4, *.wav and *_vo/ folders, *_copycheck/ folders: only if older than KEEP_DAYS
  - cache/frames_*: leftovers from crashed builds (a running build's frames are newer than an hour, so they're kept)
Never touches scheduled/ (the frozen copies the poster uses), specs/, data/, or small .json/.txt files in out/.
usage: python3 bin/clean_disk.py [--dry]     prints what it freed"""
import sys, time, shutil, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent; DRY = "--dry" in sys.argv; KEEP_DAYS = 3
now = time.time(); freed = 0; n = 0


def size(p): return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size


def drop(p):
    global freed, n
    freed += size(p); n += 1
    if not DRY: shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


out = ROOT / "out"
for p in list(out.glob("*.mp4")) + list(out.glob("*.wav")) + list(out.glob("*_vo")) + list(out.glob("*_copycheck")):
    if now - p.stat().st_mtime > KEEP_DAYS * 86400: drop(p)
for p in (ROOT / "cache").glob("frames_*"):
    if now - p.stat().st_mtime > 3600: drop(p)
print(f"{'would free' if DRY else 'freed'} {freed / 1e9:.2f} GB ({n} items); {shutil.disk_usage(str(ROOT)).free / 1e9:.1f} GB free")
