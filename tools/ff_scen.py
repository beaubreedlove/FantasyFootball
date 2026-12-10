#!/usr/bin/env python3
"""Final-week scenarios in the "if you get X, you clinch Y, and improve for
each of these" shape.

The additive shape is not a presentational trick -- it is exactly true, and for
a reason worth stating: a team's seed is one plus the number of teams finishing
above it. So once your own result is fixed, every rival either is above you, is
below you, or is the sort that depends on its own result. Each of those last
ones is worth precisely one place. There is nothing to approximate.

What has to be checked, rather than assumed, is that the conditions are jointly
free. The median couples the whole league -- exactly six teams clear it when
nobody lands on it -- so "all four rivals lose" is a sentence the arithmetic
permits and the schedule might not. Every combination is therefore tested
against the enumerated outcome space, and any that cannot occur is reported
instead of being quietly printed as though it could.

Ties are live here. A rival that merely ties you still sits above or below you
by the tiebreak chain, so each condition is phrased to say whether a tie is
enough -- which is the difference between "Flush It Down loses" and "Flush It
Down loses (or ties)".
"""
import json
from itertools import combinations

import ff_core as F
import ff_final as FF

# a team's own week-14 result, as (wins gained, ties gained). The nine ways a
# week can go collapse to these six, because the standings read only the record.
CLASSES = ORDER = [(2, 0), (1, 1), (1, 0), (0, 2), (0, 1), (0, 0)]
CLASS_NAME = {
    (2, 0): "win both",
    (1, 1): "win one, tie the other",
    (1, 0): "win one, lose one",
    (0, 2): "tie both",
    (0, 1): "tie one, lose one",
    (0, 0): "lose both",
}


def key_for(t, names, cur, rec, addw, addt):
    """Seeding key for one team given its gain this week. Bigger is better."""
    wk = [(addw, addt)] + [(rec[t][w], 0) for w in sorted(F.PLAYED, reverse=True)]
    return (cur[t] + addw, addt, tuple(wk))


def below_rank(below_classes):
    """How far down a rival must finish to sit below you, as a suffix length.

    The seeding key compares wins, then ties, then week records -- all
    monotone in the strength order above. So the set of rival results that
    leave it below you is always a suffix of that order, never a scattered
    subset. Returning its length collapses the wording problem to seven cases
    and makes a non-suffix set a loud failure rather than a vague sentence.
    """
    s = set(below_classes)
    n = len(s)
    assert s == set(ORDER[len(ORDER) - n:]), f"not a suffix: {sorted(s)}"
    return n


def main():
    names, cur, base_tv, sched, rec, pts = F.load()
    idx = {t: i for i, t in enumerate(names)}
    wk = F.REM[0]
    pairs = [(idx[a], idx[b]) for a, b in sched[wk]]
    opp = {}
    for a, b in sched[wk]:
        opp[a], opp[b] = b, a

    space = FF.week_space(pairs, ties=True)
    print(f"{len(space):,} week-{wk} outcomes, ties included\n")

    # seed of every team in every outcome, computed once
    nt = len(names)
    seeds = []
    for W, T, _w in space:
        keys = [key_for(names[i], names, cur, rec, W[i], T[i]) for i in range(nt)]
        order = sorted(range(nt), key=lambda i: keys[i], reverse=True)
        sd = [0] * nt
        for s, i in enumerate(order):
            sd[i] = s + 1
        seeds.append(sd)

    report = {}
    for ti, T in enumerate(names):
        tinfo = {"team": T, "rec": f"{cur[T]}-{2*len(F.PLAYED)-cur[T]}",
                 "opp": opp[T], "classes": []}
        for cT in CLASSES:
            kT = key_for(T, names, cur, rec, *cT)
            always, cond = [], []
            for rj, R in enumerate(names):
                if R == T:
                    continue
                above = {cR for cR in CLASSES
                         if key_for(R, names, cur, rec, *cR) > kT}
                if not above:
                    continue
                if above == set(CLASSES):
                    always.append(R)
                else:
                    below = set(CLASSES) - above
                    cond.append((R, below_rank(below), below))

            floor = 1 + len(always) + len(cond)
            best = 1 + len(always)

            # does the outcome space agree, and are the conditions jointly free?
            got = {}
            for oi, (W, Tg, _w) in enumerate(space):
                if (W[ti], Tg[ti]) != cT:
                    continue
                met = frozenset(R for R, _d, below in cond
                                if (W[idx[R]], Tg[idx[R]]) in below)
                got.setdefault(met, set()).add(seeds[oi][ti])

            if not got:
                continue
            bad_add = {k: sorted(v) for k, v in got.items()
                       if v != {floor - len(k)}}
            nmes = [c[0] for c in cond]
            allcombos = {frozenset(c) for n in range(len(nmes) + 1)
                         for c in combinations(nmes, n)}
            impossible = sorted(sorted(c) for c in allcombos - set(got))

            tinfo["classes"].append({
                "own": cT, "own_label": CLASS_NAME[cT],
                "floor": floor, "best": best,
                "always_above": always,
                "conditions": [(R, d) for R, d, _b in cond],
                "additive": not bad_add,
                "violations": {",".join(sorted(k)) or "(none)": v
                               for k, v in bad_add.items()},
                "impossible_combos": [c for c in impossible],
                "seeds_possible": sorted({s for v in got.values() for s in v}),
            })
        report[T] = tinfo

    order0 = sorted(names, key=lambda t: -cur[t])
    nonadd = 0
    for T in order0:
        info = report[T]
        print(f"=== {T}  ({info['rec']})   plays {info['opp']}")
        for c in info["classes"]:
            tag = "" if c["additive"] else "   <-- NOT ADDITIVE"
            rng = (f"seed {c['best']}" if c["best"] == c["floor"]
                   else f"seeds {c['best']}-{c['floor']}")
            print(f"   {c['own_label']:24s} {rng:14s} "
                  f"{len(c['conditions'])} condition(s){tag}")
            if not c["additive"]:
                nonadd += 1
                for k, v in c["violations"].items():
                    print(f"        with {k}: seeds {v}")
            if c["impossible_combos"]:
                print(f"        unreachable combos: {c['impossible_combos']}")
        print()

    print(f"non-additive class count: {nonadd}")
    json.dump(report, open(f"scen_w{max(F.PLAYED)}.json", "w"), indent=1)
    print(f"wrote scen_w{max(F.PLAYED)}.json")


if __name__ == "__main__":
    main()
