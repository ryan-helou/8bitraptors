"""GAME NIGHT reel v2 (PIVOT.md; rebuilt 2026-12-04 after editor review). After every final: scoreboard hook, the moment that
decided it, our star, their best, where we stand + next game, and a data-driven take (SIX on the Raptors) with its own question.
usage: python3 gen/gamenight.py raptors|warriors [EVENT_ID] [--log]  -> specs/<r|w>_gn<MMDD>.json (prints the path)
  --log records the episode number and the take used (data/gamenight_log.json), so takes don't repeat within 8 games.
Then: python3 gen/factcheck.py <spec>; zsh gen/batch.sh <spec>."""
import sys, json, pathlib, datetime as dt, re
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "gen")); sys.path.insert(0, str(ROOT / "bin"))
import espn
from refresh_stats import words
TOR = ZoneInfo("America/Toronto")
S = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
TEAMS = {"raptors": {"id": "28", "code": "TOR", "logo": "l:TOR", "short": "Raptors", "tags": "#NBA #Raptors #WeTheNorth #Basketball"},
         "warriors": {"id": "9", "code": "GSW", "logo": "l:GSW", "short": "Warriors", "tags": "#NBA #Warriors #DubNation #Basketball"}}
NICK = {"Scottie Barnes": "Scottie", "Immanuel Quickley": "IQ", "RJ Barrett": "RJ", "Kawhi Leonard": "Kawhi", "Jakob Poeltl": "Poeltl",
        "Ja'Kobe Walter": "Walter", "Jamal Shead": "Shead", "Collin Murray-Boyles": "CMB", "Jamison Battle": "Battle",
        "Stephen Curry": "Steph", "Draymond Green": "Draymond", "Brandin Podziemski": "Podz", "Yaxel Lendeborg": "Yaxel",
        "De'Anthony Melton": "Melton", "Charles Bassey": "Bassey", "Al Horford": "Horford"}
SUFFIX = {"jr.", "jr", "sr.", "sr", "ii", "iii", "iv"}


def nick(full):
    if full in NICK: return NICK[full]
    parts = [p for p in full.split() if p.lower() not in SUFFIX]
    return parts[-1] if parts else full


def spoken(text):
    """Voice line: W-L records -> "eight and twelve", clocks "8:09" -> "eight oh nine", every other number -> words
    (never a partial swap inside a name like 76ers)."""
    text = re.sub(r"(?<![\w.])(\d+)-(\d+)(?!\w|\.\d)", lambda m: f"{words(m.group(1))} and {words(m.group(2))}" if "run" not in text[m.end():m.end() + 5] else f"{words(m.group(1))}-{'oh' if m.group(2) == '0' else words(m.group(2))}", text)
    text = re.sub(r"(?<![\w.])(\d+):(\d\d)(?![\w])", lambda m: f"{words(m.group(1))} {('oh ' + words(str(int(m.group(2))))) if int(m.group(2)) < 10 else words(m.group(2))}", text)
    return re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)(?!\w|\.\d)", lambda m: words(m.group(1)), text)


def plural(n, word): return f"{n} {word}" + ("" if n == 1 else "s")


def streak_phrase(n, wins):
    return "" if n < 2 else f"{n} straight {'wins' if wins else 'losses'}"


def team_box(b, tid):
    out = {}
    for tm in b["boxscore"]["players"]:
        if tm["team"]["id"] != tid: continue
        st = tm["statistics"][0]; keys = st["keys"]
        for a in st["athletes"]:
            if a.get("didNotPlay") or not a.get("stats"): continue
            r = dict(zip(keys, a["stats"]))
            out[a["athlete"]["id"]] = {"name": a["athlete"]["displayName"], "pts": int(r.get("points") or 0),
                                       "reb": int(r.get("rebounds") or 0), "ast": int(r.get("assists") or 0)}
    return out


def tstat(b, tid, label):
    for t in b["boxscore"]["teams"]:
        if t["team"]["id"] == tid:
            for s in t["statistics"]:
                if label in (s.get("label"), s.get("abbreviation"), s.get("name")): return s["displayValue"]


