#!/usr/bin/env python3
"""Build the final-week page.

Same shape as every other week -- picker, standings, per-team detail, prizes --
with two changes the last week calls for: no elimination section (the question
is now "where do you land", not "are you still alive"), and clinching replaced
by the final-week scenario table, which says it better because only one week is
left.

The stylesheet is lifted from the previous week's page rather than restated, so
the look cannot drift from week to week.

Usage: make_final.py <template.html> <out.html>
"""
import html
import json
import os
import re
import sys

import ff_core as F

HERE = os.path.dirname(os.path.abspath(__file__))
TPL = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
    HERE, "..", "docs", "s13", "w13", "index.html")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "page_w14.html")

WK = F.REM[0]
PLAYED = max(F.PLAYED)
CUT = 6


def pct(p):
    """Keep digits until three significant figures of the smaller tail."""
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


def ordn(n):
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


def main():
    names, cur, base_tv, sched, rec, pts = F.load()
    EX = json.load(open(os.path.join(HERE, f"exact_w{PLAYED}.json")))
    TXT = json.load(open(os.path.join(HERE, f"text_w{PLAYED}.json")))
    PZ = json.load(open(os.path.join(HERE, f"prizes_w{PLAYED}.json")))
    tw = EX["total_weight"]

    order = sorted(names, key=lambda t: -(cur[t] * F.BIG + base_tv[t]))

    # standings rows; the last-week record is shown only where it breaks a tie
    S = []
    for i, t in enumerate(order):
        tie = any(cur[o] == cur[t] for o in order if o != t)
        wk = f"{rec[t][PLAYED]}-{2-rec[t][PLAYED]}" if tie else ""
        S.append([t, f"{cur[t]}-{2*len(F.PLAYED)-cur[t]}", wk, f"{pts[t]:.2f}"])

    ODDS = {}
    for t in names:
        d = EX["teams"][t]
        p1, p2, p3, pp = d["pct"]
        dist = [(i + 1, v / tw) for i, v in enumerate(d["seed"]) if v]
        ODDS[t] = {"s1": pct(p1), "s2": pct(p2), "s3": pct(p3), "po": pct(pp),
                   "clinched": pp >= 1.0, "dead": pp <= 0.0,
                   "lock1": p1 >= 1.0,
                   "dist": [[s, pct(v)] for s, v in dist]}

    SCEN = {}
    for t in names:
        info = TXT[t]
        rows = []
        for r in info["rows"]:
            rows.append({
                "label": r["label"][0].upper() + r["label"][1:],
                "floor": r["floor"], "best": r["best"],
                "phrase": seed_phrase(r["floor"], r["best"]),
                "conds": [{"team": c["team"], "text": c["text"]}
                          for c in r["conditions"]],
            })
        SCEN[t] = {"opp": info["opp"], "rows": rows}

    # playoff cutoff: the 6/7 boundary, as the midpoint of the two win totals
    cut6 = EX["cut"]["s6"]
    tot = sum(float(v) for v in cut6.values())
    lines = sorted((int(b) / 2.0, v / tot if tot else 0) for b, v in cut6.items())
    mean = sum(b * p for b, p in lines)
    mode = max(lines, key=lambda x: x[1])[0]
    acc, med = 0.0, lines[-1][0]
    for b, p in lines:
        acc += p
        if acc >= 0.5:
            med = b
            break
    CUTINFO = {"mean": f"{mean:.2f}", "median": f"{med:.1f}",
               "mode": f"{mode:.1f}",
               "dist": [[f"{b:.1f}", pct(p)] for b, p in lines if p > 0]}

    css = extract_style(open(TPL).read())
    page = render(S, ODDS, SCEN, PZ, CUTINFO, css, EX)
    open(OUT, "w").write(page)
    print(f"wrote {OUT}  ({len(page):,} bytes)")


def seed_phrase(floor, best):
    if floor == best:
        return f"you finish <b>{ordn(floor)}</b>"
    if floor <= CUT:
        return f"you're no worse than <b>{ordn(floor)}</b>"
    if best <= CUT:
        need = floor - CUT
        many = "one" if need == 1 else str(need)
        verb = "happens" if need == 1 else "happen"
        return (f"you're <b>{ordn(floor)}</b> and out, unless at least {many} "
                f"of these {verb}")
    return f"you're no worse than <b>{ordn(floor)}</b>, and out either way"


