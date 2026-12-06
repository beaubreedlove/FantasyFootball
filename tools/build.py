#!/usr/bin/env python3
"""Assemble the ruling page.

Two things are enforced here rather than trusted to proofreading:

1. Rules are never paraphrased. The body writes {{Q154}} / {{BQ165}} and the
   text is lifted verbatim from rules.md at build time, so a quotation cannot
   drift from the rulebook and a citation cannot point at the wrong line.
2. Every rule raised by either advocate or any of the three judges must appear
   in the finished page. The required set is recomputed from those five source
   documents on every build, so adding an argument that leans on a new line
   fails the build until the page mentions it.
"""
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
RULES = Path.home() / "Projects/FantasyFootball/rules.md"

BRIEFS = {"a1": "arg_remedy.md", "a2": "arg_closed.md"}
JUDGES = ("judge_a.md", "judge_b.md", "judge_c.md")

# Lines that are headings or anchors, not propositions. A cited range sweeps
# these up; there is nothing to quote and nothing for the league to weigh.
STRUCTURAL = {47, 51, 139, 153, 156, 162, 169, 184, 190, 199, 210,
              228, 236, 241, 249, 254}


def load_rules() -> dict[int, str]:
    """-> {line number: the rule's text, markdown stripped}."""
    out = {}
    for i, raw in enumerate(RULES.read_text().splitlines(), start=1):
        t = raw.strip()
        t = re.sub(r"^\d+[.)]\s*", "", t)
        t = re.sub(r"<a id=\"[^\"]*\">(.*?)</a>", r"\1", t)
        t = re.sub(r"\[([^\]]+)\]\(#[^)]*\)", r"\1", t)
        t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
        out[i] = t.strip()
    return out


def cited_lines(text: str) -> set[int]:
    """Line numbers a document leans on, including ranges."""
    found = set()
    for m in re.finditer(r"lines?\s+(\d+)(?:\s*[-–—]\s*(\d+))?", text, re.I):
        a = int(m.group(1))
        b = int(m.group(2) or a)
        if b < a or b - a > 30:
            b = a
        found.update(range(a, b + 1))
    return found


def inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return s


def md_to_html(md: str) -> str:
    out, buf, mode = [], [], None

    def flush():
        nonlocal buf, mode
        if not buf:
            return
        if mode == "ul":
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in buf) + "</ul>")
        elif mode == "quote":
            out.append(f"<blockquote>{inline(' '.join(buf))}</blockquote>")
        else:
            out.append(f"<p>{inline(' '.join(buf))}</p>")
        buf, mode = [], None

    for raw in md.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush()
            continue
        if m := re.match(r"^(#{1,6})\s+(.*)", line):
            flush()
            out.append(f"<h3>{inline(m.group(2))}</h3>")
        elif m := re.match(r"^[-*+]\s+(.*)", line):
            if mode != "ul":
                flush()
                mode = "ul"
            buf.append(m.group(1))
        elif m := re.match(r"^\d+[.)]\s+(.*)", line):
            if mode != "ul":
                flush()
                mode = "ul"
            buf.append(m.group(1))
        elif m := re.match(r"^>\s?(.*)", line):
            if mode != "quote":
                flush()
                mode = "quote"
            buf.append(m.group(1))
        elif re.match(r"^([-=_])\1{2,}$", line.strip()):
            flush()
        else:
            if mode in ("ul", "quote") and buf:
                buf[-1] += " " + line.strip()
            else:
                mode = "p"
                buf.append(line.strip())
    flush()
    return "".join(out)


def rulebook_permalink() -> str | None:
    """A URL template pinned to a commit, so a cite can never drift.

    Pinned rather than branch-tipped: rules.md is a living document, and a link
    to master would silently start pointing at a different line the next time
    anybody renumbers it. Returns None if rules.md has uncommitted edits, in
    which case no line number is trustworthy and the markers go unlinked.
    """
    import subprocess

    def git(*a):
        return subprocess.run(("git", "-C", str(RULES.parent)) + a,
                              capture_output=True, text=True).stdout.strip()

    if git("status", "--porcelain", "--", "rules.md"):
        return None
    sha = git("log", "-1", "--format=%H", "--", "rules.md")
    if not re.fullmatch(r"[0-9a-f]{40}", sha or ""):
        return None
    return ("https://github.com/beaubreedlove/FantasyFootball/blob/"
            f"{sha}/rules.md#L{{n}}")


