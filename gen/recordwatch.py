"""RECORD WATCH #n (PIVOT.md, Mondays): Scottie's points per game vs Vince Carter's franchise record, 27.6 (2000-01).
usage: python3 gen/recordwatch.py [--date YYYY-MM-DD]  -> writes specs/r_rw<n>.json and prints its path; episode log in data/recordwatch.json
Then: zsh gen/batch.sh <spec>; python3 gen/factcheck.py <spec>; editor review; queue Monday."""
import sys, json, pathlib, datetime as dt, urllib.request
from zoneinfo import ZoneInfo
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "gen")); sys.path.insert(0, str(ROOT / "bin"))
import espn
from refresh_stats import words
TOR = ZoneInfo("America/Toronto"); SB = "4433134"; RECORD = 27.6
S = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
EP = f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{SB}/stats"


def season_ppg():
    d = json.load(urllib.request.urlopen(urllib.request.Request(EP + "?region=us&lang=en&contentorigin=espn", headers={"User-Agent": "Mozilla/5.0"}), timeout=25))
    for c in d["categories"]:
        if c["name"] == "averages":
            r = c["statistics"][-1]; row = dict(zip(c["labels"], r["stats"])); return float(row["PTS"]), int(row["GP"])


def week_games(today):
    d = espn.get(f"{S}/teams/28/schedule"); out = []
    for e in d["events"]:
        c = e["competitions"][0]
        if not c["status"]["type"]["completed"]: continue
        when = dt.datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(TOR)
        if (today - when.date()).days > 7: continue
        b = espn.get(f"{S}/summary?event={e['id']}")
        ot = next(x for x in c["competitors"] if x["team"]["id"] != "28")["team"]; opp = ot["abbreviation"]; oname = ot.get("shortDisplayName") or ot.get("name") or opp
        me = next(x for x in c["competitors"] if x["team"]["id"] == "28")
        pts = None
        for tm in b["boxscore"]["players"]:
            if tm["team"]["id"] != "28": continue
            st = tm["statistics"][0]
            for a in st["athletes"]:
                if a["athlete"]["id"] == SB: pts = int(dict(zip(st["keys"], a["stats"])).get("points") or 0) if a.get("stats") else None
        out.append({"id": e["id"], "opp": opp, "home": me["homeAway"] == "home", "pts": pts, "date": f"{when:%b %-d}".upper(), "name": oname})
    return out


