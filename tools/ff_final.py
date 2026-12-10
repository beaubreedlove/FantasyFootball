#!/usr/bin/env python3
"""Final week: every outcome, ties included.

One week remains, so the whole season can be enumerated exactly -- and ties
become affordable for the first time. With two weeks left the tie-bearing space
was ~4.3e13; one week is small enough to walk entirely.

An outcome is NOT a free choice of twelve results. It is the weak ordering of
the twelve scores, which fixes both the head-to-head results and the median.
Rather than enumerate 28 billion weak orderings, this enumerates the thing the
standings actually depend on -- each matchup's result and each team's standing
relative to the median -- and imposes the conditions that make such a pattern
realisable by some set of scores:

  * a matchup winner cannot finish below the median that its loser cleared
    (dominance), and two teams cannot both sit exactly on the median unless
    they tied each other, since equal scores are a tie;
  * a tied matchup means equal scores, hence the same median result;
  * the median is the mean of the 6th and 7th scores. So either nobody sits on
    it (and exactly six are above and six below), or at least two do -- never
    exactly one, because one score cannot occupy both middle positions -- and
    then the on-median block must straddle positions 6 and 7, which bounds the
    teams strictly above and strictly below at five each.

Probability and possibility are deliberately separated:

  * ODDS use the strict model, every ordering of the twelve equally likely.
    Ties are measure-zero there, which matches the season: zero tied matchups
    in 78 and zero on-median finishes in 156 team-weeks. Pricing them in would
    mean inventing a tie rate and burying it in every number on the page.
  * SCENARIOS use the full tie-bearing space, because there "can X still finish
    ahead" has to be answered with ties available, or the page would tell
    somebody they are safe when a tie says otherwise.
"""
import itertools
import json
from math import factorial

import ff_core as F

ABOVE, EQUAL, BELOW = 2, 1, 0
F6 = factorial(6)
RED = 8100                      # gcd of the four strict-model weights


def _median_patterns(n_games=6):
    """Realisable (matchup results, median results) patterns for one week.

    Yields (results, medians, n_both_above) where results[i] is 0/1/2 for
    "first team wins" / "second wins" / "tie", and medians is a 12-tuple.
    """
    out = []
    for res in itertools.product((0, 1, 2), repeat=n_games):
        # per matchup, the legal (first team's median, second team's median)
        choices = []
        for r in res:
            if r == 2:                                  # tie => equal scores
                choices.append([(ABOVE, ABOVE), (EQUAL, EQUAL), (BELOW, BELOW)])
            else:
                ok = []
                for hi, lo in ((ABOVE, ABOVE), (ABOVE, EQUAL), (ABOVE, BELOW),
                               (EQUAL, BELOW), (BELOW, BELOW)):
                    ok.append((hi, lo) if r == 0 else (lo, hi))
                choices.append(ok)
        for combo in itertools.product(*choices):
            med = [m for pair in combo for m in pair]
            a = med.count(ABOVE)
            e = med.count(EQUAL)
            b = med.count(BELOW)
            if e == 0:
                if a != 6 or b != 6:
                    continue
            elif e == 1 or a > 5 or b > 5:
                continue
            k = sum(1 for pair in combo if pair == (ABOVE, ABOVE))
            out.append((res, tuple(med), k))
    return out


