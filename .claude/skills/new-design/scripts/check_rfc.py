#!/usr/bin/env python3
"""Check an RFC against the shape the practice site's Design tab parses, and rfc-spec.md.

    check_rfc.py design_docs/<slug>/rfc.md                 the exported RFC
    check_rfc.py design_docs/<slug>/rfc-draft.md              the part above the loop-state marker
    check_rfc.py <file> --requirements <requirements.md>   default: requirements.md beside the file

Errors are what the Design tab (practice/src/lib/rfc.ts in LambdaNotFound/lambdanotfound.github.io)
would drop, misread or show empty: a missing section it reads, a requirement row whose ID it skips,
a decision with no **Chosen:** line, no forcing-question sentence, no architecture drawing. The
block and section parsing below is a port of that file, so a finding here is what the page does.
Warnings are rfc-spec.md's other mechanical rules: section order, the word budgets, the caps on
decisions, failure modes and tasks, rows carried over verbatim from the brief, and dashes.

Exit 0 with no errors, 1 with errors, 2 when the file is missing. Standard library only.
"""
import argparse
import re
import sys
from pathlib import Path

MARKER = "<!-- loop state below: not part of the RFC -->"
LOOP_SECTIONS = ("Evidence", "Revision log", "Objection responses")
ID = re.compile(r"^(?:N?FR|EC)\d+$")
LIST_ITEM = re.compile(r"^([-*]|\d+[.)])\s+(.*)$")
PROS_CONS = re.compile(r"^\*\*Pros?:\*\*\s*(.*?)\s*\*\*Cons?:\*\*\s*(.*)$", re.S)
ALTERNATIVE = re.compile(r"^\*\*(.+?)\*\*\s*Pro:\s*(.*?)\s+Con:\s*(.*)$", re.S)
CHOSEN = re.compile(r"^\*\*Chosen:\*\*\s*(.*)$", re.S)
FORCING = re.compile(r"(?:^|\.\s+)The forcing question is (.+?)\.?$")
BOLD_LEAD = re.compile(r"^\*\*(.+?)\*\*\s*(.*)$", re.S)
SEQUENCE = re.compile(r"^\s*(%%.*\n\s*)*sequenceDiagram\b")
IMAGE = re.compile(r"^!\[[^\]]*\]\([^)]+\)$")
HEADING = re.compile(r"^(#{1,3})\s+(.*?)\s*#*\s*$")

# rfc-spec.md's sections, in order. Out of Scope and Use cases may also sit inside Requirements.
ORDER = ["background", "terminologies", "problem statement", "requirements", "out of scope",
         "use cases", "estimates", "proposed solution", "alternatives considered",
         "failure modes and observability", "open questions", "work breakdown", "appendix",
         "references"]
NUMBERS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten".split())}
TASKS_HEAD = ["#", "Task", "Description", "Depends on"]
BUDGET, OLD_BUDGET, APPENDIX_CAP = 1500, 4000, 300
MAX_DECISIONS, MAX_MODES, MAX_TASKS = 3, 5, 6


# --- document structure, as rfc.ts's splitDocument ---

class Part:
    def __init__(self, title, line):
        self.title, self.line, self.lines, self.subs = title, line, [], []


def split_document(text, errors):
    """Return (title, title line, head lines, chapters). Records the structure errors it sees."""
    title, title_line, head, chapters = "", 0, [], []
    fence, fence_line = False, 0
    for number, line in enumerate(text.split("\n"), 1):
        if re.match(r"^\s*```", line):
            fence, fence_line = not fence, number
        m = None if fence else HEADING.match(line)
        if m and m.group(1) == "#" and not title:
            title, title_line = m.group(2), number
        elif m and m.group(1) == "##":
            chapters.append(Part(m.group(2), number))
        elif m and m.group(1) == "###" and chapters:
            chapters[-1].subs.append(Part(m.group(2), number))
        else:
            if m and m.group(1) == "#":
                errors.append(f"line {number}: a second '# ' heading. The site reads '## ' chapters "
                              "and '### ' subsections only, so this heading and its text merge into "
                              "the section above")
            if chapters:
                (chapters[-1].subs[-1] if chapters[-1].subs else chapters[-1]).lines.append(line)
            else:
                head.append(line)
    if fence:
        errors.append(f"line {fence_line}: a code fence is never closed, so the site reads the rest "
                      "of the file as code")
    return title, title_line, head, chapters