def expand_quotes(body: str, rules: dict[int, str]) -> tuple[str, set[int]]:
    """{{Q<n>}} -> inline quotation, {{BQ<n>}} -> block quotation."""
    used: set[int] = set()
    perma = rulebook_permalink()

    def block(m):
        n = int(m.group(1))
        used.add(n)
        cite = f"line {n}"
        if perma:
            cite = (f'<a class="src" href="{perma.format(n=n)}" '
                    f'target="_blank" rel="noopener">line {n}</a>')
        return (f'<blockquote>&ldquo;{html.escape(rules[n])}&rdquo;'
                f'<cite>{cite}</cite></blockquote>')

    def spot(m):
        n = int(m.group(1))
        used.add(n)
        q = f'<q class="rq">{html.escape(rules[n])}</q>'
        if not perma:
            return q + f'<span class="ln" title="rulebook line {n}">{n}</span>'
        return (q + f'<a class="ln" href="{perma.format(n=n)}" target="_blank"'
                f' rel="noopener" title="rulebook line {n}">{n}</a>')

    missing = [int(n) for n in re.findall(r"\{\{B?Q(\d+)\}\}", body)
               if int(n) not in rules]
    if missing:
        raise SystemExit(f"FAIL: cited lines absent from rules.md: {missing}")

    body = re.sub(r"\{\{BQ(\d+)\}\}", block, body)
    body = re.sub(r"\{\{Q(\d+)\}\}", spot, body)
    return body, used


def check_balance(doc: str) -> list[str]:
    void = {"br", "hr", "img", "input", "meta", "link", "source", "col", "area"}
    stack, errs = [], []
    for m in re.finditer(r"<(/?)([a-zA-Z][\w-]*)([^>]*?)(/?)>", doc):
        close, tag, _a, self_close = m.groups()
        tag = tag.lower()
        if tag in void or self_close:
            continue
        if not close:
            stack.append(tag)
        elif not stack:
            errs.append(f"</{tag}> with nothing open")
        elif stack[-1] != tag:
            errs.append(f"</{tag}> closes <{stack[-1]}>")
            if tag in stack:
                while stack and stack.pop() != tag:
                    pass
        else:
            stack.pop()
    if stack:
        errs.append("never closed: " + ", ".join(stack))
    return errs


def main() -> int:
    rules = load_rules()
    head = (HERE / "ruling_head.html").read_text()
    body = (HERE / "ruling_body.html").read_text()

    # what the league is owed a mention of
    required: set[int] = set()
    for fn in list(BRIEFS.values()) + list(JUDGES):
        p = HERE / fn
        if not p.exists():
            print(f"FAIL: missing source {fn}", file=sys.stderr)
            return 1
        required |= cited_lines(p.read_text(errors="replace"))
    required = {n for n in required if n in rules and rules[n]
                and n not in STRUCTURAL}

    body, quoted = expand_quotes(body, rules)
    if left := re.findall(r"\{\{[^}]*\}\}", body):
        print(f"FAIL: unresolved placeholders {left[:5]}", file=sys.stderr)
        return 1

    for anchor, fn in BRIEFS.items():
        frag = md_to_html((HERE / fn).read_text())
        target = f'<div class="body" id="{anchor}"></div>'
        if target not in body:
            print(f"FAIL: no injection point for {anchor}", file=sys.stderr)
            return 1
        body = body.replace(target, f'<div class="body" id="{anchor}">{frag}</div>')

    # GitHub Pages serves this raw -- no wrapper supplies a charset, and without
    # one the em-dashes arrive as mojibake.
    shell = ('<!DOCTYPE html>\n<html lang="en">\n<head>\n'
             '<meta charset="utf-8">\n'
             '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
             '<meta name="color-scheme" content="light dark">\n'
             '<meta name="description" content="Week 13 rules review: three '
             'independent AI judges on the Thursday kicker objection, with '
             'method and raw advocacy published.">\n')
    doc = shell + head + "\n</head>\n<body>\n" + body + "\n</body>\n</html>\n"

    gap = sorted(required - quoted)
    if gap:
        print(f"FAIL: raised but never mentioned in the page: {gap}", file=sys.stderr)
        for n in gap:
            print(f"   {n}: {rules[n][:88]}", file=sys.stderr)
        return 1

    for fn in BRIEFS.values():
        plain = html.unescape(re.sub(r"<[^>]+>", " ", doc))
        lost = [w for w in re.findall(r"[a-zA-Z']{6,}",
                                      (HERE / fn).read_text()) if w not in plain]
        if lost:
            print(f"FAIL: {fn} lost {len(lost)} words, e.g. {lost[:6]}",
                  file=sys.stderr)
            return 1

    if errs := check_balance(doc):
        print("FAIL: unbalanced HTML", file=sys.stderr)
        for e in errs:
            print("   " + e, file=sys.stderr)
        return 1

    (HERE / "ruling.html").write_text(doc)
    extra = sorted(quoted - required)
    print(f"  rules quoted verbatim : {len(quoted)}")
    print(f"  raised by a party     : {len(required)}  (all mentioned)")
    if extra:
        print(f"  added by the review   : {len(extra)} -> {extra}")
    print(f"  {doc.count('<details>')} collapsible sections, "
          f"{doc.count('<blockquote>')} block quotations")
    print(f"\n  -> ruling.html  ({len(doc):,} bytes)")
    (HERE / "quoted.json").write_text(json.dumps(sorted(quoted)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