def build(today=None):
    today = today or dt.datetime.now(TOR).date()
    logp = ROOT / "data/recordwatch.json"; hist = json.loads(logp.read_text()) if logp.exists() else []
    n = len(hist) + 1; ppg, gp = season_ppg(); prev = hist[-1]["ppg"] if hist else None
    gap = round(RECORD - ppg, 1); games = week_games(today)
    played = [g for g in games if g["pts"] is not None]
    head = f"RECORD WATCH #{n}"
    gap_txt = "AHEAD OF VINCE" if gap < 0 else ("TIED WITH VINCE" if gap == 0 else f"{gap} BEHIND VINCE")
    gap_vo = ("He's ahead of Vince's record." if gap < 0 else "He's tied with Vince." if gap == 0 else "That's a tenth of a point behind Vince's record." if gap == 0.1 else f"That's {words(str(gap))} behind Vince's record.")
    beats = [{"kind": "fire", "head": head, "key": "p:4433134@TOR", "name": "SCOTTIE", "badge": f"WEEK {n}",
              "lines": [[f"{ppg:.1f}", "SCOTTIE"], [f"{RECORD}", "OUR RECORD"]],
              "vo": f"Record Watch, week {words(str(n))}. Scottie is at {words(f'{ppg:.1f}')} a night. {gap_vo}",
              "dlg": f"SCOTTIE: {ppg:.1f} PPG. VINCE'S RECORD: {RECORD}.|{gap_txt}."}]
    facts = [{"player": SB, "season": "2026-27", "stat": "PTS", "value": ppg}, {"player": SB, "season": "2026-27", "stat": "GP", "value": gp}]
    if games:
        rows = [{"logo": f"l:{g['opp']}", "name": ("VS " if g["home"] else "AT ") + g["opp"], "sub": g["date"], "val": str(g["pts"]) if g["pts"] is not None else "OUT", "w": 1 if g["pts"] is not None else 0} for g in games[-5:]]
        said = ", ".join(f"{words(str(g['pts']))} {'against' if g['home'] else 'at'} the {g['name']}" if g["pts"] is not None else f"out {'against' if g['home'] else 'at'} the {g['name']}" for g in games[-5:])
        beats.append({"kind": "hot", "head": "THIS WEEK", "rows": rows, "vo": f"This week: {said}.",
                      "dlg": "THIS WEEK: " + ", ".join(str(g["pts"]) if g["pts"] is not None else "OUT" for g in games[-5:]) + "."})
        facts += [{"game": g["id"], "player": SB, "stat": "PTS", "value": g["pts"]} for g in played]
    chase = sorted([("VINCE CARTER", "2000-01", RECORD), ("DEMAR DEROZAN", "2016-17", 27.3), ("KAWHI LEONARD", "2018-19", 26.6), ("SCOTTIE BARNES", "2026-27", ppg)], key=lambda x: -x[2])
    beats.append({"kind": "hot", "head": "THE CHASE", "rows": [{"logo": "l:TOR", "name": nm, "sub": yr, "val": f"{v:.1f}", "w": 1 if nm.startswith("SCOTTIE") else 0} for nm, yr, v in chase],
                  "vo": f"Our best scoring seasons ever. Scottie is number {words(str([c[0] for c in chase].index('SCOTTIE BARNES') + 1))}.",
                  "dlg": "OUR BEST SCORING SEASONS.|SCOTTIE: NO. " + str([c[0] for c in chase].index("SCOTTIE BARNES") + 1) + "."})
    if gap < 0: take, mood = "He's passing Vince. Somebody hang a banner.", "six_hype"
    elif prev is not None and ppg > prev: take, mood = "He's climbing. Vince, start sweating.", "six_hype"
    elif prev is not None and ppg < prev: take, mood = "He slipped this week. I'm not worried. Yet.", "six_mad"
    elif played and max(g["pts"] for g in played) >= 35: take, mood = "Big games keep coming. That record is in trouble.", "six_hype"
    else: take, mood = "He's right there. All he has to do is keep it up for 60 more games.", "six"
    beats.append({"kind": "fire", "head": "SIX'S TAKE", "key": f"m:{mood}", "name": "SIX", "badge": "FROM THE 6", "lines": [[f"{ppg:.1f}", "NOW"]],
                  "vo": take.replace("60", "sixty"), "dlg": take.upper().replace(". ", ".|", 1)})
    beats.append({"kind": "next", "head": "THE RECORD", "logo": "l:TOR", "rec": f"{ppg:.1f}", "ntxt": "TO BEAT", "nday": f"{RECORD}",
                  "vo": "So, will Scottie break it? Comment below. That's the take from the 6.", "dlg": "WILL SCOTTIE BREAK IT?|COMMENT BELOW."})
    facts += [{"player": "6450", "season": "2018-19", "stat": "PTS", "value": 26.6}, {"player": "3978", "season": "2016-17", "stat": "PTS", "value": 27.3},
              {"claim": f"Toronto Raptors record: highest points per game in a season, 27.6, Vince Carter (2000-01); Record Watch episode {n} (#{n}, week {n}); "
                        f"gap {gap}; Scottie ranks {[c[0] for c in chase].index('SCOTTIE BARNES') + 1} of these 4 (No. 1-4); 60 games is roughly what's left of 82",
               "source": "https://en.wikipedia.org/wiki/Vince_Carter"},
              {"claim": "game dates " + ", ".join(g["date"] for g in games) + "; row flags 0 / 1 are colours; OUT = did not play; SIX is our original pixel fan character; the 6 = Toronto (6)", "source": f"{S}/teams/28/schedule"}]
    cap = (f"RECORD WATCH #{n} 🎮🏀 Scottie Barnes: {ppg:.1f} PPG. Vince Carter's franchise record: {RECORD}.\n\n"
           + (f"• This week: " + ", ".join(f"{g['pts'] if g['pts'] is not None else 'out'} {'vs' if g['home'] else 'at'} {g['opp']}" for g in games[-5:]) + "\n" if games else "")
           + f"• Our best: Vince 27.6, DeMar 27.3, Kawhi 26.6\n• Scottie: {ppg:.1f} in {gp} games\n\nSIX's take: {take}\n\nDoes he break it? New episode every Monday. 👇")
    spec = {"team": "raptors", "name": f"rw{n}", "pace": "wolves", "caption": cap, "beats": beats, "facts": facts}
    p = ROOT / "specs" / f"r_rw{n}.json"; p.write_text(json.dumps(spec, indent=1, ensure_ascii=False))
    if "--log" in sys.argv:
        hist.append({"n": n, "date": str(today), "ppg": ppg}); logp.write_text(json.dumps(hist, indent=1))
    return p


if __name__ == "__main__":
    d = sys.argv[sys.argv.index("--date") + 1] if "--date" in sys.argv else None
    print(build(dt.date.fromisoformat(d) if d else None))