def same(title, pattern):
    return re.search(pattern, title.strip(), re.I) is not None


def find_chapter(chapters, pattern):
    return next((c for c in chapters if same(c.title, pattern)), None)


def find_part(chapters, pattern):
    """A chapter or a subsection by title, at either level, as rfc.ts's findPart."""
    for c in chapters:
        if same(c.title, pattern):
            return c
        for s in c.subs:
            if same(s.title, pattern):
                return s
    return None


def whole_chapter(c):
    out = list(c.lines)
    for s in c.subs:
        out += [f"**{s.title}.**", ""] + s.lines
    return out


# --- blocks, as rfc.ts's parseBlocks ---

def split_row(line):
    cells = line.strip().replace("\\|", "\0")
    cells = re.sub(r"\|$", "", re.sub(r"^\|", "", cells)).split("|")
    return [c.replace("\0", "|").strip() for c in cells]


def parse_blocks(lines):
    out, i, n = [], 0, len(lines)

    def blank(s):
        return s is None or s.strip() == ""

    while i < n:
        line = lines[i]
        if blank(line) or re.match(r"^\s*<!--.*-->\s*$", line):
            i += 1
            continue
        fence = re.match(r"^\s*```\s*([\w-]*)", line, re.A)
        if fence:
            body = []
            i += 1
            while i < n and not re.match(r"^\s*```\s*$", lines[i]):
                body.append(lines[i])
                i += 1
            i += 1
            text = "\n".join(body)
            out.append({"kind": "mermaid", "text": text} if fence.group(1) == "mermaid"
                       else {"kind": "code", "lang": fence.group(1), "text": text})
            continue
        if line.strip().startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                row = split_row(lines[i])
                i += 1
                if not all(re.match(r"^:?-{2,}:?$", c) for c in row):
                    rows.append(row)
            out.append({"kind": "table", "head": rows[0] if rows else [], "rows": rows[1:]})
            continue
        item = LIST_ITEM.match(line)
        if item:
            items = []
            while i < n:
                cur = lines[i]
                top = LIST_ITEM.match(cur)
                after = lines[i + 1] if i + 1 < n else ""
                if top and not re.match(r"^\s", cur):
                    items.append(top.group(2).strip())
                elif not blank(cur) and re.match(r"^\s+\S", cur) and items:
                    items[-1] += " " + LIST_ITEM.sub(r"\2", cur.strip(), count=1)
                elif blank(cur) and LIST_ITEM.match(after) and not re.match(r"^\s", after):
                    pass
                else:
                    break
                i += 1
            out.append({"kind": "list", "ordered": bool(re.search(r"\d", item.group(1))), "items": items})
            continue
        para = []
        while (i < n and not blank(lines[i]) and not re.match(r"^\s*```", lines[i])
               and not lines[i].strip().startswith("|") and not (para and LIST_ITEM.match(lines[i]))):
            para.append(re.sub(r"^#{4,6}\s+(.*)$", r"**\1**", lines[i].strip()))
            i += 1
        text = " ".join(para)
        pc = PROS_CONS.match(text)
        out.append({"kind": "pc", "pro": pc.group(1), "con": pc.group(2)} if pc else {"kind": "p", "text": text})
    return out


def is_sequence(block):
    return block["kind"] == "mermaid" and SEQUENCE.match(block["text"]) is not None


def first_table(part):
    return next((b for b in parse_blocks(part.lines) if b["kind"] == "table"), None) if part else None


