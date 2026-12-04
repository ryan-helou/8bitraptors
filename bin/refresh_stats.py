#!/usr/bin/env python3
"""Refresh a reel whose season stats went out of date (Ryan 2026-11-29: "lock in 5 a day / 3 a day").
Runs the fact check, takes every "spec X but ESPN has Y" mismatch, writes Y into the spec's facts and into the reel's text
(caption, voice lines, on-screen text), rebuilds (QA must pass), and re-checks the facts. Text is only changed where it is
safe: decimals and percentages anywhere ("23.5" -> "24.3"), whole numbers only next to their stat word ("9 GAMES" -> "11
GAMES"). Any mismatch it can't place safely means the reel is skipped, never guessed.
usage: python3 bin/refresh_stats.py specs/r_scottie41.json [...]   -> prints OK <spec> or SKIP <spec>: why"""
import sys, re, json, subprocess, pathlib, os
ROOT = pathlib.Path(__file__).resolve().parent.parent; PY = "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"
WORD = {"3P%": r"3P%|FROM (?:3|THREE)", "FG%": r"FG%?|FROM THE FIELD", "3PM": r"3PM|THREES?", "GP": r"GAMES?|GP", "PTS": r"POINTS?|PTS|PPG", "REB": r"REBOUNDS?|BOARDS?|REB|RPG", "AST": r"ASSISTS?|DIMES?|AST|APG",
        "STL": r"STEALS?|STL", "BLK": r"BLOCKS?|BLK", "MIN": r"MINUTES?|MIN|MPG", "OR": r"OFFENSIVE|OREB|BOARDS?", "3PM": r"THREES?|3PM|3S"}
ENV = {**os.environ, "PATH": "/Library/Frameworks/Python.framework/Versions/3.12/bin:/opt/homebrew/bin:/usr/bin:/bin"}


def check(spec):
    return subprocess.run([PY, str(ROOT / "gen/factcheck.py"), str(spec)], capture_output=True, text=True, cwd=str(ROOT), env=ENV).stdout


def fix_text(s, old, new, stat, shared=False):
    """shared=True: another fact in the spec has the same value (2026-12-03: Poeltl's 1.1 steals -> 1.0 also rewrote CMB's
    1.1 blocks). Then only swap the copy that sits next to its own stat word, never every copy."""
    n = 0
    if shared:
        w = WORD.get(stat)
        if w: s, n = re.subn(rf"(?<![\d.]){re.escape(old)}(%?\s+(?:{w})\b|%?\",\s*\"(?:{w})\b)", new + r"\1", s, flags=re.I)
        return s, n
    if "." in old or stat.endswith("%"):
        s, n = re.subn(rf"(?<![\d.]){re.escape(old)}(?![\d])", new, s)
    else:
        w = WORD.get(stat)
        if w: s, n = re.subn(rf"(?<![\d.]){re.escape(old)}(\s+(?:{w})\b|\",\s*\"(?:{w})\b)", new + r"\1", s, flags=re.I)   # also a poll stat box ["19", "GAMES"] (2026-12-03)
    return s, n


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(num):
    """How a voice line says a stat: 17 -> seventeen, 6.9 -> six point nine, 23.5 -> twenty-three point five."""
    whole, _, dec = num.partition(".")
    def w(n):
        n = int(n)
        if n < 20: return ONES[n]
        if n < 100: return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
        return ONES[n // 100] + " hundred" + (" " + w(n % 100) if n % 100 else "")
    return w(whole) + ("" if not dec else " point " + " ".join(ONES[int(c)] for c in dec))


def fix_words(s, old, new, stat, shared=False):
    """The same swap as fix_text, for the spelled-out number in a voice line (2026-11-30: IQ + Shead had to be fixed by hand)."""
    o, nw = words(old), words(new)
    if "." in old and shared:   # ambiguous: only next to its stat word
        w = WORD.get(stat)
        return re.subn(rf"(?<![\w-]){re.escape(o)}(\s+(?:{w})\b)", nw + r"\1", s, flags=re.I) if w else (s, 0)
    if "." in old or stat.endswith("%"): return re.subn(rf"(?<![\w-]){re.escape(o)}(?![\w-])", nw, s, flags=re.I)
    w = WORD.get(stat)
    return re.subn(rf"(?<![\w-]){re.escape(o)}(\s+(?:{w})\b)", nw + r"\1", s, flags=re.I) if w else (s, 0)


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
        said = re.search(rf"(?<![\w-]){re.escape(words(old))}(?![\w-])", txt, re.I)
        if old not in txt and not said: continue          # the number isn't shown or said; only the fact changes
        n = 0
        sh = sum(1 for f in d.get("facts", []) if "value" in f and str(f["value"]) in (old, str(float(old)) if "." in old else old)) > 1
        if old in txt: txt, n = fix_text(txt, old, new, stat, sh)
        txt, m = fix_words(txt, old, new, stat, sh)
        if n + m == 0: return f"SKIP: couldn't safely place {stat} {old} -> {new} in the text"
    new_d = {**json.loads(txt), "facts": d.get("facts", [])}
    # The voice line spells numbers out, so fix_words swaps those too. If a beat's screen changed but its voice line still
    # says an old value (or digits), the audio would contradict the screen: skip rather than guess.
    for ob, nb in zip(d.get("beats", []), new_d.get("beats", [])):
        if {k: v for k, v in ob.items() if k != "vo"} == {k: v for k, v in nb.items() if k != "vo"}: continue
        vo = nb.get("vo", "")
        stale = [o for _, st, o, _ in bad if re.search(rf"(?<![\w-]){re.escape(words(o))}(?![\w-])", vo, re.I) and (("." in o) or re.search(rf"{re.escape(words(o))}\s+(?:{WORD.get(st, 'x^')})\b", vo, re.I))]
        if stale or re.search(r"\d", vo): return f"SKIP: voice line still says an old number ({', '.join(stale) or 'digits'}); rewrite the vo by hand: {vo[:80]}"
    (ROOT / "cache" / f"{spec.stem}.json.bak_refresh").write_text(raw); spec.write_text(json.dumps(new_d, indent=1, ensure_ascii=False))
    if "facts OK" not in check(spec): spec.write_text(raw); return "SKIP: still fails the fact check after refresh (restored)"
    b = subprocess.run(["zsh", str(ROOT / "gen/batch.sh"), str(spec)], capture_output=True, text=True, cwd=str(ROOT), env=ENV)
    stem = ("raptors_" if spec.stem.startswith("r_") else "warriors_") + spec.stem[2:]
    qa = ROOT / "out" / f"{stem}.qa.json"
    if b.returncode or not qa.exists() or json.loads(qa.read_text()).get("issues") != 0: return f"SKIP: rebuild or QA failed ({b.stdout[-120:]} {b.stderr[-120:]})"
    return f"OK rebuilt out/{stem}.mp4"


if __name__ == "__main__":
    for s in sys.argv[1:]: print(s, refresh(s), flush=True)