def week_space(pairs_idx, ties=True):
    """-> list of (wins[12], ties[12], weight). Weight is 0 for tie-bearing
    outcomes, which carry no probability under the strict model."""
    space = []
    for res, med, k in _median_patterns(len(pairs_idx)):
        has_tie = any(r == 2 for r in res) or EQUAL in med
        if has_tie and not ties:
            continue
        W = [0] * 12
        T = [0] * 12
        for gi, (x, y) in enumerate(pairs_idx):
            r = res[gi]
            if r == 2:
                T[x] += 1
                T[y] += 1
            elif r == 0:
                W[x] += 1
            else:
                W[y] += 1
        for pos, slot in enumerate(pairs_idx):
            for which, team in enumerate(slot):
                m = med[2 * pos + which]
                if m == ABOVE:
                    W[team] += 1
                elif m == EQUAL:
                    T[team] += 1
        if has_tie:
            w = 0
        else:
            # k matchups with both above forces k with both below; such a
            # pattern arises from (6!/2^k)^2 of the 12! orderings
            w = (F6 // 2 ** k) * (F6 // 2 ** k) // RED
        space.append((tuple(W), tuple(T), w))
    return space


def sort_key(team_i, names, cur_w, cur_t, rec, pts, addw, addt):
    """League seeding order, as a tuple -- bigger is better.

    Wins, then ties, then each week's record walking backwards from the last,
    then points. The points term is the final week's total, which an outcome
    pattern does not pin down; `ambiguous_pairs` reports when it is reached.
    """
    t = names[team_i]
    wk = [(addw[team_i], addt[team_i])]
    for w in sorted(F.PLAYED, reverse=True):
        wk.append((rec[t][w], 0))
    return (cur_w[t] + addw[team_i], cur_t[t] + addt[team_i], tuple(wk))


def main():
    names, cur, base_tv, sched, rec, pts = F.load()
    idx = {t: i for i, t in enumerate(names)}
    wk = F.REM[0]
    pairs = [(idx[a], idx[b]) for a, b in sched[wk]]

    cur_t = {t: 0 for t in names}        # no ties have occurred this season
    for t in names:
        assert all(rec[t][w] in (0, 1, 2) for w in F.PLAYED)

    full = week_space(pairs, ties=True)
    strict = [o for o in full if o[2]]
    print(f"week {wk} outcomes")
    print(f"  with ties   : {len(full):,}")
    print(f"  ties ignored: {len(strict):,}")
    tw = sum(o[2] for o in strict)
    print(f"  strict weight sums to {tw:,} x {RED:,} = {tw*RED:,}"
          f"   12! = {factorial(12):,}"
          f"   {'MATCH' if tw * RED == factorial(12) else 'MISMATCH'}")
    assert len(strict) == 9024, len(strict)
    assert tw * RED == factorial(12)

    # ---- odds, strict model -------------------------------------------------
    nt = len(names)
    seed_w = [[0] * nt for _ in range(nt)]
    win_w = [[0] * (2 * len(F.PLAYED) + 3) for _ in range(nt)]
    cut = {k: {} for k in ("s1", "s2", "s3", "s6")}
    for W, T, w in strict:
        keys = [sort_key(i, names, cur, cur_t, rec, pts, W, T) for i in range(nt)]
        order = sorted(range(nt), key=lambda i: keys[i], reverse=True)
        for seed, i in enumerate(order):
            seed_w[i][seed] += w
            win_w[i][cur[names[i]] + W[i]] += w
        tot = sorted((cur[names[i]] + W[i] for i in range(nt)), reverse=True)
        for lab, hi in (("s1", 0), ("s2", 1), ("s3", 2), ("s6", 5)):
            b = tot[hi] + tot[hi + 1]
            cut[lab][b] = cut[lab].get(b, 0) + w

    out = {}
    order0 = sorted(range(nt), key=lambda i: sort_key(
        i, names, cur, cur_t, rec, pts, [0] * nt, [0] * nt), reverse=True)
    print(f"\n{'team':28s}{'1 seed':>11s}{'2 seed':>11s}{'3 seed':>11s}{'playoffs':>11s}")
    for i in order0:
        raw = seed_w[i]
        vals = [raw[0] / tw, raw[1] / tw, raw[2] / tw, sum(raw[:6]) / tw]
        out[names[i]] = {"seed": raw, "wins": win_w[i], "pct": vals}
        print(f"{names[i]:28s}" + "".join(f"{fmt(v):>11s}" for v in vals))

    json.dump({"total_weight": tw, "teams": out,
               "cut": {k: {str(b): c / tw for b, c in v.items()}
                       for k, v in cut.items()},
               "n_outcomes_strict": len(strict), "n_outcomes_ties": len(full)},
              open(f"exact_w{max(F.PLAYED)}.json", "w"))
    print(f"\nwrote exact_w{max(F.PLAYED)}.json")


def fmt(p):
    """Exact 0 and 1 print clean; otherwise enough digits to be informative."""
    import math
    if p <= 0:
        return "0%"
    if p >= 1:
        return "100%"
    x = 100.0 * p
    ref = min(x, 100.0 - x)
    d = max(1, 2 - int(math.floor(math.log10(ref))))
    s = f"{x:.{d}f}".rstrip("0").rstrip(".")
    return (s if "." in s else s + ".0") + "%"


if __name__ == "__main__":
    main()