def requirement_rows(chapters, pattern):
    table = first_table(find_part(chapters, pattern))
    return [(r[0], r[1] if len(r) > 1 else "") for r in table["rows"] if ID.match(r[0] if r else "")] if table else []


def amended_rows(chapters):
    """{ID: text} from the tables in the brief's `## Amendment` chapters, the latest winning."""
    lines = [whole_chapter(c) for c in chapters if same(c.title, r"^amendment\b")]
    return {r[0]: r[1] for part in lines for b in parse_blocks(part) if b["kind"] == "table"
            for r in b["rows"] if len(r) > 1 and ID.match(r[0])}


# --- word counts, as rfc-spec.md's two awk commands ---

def body_words(lines):
    n, mermaid, table_part = 0, False, False
    for line in lines[1:]:
        if line == MARKER or re.match(r"^#+ (Appendix|References)", line):
            break
        if line.startswith("```mermaid"):
            mermaid = True
        if mermaid:
            if re.match(r"^```[ \t]*$", line):
                mermaid = False
            continue
        if line.startswith("#"):
            table_part = re.match(r"^#+ ((Functional|Non-functional) Requirements|Edge Cases)", line) is not None
        if table_part and line.startswith("|"):
            continue
        if re.match(r"^\|[-: |]+\|$", line):
            continue
        n += len(line.replace("|", " ").split())
    return n


def appendix_words(lines):
    n, inside = 0, False
    for line in lines:
        if line == MARKER:
            break
        if re.match(r"^#+ References", line):
            inside = False
        if inside:
            n += len(line.split())
        if re.match(r"^#+ Appendix", line):
            inside = True
    return n


# --- the checks ---

