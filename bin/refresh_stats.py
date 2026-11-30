#!/usr/bin/env python3
"""Refresh a reel whose season stats went out of date (Ryan 2026-11-29: "lock in 5 a day / 3 a day").
Runs the fact check, takes every "spec X but ESPN has Y" mismatch, writes Y into the spec's facts and into the reel's text
(caption, voice lines, on-screen text), rebuilds (QA must pass), and re-checks the facts. Text is only changed where it is
safe: decimals and percentages anywhere ("23.5" -> "24.3"), whole numbers only next to their stat word ("9 GAMES" -> "11
GAMES"). Any mismatch it can't place safely means the reel is skipped, never guessed.
usage: python3 bin/refresh_stats.py specs/r_scottie41.json [...]   -> prints OK <spec> or SKIP <spec>: why"""
import sys, re, json, subprocess, pathlib, os
ROOT = pathlib.Path(__file__).resolve().parent.parent; PY = "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"
WORD = {"GP": r"GAMES?|GP", "PTS": r"POINTS?|PTS|PPG", "REB": r"REBOUNDS?|BOARDS?|REB|RPG", "AST": r"ASSISTS?|DIMES?|AST|APG",
        "STL": r"STEALS?|STL", "BLK": r"BLOCKS?|BLK", "MIN": r"MINUTES?|MIN|MPG", "OR": r"OFFENSIVE|OREB|BOARDS?", "3PM": r"THREES?|3PM|3S"}
ENV = {**os.environ, "PATH": "/Library/Frameworks/Python.framework/Versions/3.12/bin:/opt/homebrew/bin:/usr/bin:/bin"}


def check(spec):
    return subprocess.run([PY, str(ROOT / "gen/factcheck.py"), str(spec)], capture_output=True, text=True, cwd=str(ROOT), env=ENV).stdout


def fix_text(s, old, new, stat):
    n = 0
    if "." in old or stat.endswith("%"):
        s, n = re.subn(rf"(?<![\d.]){re.escape(old)}(?![\d])", new, s)
    else:
        w = WORD.get(stat)
        if w: s, n = re.subn(rf"(?<![\d.]){re.escape(old)}(\s+(?:{w})\b)", new + r"\1", s, flags=re.I)
    return s, n


def refresh(spec):
    spec = ROOT / spec; out = check(spec)
    if "facts OK" in out: return "OK (already current)"
    bad = re.findall(r"player (\d+) \S+ regular (\S+): spec ([\d.]+) but ESPN has ([\d.]+)", out)
    if not bad or len(bad) != len([l for l in out.splitlines() if "but ESPN has" in l]): return "SKIP: fact check failed for a reason other than stale stats"
    raw = spec.read_text(); d = json.loads(raw)
    for pid, stat, old, new in bad:
        for f in d.get("facts", []):
            if pid in json.dumps(f) and f.get("stat") == stat and str(f.get("value")) in (old, str(float(old))): f["value"] = float(new) if "." in new else int(new)
    txt = json.dumps({k: v for k, v in d.items() if k != "facts"}, ensure_ascii=False)
    for pid, stat, old, new in bad:
        if old not in txt: continue                       # the number isn't shown or said; only the fact changes
        txt, n = fix_text(txt, old, new, stat)
        if n == 0: return f"SKIP: couldn't safely place {stat} {old} -> {new} in the text"
    new_d = {**json.loads(txt), "facts": d.get("facts", [])}
    # 2026-11-29 fix: the voice line spells numbers out ("twenty-three point five"), so the digit swap above never reaches it.
    # If a beat's on-screen numbers changed and its voice line says any number, the audio would contradict the screen: skip.
    NUMW = r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|point|percent|half)\b|\d"
    for ob, nb in zip(d.get("beats", []), new_d.get("beats", [])):
        if {k: v for k, v in ob.items() if k != "vo"} != {k: v for k, v in nb.items() if k != "vo"} and re.search(NUMW, nb.get("vo", ""), re.I):
            return f"SKIP: voice line has numbers that changed on screen; rewrite the vo by hand: {nb.get('vo', '')[:80]}"
    (ROOT / "cache" / f"{spec.stem}.json.bak_refresh").write_text(raw); spec.write_text(json.dumps(new_d, indent=1, ensure_ascii=False))
    if "facts OK" not in check(spec): spec.write_text(raw); return "SKIP: still fails the fact check after refresh (restored)"
    b = subprocess.run(["zsh", str(ROOT / "gen/batch.sh"), str(spec)], capture_output=True, text=True, cwd=str(ROOT), env=ENV)
    stem = ("raptors_" if spec.stem.startswith("r_") else "warriors_") + spec.stem[2:]
    qa = ROOT / "out" / f"{stem}.qa.json"
    if b.returncode or not qa.exists() or json.loads(qa.read_text()).get("issues") != 0: return f"SKIP: rebuild or QA failed ({b.stdout[-120:]} {b.stderr[-120:]})"
    return f"OK rebuilt out/{stem}.mp4"


if __name__ == "__main__":
    for s in sys.argv[1:]: print(s, refresh(s), flush=True)
