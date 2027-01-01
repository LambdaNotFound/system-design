#!/usr/bin/env python3
"""Unit tests for check_note.py: one note that passes clean, and one break per rule."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_note  # noqa: E402

FILLER = "The store keeps one value for each key and answers from memory in most cases. " * 50
GOOD = f"""# Thing cache

## What it is
A copy of slow data in a fast place [1].

## Why it matters
Without it, the database answers 20,000 reads a second and falls over.

Used in: [shop](../design_docs/shop/)

## How it works
{FILLER}

```mermaid
flowchart LR
    A[1] -->|"you read [9] here — always"| B
```

## Trade-offs and variants
A reader sees its own change under "read your own writes", the name for that rule [1, 2]. The
[other note](other.md) covers `cache[7]`.

## In real systems
- **Redis:** keeps it in memory, and writes a log
  on the side [2].
- **Memcached:** keeps it in memory and writes nothing [1][2].

## Check your understanding
1. The cache is emptied at peak. What does the database get?
2. The hit rate falls from 95% to 90%. What changes?
3. Choose between a copy and a cache for varied reports.

## My notes
<!-- yours -->

## Sources
1. [Cache docs](https://example.com/docs), Example, 2026. Read 12/31/26.
2. *Designing Data-Intensive Applications*, ch. 5, "Replication". From memory.
"""
INDEX = """# Concepts

## Patterns

| Pattern | Notes |
|---|---|
| Reads | [thing cache](thing-cache.md) |

## Index

- [Other](other.md): another thing
- [Thing cache](thing-cache.md): a copy of slow data in a fast place
- [Zebra](zebra.md): the last thing
"""


class CheckNote(unittest.TestCase):
    def run_on(self, text=GOOD, index=INDEX):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "design_docs" / "shop").mkdir(parents=True)
            (root / "concepts").mkdir()
            (root / "concepts" / "other.md").write_text("# Other\n", encoding="utf-8")
            if index is not None:
                (root / "concepts" / "README.md").write_text(index, encoding="utf-8")
            note = root / "concepts" / "thing-cache.md"
            note.write_text(text, encoding="utf-8")
            return check_note.check(note)

    def swap(self, old, new, count=1):
        self.assertEqual(GOOD.count(old), count, f"the test expects {old!r} in GOOD")
        return GOOD.replace(old, new)

    def expect_error(self, piece, text=GOOD, index=INDEX):
        errors, _, _ = self.run_on(text, index)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn(piece, errors[0])

    def expect_warning(self, piece, text=GOOD, index=INDEX):
        errors, warnings, _ = self.run_on(text, index)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn(piece, warnings[0])

    def test_a_good_note_is_clean(self):
        self.assertEqual(self.run_on()[:2], ([], []))

    def test_a_code_line_under_the_title_is_allowed(self):
        text = self.swap("# Thing cache\n", "# Thing cache\n\n**Code:** [crate](../design_docs/shop/)\n")
        self.assertEqual(self.run_on(text)[:2], ([], []))

    def test_other_text_under_the_title(self):
        self.expect_error("between the title", self.swap("# Thing cache\n", "# Thing cache\n\nAn aside.\n"))

    def test_sections(self):
        self.expect_error("missing Check your understanding",
                          self.swap("## Check your understanding\n", ""))
        self.expect_error("not in the spec: History",
                          self.swap("## In real systems\n", "## History\nOld.\n\n## In real systems\n"))

    def test_my_notes_is_never_read(self):
        text = self.swap("<!-- yours -->", "- we love this \u2014 see [x](nowhere.md) and [8]\n-   TODO")
        self.assertEqual(self.run_on(text)[:2], ([], []))

    def test_a_dash(self):
        self.expect_error("dash", self.swap("falls over.", "falls over \u2013 often."))

    def test_used_in(self):
        self.expect_error("0 `Used in:` lines", self.swap("Used in: [shop]", "See [shop]"))
        self.expect_error("links no design", self.swap("[shop](../design_docs/shop/)", "the shop"))
        text = self.swap("[shop](../design_docs/shop/)", "no design yet.")
        self.assertEqual(self.run_on(text)[:2], ([], []))

    def test_used_in_may_link_an_archived_design(self):
        text = self.swap("](../design_docs/shop/)", "](https://github.com/o/r/blob/abc/design-doc/shop/rfc.md)")
        self.assertEqual(self.run_on(text)[:2], ([], []))

    def test_links(self):
        self.expect_error("doesn't exist: gone.md", self.swap("](other.md)", "](gone.md)"))
        self.expect_error("absolute path", self.swap("](other.md)", "](/Users/x/other.md)"))

    def test_real_systems(self):
        self.expect_error("no citation", self.swap("  on the side [2].", "  on the side."))
        one = self.swap("- **Memcached:** keeps it in memory and writes nothing [1][2].\n", "")
        self.expect_error("1 bullets", one)

    def test_questions(self):
        self.expect_error("2 numbered questions",
                          self.swap("3. Choose between a copy and a cache for varied reports.\n", ""))

    def test_source_marks(self):
        self.expect_error("source 1 doesn't end", self.swap("Read 12/31/26.", "Accessed 12/31/26."))
        self.expect_error("source 1 doesn't end", self.swap("Read 12/31/26.", "Read 12/31/26. Good."))
        self.expect_error("source 2 doesn't end", self.swap("From memory.", "Read 12/31/26. From memory."))
        self.expect_error("source 3 should be 2", self.swap("2. *Designing", "3. *Designing"))

    def test_a_citation_without_an_entry(self):
        self.expect_error("[4] has no entry", self.swap("fast place [1].", "fast place [1][4]."))

    def test_an_entry_never_cited(self):
        text = GOOD.replace("From memory.\n", "From memory.\n3. *Another Book*, ch. 1, \"One\". From memory.\n")
        self.expect_warning("never cited in the text: [3]", text)

    def test_the_reader(self):
        self.expect_warning('"you" may address', self.swap("the database answers", "you watch it answer"))
        self.expect_warning('"We" may address', self.swap("A reader sees", "We see"))

    def test_length(self):
        self.expect_warning("words; the spec", self.swap(FILLER, FILLER * 2))
        self.expect_warning("words; the spec", self.swap(FILLER, "Short."))

    def test_index(self):
        line = "- [Thing cache](thing-cache.md): a copy of slow data in a fast place\n"
        self.expect_error("0 index lines", index=INDEX.replace(line, ""))
        self.expect_error("2 index lines", index=INDEX.replace(line, line * 2))
        self.expect_error("_None yet", index=INDEX + "\n_None yet. Start one._\n")
        self.expect_error("README.md is missing", index=None)
        self.expect_warning("alphabetical", index=INDEX.replace(line, "") + line)

    def test_exit_codes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check_note.main(["/nowhere/at-all.md"]), 2)


if __name__ == "__main__":
    unittest.main()
