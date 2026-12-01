#!/usr/bin/env python3
"""Exact odds: enumerate every way the season can finish, no sampling.

Two weeks remain, 9,024 schedule-legal outcomes each, so 81,432,576 complete
futures. Every probability this prints is a counted fraction.

Outcomes are not equally likely. A week is settled by an ordering of the twelve
teams, and an outcome with k matchups where both teams clear the median (and
therefore k where both fall below) arises from (6!/2^k)^2 of the 12! orderings.
Those weights share a factor of 8100, so they reduce to 4**(3-k) and a week's
weights then sum to 12!/8100 = 59,136. Two weeks is 59,136**2 = 3.5e9, which is
exactly representable in float64 -- the unreduced 2.3e17 would not be, and the
counts would quietly stop being exact.

Ties are excluded: with ties a week has 6,539,607 outcomes, so two weeks is
4.3e13 and only the final week alone (6.5M) is tractable.
"""
import itertools
import json
from math import factorial

import numpy as np

import ff_core as F

F6 = factorial(6)
RED = 8100                      # gcd of the four possible weights


def week_outcomes(pairs_idx):
    """-> (records [n,12] int8, reduced weights [n] int64)."""
    recs, wts = [], []
    for types in itertools.product("ASB", repeat=6):
        k, j = types.count("A"), types.count("B")
        if k != j:                               # 2k + (6-k-j) = 6 forces j == k
            continue
        w = (F6 // 2 ** k) * (F6 // 2 ** j) // RED
        for picks in itertools.product((0, 1), repeat=6):
            rv = [0] * 12
            for p, (ty, pick) in enumerate(zip(types, picks)):
                a, b = pairs_idx[p]
                hi, lo = (a, b) if pick == 0 else (b, a)
                if ty == "S":
                    rv[hi], rv[lo] = 2, 0
                elif ty == "A":
                    rv[hi], rv[lo] = 2, 1
                else:
                    rv[hi], rv[lo] = 1, 0
            recs.append(rv)
            wts.append(w)
    return np.array(recs, dtype=np.int8), np.array(wts, dtype=np.int64)


def main():
    names, cur, base_tv, sched, rec, pts = F.load()
    idx = {t: i for i, t in enumerate(names)}
    wa, wb = F.REM
    o1, w1 = week_outcomes([(idx[a], idx[b]) for a, b in sched[wa]])
    o2, w2 = week_outcomes([(idx[a], idx[b]) for a, b in sched[wb]])
    n1, n2, nt = len(o1), len(o2), len(names)
    print(f"week {wa}: {n1:,} outcomes    week {wb}: {n2:,} outcomes")
    print(f"complete futures: {n1*n2:,}")
    assert int(w1.sum()) * RED == factorial(12), "weights must sum to 12!"
    TOTW = int(w1.sum()) * int(w2.sum())
    print(f"weight check: {int(w1.sum()):,} x {RED:,} = 12!   total {TOTW:,}\n")

    base = np.array([cur[t] * F.BIG + base_tv[t] for t in names], dtype=np.int64)
    k1 = o1.astype(np.int64) * (F.BIG + np.int64(F.POW3[wa])) + base
    k2 = o2.astype(np.int64) * (F.BIG + np.int64(F.POW3[wb]))

    seed_w = np.zeros((nt, nt), dtype=np.float64)
    win_w = np.zeros((nt, 29), dtype=np.float64)
    cut = {k: np.zeros(2 * 28 + 1) for k in ("s1", "s2", "s3", "s6")}
    CH = 48
    for s in range(0, n2, CH):
        kb, wbk = k2[s:s + CH], w2[s:s + CH]
        key = (k1[None, :, :] + kb[:, None, :]).reshape(-1, nt)
        w = (w1[None, :] * wbk[:, None]).reshape(-1).astype(np.float64)
        seeds = np.argsort(np.argsort(-key, axis=1), axis=1)
        wins = key // F.BIG
        for t in range(nt):
            seed_w[t] += np.bincount(seeds[:, t], weights=w, minlength=nt)
            win_w[t] += np.bincount(wins[:, t], weights=w, minlength=29)
        ks = np.sort(key, axis=1) // F.BIG
        for lab, (hi, lo) in (("s1", (11, 10)), ("s2", (10, 9)),
                              ("s3", (9, 8)), ("s6", (6, 5))):
            cut[lab] += np.bincount(ks[:, hi] + ks[:, lo], weights=w,
                                    minlength=2 * 28 + 1)
        if (s // CH) % 40 == 0:
            print(f"  {s:,}/{n2:,}", flush=True)

    got = seed_w.sum() / nt
    assert abs(got - TOTW) / TOTW < 1e-12, (got, TOTW)
    print(f"\naccumulated weight matches the total exactly ({TOTW:,})\n")

    order = sorted(range(nt), key=lambda i: -(cur[names[i]] * F.BIG + base_tv[names[i]]))
    out = {}
    print(f"{'team':28s}{'1 seed':>12s}{'2 seed':>12s}{'3 seed':>12s}{'playoffs':>12s}")
    for i in order:
        # divide AFTER summing: dividing first leaves six inexact floats whose
        # sum lands an ulp below 1.0 and prints a clinched team as 99.99...%
        raw = seed_w[i]
        vals = [raw[0] / TOTW, raw[1] / TOTW, raw[2] / TOTW, raw[:6].sum() / TOTW]
        out[names[i]] = {"seed": list(raw), "wins": list(win_w[i]),
                         "pct": vals}
        print(f"{names[i]:28s}" + "".join(f"{fmt(v):>12s}" for v in vals))
    json.dump({"total_weight": TOTW, "teams": out,
               "cut": {k: list(v / TOTW) for k, v in cut.items()}},
              open("exact_w12.json", "w"))
    print("\nplayoff-cutoff lines (exact):")
    for lab, nm in (("s1", "1 seed"), ("s2", "2 seed"), ("s3", "3 seed"),
                    ("s6", "playoff")):
        h = cut[lab] / TOTW
        v = np.nonzero(h)[0]
        mean = (v * h[v]).sum() / 2
        c = np.cumsum(h)
        med = float(np.searchsorted(c, 0.5)) / 2
        print(f"   {nm:9s} mean {mean:6.3f}   median {med:5.1f}   "
              f"mode {float(np.argmax(h))/2:5.1f}")


def fmt(p):
    """exact zero prints as 0%; otherwise three significant figures."""
    import math
    if p <= 0:
        return "0%"
    x = 100.0 * p
    tail = 100.0 - x
    ref = min(x, tail) if 0 < tail else x
    d = max(1, 2 - int(math.floor(math.log10(ref)))) if ref > 0 else 1
    s = f"{x:.{d}f}".rstrip("0").rstrip(".")
    return (s if "." in s else s + ".0") + "%"


if __name__ == "__main__":
    main()