EXTRA_CSS = """
  /* final-week scenario rows */
  .clin .row h3{font-size:16px; font-weight:600; margin:0 0 2px;}
  .scenrow{display:flex; flex-direction:column; gap:5px; padding:7px 0 2px;}
  .scenrow + .scenrow{border-top:1px dashed var(--line); padding-top:10px;}
  .scenhead{font-size:14.5px; color:var(--ink);}
  .scenhead .own{font:600 10.5px/1.5 ui-monospace,Menlo,monospace;
    letter-spacing:.07em; text-transform:uppercase; color:var(--accent-ink);
    display:inline-block; margin-right:4px;}
  ul.conds{margin:2px 0 0; padding:0; list-style:none;
    display:flex; flex-direction:column; gap:4px;}
  ul.conds li{font-size:14px; color:var(--muted); padding-left:16px;
    position:relative;}
  ul.conds li::before{content:"+1"; position:absolute; left:0; top:0;
    font:600 10px/1.9 ui-monospace,Menlo,monospace; color:var(--good);}
  ul.conds li .who{color:var(--ink); font-weight:600;}
  ul.conds li b{color:var(--warn);}
  /* seed and cutoff distributions */
  p.big{font:600 25px/1.15 ui-sans-serif,-apple-system,sans-serif;
    color:var(--ink); font-variant-numeric:tabular-nums;}
  p.big span{font:400 13.5px/1.4 ui-sans-serif,-apple-system,sans-serif;
    color:var(--muted);}
  ul.seeds{margin:0; padding:0; list-style:none; display:flex;
    flex-wrap:wrap; gap:3px 10px;}
  ul.seeds li{display:flex; gap:5px; align-items:baseline; font-size:13px;}
  ul.seeds .seedn{font:600 10.5px/1.6 ui-monospace,Menlo,monospace;
    color:var(--muted); min-width:20px; text-align:right;}
  ul.seeds .seedp{font-variant-numeric:tabular-nums; color:var(--ink);}
"""


def extract_style(src):
    m = re.search(r"<style>.*?</style>", src, re.S)
    if not m:
        raise SystemExit("no <style> block in the template")
    # new rules go last so they win on equal specificity
    return m.group(0).replace("</style>", EXTRA_CSS + "</style>")


