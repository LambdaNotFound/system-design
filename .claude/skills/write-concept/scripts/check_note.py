#!/usr/bin/env python3
"""Check concept notes against the mechanical rules of note-spec.md.

    check_note.py concepts/<slug>.md [concepts/<slug>.md ...]

Errors break the note's shape: a section missing or out of order, a source without its mark, a
citation with no entry, a claim under In real systems without a citation, a link to nothing, an index
line missing or doubled. Warnings need a judgment: the length, an entry the text never cites, a word
that may address the reader, the index order. What the note says is not checked: whether it is
right, whether a source supports it, whether a question can be answered from it.

My notes belongs to the user and is never read. Lines in a code or Mermaid block count as no text.
The index is README.md in the note's own folder.

Exit 0 with no errors, 1 with errors, 2 when a file is missing. Standard library only.
"""
import re
import sys
from pathlib import Path

SECTIONS = ["What it is", "Why it matters", "How it works", "Trade-offs and variants",
            "In real systems", "Check your understanding", "My notes", "Sources"]
# note-spec.md asks for about 800 to 1,200 words. A tenth either way passes as "about".
MIN_WORDS, MAX_WORDS, SLACK = 800, 1200, 0.1
MIN_SYSTEMS, MAX_SYSTEMS, QUESTIONS = 2, 4, 3
NO_DESIGN = "Used in: no design yet."
MARK = re.compile(r"(?:Read \d\d/\d\d/\d\d|From memory)\.")
CITATION = re.compile(r"(?<![\w\]])((?:\[\d+(?:,\s*\d+)*\])+)(?!\()")
LINK = re.compile(r"\]\(([^)\s]+)\)")
READER = re.compile(r"\b(?:[Ww]e|[Yy]ou|[Yy]ours?|[Ll]et's|[Oo]urs?|us)\b")
INDEX_LINE = re.compile(r"^- \[([^\]]+)\]\(([^)]+)\): \S")


def without_fences(text):
    """The lines of text, with every line of a fenced block blanked so line numbers stay true."""
    lines, fence = [], None
    for line in text.split("\n"):
        m = re.match(r"^\s*(`{3,}|~{3,})", line)
        if m and fence is None:
            fence = m.group(1)[:3]
            lines.append("")
        elif fence is not None:
            lines.append("")
            if m and m.group(1).startswith(fence):
                fence = None
        else:
            lines.append(line)
    return lines


def items(lines, start, pattern):
    """List items as [line number, text], a wrapped line joined to the item above it."""
    found = []
    for number, line in enumerate(lines, start):
        if re.match(pattern, line):
            found.append([number, line.strip()])
        elif found and line.strip():
            found[-1][1] += " " + line.strip()
    return found


def prose(line):
    """A line without what the voice rules don't reach: code, quotations, link texts and targets."""
    return re.sub(r'`[^`]*`|"[^"]*"|\[[^\]]*\]\([^)]*\)|[Rr]ead[ -](?:your|our)[ -]own[ -]writes?',
                  "", line)


def check_index(note, errors, warnings):
    readme = note.parent / "README.md"
    if not readme.exists():
        errors.append(f"no index: {readme.name} is missing from the note's folder")
        return
    lines = readme.read_text(encoding="utf-8").split("\n")
    if "## Index" not in lines:
        errors.append("README.md has no `## Index` section")
        return
    entries = [m.groups() for m in map(INDEX_LINE.match, lines[lines.index("## Index"):]) if m]
    own = [n for n, (_, target) in enumerate(entries) if target == note.name]
    if len(own) != 1:
        errors.append(f"README.md has {len(own)} index lines for {note.name}, not 1 "
                      f"(`- [<Concept>]({note.name}): <one clause>`)")
    if any(line.startswith("_None yet") for line in lines):
        errors.append("README.md still has its `_None yet` placeholder")
    if len(own) == 1:
        names = [name.lower() for name, _ in entries]
        n = own[0]
        if (n and names[n - 1] > names[n]) or (n + 1 < len(names) and names[n + 1] < names[n]):
            warnings.append("its index line is out of alphabetical order")