def check(path, requirements=None):
    errors, warnings = [], []
    text = Path(path).read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if MARKER in lines:
        if Path(path).name == "rfc.md":
            errors.append(f"line {lines.index(MARKER) + 1}: the loop-state marker is in rfc.md. "
                          "The export stops above it, so the loop sections would show as chapters")
        lines = lines[:lines.index(MARKER)]
        text = "\n".join(lines)

    title, title_line, head, chapters = split_document(text, errors)
    if title_line != 1 or not re.match(r"^RFC:\s*\S", title):
        errors.append("line 1: the first line must be '# RFC: <Title>'")
    if not re.search(r"\*\*Status:\*\*\s*[^·\n|]+", "\n".join(head)):
        errors.append("the header block has no '**Status:**', which the site shows beside the title")
    for c in chapters:
        if c.title in LOOP_SECTIONS:
            errors.append(f"line {c.line}: '## {c.title}' is a loop section. It belongs below the "
                          "loop-state marker in rfc-draft.md, never in the RFC")

    # Section order, and the required sections the site does not read.
    known = [(ORDER.index(c.title.strip().lower()), c) for c in chapters if c.title.strip().lower() in ORDER]
    for (a, ca), (b, cb) in zip(known, known[1:]):
        if b < a:
            warnings.append(f"line {cb.line}: '{cb.title}' comes after '{ca.title}'; rfc-spec.md puts it before")
    for c in chapters:
        if c.title.strip().lower() not in ORDER and c.title not in LOOP_SECTIONS:
            warnings.append(f"line {c.line}: '## {c.title}' is not a section rfc-spec.md names, "
                            "so the site does not show it")
    for name in ("Background", "Work Breakdown", "References"):
        if not find_chapter(chapters, rf"^{name}$"):
            warnings.append(f"no '## {name}' section, which rfc-spec.md requires")

    # Problem Statement: the forcing question.
    problem = find_chapter(chapters, r"^problem statement$")
    if not problem:
        errors.append("no '## Problem Statement' section: the site takes the forcing question and "
                      "the design's one-line summary from it")
    else:
        paras = [b["text"] for b in parse_blocks(whole_chapter(problem)) if b["kind"] == "p"]
        found = [m for m in (FORCING.search(p) for p in paras) if m]
        if not found:
            hint = (" The phrase is there, but it must start a paragraph or follow a sentence that "
                    "ends in a period." if any("The forcing question is" in p for p in paras) else "")
            errors.append(f"line {problem.line}: the Problem Statement has no 'The forcing question "
                          f"is ...' sentence, which the site shows as the design's question.{hint}")
        elif re.search(r"[.!?]\s+\S", found[0].group(1)):
            warnings.append(f"line {problem.line}: text follows the forcing-question sentence in its "
                            "paragraph, and the site shows all of it as the question. End the "
                            "paragraph with that sentence")

    # Requirements: the three tables, every row with an ID the site reads.
    tables = [("Functional Requirements", r"^functional requirements$", ["ID", "Requirement"], "FR"),
              ("Non-functional Requirements", r"^non-functional requirements$", ["ID", "Requirement"], "NFR"),
              ("Edge Cases", r"^edge cases$", ["ID", "Edge case"], "EC")]
    brief = Path(requirements) if requirements else Path(path).with_name("requirements.md")
    brief_text = brief.read_text(encoding="utf-8") if brief.exists() else None
    brief_chapters = split_document(brief_text, [])[3] if brief_text else []
    amendments = amended_rows(brief_chapters)
    brief_has_ec = brief_text is not None and find_part(brief_chapters, r"^edge cases$") is not None
    for name, pattern, want_head, prefix in tables:
        part = find_part(chapters, pattern)
        if not part:
            if prefix != "EC" or brief_has_ec:
                errors.append(f"no '### {name}' section with its `| {' | '.join(want_head)} |` table"
                              + (": the brief has one, and the RFC carries it verbatim" if prefix == "EC" else ""))
            continue
        table = first_table(part)
        if not table:
            errors.append(f"line {part.line}: '{name}' has no table, so the site shows no rows")
            continue
        if table["head"] != want_head:
            errors.append(f"line {part.line}: '{name}' table header is `| {' | '.join(table['head'])} |`, "
                          f"not `| {' | '.join(want_head)} |`")
        for row in table["rows"]:
            if not ID.match(row[0] if row else ""):
                errors.append(f"line {part.line}: '{name}' has a row whose first cell, "
                              f"'{row[0] if row else ''}', is not an ID like {prefix}1. The site skips it")
            elif not row[0].startswith(prefix) or (prefix == "FR" and row[0].startswith("NFR")):
                warnings.append(f"line {part.line}: '{name}' holds {row[0]}")
        if brief_text is not None:
            ours = [(i, t) for i, t in requirement_rows(chapters, pattern)]
            signed = requirement_rows(brief_chapters, pattern)
            theirs = [(i, amendments.get(i, t)) for i, t in signed]
            theirs += [(i, t) for i, t in amendments.items()
                       if re.match(rf"{prefix}\d", i) and i not in dict(signed)]
            if [i for i, _ in ours] != [i for i, _ in theirs]:
                warnings.append(f"line {part.line}: '{name}' rows are {', '.join(i for i, _ in ours) or 'none'}; "
                                f"the brief's are {', '.join(i for i, _ in theirs) or 'none'}. "
                                "The RFC adds no row and drops none")
            else:
                for (i, ours_text), (_, brief_row) in zip(ours, theirs):
                    if ours_text != brief_row:
                        in_prose = re.search(rf"^\*\*{i}\.\*\*", brief_text, re.M)
                        warnings.append(f"line {part.line}: {i} differs from "
                                        + ("the amended row; the RFC carries the latest one verbatim"
                                           if i in amendments else
                                           "the brief's row, which an amendment changes" if in_prose else
                                           "the brief's row; the RFC carries it verbatim"))
    if not find_part(chapters, r"^out of scope$"):
        errors.append("no 'Out of Scope' section, which the site shows with the requirements")
    if not find_chapter(chapters, r"^estimates$"):
        errors.append("no '## Estimates' section, which the site shows as its own step")

    # Proposed Solution: the Overview and its architecture drawing, then API and data model.
    solution = find_chapter(chapters, r"^proposed solution$")
    if not solution:
        errors.append("no '## Proposed Solution' section: the site's architecture, API, data model "
                      "and flow steps all come from it")
    else:
        overview = next((s for s in solution.subs if same(s.title, r"^overview$")), None)
        if overview is None and any(l.strip() for l in solution.lines):
            overview = solution
        if overview is None:
            errors.append(f"line {solution.line}: Proposed Solution has no Overview, as a '### Overview' "
                          "subsection or as its opening paragraphs")
        else:
            blocks = parse_blocks(overview.lines)
            drawings = [i for i, b in enumerate(blocks)
                        if (b["kind"] == "mermaid" and not is_sequence(b))
                        or (b["kind"] == "p" and (IMAGE.match(b["text"].strip()) or b["text"].startswith("*Diagram:")))]
            if not drawings:
                errors.append(f"line {overview.line}: the Overview has no architecture drawing: a Mermaid "
                              "block other than a sequence, an embedded image, or the '*Diagram:' line")
            if len(drawings) > 1:
                warnings.append(f"line {overview.line}: the Overview has {len(drawings)} drawings, and the "
                                "site moves every one into its Architecture step")
            for i in drawings:
                if blocks[i]["kind"] == "p" and blocks[i]["text"].startswith("*Diagram:"):
                    warnings.append(f"line {overview.line}: the architecture is still the '*Diagram:' brief; "
                                    "/new-design's Close draws and embeds it")
                    continue
                before = blocks[i - 1] if i else None
                if not (before and before["kind"] == "p" and before["text"].strip().endswith(":")):
                    warnings.append(f"line {overview.line}: the architecture drawing has no lead-in "
                                    "paragraph ending in a colon just before it")
                if not (i + 1 < len(blocks) and blocks[i + 1]["kind"] == "list"):
                    warnings.append(f"line {overview.line}: the architecture drawing has no legend list "
                                    "just after it")
        for label, pattern in (("API", r"^api\b"), ("Data model and storage", r"^data model")):
            if not any(same(s.title, pattern) for s in solution.subs):
                errors.append(f"line {solution.line}: Proposed Solution has no '### {label}' subsection, "
                              "which the site shows as its own step")

    # Alternatives Considered: each group's **Chosen:** line and its Pro/Con bullets.
    alternatives = find_chapter(chapters, r"^alternatives considered$")
    if not alternatives:
        errors.append("no '## Alternatives Considered' section, which the site shows as the decisions")
    else:
        groups = alternatives.subs or [alternatives]
        if len(groups) > MAX_DECISIONS:
            warnings.append(f"line {alternatives.line}: {len(groups)} groups of alternatives; "
                            f"rfc-spec.md allows at most {MAX_DECISIONS}")
        for g in groups:
            name = g.title if g is not alternatives else "Alternatives Considered"
            blocks = parse_blocks(g.lines)
            if not any(b["kind"] == "p" and CHOSEN.match(b["text"]) for b in blocks):
                errors.append(f"line {g.line}: '{name}' has no paragraph starting '**Chosen:**', "
                              "which the site shows above the rejected options")
            items = [t for b in blocks if b["kind"] == "list" for t in b["items"]]
            parsed = [t for t in items if ALTERNATIVE.match(t)]
            if not parsed:
                errors.append(f"line {g.line}: '{name}' has no bullet of the form "
                              "'**<Name>.** Pro: <...>. Con: <...>.', so the site shows no options")
            for t in items:
                if t.startswith("**") and not ALTERNATIVE.match(t):
                    errors.append(f"line {g.line}: in '{name}', the bullet '{t[:50]}...' is not "
                                  "'**<Name>.** Pro: <...>. Con: <...>.' (`Pro:` comes right after the "
                                  "bold name), so the site shows it as a note, not an option")

    # Failure Modes: the first list whose every item opens in bold.
    failure = find_chapter(chapters, r"^failure modes")
    if not failure:
        errors.append("no '## Failure Modes and Observability' section, which the site shows as its own step")
    else:
        blocks = parse_blocks(whole_chapter(failure))
        modes = next((b["items"] for b in blocks
                      if b["kind"] == "list" and b["items"] and all(BOLD_LEAD.match(t) for t in b["items"])), None)
        if not modes:
            errors.append(f"line {failure.line}: no list of failure modes with each mode in bold, "
                          "so the site shows none")
        else:
            if len(modes) > MAX_MODES:
                warnings.append(f"line {failure.line}: {len(modes)} failure modes; rfc-spec.md allows "
                                f"at most {MAX_MODES}")
            lead = next((b["text"] for b in blocks if b["kind"] == "p"), "")
            said = re.match(r"^(\w+) failure modes?\b", lead, re.I)
            count = said and (NUMBERS.get(said.group(1).lower()) if not said.group(1).isdigit()
                              else int(said.group(1)))
            if count is not None and count is not False and count != len(modes):
                warnings.append(f"line {failure.line}: the lead sentence counts {said.group(1).lower()} "
                                f"failure modes and the list has {len(modes)}")

    # Work Breakdown.
    work = find_chapter(chapters, r"^work breakdown$")
    if work:
        table = first_table(work)
        if not table or table["head"] != TASKS_HEAD:
            warnings.append(f"line {work.line}: Work Breakdown has no `| {' | '.join(TASKS_HEAD)} |` table")
        elif len(table["rows"]) > MAX_TASKS:
            warnings.append(f"line {work.line}: {len(table['rows'])} tasks; rfc-spec.md allows at most {MAX_TASKS}")

    # Word budgets.
    budget, why = BUDGET, "the default"
    if brief_text is not None:
        set_lines = re.findall(r"^Word budget:\s*([\d,]+)", brief_text, re.M)
        if set_lines:
            budget, why = int(set_lines[-1].replace(",", "")), "the brief's 'Word budget:'"
        elif not brief_has_ec:
            budget, why = OLD_BUDGET, "a brief with no Edge Cases"
    words = body_words(lines)
    if words > budget:
        warnings.append(f"the body is {words} words, over the {budget:,} that {why} allows")
    appendix = appendix_words(lines)
    if appendix > APPENDIX_CAP:
        warnings.append(f"the Appendix is {appendix} words, over its cap of {APPENDIX_CAP}")

    # Prose: zero em or en dashes, outside code.
    fence, dashes = False, []
    for number, line in enumerate(lines, 1):
        if re.match(r"^\s*```", line):
            fence = not fence
        elif not fence and re.search("[\u2013\u2014]", line):
            dashes.append(str(number))
    if dashes:
        warnings.append(f"lines {', '.join(dashes[:5])}{' ...' if len(dashes) > 5 else ''}: "
                        "em or en dashes; rfc-spec.md allows none")
    return errors, warnings, {"words": words, "budget": budget, "appendix": appendix}


def main():
    ap = argparse.ArgumentParser(description="Check an RFC against the practice site's parser and rfc-spec.md.")
    ap.add_argument("rfc", help="rfc.md, or rfc-draft.md (checked down to its loop-state marker)")
    ap.add_argument("--requirements", help="the brief; default: requirements.md beside the RFC")
    a = ap.parse_args()
    if not Path(a.rfc).exists():
        print(f"check_rfc: no such file: {a.rfc}")
        return 2
    errors, warnings, counts = check(a.rfc, a.requirements)
    for e in errors:
        print(f"  error  {e}")
    for w in warnings:
        print(f"  warn   {w}")
    print(f"{counts['words']} of {counts['budget']:,} words; "
          f"{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
