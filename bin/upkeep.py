#!/usr/bin/env python3
"""Daily queue upkeep, run by morning_report.py (2026-11-30, after IQ deal + Shead 45 sat held with stale stats).
1. Every queued reel due in the next 3 days that was built from a spec gets its fact check re-run. If a player's
   season stats moved, bin/refresh_stats.py rewrites the numbers (screen, caption and voice), rebuilds, re-runs QA,
   and the fresh reel replaces the frozen copy in the same slot. A reel it can't refresh safely stays as is and is
   reported. Reels already handed to Business Suite (bs_scheduled) can't be swapped, so they're left alone.
2. bin/fill_gaps.py tops today and tomorrow up to the daily target (Raptors 5, Warriors 3).
usage: python3 bin/upkeep.py [--dry]      log: data/logs/upkeep.log"""
import sys, re, json, pathlib, subprocess, datetime as dt
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parent.parent; TOR = ZoneInfo("America/Toronto"); DRY = "--dry" in sys.argv
sys.path.insert(0, str(ROOT / "bin")); import refresh_stats
now = dt.datetime.now(TOR); qf = ROOT / "data/api_queue.json"; log = []


def spec_for(label):
    m = re.fullmatch(r"api_(raptors|warriors)_(.+?)(?:_v\d+)?", label)
    if not m: return None
    p = ROOT / "specs" / f"{m.group(1)[0]}_{m.group(2)}.json"
    return p if p.exists() else None


q = json.loads(qf.read_text())
due = [j for j in q if j["state"] == "queued" and not j.get("trial")
       and now + dt.timedelta(minutes=30) < dt.datetime.fromisoformat(j["due_et"]) < now + dt.timedelta(days=3)]
for j in due:
    spec = spec_for(j["label"])
    if not spec: continue
    if DRY:
        out = refresh_stats.check(spec); log.append(f"{j['label']}: {'current' if 'facts OK' in out else 'STALE: ' + out.strip().splitlines()[0]}"); continue
    r = refresh_stats.refresh(spec.relative_to(ROOT))
    if not r.startswith("OK rebuilt"):
        if not r.startswith("OK"): log.append(f"{j['label']}: {r}")
        continue
    stem = ("raptors_" if spec.stem.startswith("r_") else "warriors_") + spec.stem[2:]
    t = dt.datetime.fromisoformat(j["due_et"]).astimezone(TOR)
    # free the slot so the gap check doesn't collide with the old copy of itself, then re-queue under the same label
    q = json.loads(qf.read_text()); old = next(x for x in q if x["label"] == j["label"]); old["state"] = "refreshing"; qf.write_text(json.dumps(q, indent=1))
    a = subprocess.run([sys.executable, str(ROOT / "bin/api_queue.py"), j["label"], j["account"], f"out/{stem}.mp4", f"out/{stem}.caption.txt",
                        f"{t:%Y-%m-%d}", f"{t:%H:%M}"], capture_output=True, text=True, cwd=str(ROOT))
    if a.returncode:
        q = json.loads(qf.read_text())
        for x in q:
            if x["label"] == j["label"] and x["state"] == "refreshing": x["state"] = "queued"
        qf.write_text(json.dumps(q, indent=1)); log.append(f"{j['label']}: refreshed but re-queue failed, kept the old copy: {(a.stdout + a.stderr).strip()[-200:]}")
    else: log.append(f"{j['label']}: stats refreshed, rebuilt, re-queued for {t:%a %H:%M}")

g = subprocess.run([sys.executable, str(ROOT / "bin/fill_gaps.py")] + (["--dry"] if DRY else []), capture_output=True, text=True, cwd=str(ROOT))
log += [l for l in (g.stdout + g.stderr).strip().splitlines() if l.strip()]
msg = "\n".join(log) or "queue current, nothing to fill"
(ROOT / "data/logs").mkdir(exist_ok=True)
with open(ROOT / "data/logs/upkeep.log", "a") as f: f.write(f"{now:%Y-%m-%dT%H:%M} {'(dry) ' if DRY else ''}{msg}\n")
bad = [l for l in log if "SKIP" in l or "failed" in l]   # surface what needs a hand rewrite in the morning report's alert feed
if bad and not DRY:
    with open(ROOT / "data/logs/alerts.log", "a") as f: f.write(f"{now:%Y-%m-%dT%H:%M:%S} upkeep: {len(bad)} reel(s) need a hand fix: " + " | ".join(bad) + "\n")
print(msg)
