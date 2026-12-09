#!/usr/bin/env python3
"""GAME NIGHT trigger (PIVOT.md, 2026-12-04). launchd runs this every 15 min. When our latest game went final in the last
6 h and has no game-night reel yet: generate the spec (gen/gamenight.py), build it, and queue it ONLY if the fact check
prints "facts OK" and QA shows 0 text issues. Otherwise it alerts (data/logs/alerts.log) and leaves the reel for a human or
the next scheduled run.
Posting: 15 min from now if that's before 22:30 Toronto, otherwise 12:00 next day (the queue refuses posts before noon) (still before the next tip-off).
The format itself was editor-reviewed on 2026-12-04. Each game's reel passes the objective gates (sourced numbers + QA);
the Tuesday/Friday run spot-checks posted game-night reels.
usage: python3 bin/gamenight_watch.py [--dry] [raptors|warriors]"""
import sys, json, pathlib, subprocess, datetime as dt
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parent.parent; TOR = ZoneInfo("America/Toronto"); DRY = "--dry" in sys.argv
PY = "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"
ENV = {"PATH": "/Library/Frameworks/Python.framework/Versions/3.12/bin:/opt/homebrew/bin:/usr/bin:/bin", "HOME": str(pathlib.Path.home())}
sys.path.insert(0, str(ROOT / "gen")); import espn
IDS = {"raptors": "28", "warriors": "9"}
now = dt.datetime.now(TOR); qf = ROOT / "data/api_queue.json"; log = ROOT / "data/logs/gamenight.log"


def say(msg, alert=False):
    line = f"{now:%Y-%m-%dT%H:%M} {msg}"; print(line)
    if not DRY:
        log.parent.mkdir(exist_ok=True)
        with open(log, "a") as f: f.write(line + "\n")
        if alert:
            with open(ROOT / "data/logs/alerts.log", "a") as f: f.write(f"{now:%Y-%m-%dT%H:%M:%S} gamenight: {msg}\n")


def slot(acc):
    q = json.loads(qf.read_text()); taken = [dt.datetime.fromisoformat(j["due_et"]) for j in q if j["account"] == acc and j["state"] in ("queued", "bs_scheduled", "posted", "running")]
    t = now + dt.timedelta(minutes=15)
    if t.hour * 60 + t.minute > 22 * 60 + 30 or t.hour < 9: t = (now + dt.timedelta(days=1 if now.hour >= 9 else 0)).replace(hour=12, minute=0, second=0, microsecond=0)
    while any(abs((t - x).total_seconds()) < 90 * 60 for x in taken): t += dt.timedelta(minutes=30)
    return t


READY = ROOT / "data/gamenight_ready"   # created only after the format passes editor review (2026-12-04)
if not READY.exists() and "--force-test" not in sys.argv:
    say("format not marked ready (data/gamenight_ready missing): skipping"); sys.exit(0)
for team in [a for a in IDS if a in sys.argv] or list(IDS):
    d = espn.get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{IDS[team]}/schedule")
    done = [e for e in d["events"] if e["competitions"][0]["status"]["type"]["completed"]]
    if not done: continue
    ev = done[-1]; start = dt.datetime.fromisoformat(ev["date"].replace("Z", "+00:00")).astimezone(TOR)
    if now - start > dt.timedelta(hours=9): continue          # tipped more than 9 h ago (final more than ~6 h ago): too old
    stem = f"gn{start:%m%d}"; label = f"api_{team}_{stem}"
    q = json.loads(qf.read_text())
    if any(j["label"] == label for j in q) or (ROOT / "data/logs" / f"gamenight_{team}_{stem}.done").exists(): continue
    say(f"{team}: final {ev['id']} ({ev['name']}), building {label}")
    if DRY: continue
    spec = subprocess.run([PY, str(ROOT / "gen/gamenight.py"), team, ev["id"]], capture_output=True, text=True, cwd=str(ROOT), env=ENV).stdout.strip().splitlines()[-1]
    fc = subprocess.run([PY, str(ROOT / "gen/factcheck.py"), spec], capture_output=True, text=True, cwd=str(ROOT), env=ENV).stdout
    if "facts OK" not in fc: say(f"{team}: {stem} NOT queued, fact check: {fc.strip()[:200]}", alert=True); (ROOT / "data/logs" / f"gamenight_{team}_{stem}.done").write_text("factcheck failed"); continue
    subprocess.run(["zsh", str(ROOT / "gen/batch.sh"), spec], capture_output=True, text=True, cwd=str(ROOT), env=ENV)
    qa = ROOT / "out" / f"{team}_{stem}.qa.json"
    issues = json.loads(qa.read_text()).get("issues") if qa.exists() else None
    if issues != 0: say(f"{team}: {stem} NOT queued, QA issues={issues}", alert=True); (ROOT / "data/logs" / f"gamenight_{team}_{stem}.done").write_text("qa failed"); continue
    t = slot(team)
    a = subprocess.run([PY, str(ROOT / "bin/api_queue.py"), label, team, f"out/{team}_{stem}.mp4", f"out/{team}_{stem}.caption.txt", f"{t:%Y-%m-%d}", f"{t:%H:%M}"],
                       capture_output=True, text=True, cwd=str(ROOT), env=ENV)
    out = (a.stdout + a.stderr).strip().splitlines()
    if a.returncode: say(f"{team}: {stem} queue FAILED: {out[-1] if out else a.returncode}", alert=True)
    else:
        say(f"{team}: {out[-1] if out else 'queued'}")
        # log the episode + take only once it's queued, so episode numbers count up and takes don't repeat within 8 games
        sp = json.loads(pathlib.Path(spec).read_text()); lp = ROOT / "data/gamenight_log.json"; hist = json.loads(lp.read_text()) if lp.exists() else {}
        hist.setdefault(team, []).append({"n": len(hist.get(team, [])) + 1, "event": ev["id"], "date": f"{start:%Y-%m-%d}", "take": sp.get("take")})
        lp.write_text(json.dumps(hist, indent=1))
    (ROOT / "data/logs" / f"gamenight_{team}_{stem}.done").write_text("ok" if not a.returncode else "queue failed")