def secs(p):
    c = p.get("clock", {}).get("displayValue", "0")
    try: return float(c.split(":")[0]) * 60 + float(c.split(":")[1]) if ":" in c else float(c)
    except ValueError: return 0.0


def when_txt(p):
    per = p.get("period", {}).get("number", 4); c = p.get("clock", {}).get("displayValue", "")
    where = "the fourth" if per == 4 else ("overtime" if per == 5 else f"overtime number {per - 4}" if per > 5 else f"the {['first', 'second', 'third'][per - 1]} quarter")
    badge = (f"Q{per}" if per <= 4 else ("OT" if per == 5 else f"{per - 4}OT")) + f" {c}{'' if ':' in c else 's'}"
    return c, where, badge


def build(team, event_id=None, log=False):
    T = TEAMS[team]; us = T["id"]; six = team == "raptors"
    sched = espn.get(f"{S}/teams/{us}/schedule")["events"]
    done = [e for e in sched if e["competitions"][0]["status"]["type"]["completed"]]
    event_id = event_id or done[-1]["id"]
    b = espn.get(f"{S}/summary?event={event_id}"); comp = b["header"]["competitions"][0]; cs = comp["competitors"]
    me = next(c for c in cs if c["team"]["id"] == us); op = next(c for c in cs if c["team"]["id"] != us); oid = op["team"]["id"]
    ours, theirs = int(me["score"]), int(op["score"]); won = ours > theirs; margin = abs(ours - theirs)
    rec = (me.get("record") or [{}])[0].get("summary", ""); orec = (op.get("record") or [{}])[0].get("summary", "")
    oab = op["team"]["abbreviation"]; oname = op["team"].get("shortDisplayName") or op["team"]["displayName"].split()[-1]
    where = "vs" if me["homeAway"] == "home" else "at"
    gdate = dt.datetime.fromisoformat(comp["date"].replace("Z", "+00:00")).astimezone(TOR)
    plays = b.get("plays", []); maxper = max([p.get("period", {}).get("number", 4) for p in plays] or [4]); ot = maxper > 4
    otxt = "" if not ot else (" IN OT" if maxper == 5 else f" IN {maxper - 4}OT")
    ours_txt = f"{ours}-{theirs}"; score_fact = f"{max(ours, theirs)}-{min(ours, theirs)}"
    box, obox = team_box(b, us), team_box(b, oid)
    star_id, star = max(box.items(), key=lambda kv: (kv[1]["pts"], kv[1]["reb"] + kv[1]["ast"]))
    ostar_id, ostar = max(obox.items(), key=lambda kv: (kv[1]["pts"], kv[1]["reb"] + kv[1]["ast"]))
    sn, on_ = nick(star["name"]), nick(ostar["name"])
    def fta(tid):
        v = tstat(b, tid, "FT") or "0-0"; return int(v.split("-")[1])
    fta_u, fta_t = fta(us), fta(oid)
    to_u = int(tstat(b, us, "TO") or tstat(b, us, "turnovers") or 0)
    tpm_u = int((tstat(b, us, "3PT") or "0-0").split("-")[0])
    src = f"https://www.espn.com/nba/game/_/gameId/{event_id}"
    facts = [{"game": event_id, "score": score_fact},
             {"game": event_id, "player": star_id, "stat": "PTS", "value": star["pts"]}, {"game": event_id, "player": star_id, "stat": "REB", "value": star["reb"]},
             {"game": event_id, "player": star_id, "stat": "AST", "value": star["ast"]}, {"game": event_id, "player": ostar_id, "stat": "PTS", "value": ostar["pts"]},
             {"game": event_id, "player": ostar_id, "stat": "REB", "value": ostar["reb"]}, {"game": event_id, "player": ostar_id, "stat": "AST", "value": ostar["ast"]}]
    claim = [f"ESPN final {event_id}: {T['short']} {ours}, {oname} {theirs} ({'win' if won else 'loss'} by {margin}{', overtime' if ot else ''}); our record after: {rec}; {oname} record after: {orec}",
             f"free throws attempted {T['short']} {fta_u}, {oname} {fta_t}; our turnovers {to_u}; our threes made {tpm_u}"]

    # our lead after each scoring play -> the decisive play, a buzzer-beater, our last shot, the biggest run
    us_home = me["homeAway"] == "home"
    def lead(p):
        hs, as_ = int(p.get("homeScore") or 0), int(p.get("awayScore") or 0); return (hs - as_) if us_home else (as_ - hs)
    scoring = [p for p in plays if p.get("scoringPlay")]
    sign = 1 if won else -1; decisive = None
    for i, p in enumerate(scoring):
        if lead(p) * sign > 0 and (i == 0 or lead(scoring[i - 1]) * sign <= 0): decisive = p
    buzzer = bool(decisive and decisive.get("period", {}).get("number", 0) >= 4 and secs(decisive) <= 5.0)
    last_shot, cur_lead = None, 0
    if not won:
        for p in plays:
            if p.get("scoringPlay"): cur_lead = lead(p)
            if (p.get("team", {}).get("id") == us and "misses" in (p.get("text") or "") and "free throw" not in p["text"]
                    and p.get("period", {}).get("number", 0) >= 4 and secs(p) <= 30 and -3 <= cur_lead <= 0):
                last_shot = (p, cur_lead)
    runs, cur = [], None
    for p in scoring:
        tm = p.get("team", {}).get("id"); pts = int(p.get("scoreValue") or 0)
        if cur and cur["team"] == tm: cur["pts"] += pts; cur["end"] = p
        else:
            if cur: runs.append(cur)
            cur = {"team": tm, "pts": pts, "start": p, "end": p}
    if cur: runs.append(cur)
    win_id = us if won else oid   # only the winner's run explains the result
    run = max([r for r in runs if r["team"] == win_id], key=lambda r: r["pts"], default=None)
    if run and run["pts"] < 10: run = None

    # streak + next game
    streak, sw = 0, None
    for e in reversed(done[:[x["id"] for x in done].index(event_id) + 1]):
        c = next(x for x in e["competitions"][0]["competitors"] if x["team"]["id"] == us); wv = bool(c.get("winner"))
        if sw is None: sw = wv
        if wv != sw: break
        streak += 1
    nxt = next((e for e in sched if not e["competitions"][0]["status"]["type"]["completed"]), None)
    nxt_txt, nxt_vo, nxt_cap, nshort = "", "", "", ""
    if nxt:
        nc = nxt["competitions"][0]; nop = next(x for x in nc["competitors"] if x["team"]["id"] != us)["team"]
        nwhen = dt.datetime.fromisoformat(nxt["date"].replace("Z", "+00:00")).astimezone(TOR)
        nhome = next(x for x in nc["competitors"] if x["team"]["id"] == us)["homeAway"] == "home"
        nshort = nop.get("shortDisplayName") or nop["abbreviation"]
        nxt_txt = f"{'VS' if nhome else 'AT'} {nshort} {nwhen:%a}".upper(); nxt_cap = f"{'vs' if nhome else 'at'} the {nshort}, {nwhen:%A}"
        nxt_vo = f"Next: the {nshort}, {nwhen:%A}."
        claim.append(f"next game: {nop['displayName']} {nwhen:%a %b %-d} ({'home' if nhome else 'away'})")
    st_txt = f"{'W' if sw else 'L'}{streak}"; claim.append(f"streak: {streak} straight {'wins' if sw else 'losses'} ({st_txt})")

    bh = ""
    if buzzer and decisive:
        _h = (decisive.get("participants") or [{}])[0].get("athlete", {}).get("id"); bh = nick((box if won else obox).get(_h, {"name": "him"})["name"])
    # ---- the take: data-driven, never repeated within 8 games, with its own question
    o_w, o_l = (int(x) for x in orec.split("-")) if re.fullmatch(r"\d+-\d+", orec) else (0, 0)
    opp_good, opp_bad = o_w > o_l + 3, o_l > o_w + 3
    pool = [
        ("ft", not won and fta_t - fta_u >= 10, f"{fta_t} to {fta_u} at the line. I'm just saying.", "six_mad", [f"{fta_t}-{fta_u}", "FT ATT"], "Refs or us?"),
        ("bos_l", not won and oab == "BOS", "Losing to Boston is the worst feeling in sports. I need a minute.", "six_mad", [str(theirs), "BOSTON"], "Worst loss of the season?"),
        ("bos_w", won and oab == "BOS", "We beat Boston. Best feeling in sports. Frame it.", "six_hype", [str(ours), "US"], "Best win of the season?"),
        ("star_l", not won and star["pts"] >= 35, f"{sn} drops {star['pts']} and we still lose? Somebody help the man.", "six_mad", [str(star["pts"]), sn.upper()], f"Who's {sn}'s sidekick?"),
        ("star_w", won and star["pts"] >= 35, f"{sn} with {star['pts']}. Put some respect on his name.", "six_hype", [str(star["pts"]), sn.upper()], f"Is {sn} top 10 in the league right now?"),
        ("streak_w", bool(sw) and streak >= 3, f"{streak} straight. Don't wake me up.", "six_hype", [st_txt, "STREAK"], "How long does this run go?"),
        ("streak_l", (not sw) and streak >= 3, f"{streak} straight losses. Somebody do something.", "six_mad", [st_txt, "STREAK"], "What's the fix?"),
        ("to", not won and to_u >= 17, f"{to_u} turnovers. You can't hand a team {to_u} free chances.", "six_mad", [str(to_u), "TURNOVERS"], "Whose fault is it?"),
        ("threes", won and tpm_u >= 17, f"{tpm_u} threes. That's the new us.", "six_hype", [str(tpm_u), "THREES"], "Who's our best shooter?"),
        ("good_w", won and opp_good, f"We just beat the {oname}, and they're {orec}. Respect us.", "six_hype", [orec, oname.upper()], "Are we for real?"),
        ("bad_w", won and opp_bad, f"A win's a win. But the {oname} are {orec}. Let's not get carried away.", "six", [orec, oname.upper()], "Statement win or nothing win?"),
        ("buzzer_w", won and buzzer, f"{bh} hit the biggest shot of our season. Give him more minutes.", "six_hype", [ours_txt, "FINAL"], f"Should {bh} play more?"),
        ("close_l", not won and margin <= 5, "One possession. We need a closer, and I think we know who it is.", "six_mad", [f"-{margin}", "MARGIN"], "Who's our closer?"),
        ("blow_l", not won and margin >= 13, "Burn the tape. I'm not watching that again.", "six_mad", [f"-{margin}", "MARGIN"], "Bounce back next game?"),
        ("close_w", won and margin <= 5, "Win the close ones and everything changes. Remember this one.", "six_hype", [f"+{margin}", "MARGIN"], "Turning point of the season?"),
        ("w", won, "Nobody's talking about us. Keep it that way.", "six_hype", [rec, "RECORD"], "How high can we go?"),
        ("l", True, "One bad night. Next game we go again.", "six", [rec, "RECORD"], "What needs to change?"),
    ]
    if not six: pool = [p for p in pool if not p[0].startswith("bos")]
    logp = ROOT / "data/gamenight_log.json"; hist = json.loads(logp.read_text()) if logp.exists() else {}
    used = [h["take"] for h in hist.get(team, [])][-8:]
    pick = next((p for p in pool if p[1] and p[0] not in used), None) or next(p for p in pool if p[1])
    tid_, _, take, mood, tline, q = pick
    # ---- beat 0: scoreboard hook, on screen at frame 0
    if buzzer and decisive:
        hero = (decisive.get("participants") or [{}])[0].get("athlete", {}).get("id")
        hn = nick((box if won else obox).get(hero, {"name": "They"})["name"]); c, wh, bd = when_txt(decisive)
        head = "GAME-WINNER" + otxt
        hook = f"Final: {hn}, with {c} seconds left. We win." if won else f"Final: {hn} beat us with {c} seconds left. That hurts."
    elif won:
        head = f"W BY {margin}{otxt}"
        hook = (f"Final: we beat the {oname} by {margin}{' in overtime' if ot else ''}. Down to the wire." if margin <= 5 else
                f"Final: we beat the {oname} by {margin}." if margin <= 12 else f"Final: we beat the {oname} by {margin}. Not close.")
    else:
        head = f"L BY {margin}{otxt}"
        hook = (f"Final: we lost to the {oname} by {margin}{' in overtime' if ot else ''}. We were right there." if margin <= 5 else
                f"Final: the {oname} beat us by {margin}." if margin <= 12 else f"Final: the {oname} beat us by {margin}. Ugly.")
    line2, extra = {
        "ft": (f"THEY SHOT {fta_t} FTS. WE SHOT {fta_u}.", f" They shot {fta_t} free throws. We shot {fta_u}."),
        "star_l": (f"{sn.upper()}: {star['pts']} POINTS.", f" {sn} had {star['pts']}."), "star_w": (f"{sn.upper()}: {star['pts']} POINTS.", f" {sn} had {star['pts']}."),
        "to": (f"{to_u} TURNOVERS.", f" {to_u} turnovers."), "threes": (f"{tpm_u} THREES.", f" {tpm_u} threes."),
        "good_w": (f"THE {oname.upper()} ARE {orec}.", ""), "bad_w": (f"THE {oname.upper()} ARE {orec}.", ""),
        "streak_w": (f"{streak} STRAIGHT WINS.", ""), "streak_l": (f"{streak} STRAIGHT LOSSES.", ""),
        "buzzer_w": (f"{bh.upper()}, {when_txt(decisive)[0] if decisive else ''} LEFT. GAME.", ""),
    }.get(tid_, (f"WE'RE {rec}.", ""))
    beats = [{"kind": "hot", "head": head, "rows": [
                 {"logo": T["logo"], "name": T["short"].upper(), "sub": rec, "val": str(ours), "w": 1 if won else 0},
                 {"logo": f"l:{oab}", "name": oname.upper(), "sub": orec, "val": str(theirs), "w": 0 if won else 1}],
              "vo": spoken(hook + extra), "dlg": f"{'W' if won else 'L'} {ours_txt}{otxt} {where.upper()} {oname.upper()}.|{line2}"}]

    # ---- beat 1: the moment (or the run that decided a bigger game)
    mom = None
    late_decisive = bool(decisive and decisive.get("period", {}).get("number", 0) == maxper and secs(decisive) <= 180)
    if decisive and (buzzer or (margin <= 5 and late_decisive)):
        hero = (decisive.get("participants") or [{}])[0].get("athlete", {}).get("id"); c, wh, bd = when_txt(decisive)
        if won and hero in box:
            hn = nick(box[hero]["name"])
            sv = int(decisive.get("scoreValue") or 2)
            mom = (hero, "THE SHOT" if buzzer else "THE MOMENT", bd,
                   f"{hn} had {box[hero]['pts']} points all night. The last {sv} won it." if buzzer else f"{hn} put us ahead for good with {c} left in {wh}.",
                   f"{hn.upper()}: {box[hero]['pts']} POINTS ALL NIGHT.|THE LAST {sv} WON IT." if buzzer else f"{hn.upper()} PUTS US AHEAD|FOR GOOD, {c} LEFT.")
        elif not won and hero in obox and not last_shot:
            hn = nick(obox[hero]["name"])
            mom = (hero, "THEIR DAGGER", bd, f"{hn} put them ahead for good with {c} left in {wh}.", f"{hn.upper()} PUTS THEM AHEAD|FOR GOOD, {c} LEFT.")
        claim.append(f"decisive play: {decisive.get('text', '')} ({bd})")
    if not won and last_shot:
        p, ld = last_shot; hero = (p.get("participants") or [{}])[0].get("athlete", {}).get("id"); c, wh, bd = when_txt(p)
        if hero in box:
            hn = nick(box[hero]["name"])
            mom = (hero, "THE LAST SHOT", bd,
                   (f"Down {abs(ld)}, {c} left. {hn} for the game. No good." if ld < 0 else f"Tied, {c} left. {hn} for the win. No good."),
                   f"{('DOWN ' + str(abs(ld))) if ld < 0 else 'TIED'}, {c} LEFT.|{hn.upper()}: NO GOOD.")
            claim.append(f"our last shot: {p.get('text', '')} ({bd}), down {abs(ld)}")
    if not mom and margin <= 6 and decisive and not buzzer:
        late = [p for p in scoring if p.get("period", {}).get("number", 0) >= 4 and secs(p) <= 120 and (p.get("period", {}).get("number") == maxper)]
        if late:
            if won:
                cl = min(late, key=lambda p: lead(p)); d = lead(cl)
                if 0 < d < margin:
                    c, wh, bd = when_txt(cl)
                    beats.append({"kind": "fire", "head": "WE HELD ON", "key": T["logo"], "name": "US", "badge": bd, "lines": [[f"+{d}", f"{c} LEFT"]],
                                  "vo": spoken(f"And they got within {d} with {c} left. We held on."), "dlg": f"THEY GOT WITHIN {d},|{c} LEFT. WE HELD ON."})
                    claim.append(f"closest late: {cl.get('text', '')} ({bd}), our lead {d}"); mom = ("late", None, None, None, None)
            else:
                cl = max(late, key=lambda p: lead(p)); d = -lead(cl)
                if 0 < d < margin:
                    c, wh, bd = when_txt(cl)
                    beats.append({"kind": "fire", "head": "SO CLOSE", "key": T["logo"], "name": "US", "badge": bd, "lines": [[f"-{d}", f"{c} LEFT"]],
                                  "vo": spoken(f"And we got within {d} with {c} left. Couldn't finish it."), "dlg": f"WE GOT WITHIN {d},|{c} LEFT. COULDN'T FINISH."})
                    claim.append(f"closest late: {cl.get('text', '')} ({bd}), down {d}"); mom = ("late", None, None, None, None)
    if not mom and run:
        rt = run["team"] == us; c1, wh1, bd1 = when_txt(run["start"])
        beats.append({"kind": "fire", "head": "THE RUN", "key": T["logo"] if rt else f"l:{oab}", "name": "US" if rt else oname.upper(), "badge": bd1.split(" ")[0],
                      "lines": [[f"{run['pts']}-0", "RUN"]], "vo": spoken(f"The difference: a {run['pts']}-0 run {'by us' if rt else 'by them'} in {wh1}."),
                      "dlg": f"THE DIFFERENCE: A {run['pts']}-0|RUN {'BY US' if rt else 'BY THEM'}."})
        claim.append(f"biggest run: {run['pts']}-0 ({run['pts']}, 0) by {'us' if rt else oname} in {bd1.split(' ')[0]} ({bd1}), from \"{run['start'].get('text', '')}\" to \"{run['end'].get('text', '')}\"")
    if mom and mom[0] != "late":
        hid, h, bd, vo, dl = mom; ours_side = hid in box; side = box if ours_side else obox
        key = f"p:{hid}@{T['code']}" if ours_side else f"p:{hid}"
        if hid == star_id:
            beats.append({"kind": "fire", "head": h, "key": key, "name": sn.upper(), "badge": bd,
                          "lines": [[str(star["pts"]), "POINTS"], [f"{star['reb']} / {star['ast']}", "REB / AST"]],
                          "vo": spoken(f"{vo} {sn} finished with {star['pts']}, {plural(star['reb'], 'rebound')} and {plural(star['ast'], 'assist')}."), "dlg": dl})
        else:
            beats.append({"kind": "fire", "head": h, "key": key, "name": nick(side[hid]["name"]).upper(), "badge": bd,
                          "lines": [[str(side[hid]["pts"]), "POINTS"]], "vo": spoken(vo), "dlg": dl})
            facts.append({"game": event_id, "player": hid, "stat": "PTS", "value": side[hid]["pts"]})
    if not mom or mom[0] in ("late",) or mom[0] != star_id:
        beats.append({"kind": "fire", "head": f"{sn.upper()}'S NIGHT", "key": f"p:{star_id}@{T['code']}", "name": sn.upper(), "badge": "OUR BEST",
                      "lines": [[str(star["pts"]), "POINTS"], [f"{star['reb']} / {star['ast']}", "REB / AST"]],
                      "vo": spoken(f"{sn}: {plural(star['pts'], 'point')}, {plural(star['reb'], 'rebound')}, {plural(star['ast'], 'assist')}."),
                      "dlg": f"{sn.upper()}: {star['pts']} POINTS,|{star['reb']} REBOUNDS, {star['ast']} ASSISTS."})
    beats.append({"kind": "hot", "head": "THEIR BEST", "rows": [{"logo": f"l:{oab}", "name": on_.upper(), "sub": f"{ostar['reb']} REB / {ostar['ast']} AST", "val": str(ostar["pts"]), "w": 0}],
                  "vo": spoken(f"Their best: {on_}, with {ostar['pts']} points."), "dlg": f"THEIR BEST: {on_.upper()},|{ostar['pts']} POINTS."})
    beats.append({"kind": "next", "head": "WHERE WE ARE", "logo": T["logo"], "rec": rec, "ntxt": "NEXT:", "nday": (nshort.upper() if nxt_txt else st_txt),
                  "vo": spoken(f"That puts us at {rec}" + (f", {streak_phrase(streak, sw)}." if streak >= 2 else ".") + f" {nxt_vo}"),
                  "dlg": f"WE'RE {rec}." + (f" {streak_phrase(streak, sw).upper()}." if streak >= 2 else "") + (f"|NEXT: {nxt_txt}." if nxt_txt else "")})

    signoff = " That's the take from the 6." if six else ""
    beats.append({"kind": "fire", "head": "SIX'S TAKE" if six else "OUR TAKE", "key": f"m:{mood}" if six else T["logo"], "name": "SIX" if six else "US",
                  "badge": "FROM THE 6" if six else "THE TAKE", "lines": [tline],
                  "vo": spoken(f"{take} {q} Comment below.{signoff}"), "dlg": f"{take.upper()}|{q.upper()}" if len(take) + len(q) <= 64 else take.upper()})
    n = len(hist.get(team, [])) + 1; stem = f"gn{gdate:%m%d}"
    cap = (f"{'W' if won else 'L'} {ours_txt}{otxt.lower()} {where} {oname.upper()} 🎮🏀 {hook}\n\n"
           f"• {sn}: {star['pts']} points, {star['reb']} rebounds, {star['ast']} assists\n• Their best: {on_}, {ostar['pts']} points\n"
           + (f"• Free throws: {oname} {fta_t}, us {fta_u}\n" if tid_ == "ft" else "")
           + f"• We're {rec}" + (f". Next: {nxt_cap}" if nxt_cap else "") + "\n\n"
           + f"{'SIX’s take' if six else 'Our take'}: {take}\n\n{q} 👇\n\nGame Night #{n}")
    claim.append(f"Game Night episode #{n}; SIX is our original pixel fan character; the 6 = Toronto (6); row flags 0 / 1 are colours; take stat {tline[0]} {tline[1]}")
    spec = {"team": team, "name": stem, "pace": "wolves", "record": rec, "caption": cap, "beats": beats, "event": event_id, "take": tid_,
            "hashtags": T["tags"], "facts": facts + [{"claim": "; ".join(claim), "source": src}]}
    p = ROOT / "specs" / f"{team[0]}_{stem}.json"; p.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
    if log:
        hist.setdefault(team, []).append({"n": n, "event": event_id, "date": f"{gdate:%Y-%m-%d}", "take": tid_}); logp.write_text(json.dumps(hist, indent=1))
    return p


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    print(build(args[0], args[1] if len(args) > 1 else None, log="--log" in sys.argv))
