#!/usr/bin/env python3
"""Season-long prize standings, computed from scores and rosters.

Two rulebook details that are easy to get wrong and are handled explicitly:

  * Best worst player is a MAXIMUM OVER THE SEASON, not a weekly tally -- "the
    highest scoring worst player in any single week of the year" -- and only
    weeks where the team "fills all roster positions" are eligible.
  * Most best weeks IS a weekly tally, one point to each week's top scorer.

The roster pages do not always agree with Yahoo's own recorded team score: a
slot can show a player acquired later, who was on bye that week. Every
team-week is therefore reconciled against the team's score, and where a
non-numeric slot is the only gap, that slot is credited with the exact residual
rather than silently treated as a zero -- which would invent a worst player out
of a display artifact.
"""
import json
import os
from collections import defaultdict

import ff_core as F

HERE = os.path.dirname(os.path.abspath(__file__))
SLOTS = {"QB", "RB", "WR", "TE", "W/R/T", "K", "DEF", "BN", "IR"}
BENCH = {"BN", "IR"}
TEAM_ID = {
    "Flowers For Charlie": 1, "Omarion my wayward son": 2,
    "You Give Love A Brad Name": 3, "XXI": 4,
    "Rock You Like a Burrowcane": 5, "Chasing Nabors": 6,
    "Flush It Down": 7, "Showtime": 8, "Swap's Team": 9,
    "It's Allen The Hips": 10, "Jahmyrs For Fears": 11,
    "The Nightman Re-Cometh": 12,
}


def clean(name):
    """Drop Yahoo's inline note/forecast chrome and the game-result tail."""
    import re
    n = re.sub(r"(Video Forecast|New Player Note|Player Note|"
               r"No new player Notes|No new player notes)+", "", name)
    n = re.split(r"[A-Z][a-zA-Z]{1,2} - (QB|RB|WR|TE|K|DEF|EF|B)\b", n)[0]
    return n.rstrip("QODIR ").strip() or name.strip()


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def rosters(scores, weeks):
    """-> {(team, week): [(slot, name, pts)]} with every week reconciled."""
    out, notes = {}, []
    for t, tid in TEAM_ID.items():
        for w in weeks:
            p = os.path.join(HERE, "players", f"t{tid}_w{w}.json")
            if not os.path.exists(p):
                continue
            rows = json.loads(json.loads(open(p).read()))
            rows = [[r[0], clean(r[1]), r[2]] for r in rows
                    if r[0] in SLOTS]
            start = [r for r in rows if r[0] not in BENCH]
            known = [(s, n, num(v)) for s, n, v in start if num(v) is not None]
            blank = [(s, n) for s, n, v in start if num(v) is None]
            tot = round(sum(v for _s, _n, v in known), 2)
            want = scores[str(w)][t]
            gap = round(want - tot, 2)
            if abs(gap) < 5e-3:
                filled = known + [(s, n, 0.0) for s, n in blank]
                if blank:
                    kind = ("EMPTY SLOT -- week ineligible"
                            if any("empty" in n.lower() for _s, n in blank)
                            else "blank slot scored 0")
                    notes.append((t, w, kind, blank[0][1], 0.0))
            elif len(blank) == 1:
                # the one slot without a number must account for the whole gap
                filled = known + [(blank[0][0], blank[0][1], gap)]
                notes.append((t, w, "residual credited", blank[0][1], gap))
            else:
                raise SystemExit(
                    f"cannot reconcile {t} week {w}: have {tot}, Yahoo {want}, "
                    f"{len(blank)} non-numeric slots")
            out[(t, w)] = filled
    return out, notes


