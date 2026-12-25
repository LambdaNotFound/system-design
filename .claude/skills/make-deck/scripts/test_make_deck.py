#!/usr/bin/env python3
"""Unit tests for check_deck.py and render_deck.py's parsing and HTML. No browser needed."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_deck  # noqa: E402
import render_deck  # noqa: E402

SOURCE = """# RFC: Thing
| NFR3 | Redirects answer within 100 ms at p99. |
| FR3 | Equal URLs share one code. |
Peak is 11,600 creations a second; retries at most 5 times.
"""

GOOD = """---
title: Thing
source: rfc.md
slides: 4
---

# Thing

One sentence thesis

---

## Redirects stay local, so they answer in 100 ms (NFR3)

- **Cache** first, then the local replica
- Peak is 11,600 creations a second

Notes: Overview.

---

## Equal URLs share one code (FR3)

```text
Phase 1, look up
```

Notes: Link Creation.
"""


def run(deck, source=SOURCE):
    d = Path(tempfile.mkdtemp())
    (d / "rfc.md").write_text(source, encoding="utf-8")
    (d / "deck.md").write_text(deck, encoding="utf-8")
    return check_deck.check(d / "deck.md")


class CheckDeck(unittest.TestCase):
    def test_good_deck_is_clean(self):
        errors, warnings = run(GOOD)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_number_not_in_source(self):
        errors, _ = run(GOOD.replace("11,600", "12,000"))
        self.assertTrue(any("12000 is not in the source" in e for e in errors), errors)

    def test_requirement_id_not_in_source(self):
        errors, _ = run(GOOD.replace("(FR3)", "(FR9)"))
        self.assertTrue(any("FR9 is not in the source" in e for e in errors), errors)

    def test_edge_case_id_not_in_source(self):
        errors, _ = run(GOOD.replace("(FR3)", "(EC4)"))
        self.assertTrue(any("EC4 is not in the source" in e for e in errors), errors)

    def test_single_digits_are_not_checked(self):
        errors, _ = run(GOOD.replace("Phase 1", "Phase 7"))
        self.assertEqual(errors, [])

    def test_too_many_bullets(self):
        bullets = "\n".join(f"- point {i}" for i in range(1, 8))
        errors, _ = run(GOOD.replace("- **Cache** first, then the local replica", bullets))
        self.assertTrue(any("8 bullets" in e for e in errors), errors)

    def test_too_many_words(self):
        errors, _ = run(GOOD.replace("then the local replica", "word " * 50))
        self.assertTrue(any("words outside code" in e for e in errors), errors)

    def test_dash_is_an_error(self):
        errors, _ = run(GOOD.replace("first, then", "first — then"))
        self.assertTrue(any("em dash" in e for e in errors), errors)

    def test_missing_title_and_two_titles(self):
        errors, _ = run(GOOD.replace("## Equal URLs share one code (FR3)", "Equal URLs"))
        self.assertTrue(any("exactly one `## ` title, has 0" in e for e in errors), errors)

    def test_over_budget_but_backup_is_free(self):
        errors, _ = run(GOOD.replace("slides: 4", "slides: 2"))
        self.assertTrue(any("3 main slides" in e for e in errors), errors)
        backup = GOOD.replace("## Equal URLs share one code (FR3)", "## Backup: equal URLs (FR3)")
        errors, _ = run(backup.replace("slides: 4", "slides: 2"))
        self.assertEqual(errors, [])

    def test_mermaid_has_its_own_limits(self):
        diagram = "```mermaid\nflowchart LR\n" + "\n".join(f"  A{i % 5} --> B{i % 7}" for i in range(20)) + "\n```"
        slide = "\n---\n\n## The flow\n\n" + diagram + "\n\nNotes: Overview.\n"
        errors, _ = run(GOOD + slide)
        self.assertEqual(errors, [])
        long = diagram.replace("```\n", "", 0).replace("\n```", "\n" + "\n".join(f"  B{i % 7} --> A{i % 5}" for i in range(10)) + "\n```")
        errors, _ = run(GOOD + slide.replace(diagram, long))
        self.assertTrue(any("Mermaid diagram of" in e for e in errors), errors)
        wordy = slide.replace("## The flow", "## The flow\n\n- " + "word " * 25)
        errors, _ = run(GOOD + wordy)
        self.assertTrue(any("beside a diagram" in e for e in errors), errors)

    # Regressions from the 12/24/26 review: each input printed a wrong result with 0 errors, or a
    # wrong error, before its fix.

    def slide(self, body, **swap):
        source = swap.get("source", SOURCE)
        return run(GOOD + "\n---\n\n" + body + "\n\nNotes: Overview.\n", source)

    def test_a_comment_in_code_is_not_a_heading(self):
        for fence in ("```python\n# says whether the call fits\ndef allow(key): ...\n```",
                      "```yaml\n## limits\nburst: on\n```"):
            self.assertEqual(self.slide("## The limiter is one call\n\n" + fence), ([], []))

    def test_an_open_fence_is_an_error(self):
        errors, _ = self.slide("## A claim\n\n```text\nnever closed")
        self.assertTrue(any("never closed" in e for e in errors), errors)

    def test_a_claim_that_starts_with_backup_counts_as_a_main_slide(self):
        deck = GOOD.replace("## Redirects stay local, so they answer in 100 ms (NFR3)",
                            "## Backup nodes take over when the primary dies")
        errors, warnings = run(deck.replace("slides: 4", "slides: 2"))
        self.assertTrue(any("3 main slides" in e for e in errors), errors)
        self.assertTrue(any("counts as a main slide" in w for w in warnings), warnings)
        for title in ("Backup: x", "Appendix: x", "Backup 2: x", "Backup", "Backup slides"):
            self.assertTrue(check_deck.BACKUP.match(title), title)

    def test_the_title_slides_date_is_not_a_fact(self):
        for day in ("12/24/26", "2026-12-24", "December 24, 2026", "24 Dec 2026"):
            errors, _ = run(GOOD.replace("One sentence thesis", f"One sentence thesis\n\nDesign review, {day}"))
            self.assertEqual(errors, [], day)
        errors, _ = run(GOOD.replace("Overview.", "Overview, 12/24/26."))
        self.assertTrue(any("24 is not in the source" in e for e in errors), errors)

    def test_ten_x_is_a_question_and_other_factors_are_facts(self):
        self.assertEqual(self.slide("## At 10x the store splits first\n\n- x")[0], [])
        errors, _ = self.slide("## At 25x the store splits first\n\n- x")
        self.assertTrue(any("25 is not in the source" in e for e in errors), errors)

    def test_a_number_keeps_its_unit(self):
        errors, _ = self.slide("## Redirects answer in 100 s\n\n- x")
        self.assertTrue(any("100 s is not in the source, which says 100 ms" in e for e in errors), errors)
        for same in ("100 milliseconds", "100ms", "100-millisecond"):
            self.assertEqual(self.slide(f"## Redirects answer in {same}\n\n- x")[0], [], same)
        # Bare in the source ("Limit: 100"), so any unit may follow it.
        self.assertEqual(self.slide("## It takes 100 s\n\n- x", source=SOURCE + "Limit: 100.\n")[0], [])

    def test_a_single_digit_with_a_unit_is_checked(self):
        errors, _ = self.slide("## Events stay for 7 days\n\n- x")
        self.assertTrue(any("7 day is not in the source" in e for e in errors), errors)
        for said in ("kept for seven days", "kept 7 days", "kept 3 to 7 days", "a 7-day window"):
            self.assertEqual(self.slide("## Events stay for 7 days\n\n- x", source=SOURCE + said + ".\n")[0], [], said)
        self.assertEqual(self.slide("## It polls every 1 s\n\n- x", source=SOURCE + "polls every second\n")[0], [])

    def test_loop_state_below_the_marker_is_not_the_source(self):
        source = SOURCE + "\n" + check_deck.MARKER + "\n\n## Evidence\n\n| 777 requests | FR9 |\n"
        errors, _ = self.slide("## It serves 777 requests (FR9)\n\n- x", source=source)
        self.assertEqual(len([e for e in errors if "777" in e or "FR9" in e]), 2, errors)

    def test_an_escaped_pipe_stays_in_its_cell(self):
        table = "| A | B | C | D |\n| --- | --- | --- | --- |\n| `a \\| b` | two | three | four |"
        self.assertEqual(self.slide("## A claim\n\n" + table), ([], []))
        self.assertIn("<td><code>a | b</code></td>", render_deck.render_table(table.splitlines()))

    def test_text_right_under_the_title_is_content(self):
        self.assertEqual(self.slide("## A claim\nOne line of text."), ([], []))

    def test_an_image_beside_text_is_an_error(self):
        errors, _ = self.slide("## A claim\n\n![arch](rfc.md) and more")
        self.assertTrue(any("shares its line" in e for e in errors), errors)

    def test_flowchart_nodes_are_counted(self):
        nodes = check_deck.flowchart_nodes
        block = ('flowchart LR\n  C([Client]) -->|GET /code| LB\n  subgraph A[Region A]\n    LB[L4 (x) lb] --> S[Fleet]\n'
                 '    S -- cache miss --> N[(Store)]\n    S -. async .-> api-1 & api-2\n  end\n  N ==> B["Region (B)"]\n'
                 '  N-->orders-->Q{ok?}\n  A --> Z\n  classDef red fill:#f00\n  %% note').splitlines()
        self.assertEqual(nodes(block), {"C", "LB", "S", "N", "api-1", "api-2", "B", "orders", "Q", "Z"})
        self.assertEqual(nodes(["sequenceDiagram", "A->>B: x"]), set())
        chain = "\n".join(f"  A{i} --> A{i+1}" for i in range(12))
        errors, _ = self.slide(f"## The flow\n\n```mermaid\nflowchart LR\n{chain}\n```")
        self.assertTrue(any("a flowchart of 13 nodes" in e for e in errors), errors)

    def test_a_bar_chart_starts_at_zero(self):
        chart = '## Bars\n\n```mermaid\nxychart-beta\n  x-axis [A, B]\n  %s\n  bar [100, 11600]\n```'
        for axis in ('y-axis "ms"', "y-axis 100 --> 11600", 'y-axis "in 0 to n"'):
            errors, _ = self.slide(chart % axis)
            self.assertTrue(any("does not start at 0" in e for e in errors), (axis, errors))
        self.assertEqual(self.slide(chart % 'y-axis "ms" 0 --> 11600')[0], [])
        self.assertEqual(self.slide((chart % 'y-axis "ms"').replace("bar [", "line ["))[0], [])

    def test_a_deck_outside_the_repository_finds_its_source_from_the_working_folder(self):
        repo, outside = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        (repo / "rfc.md").write_text(SOURCE, encoding="utf-8")
        (outside / "deck.md").write_text(GOOD, encoding="utf-8")
        before = os.getcwd()
        os.chdir(str(repo))
        try:
            self.assertEqual(check_deck.check(outside / "deck.md")[0], [])
        finally:
            os.chdir(before)

    def test_missing_image(self):
        errors, _ = run(GOOD.replace("Notes: Overview.", "![arch](nope.svg)\n\nNotes: Overview."))
        self.assertTrue(any("image not found" in e for e in errors), errors)

    def test_missing_source(self):
        errors, _ = run(GOOD.replace("source: rfc.md", "source: gone.md"))
        self.assertTrue(any("source not found" in e for e in errors), errors)

    def test_title_slide_lines(self):
        errors, _ = run(GOOD.replace("One sentence thesis", "a\nb\nc"))
        self.assertTrue(any("3 lines under the title" in e for e in errors), errors)


class Render(unittest.TestCase):
    def test_separator_inside_code_is_not_a_slide_break(self):
        _, slides = render_deck.parse_deck("---\ntitle: T\n---\n# T\n---\n## A\n```\n---\n```\n")
        self.assertEqual(len(slides), 2)

    def test_notes_are_split_off(self):
        _, slides = render_deck.parse_deck("# T\n---\n## A\n- x\n\nNotes: secret\nmore\n")
        self.assertEqual(slides[1]["notes"], "secret\nmore")
        self.assertNotIn("secret", slides[1]["body"])

    def test_inline_bold_around_code_and_escaping(self):
        out = render_deck.inline("**A `B` C** <x> `a*b*`")
        self.assertEqual(out, "<strong>A <code>B</code> C</strong> &lt;x&gt; <code>a*b*</code>")

    def test_nested_list_html_is_balanced(self):
        out = render_deck.render_list(["- a", "  - b", "  - c", "- d"])
        self.assertEqual(out.count("<ul>"), out.count("</ul>"))
        self.assertEqual(out.count("<li>"), out.count("</li>"))

    def body(self, md):
        return render_deck.render_body(md, Path("."), "", [], [0])

    def test_every_line_prints(self):
        out = self.body("#1 priority is durability\n\n#### Fourth level\n\n![arch](x.png) with words\n\n"
                        "- item\n#2 goes on\n\n-\n\nlast")
        for text in ("#1 priority is durability", "<h3>Fourth level</h3>", "arch with words", "#2 goes on", "last"):
            self.assertIn(text, out)

    def test_numbered_lists_keep_their_numbers(self):
        out = self.body("1. a\n\n2. b\n\n3. c")
        self.assertEqual((out.count("<ol"), out.count("<li>")), (1, 3))
        self.assertIn('<ol start="4">', self.body("4. d\n5. e"))
        mixed = self.body("- a\n\n1. b\n\ntext\n\n2. c")
        self.assertEqual((mixed.count("<ul>"), mixed.count("<ol>"), mixed.count('<ol start="2">')), (1, 1, 1))

    def test_title_is_not_a_comment_in_code(self):
        self.assertEqual(render_deck.slide_title("```sh\n# run it\n```\n## The title"), "The title")

    def test_html_has_one_section_per_slide_and_no_notes(self):
        fields, slides = render_deck.parse_deck(GOOD)
        html = render_deck.build_html(fields, slides, Path("."), tempfile.mkdtemp(), [])
        self.assertEqual(html.count("<section"), 3)
        self.assertNotIn("Link Creation.", html)

    def test_mermaid_block_becomes_a_slot_holding_its_source(self):
        out = render_deck.render_mermaid("sequenceDiagram\nA->>B: x", tempfile.mkdtemp(), 1, [])
        self.assertIn('<div class="diagram">', out)
        self.assertIn("A-&gt;&gt;B: x", out)

    def test_no_local_copy_uses_the_pinned_cdn_with_its_hash(self):
        old = os.environ.pop("MERMAID_JS", None)
        saved, render_deck.MERMAID_CACHE = render_deck.MERMAID_CACHE, Path(tempfile.mkdtemp()) / "none.js"
        try:
            src, integrity = render_deck.mermaid_source([])
        finally:
            render_deck.MERMAID_CACHE = saved
            if old is not None:
                os.environ["MERMAID_JS"] = old
        self.assertIn("mermaid@" + render_deck.MERMAID_VERSION, src)
        self.assertEqual(integrity, "sha384-" + render_deck.MERMAID_SHA384)

    def test_a_local_copy_with_the_wrong_hash_is_not_used(self):
        fake = Path(tempfile.mkdtemp()) / "mermaid.min.js"
        fake.write_text("window.mermaid = {};", encoding="utf-8")
        old = os.environ.get("MERMAID_JS")
        os.environ["MERMAID_JS"] = str(fake)
        warnings = []
        try:
            src, integrity = render_deck.mermaid_source(warnings)
        finally:
            if old is None:
                del os.environ["MERMAID_JS"]
            else:
                os.environ["MERMAID_JS"] = old
        self.assertTrue(src.startswith("https://"))
        self.assertTrue(any("hash mismatch" in w for w in warnings), warnings)

    def test_no_script_tag_without_a_diagram(self):
        fields, slides = render_deck.parse_deck(GOOD)
        page = render_deck.build_html(fields, slides, Path("."), tempfile.mkdtemp(), [])
        self.assertNotIn("<script src=", page)


class Overflow(unittest.TestCase):
    """Needs a local Chrome or Chromium; skipped without one."""

    def test_a_long_code_block_is_reported(self):
        # Regression: a code block shrank to fit the slide and clipped its own last
        # lines, so the overflow check passed a slide that had lost content.
        chrome = render_deck.find_chrome()
        if not chrome:
            self.skipTest("no Chrome or Chromium")
        code = "\n".join(f"line {i}" for i in range(30))
        deck = f"# T\n---\n## Fits\n- one\n---\n## Long code\n```\n{code}\n```\n"
        fields, slides = render_deck.parse_deck(deck)
        d = Path(tempfile.mkdtemp())
        page = d / "deck.html"
        page.write_text(render_deck.build_html(fields, slides, d, str(d), []), encoding="utf-8")
        self.assertEqual(render_deck.overflowing(chrome, page), [3])

    def test_a_code_line_cut_off_at_the_right_is_reported(self):
        # Regression: a code block hides what overflows it, so a line too long for the
        # slide lost its end while the slide's body, all the check measured, still fit
        # (the delivery-service deck's backup slides, 12/14/26).
        chrome = render_deck.find_chrome()
        if not chrome:
            self.skipTest("no Chrome or Chromium")
        short = "fn fits() -> u32;"
        wide = "let total = " + "a_long_name + " * 12 + "0;"
        deck = f"# T\n---\n## Fits\n```\n{short}\n```\n---\n## Too wide\n```\n{wide}\n```\n"
        fields, slides = render_deck.parse_deck(deck)
        d = Path(tempfile.mkdtemp())
        page = d / "deck.html"
        page.write_text(render_deck.build_html(fields, slides, d, str(d), []), encoding="utf-8")
        found = render_deck.inspect(chrome, page)
        self.assertEqual(found.get("clipped"), [3])
        self.assertEqual(found["overflow"], [])


    def notes_page(self, words):
        chrome = render_deck.find_chrome()
        if not chrome:
            self.skipTest("no Chrome or Chromium")
        fields, slides = render_deck.parse_deck("# T\n---\n## A claim\n- x\n\nNotes: " + "word " * words)
        d = Path(tempfile.mkdtemp())
        page = d / "notes.html"
        page.write_text(render_deck.build_html(fields, slides, d, str(d), [], notes=True), encoding="utf-8")
        return render_deck.inspect(chrome, page)["overflow"]

    def test_long_notes_shrink_to_fit_and_longer_ones_are_reported(self):
        # Regression: notes past about 250 words were cut off in the notes PDF, unreported.
        self.assertEqual(self.notes_page(450), [])
        self.assertEqual(self.notes_page(1500), [2])


class Diagrams(unittest.TestCase):
    """Needs a local Chrome or Chromium. The tests that draw also need a verified copy of the
    pinned Mermaid, in the cache or named by MERMAID_JS; without one they are skipped."""

    def page(self, body):
        fields, slides = render_deck.parse_deck("# T\n---\n" + body)
        d = Path(tempfile.mkdtemp())
        page = d / "deck.html"
        page.write_text(render_deck.build_html(fields, slides, d, str(d), []), encoding="utf-8")
        return page

    def chrome(self):
        chrome = render_deck.find_chrome()
        if not chrome:
            self.skipTest("no Chrome or Chromium")
        return chrome

    def local_mermaid(self):
        if not render_deck.mermaid_source([])[0].startswith("file:"):
            self.skipTest("no verified copy of the pinned Mermaid in MERMAID_JS or the cache "
                          "(render_deck.py --help says how to fetch one)")

    def test_a_diagram_is_drawn_and_a_broken_one_reported(self):
        chrome = self.chrome()
        self.local_mermaid()
        good = "## Flow\n```mermaid\nflowchart LR\n  A[Client] --> B[Server]\n```\n"
        bad = "---\n## Broken\n```mermaid\nflowchart LR\n  A --> -->\n```\n"
        found = render_deck.inspect(chrome, self.page(good + bad))
        self.assertEqual(found["missing"], [])
        self.assertEqual([n for n, _ in found["errors"]], [3])

    def test_small_text_is_reported_by_its_printed_size(self):
        # Regression: the check went by scale, so it passed an 8 pt sequence diagram and
        # flagged a flowchart whose text printed at 15 pt (the delivery-service deck, 12/14/26).
        chrome = self.chrome()
        self.local_mermaid()
        def sequence(n):
            return ("## Path\n```mermaid\nsequenceDiagram\n" + "\n".join(f"  A->>B: step {i}" for i in range(n)) + "\n```\n")
        flow = "## Flow\n```mermaid\nflowchart LR\n" + "\n".join(
            f"  N{i}[Component {i}] -->|sends| N{i+1}[Component {i+1}]" for i in range(4)) + "\n```\n"
        found = render_deck.inspect(chrome, self.page("---\n".join([sequence(8), sequence(24), flow])))
        self.assertEqual([n for n, _ in found["small"]], [3])

    def test_a_timelines_text_stands_out_from_its_boxes(self):
        # Regression: the neutral theme printed dark text on dark grey, 2.8:1.
        chrome = self.chrome()
        self.local_mermaid()
        page = self.page("## When\n```mermaid\ntimeline\n" + "\n".join(f"  t{i} : event {i}" for i in range(8)) + "\n```\n")
        probe = """<script>const t = setInterval(() => {
          if (!document.body.hasAttribute('data-checked')) return;
          clearInterval(t);
          const lum = c => { const v = c.match(/[\\d.]+/g).slice(0, 3).map(x => { x /= 255;
            return x <= .03928 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4); });
            return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
          let least = 99;
          document.querySelectorAll('.timeline-node').forEach(n => {
            const a = lum(getComputedStyle(n.querySelector('path')).fill), b = lum(getComputedStyle(n.querySelector('text')).fill);
            least = Math.min(least, (Math.max(a, b) + .05) / (Math.min(a, b) + .05)); });
          document.body.setAttribute('data-contrast', least.toFixed(1)); }, 50);</script></body>"""
        page.write_text(page.read_text(encoding="utf-8").replace("</body>", probe), encoding="utf-8")
        dom = subprocess.run(render_deck.chrome_args(chrome) + ["--virtual-time-budget=15000", "--dump-dom", page.as_uri()],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout
        self.assertGreaterEqual(float(re.search(r'data-contrast="([\d.]+)"', dom).group(1)), 4.5)

    def test_without_the_library_the_diagram_is_reported_missing(self):
        chrome = self.chrome()
        old = os.environ.get("MERMAID_JS")
        os.environ["MERMAID_JS"] = "/nonexistent/mermaid.js"
        saved, render_deck.MERMAID_CDN = render_deck.MERMAID_CDN, "file:///nonexistent/mermaid.js"
        try:
            found = render_deck.inspect(chrome, self.page("## Flow\n```mermaid\nflowchart LR\n  A --> B\n```\n"))
        finally:
            render_deck.MERMAID_CDN = saved
            if old is None:
                del os.environ["MERMAID_JS"]
            else:
                os.environ["MERMAID_JS"] = old
        self.assertEqual(found["missing"], [2])


if __name__ == "__main__":
    unittest.main(verbosity=0)