def render(S, ODDS, SCEN, PZ, CUTINFO, css, EX):
    j = lambda o: json.dumps(o, ensure_ascii=False)
    nstrict = EX["n_outcomes_strict"]
    nties = EX["n_outcomes_ties"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Playoff Picture — Week {PLAYED} Report</title>
<meta name="description" content="The final week: exact playoff odds, what every
team needs, and the season-long prize standings.">
<meta name="color-scheme" content="light dark">
<meta property="og:title" content="Playoff Picture — Week {PLAYED}">
<meta property="og:description" content="One week left. Every outcome counted, ties included.">
<meta property="og:type" content="website">
{css}
</head>
<body>

<div class="wrap">

<header>
  <span class="eyebrow">Through Week {PLAYED} · One week remains</span>
  <h1>The playoff picture, worked all the way out</h1>
  <p class="lede">One week left — two games apiece, because every week is a
  matchup <em>and</em> the median. Every number below is counted rather than
  estimated: all {nstrict:,} ways the week can finish, and all
  {nties:,} once ties are allowed.</p>
  <div class="picker">
    <label for="teamsel">Team</label>
    <select id="teamsel"><option value="" disabled selected>Select your team…</option></select>
  </div>
</header>

<section>
  <div class="sechead"><span class="eyebrow">Standings</span>
  <h2>Where we are, ordered by our rules</h2>
  <p class="lead">Playoff seeding if the season ended today.</p></div>
  <div class="panel"><table class="stack">
    <thead><tr><th>Team</th><th class="r">Seed</th><th class="r">W-L</th>
      <th class="r">Tiebreaker</th><th class="r">Points</th></tr></thead>
    <tbody id="stand"></tbody>
  </table></div>
  <p class="lead"><b>Tiebreaker</b> appears only where two teams are actually level
  on wins. Our rule compares the most recent week first and works backwards until
  someone is ahead. A dash means nobody is tied with you. The red line marks the
  playoff cut.</p>
</section>

<section>
  <div class="sechead"><span class="eyebrow">Your final week</span>
  <h2>What you need, and what it gets you</h2>
  <p class="lead">Your own result sets the floor. Each condition under it moves you
  up one more place.</p></div>
  <div class="clin" id="scen"></div>
  <p class="lead">Conditions in <i>(parentheses)</i> are satisfied by a tie.
  Conditions in <b>bold</b> are the ones a tie would spoil. Every combination listed
  can genuinely happen — checked against all {nties:,} possible outcomes rather
  than assumed, because the median ties the whole league together and some
  combinations the arithmetic allows the schedule forbids.</p>
</section>

<section>
  <div class="sechead"><span class="eyebrow">Odds</span>
  <h2>Where you land, and how often</h2></div>
  <div class="cards" id="odds"></div>
  <p class="lead">Exact, not simulated. Each week is taken as equally likely in
  every order of the twelve teams. Ties are left out of these percentages — there
  have been none all season, in 78 matchups and 156 median results — but they are
  fully live in the scenarios above, where what matters is whether something
  <em>can</em> happen.</p>
</section>

<section>
  <div class="sechead"><span class="eyebrow">The cut</span>
  <h2>Where the line falls</h2></div>
  <div class="cards" id="cut"></div>
</section>

<section>
  <div class="sechead"><span class="eyebrow">Money</span>
  <h2>The season-long prizes</h2></div>
  <div class="cards" id="prizes"></div>
</section>

<footer>
  <p><b>How the standings are ordered.</b> Most games won, then most ties, then
  the most recent weekly records counting backwards from week {PLAYED + 1}, then
  points. A 2-0 week beats a 1-1 week, which beats an 0-2 week.</p>
  <p><b>Where the numbers come from.</b> Every figure is a count over complete
  outcomes rather than a sample. Records and points are reconciled against
  Yahoo's own standings, and each week's median against Yahoo's published
  figure, before anything is published.</p>
</footer>

</div>

<script>
const S={j(S)};
const ODDS={j(ODDS)};
const SCEN={j(SCEN)};
const PZ={j(PZ)};
const CUTINFO={j(CUTINFO)};

document.getElementById("stand").innerHTML=S.map((r,i)=>{{
  const o=ODDS[r[0]]||{{}};
  let chip="";
  if(o.lock1) chip=`<span class="chip c">1 seed locked</span>`;
  else if(o.clinched) chip=`<span class="chip c">clinched playoffs</span>`;
  else if(o.dead) chip=`<span class="chip e">eliminated from playoff contention</span>`;
  return `<tr data-team="${{r[0]}}" class="${{i===6?'cut':''}}">`+
    `<td class="team" data-l="Team">${{r[0]}}${{chip}}</td>`+
    `<td class="r" data-l="Seed">${{i+1}}</td>`+
    `<td class="r" data-l="W-L">${{r[1]}}</td>`+
    `<td class="r" data-l="Tiebreaker">${{r[2]||"—"}}</td>`+
    `<td class="r" data-l="Points">${{r[3]}}</td></tr>`;
}}).join("");

document.getElementById("scen").innerHTML=Object.keys(SCEN).map(t=>{{
  const d=SCEN[t];
  const rows=d.rows.map(r=>{{
    const conds=r.conds.length
      ? `<ul class="conds">`+r.conds.map(c=>
          `<li><span class="who">${{c.team}}</span> ${{c.text}}</li>`).join("")+`</ul>`
      : "";
    return `<div class="scenrow"><p class="scenhead">`+
           `<span class="own">${{r.label}}</span> — ${{r.phrase}}</p>${{conds}}</div>`;
  }}).join("");
  return `<div class="row" data-team="${{t}}"><h3>You play ${{d.opp}}</h3>${{rows}}</div>`;
}}).join("");

document.getElementById("odds").innerHTML=Object.keys(ODDS).map(t=>{{
  const o=ODDS[t];
  const bars=o.dist.map(d=>
    `<li><span class="seedn">${{d[0]}}</span><span class="seedp">${{d[1]}}</span></li>`
  ).join("");
  return `<div class="card" data-team="${{t}}"><h3>${{t}}</h3>`+
    `<p class="big">${{o.po}}<span> to make the playoffs</span></p>`+
    `<ul class="seeds">${{bars}}</ul>`+
    `<p class="lead">1 seed ${{o.s1}} · 2 seed ${{o.s2}} · 3 seed ${{o.s3}}</p></div>`;
}}).join("");

document.getElementById("cut").innerHTML=
  `<div class="card"><h3>The playoff cutoff</h3>`+
  `<p class="big">${{CUTINFO.median}}<span> wins, typically</span></p>`+
  `<p>Halfway between sixth and seventh place. Mean ${{CUTINFO.mean}}, `+
  `most common ${{CUTINFO.mode}}.</p>`+
  `<ul class="seeds">`+CUTINFO.dist.map(d=>
    `<li><span class="seedn">${{d[0]}}</span><span class="seedp">${{d[1]}}</span></li>`
  ).join("")+`</ul></div>`;

(function(){{
  const P=[];
  const row=(label,items,note)=>P.push(
    `<div class="card"><h3>${{label}}</h3><ol class="rank">`+
    items.map(x=>`<li data-team="${{x[0]}}"><span>${{x[0]}}</span>`+
      `<b>${{x[1]}}</b></li>`).join("")+`</ol>`+
    (note?`<p class="lead">${{note}}</p>`:"")+`</div>`);

  row("Most points — $100", PZ.pts.map(r=>[r[0], r[1].toFixed(2)]),
      "Whole-season total.");
  row("Best worst player — $50", PZ.bwp.map(r=>
      [r[0], `${{r[1].toFixed(2)}} · ${{r[2]}} (wk${{r[4]}})`]),
      "Your best single week's lowest-scoring starter. A week with an unfilled "+
      "roster spot doesn't count.");
  row("Best worst week — $50", PZ.bworst.map(r=>
      [r[0], `${{r[1].toFixed(2)}} (wk${{r[2]}})`]),
      "Your lowest-scoring week. Highest floor wins.");
  row("Best week — $50", PZ.bbest.map(r=>
      [r[0], `${{r[1].toFixed(2)}} (wk${{r[2]}})`]),
      "Single highest score of the season.");
  row("Most best weeks — $50", PZ.mbest.map(r=>
      [r[0], r[1]+(r[2].length?` (wk${{r[2].join(", wk")}})`:"")]),
      "One point for topping the league in a week.");

  const wk=PZ.weekly.map(e=>e.pending
    ? `<li><span>Week ${{e.week}}</span><b>still to play</b></li>`
    : `<li><span>Week ${{e.week}}</span><b>${{e.teams.join(" + ")}} · ${{e.total.toFixed(2)}}</b></li>`
  ).join("");
  P.push(`<div class="card"><h3>Weekly prizes — $50 each</h3><ol class="rank">${{wk}}</ol>`+
    `<p class="lead">Weeks 12 to 14. Both teams in the week's highest-scoring `+
    `matchup are paid.</p></div>`);

  document.getElementById("prizes").innerHTML=P.join("");
}})();

(function(){{
  const sel=document.getElementById("teamsel");
  if(!sel) return;
  const names=S.map(r=>r[0]);
  for(const n of names.slice().sort((a,b)=>a.localeCompare(b))){{
    const o=document.createElement("option"); o.value=n; o.textContent=n;
    sel.appendChild(o);
  }}
  const sectionOf=id=>{{const e=document.getElementById(id);
    return e?e.closest("section"):null;}};
  const SEC={{scen:sectionOf("scen"), odds:sectionOf("odds")}};
  function apply(team){{
    document.querySelectorAll("#stand tr").forEach(tr=>
      tr.classList.toggle("sel", !!team && tr.dataset.team===team));
    document.querySelectorAll("#prizes ol.rank li").forEach(li=>
      li.classList.toggle("sel", !!team && li.dataset.team===team));
    ["#scen .row","#odds .card"].forEach(q=>
      document.querySelectorAll(q).forEach(el=>
        el.classList.toggle("is-hidden", !!team && el.dataset.team!==team)));
    for(const k of ["scen","odds"])
      if(SEC[k]) SEC[k].classList.toggle("is-hidden", !team);
  }}
  let init="";
  try{{ init=new URLSearchParams(location.search).get("team")
            || localStorage.getItem("ffteam") || ""; }}catch(e){{}}
  if(names.indexOf(init)<0) init="";
  if(init) sel.value=init;
  apply(init);
  function choose(t){{
    sel.value=t;
    try{{ localStorage.setItem("ffteam",t); }}catch(e){{}}
    try{{ const u=new URL(location.href); u.searchParams.set("team",t);
      history.replaceState(null,"",u); }}catch(e){{}}
    apply(t);
  }}
  sel.addEventListener("change",()=>choose(sel.value));
  document.querySelectorAll("#stand tr").forEach(tr=>{{
    tr.addEventListener("click",()=>{{ if(tr.dataset.team) choose(tr.dataset.team); }});
  }});
}})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()
