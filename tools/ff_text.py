#!/usr/bin/env python3
"""Turn the scenario data into the final-week sentences.

Two compressions, both exact rather than approximate:

  * The nine ways a week can go read as only six records, because the standings
    count wins and ties and not which of the two results produced them. That
    the route never matters is verified in ff_scen, not assumed.
  * Records leading to the same answer merge into one line, so a team whose
    seed is settled unless it loses twice reads as one sentence, not six.

Tie wording follows the league convention: a condition a tie satisfies is
parenthesised, and a condition a tie would spoil is bolded.
"""
import json

import ff_core as F

# strongest first; the standings compare wins, then ties
ORDER = [(2, 0), (1, 1), (1, 0), (0, 2), (0, 1), (0, 0)]
RANK = {c: i for i, c in enumerate(ORDER)}
W2, W1T, W1, T2, T1, L2 = ORDER

SINGLE = {W2: "win both", W1T: "win one and tie one",
          W1: "win one and lose one", T2: "tie both",
          T1: "tie one and lose one", L2: "lose both"}
GERUND = {W2: "winning both", W1T: "winning one and tying one",
          W1: "winning one and losing one", T2: "tying both",
          T1: "tying one and losing one", L2: "losing both"}

# A rival sits below you exactly when its week lands in the last N of ORDER.
# N is all the wording needs, and there are only seven values it can take.
COND = {
    0: ("can't finish below you", False),
    1: ("loses both and <b>doesn't tie either one</b>", True),
    2: ("wins neither and <b>doesn't tie both</b>", True),
    3: ("wins neither <i>(ties are fine)</i>", False),
    4: ("fails to win both, and <b>doesn't win one and tie one</b>", True),
    5: ("doesn't win both <i>(a tie is enough)</i>", False),
    6: ("finishes below you regardless", False),
}


def group_label(classes):
    """Plain English for a set of own-week records."""
    s = frozenset(classes)
    if len(s) == 1:
        return SINGLE[next(iter(s))]
    exact = {
        frozenset(ORDER): "no matter what happens",
        frozenset({W2, W1T}): "win both, or win one and tie one",
        frozenset({W2, W1T, W1}): "win at least one",
        frozenset({W1T, W1}): "win exactly one",
        frozenset({W1T, W1, T2, T1, L2}): "fail to win both",
        frozenset({T2, T1, L2}): "win neither",
        frozenset({T2, T1}): "win neither but tie at least one",
        frozenset({T1, L2}): "lose both, or tie one and lose one",
        frozenset({W2, W1T, W1, T2}): "win at least one, or tie both",
        frozenset({W2, W1T, W1, T2, T1}): "avoid losing both",
        frozenset({W1T, W1, T2, T1}): "neither win both nor lose both",
        frozenset({W1, T2, T1}): "win no more than one, and not lose both",
    }
    if s in exact:
        return exact[s]
    idxs = sorted(RANK[c] for c in s)
    if idxs == list(range(idxs[0], idxs[-1] + 1)):
        return (f"anything from {GERUND[ORDER[idxs[0]]]} "
                f"to {GERUND[ORDER[idxs[-1]]]}")
    return " or ".join(SINGLE[c] for c in sorted(s, key=lambda c: RANK[c]))


def lines_for(info):
    by_sig = {}
    for c in info["classes"]:
        sig = (c["floor"], c["best"], tuple(tuple(x) for x in c["conditions"]))
        by_sig.setdefault(sig, []).append(tuple(c["own"]))
    rows = []
    for (floor, best, conds), cls in by_sig.items():
        cf = []
        for R, rank in conds:
            txt, strict = COND[rank]
            cf.append({"team": R, "text": txt, "strict": strict})
        rows.append({
            "label": group_label(cls),
            "classes": [list(c) for c in cls],
            "floor": floor, "best": best, "conditions": cf,
            "tie_sensitive": any(c["strict"] for c in cf),
            "rank": min(RANK[c] for c in cls),
        })
    rows.sort(key=lambda r: r["rank"])
    return rows


def ord_(n):
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def seed_phrase(floor, best, cut=6):
    """Beau's framing -- a guaranteed floor -- plus where the playoff line sits.

    The floor alone can mislead on the bubble: "no worse than 7th" sounds
    eliminated even when one condition below puts you 6th. So when the floor
    misses and the best case makes it, say how many conditions it takes.
    """
    if floor == best:
        return f"you finish <b>{ord_(floor)}</b>"
    if floor <= cut:
        return f"you're no worse than <b>{ord_(floor)}</b>"
    if best <= cut:
        need = floor - cut
        many = "one" if need == 1 else f"{need}"
        verb = "happens" if need == 1 else "happen"
        return (f"you're <b>{ord_(floor)}</b> and out, unless at least "
                f"{many} of the following {verb}")
    return f"you're no worse than <b>{ord_(floor)}</b>, and out either way"


def main():
    names, cur, base_tv, sched, rec, pts = F.load()
    scen = json.load(open(f"scen_w{max(F.PLAYED)}.json"))
    out = {}
    for T in sorted(names, key=lambda t: -cur[t]):
        info = scen[T]
        rows = lines_for(info)
        out[T] = {"rec": info["rec"], "opp": info["opp"], "rows": rows}
        print(f"=== {T}  ({info['rec']})  plays {info['opp']}")
        for r in rows:
            txt = f"  {r['label'].capitalize()}: " \
                  f"{seed_phrase(r['floor'], r['best'])}"
            print(plain(txt))
            for c in r["conditions"]:
                print(plain(f"      up one if {c['team']} {c['text']}"))
        print()
    json.dump(out, open(f"text_w{max(F.PLAYED)}.json", "w"), indent=1)
    print(f"wrote text_w{max(F.PLAYED)}.json")


def plain(s):
    return (s.replace("<b>", "*").replace("</b>", "*")
             .replace("<i>", "").replace("</i>", ""))


if __name__ == "__main__":
    main()
