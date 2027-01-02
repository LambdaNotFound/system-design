#!/usr/bin/env python3
"""Unit tests for check_rfc.py: one RFC that passes clean, and one break per rule."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_rfc  # noqa: E402

BRIEF = """# Requirement doc: Thing

Status: signed-off 12/01/26
Route: design

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller stores a value under a key. |
| FR2 | A caller reads the value back. |

## Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Latency.** A read returns within 10 ms at p99. |

## Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Two writes race on one key: the later one wins. |
"""

GOOD = """# RFC: Thing

**Status:** Draft · **Author:** @someone

| Name | Sign-off | Comments |
| --- | --- | --- |
| @TBD | - [ ] approved | |

## Background

Callers keep values in files today.

## Problem Statement

Files lose writes when two callers race. The forcing question is how to keep the later write.

## Requirements

### Functional Requirements

| ID | Requirement |
| --- | --- |
| FR1 | A caller stores a value under a key. |
| FR2 | A caller reads the value back. |

### Non-functional Requirements

| ID | Requirement |
| --- | --- |
| NFR1 | **Latency.** A read returns within 10 ms at p99. |

### Edge Cases

| ID | Edge case |
| --- | --- |
| EC1 | Two writes race on one key: the later one wins. |

### Out of Scope

- Multi-region: one region only.

## Estimates

- 100 writes a second at peak, so one node is enough.

## Proposed Solution

### Overview

This RFC adds one store behind one API.

The request path:

```mermaid
flowchart LR
  C[Caller] --> S[Store]
```

- The arrow is a gRPC call.

### API

`Put(key, value)` and `Get(key)`.

### Data model and storage

One table keyed by `key`.

```mermaid
sequenceDiagram
  C->>S: Put
```

### Store

The store orders writes by a version (EC1).

## Alternatives Considered

### Store

**Chosen:** One table with a version column.

- **Last write by clock.** Pro: no version to keep. Con: clock skew loses the later write (EC1).

## Failure Modes and Observability

Two failure modes matter.

- **The store is down.** Writes fail fast.
- **The store is slow.** Reads time out at 10 ms (NFR1).

Metrics that track:

- write errors a second.

## Work Breakdown

| # | Task | Description | Depends on |
| --- | --- | --- | --- |
| 1 | Store | The versioned table (FR1, EC1). | |

## References