def check(path):
    """Return (errors, warnings, words) for one note."""
    note, errors, warnings = Path(path), [], []
    lines = without_fences(note.read_text(encoding="utf-8"))

    heads = [(n, line[3:].strip()) for n, line in enumerate(lines, 1) if line.startswith("## ")]
    names = [name for _, name in heads]
    if names != SECTIONS:
        missing = [s for s in SECTIONS if s not in names]
        extra = [s for s in names if s not in SECTIONS]
        errors.append("sections: " + "; ".join(
            ([f"missing {', '.join(missing)}"] if missing else [])
            + ([f"not in the spec: {', '.join(extra)}"] if extra else [])
            + ([] if missing or extra else ["out of order, or one is doubled"])))
    if not re.match(r"^# \S", lines[0]):
        errors.append("line 1 is not the `# <Concept>` title")
    for number, line in enumerate(lines[1:heads[0][0] - 1] if heads else [], 2):
        if line.strip() and not line.startswith("**Code:**"):
            errors.append(f"line {number}: only a `**Code:**` line may stand between the title and "
                          "the first section")

    section = {}
    for (number, name), end in zip(heads, [n - 1 for n, _ in heads[1:]] + [len(lines)]):
        section.setdefault(name, (number + 1, lines[number:end]))
    notes = section.get("My notes", (0, []))
    mine = range(notes[0], notes[0] + len(notes[1]))

    words = 0
    for number, line in enumerate(lines, 1):
        if number in mine:
            continue
        if re.search("[\u2013\u2014]", line):
            errors.append(f"line {number}: an em or en dash")
        for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            if re.match(r"(?:https?:|mailto:|#)", target):
                continue
            if target.startswith(("/", "~", "file:")):
                errors.append(f"line {number}: an absolute path in a link: {target}")
            elif not (note.parent / target.split("#")[0]).exists():
                errors.append(f"line {number}: a link to a file that doesn't exist: {target}")
        if "My notes" not in section or number < notes[0] - 1:
            words += len(line.split())
            if not line.startswith("#"):
                m = READER.search(prose(line))
                if m:
                    warnings.append(f"line {number}: \"{m.group()}\" may address the reader")

    if "Why it matters" in section:
        start, body = section["Why it matters"]
        used = [(n, l) for n, l in enumerate(body, start) if l.startswith("Used in:")]
        if len(used) != 1:
            errors.append(f"Why it matters has {len(used)} `Used in:` lines, not 1 on its own paragraph")
        elif used[0][1].strip() != NO_DESIGN and not re.search(r"\]\([^)\s]*/design(?:_docs|-doc)/", used[0][1]):
            errors.append(f"line {used[0][0]}: `Used in:` links no design; with none, it reads `{NO_DESIGN}`")

    if "In real systems" in section:
        start, body = section["In real systems"]
        systems = items(body, start, r"^[-*] ")
        if not MIN_SYSTEMS <= len(systems) <= MAX_SYSTEMS:
            errors.append(f"In real systems has {len(systems)} bullets, not {MIN_SYSTEMS} to {MAX_SYSTEMS}")
        for number, text in systems:
            if not CITATION.search(text):
                errors.append(f"line {number}: a real system with no citation")

    if "Check your understanding" in section:
        start, body = section["Check your understanding"]
        count = len(items(body, start, r"^\d+\. "))
        if count != QUESTIONS:
            errors.append(f"Check your understanding has {count} numbered questions, not {QUESTIONS}")

    if "Sources" in section:
        start, body = section["Sources"]
        sources = items(body, start, r"^\d+\. ")
        if not sources:
            errors.append("Sources has no numbered entry")
        for expected, (number, text) in enumerate(sources, 1):
            if int(text.split(".")[0]) != expected:
                errors.append(f"line {number}: source {text.split('.')[0]} should be {expected}")
            marks = MARK.findall(text)
            if len(marks) != 1 or not text.endswith(marks[0]):
                errors.append(f"line {number}: source {expected} doesn't end with exactly one mark, "
                              "`Read <MM/DD/YY>.` or `From memory.`")
        cited = set()
        for number, line in enumerate(lines[:start - 1], 1):
            if number in mine:
                continue
            for group in CITATION.findall(re.sub(r"`[^`]*`", "", line)):
                for n in map(int, re.findall(r"\d+", group)):
                    cited.add(n)
                    if n > len(sources) or n < 1:
                        errors.append(f"line {number}: [{n}] has no entry under Sources")
        unused = [n for n in range(1, len(sources) + 1) if n not in cited]
        if unused:
            warnings.append("never cited in the text: " + ", ".join(f"[{n}]" for n in unused))

    if words > MAX_WORDS * (1 + SLACK) or words < MIN_WORDS * (1 - SLACK):
        warnings.append(f"{words:,} words; the spec asks for about {MIN_WORDS} to {MAX_WORDS:,}")
    check_index(note, errors, warnings)
    return errors, warnings, words


def main(paths):
    if not paths or paths[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if paths else 2
    gone = [p for p in paths if not Path(p).is_file()]
    if gone:
        print("check_note: no such file: " + ", ".join(gone))
        return 2
    failed = False
    for path in paths:
        errors, warnings, words = check(path)
        failed = failed or bool(errors)
        for e in errors:
            print(f"  error  {e}")
        for w in warnings:
            print(f"  warn   {w}")
        print(f"{Path(path).name}: {words:,} words; {len(errors)} errors, {len(warnings)} warnings")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
