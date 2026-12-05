#!/usr/bin/env python3
"""Keep every day at the target (Ryan 2026-11-29: "we said 5 a day for raptors and 3 a day for warriors, lock in").
For today and tomorrow, if an account has fewer queued + scheduled posts than its target, pull the next queued reels
forward from later days into free slots. Slots are the standard times; every post stays 90+ min from that account's
other posts, between 12:00 and 22:30 Toronto, and never in the past (+20 min). Runs before the 8:09 Business Suite run.
usage: python3 bin/fill_gaps.py [--dry]
       python3 bin/fill_gaps.py --place LABEL ACCOUNT VIDEO CAPTION   (queue a new reel in the first day under target)"""
import json, sys, pathlib, datetime as dt
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parent.parent; TOR = ZoneInfo("America/Toronto"); DRY = "--dry" in sys.argv
TARGET = {"raptors": 2, "warriors": 1}   # pivot 2026-12-04 (was 5 / 3)
SLOTS = {"raptors": ["12:00", "13:00", "14:30", "16:00", "17:00", "18:30", "19:30", "21:00", "22:00"],
         "warriors": ["12:30", "14:00", "16:30", "18:30", "19:00", "21:00", "22:30"]}
now = dt.datetime.now(TOR); qp = ROOT / "data/api_queue.json"; q = json.loads(qp.read_text())
LIVE = ("queued", "bs_scheduled", "posted", "running")
import re; FIXTURE = re.compile(r"_(mon|tue|wed|thu|fri|sat|sun)\d{4}(_|$)")   # e.g. api_raptors_closer_fri1204
if "--place" in sys.argv:
    import subprocess
    label, acc, video, cap = sys.argv[sys.argv.index("--place") + 1:][:4]
    for off in range(1, 21):
        day = (now + dt.timedelta(days=off)).date()
        taken = [dt.datetime.fromisoformat(j["due_et"]) for j in q if j["account"] == acc and j["state"] in LIVE and j["due_et"][:10] == str(day)]
        if len([j for j in q if j["account"] == acc and j["state"] in LIVE and j["due_et"][:10] == str(day) and not j.get("trial")]) >= TARGET[acc]: continue   # trials don't count toward the day (2026-11-29)
        for hm in SLOTS[acc]:
            t = dt.datetime.combine(day, dt.time(*map(int, hm.split(":"))), TOR)
            if all(abs((t - x).total_seconds()) >= 90 * 60 for x in taken):
                r = subprocess.run([sys.executable, str(ROOT / "bin/api_queue.py"), label, acc, video, cap, str(day), hm] + (["--long"] if "--long" in sys.argv else []), capture_output=True, text=True, cwd=str(ROOT))
                print((r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout + r.stderr).strip() else r.returncode); sys.exit(0)
    print("no free slot in the next 20 days"); sys.exit(1)
moves = []
for acc, tgt in TARGET.items():
    for off in (0, 1):
        day = (now + dt.timedelta(days=off)).date()
        todays = [j for j in q if j["account"] == acc and j["state"] in LIVE and j["due_et"][:10] == str(day) and not j.get("trial")]
        need = tgt - len(todays)
        while need > 0:
            later = sorted([j for j in q if j["account"] == acc and j["state"] == "queued" and not j.get("trial")
                            and j["due_et"][:10] > str(day) and not j["label"].split("_")[1] == "starter"
                            and not FIXTURE.search(j["label"])], key=lambda j: j["due_et"])   # a dated weekly fixture stays on its day (2026-12-01: the Friday poll got pulled to Wed)
            if not later: break
            taken = [dt.datetime.fromisoformat(j["due_et"]) for j in q if j["account"] == acc and j["state"] in LIVE and j["due_et"][:10] == str(day)]
            slot = None
            for hm in SLOTS[acc]:
                t = dt.datetime.combine(day, dt.time(*map(int, hm.split(":"))), TOR)
                if t < now + dt.timedelta(minutes=20): continue
                if all(abs((t - x).total_seconds()) >= 90 * 60 for x in taken): slot = t; break
            if not slot: break
            j = later[0]; moves.append((acc, j["label"], j["due_et"][5:16], slot.isoformat()[5:16])); j["due_et"] = slot.isoformat(); need -= 1
if moves and not DRY: (ROOT / "data/api_queue.json.bak_fill").write_text(qp.read_text()); qp.write_text(json.dumps(q, indent=1, ensure_ascii=False))
print("\n".join(f"{a} {l}: {o} -> {n}" for a, l, o, n in moves) or "no gaps")