def main():
    names, cur, base_tv, sched, rec, pts = F.load()
    data = json.load(open(os.path.join(HERE, "ff_data.json")))
    scores = data["scores"]
    weeks = [w for w in sorted(int(w) for w in scores)
             if w in set(F.PLAYED)]   # week 14 sits in the file as zeros
    ros, notes = rosters(scores, weeks)
    print(f"reconciled {len(ros)} team-weeks of rosters")
    for t, w, kind, who, v in notes:
        print(f"   note: {t} wk{w}: {kind} ({who[:24]} -> {v})")

    # ---- points ------------------------------------------------------------
    pf = {t: round(sum(scores[str(w)][t] for w in weeks), 2) for t in names}

    # ---- best / worst weeks ------------------------------------------------
    wk_scores = {t: {w: scores[str(w)][t] for w in weeks} for t in names}
    bworst = sorted(((t, min(wk_scores[t].values()),
                      min(wk_scores[t], key=lambda w: wk_scores[t][w]))
                     for t in names), key=lambda r: -r[1])
    bbest = sorted(((t, max(wk_scores[t].values()),
                     max(wk_scores[t], key=lambda w: wk_scores[t][w]))
                    for t in names), key=lambda r: -r[1])

    # most best weeks: one point to each week's top scorer
    tally = defaultdict(list)
    for w in weeks:
        top = max(names, key=lambda t: scores[str(w)][t])
        tally[top].append(w)
    mbest = sorted(((t, len(tally[t]), tally[t]) for t in names),
                   key=lambda r: (-r[1], -sum(scores[str(w)][r[0]] for w in r[2])))

    # ---- best worst player: max over eligible weeks ------------------------
    bwp = []
    for t in names:
        best = None
        for w in weeks:
            r = ros.get((t, w))
            if not r:
                continue
            if any("empty" in n.lower() for _s, n, _v in r):
                continue              # did not fill all roster positions
            lo = min(r, key=lambda x: x[2])
            if best is None or lo[2] > best[0]:
                best = (lo[2], lo[1], lo[0], w)
        if best:
            bwp.append((t, round(best[0], 2), best[1], best[2], best[3]))
    bwp.sort(key=lambda r: -r[1])

    # ---- weekly prizes: top scoring matchup, weeks 12-14 -------------------
    weekly = []
    for w in (12, 13, 14):
        if str(w) not in scores or not any(scores[str(w)].values()):
            weekly.append({"week": w, "pending": True})
            continue      # the file carries the unplayed week as zeros
        best, pair = None, None
        for a, b in sched[w]:
            tot = round(scores[str(w)][a] + scores[str(w)][b], 2)
            if best is None or tot > best:
                best, pair = tot, (a, b)
        weekly.append({"week": w, "total": best, "teams": list(pair)})

    out = {
        "pts": [[t, pf[t]] for t in sorted(names, key=lambda t: -pf[t])],
        "bworst": [[t, round(v, 2), w] for t, v, w in bworst],
        "bbest": [[t, round(v, 2), w] for t, v, w in bbest],
        "mbest": [[t, n, ws] for t, n, ws in mbest],
        "bwp": [list(r) for r in bwp],
        "weekly": weekly,
        "rec": {t: f"{cur[t]}-{2*len(F.PLAYED)-cur[t]}" for t in names},
    }
    json.dump(out, open(os.path.join(HERE, f"prizes_w{max(F.PLAYED)}.json"), "w"),
              indent=1)

    print(f"\n{'most points':22s}{out['pts'][0][0]:28s}{out['pts'][0][1]}")
    print(f"{'best worst player':22s}{bwp[0][0]:28s}{bwp[0][1]}  "
          f"{bwp[0][2]} ({bwp[0][3]}) wk{bwp[0][4]}")
    print(f"{'best worst week':22s}{bworst[0][0]:28s}{bworst[0][1]:.2f} (wk{bworst[0][2]})")
    print(f"{'best week':22s}{bbest[0][0]:28s}{bbest[0][1]:.2f} (wk{bbest[0][2]})")
    print(f"{'most best weeks':22s}{mbest[0][0]:28s}{mbest[0][1]} "
          f"(wks {','.join(map(str, mbest[0][2]))})")
    for e in weekly:
        if e.get("pending"):
            print(f"{'weekly wk'+str(e['week']):22s}not played yet")
        else:
            print(f"{'weekly wk'+str(e['week']):22s}"
                  f"{' + '.join(e['teams'])}  {e['total']}")
    print(f"\nwrote prizes_w{max(F.PLAYED)}.json")

    print("\nbest worst player, top 5")
    for t, v, who, slot, w in bwp[:5]:
        print(f"   {t:28s}{v:6.2f}  {who[:26]:26s} {slot:6s} wk{w}")


if __name__ == "__main__":
    main()