- [A paper](https://example.com/paper), the version scheme.
"""


class CheckRfc(unittest.TestCase):
    def run_check(self, rfc, brief=BRIEF, name="rfc.md"):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_text(rfc, encoding="utf-8")
            if brief is not None:
                (Path(tmp) / "requirements.md").write_text(brief, encoding="utf-8")
            return check_rfc.check(path)

    def assert_finds(self, rfc, words, kind="error", brief=BRIEF, name="rfc.md"):
        errors, warnings, _ = self.run_check(rfc, brief, name)
        found = errors if kind == "error" else warnings
        self.assertTrue(any(words in f for f in found), f"no {kind} with {words!r} in {errors + warnings}")
        return errors, warnings

    def test_good_rfc_is_clean(self):
        errors, warnings, counts = self.run_check(GOOD)
        self.assertEqual((errors, warnings), ([], []))
        self.assertLess(counts["words"], check_rfc.BUDGET)

    def test_title_and_status(self):
        self.assert_finds(GOOD.replace("# RFC: Thing", "# Thing", 1), "# RFC: <Title>")
        self.assert_finds(GOOD.replace("**Status:** Draft · ", ""), "**Status:**")

    def test_second_top_heading_and_open_fence(self):
        self.assert_finds(GOOD.replace("## Estimates", "# Estimates"), "second '# ' heading")
        self.assert_finds(GOOD + "\n```text\nnever closed\n", "never closed")

    def test_forcing_question(self):
        self.assert_finds(GOOD.replace("The forcing question is", "The question is"), "forcing question")
        _, _ = self.assert_finds(GOOD.replace("race. The forcing", "race? The forcing"), "must start a paragraph")
        self.assert_finds(GOOD.replace("later write.", "later write. More after it."),
                          "text follows the forcing-question sentence", kind="warn")

    def test_requirement_tables(self):
        self.assert_finds(GOOD.replace("| FR2 | A caller", "| FR2a | A caller"), "The site skips it")
        self.assert_finds(GOOD.replace("| ID | Edge case |", "| ID | Requirement |"), "table header")
        self.assert_finds(GOOD.replace("### Functional Requirements", "### Functional"),
                          "'### Functional Requirements'")
        no_ec = GOOD.split("### Edge Cases")[0] + "### Out of Scope" + GOOD.split("### Out of Scope")[1]
        self.assert_finds(no_ec, "the brief has one")
        errors, _, _ = self.run_check(no_ec, brief=BRIEF.split("## Edge Cases")[0])
        self.assertEqual(errors, [])

    def test_rows_follow_the_brief(self):
        self.assert_finds(GOOD.replace("reads the value back", "reads it back"), "FR2 differs", kind="warn")
        self.assert_finds(GOOD.replace("| FR2 | A caller reads the value back. |\n", ""),
                          "adds no row and drops none", kind="warn")
        amended = BRIEF + "\n## Amendment 12/02/26 (after approval)\n\n**FR2.** Reads may be stale.\n"
        self.assert_finds(GOOD.replace("reads the value back", "reads it back"), "an amendment changes",
                          kind="warn", brief=amended)

    def test_an_amended_row_is_the_one_to_carry(self):
        # distributed-cache, payroll-autopay and yelp warned on 01/01/27 about rows that were right,
        # and an RFC that still had the signed row after an amendment got no warning.
        def amendment(title, head, row):
            return f"\n## Amendment {title}\n\nIt now reads:\n\n| ID | {head} |\n| --- | --- |\n{row}\n"
        once = BRIEF + amendment("12/02/26", "Requirement", "| FR2 | A caller reads it within a day. |")
        twice = once + amendment("12/03/26, second", "Requirement", "| FR2 | A caller reads it within an hour. |")
        stale = "FR2 differs from the amended row"
        day = GOOD.replace("A caller reads the value back.", "A caller reads it within a day.")
        self.assertNotEqual(day, GOOD)
        self.assertEqual(self.run_check(day, once)[:2], ([], []))
        self.assert_finds(GOOD, stale, kind="warn", brief=once)
        self.assert_finds(day, stale, kind="warn", brief=twice)
        self.assertEqual(self.run_check(day.replace("a day", "an hour"), twice)[:2], ([], []))

        added = BRIEF + amendment("12/02/26", "Edge case", "| EC2 | A write is retried: it counts once. |")
        row = "| EC1 | Two writes race on one key: the later one wins. |\n"
        self.assertIn(row, GOOD)
        self.assert_finds(GOOD, "drops none", kind="warn", brief=added)
        more = GOOD.replace(row, row + "| EC2 | A write is retried: it counts once. |\n")
        self.assertEqual(self.run_check(more, added)[:2], ([], []))

    def test_alternatives(self):
        self.assert_finds(GOOD.replace("**Chosen:** One table", "One table"), "**Chosen:**")
        errors, _ = self.assert_finds(GOOD.replace(" Pro: no version", " No version"), "no bullet of the form")
        self.assertTrue(any("as a note, not an option" in e for e in errors))
        # Regression, 12/16/26: words between the bold name and `Pro:`, beside a bullet that parses.
        rival = "- **Cache first,** as v1 did. Pro: fewer reads. Con: stale values (EC1).\n\n## Failure Modes"
        self.assert_finds(GOOD.replace("\n## Failure Modes", rival, 1), "as a note, not an option")
        three = "### Store\n\n**Chosen:** X.\n\n- **Y.** Pro: a. Con: b.\n\n"
        self.assert_finds(GOOD.replace("## Failure Modes", three * 3 + "## Failure Modes"),
                          "4 groups of alternatives", kind="warn")

    def test_failure_modes(self):
        self.assert_finds(GOOD.replace("- **The store is down.**", "- The store is down."), "failure modes")
        self.assert_finds(GOOD.replace("Two failure modes", "Three failure modes"), "counts three", kind="warn")

    def test_architecture(self):
        no_drawing = GOOD.replace("```mermaid\nflowchart LR\n  C[Caller] --> S[Store]\n```\n", "")
        self.assert_finds(no_drawing, "no architecture drawing")
        brief_line = no_drawing.replace("The request path:", "*Diagram: the caller calling the store.*")
        self.assertEqual(self.run_check(brief_line)[0], [])
        self.assert_finds(brief_line, "still the '*Diagram:' brief", kind="warn")
        self.assert_finds(GOOD.replace("The request path:", "The request path."), "no lead-in", kind="warn")
        self.assert_finds(GOOD.replace("- The arrow is a gRPC call.", "The arrow is a gRPC call."),
                          "no legend", kind="warn")

    def test_solution_steps(self):
        self.assert_finds(GOOD.replace("### API", "### Interface"), "'### API'")
        self.assert_finds(GOOD.replace("### Data model and storage", "### Storage"), "'### Data model and storage'")
        self.assert_finds(GOOD.replace("## Estimates", "## Sizing"), "'## Estimates'")

    def test_loop_state(self):
        with_loop = GOOD + "\n" + check_rfc.MARKER + "\n\n## Evidence\n\n| Claim | Source | Label |\n"
        self.assert_finds(with_loop, "marker is in rfc.md")
        errors, warnings, _ = self.run_check(with_loop, name="rfc-draft.md")
        self.assertEqual((errors, warnings), ([], []))
        self.assert_finds(GOOD + "\n## Revision log\n\n- R0: draft.\n", "is a loop section")

    def test_budgets_order_and_dashes(self):
        self.assert_finds(GOOD, "over the 50 that the brief's 'Word budget:'", kind="warn",
                          brief=BRIEF.replace("Route: design", "Route: design\nWord budget: 50"))
        self.assert_finds(GOOD.replace("one region only", "one region \u2014 only"), "em or en dashes", kind="warn")
        moved = GOOD.replace("## Background\n\nCallers keep values in files today.\n\n", "") \
            + "\n## Background\n\nCallers keep values in files today.\n"
        self.assert_finds(moved, "'Background' comes after", kind="warn")

    def test_blocks_port(self):
        blocks = check_rfc.parse_blocks([
            "- **A.** first", "  wrapped", "", "- **B.** second", "",
            "| x | a \\| b |", "| --- | --- |", "| 1 | 2 |", "",
            "#### Sub", "", "**Pros:** fast. **Cons:** big."])
        self.assertEqual(blocks[0], {"kind": "list", "ordered": False, "items": ["**A.** first wrapped", "**B.** second"]})
        self.assertEqual(blocks[1], {"kind": "table", "head": ["x", "a | b"], "rows": [["1", "2"]]})
        self.assertEqual(blocks[2], {"kind": "p", "text": "**Sub**"})
        self.assertEqual(blocks[3], {"kind": "pc", "pro": "fast.", "con": "big."})


if __name__ == "__main__":
    unittest.main(verbosity=1)
