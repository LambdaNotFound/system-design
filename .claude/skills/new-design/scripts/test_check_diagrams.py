#!/usr/bin/env python3
"""Unit tests for check_diagrams.py. The drawing tests need a local Chrome and the pinned Mermaid."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_diagrams as c  # noqa: E402

FLOW = "```mermaid\nflowchart LR\n  A[Client] --> B[(Store)]\n```\n"


def run(text, **env):
    d = Path(tempfile.mkdtemp())
    (d / "rfc-draft.md").write_text(text, encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", str(HERE / "check_diagrams.py"), str(d / "rfc-draft.md"), "--out", str(d / "out")],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, env={**os.environ, **env})
    return done.returncode, done.stdout, d / "out"


class Static(unittest.TestCase):
    def test_blocks_stop_at_the_loop_state(self):
        text = "# RFC\n\n" + FLOW + "\n```text\n```\n\n" + FLOW + "\n" + c.MARKER + "\n\n" + FLOW
        self.assertEqual([n for n, _ in c.blocks(text)], [3, 11])

    def test_a_semicolon_inside_a_message(self):
        seq = "sequenceDiagram\n  participant A as Node; one\n"
        for bad in ("A->>B: run it; wait 1 ms", "A-->>-B: one;two", "A-)B: x; B->>A: y", "A->>+B: a; b"):
            self.assertEqual(c.cut_messages(seq + "  " + bad), [bad])
        for good in ("A->>B: run it, wait 1 ms", "A->>B: one#59; two", "A->>B: ends here;", "Note over A,B: a; b"):
            self.assertEqual(c.cut_messages(seq + "  " + good), [], good)
        self.assertEqual(c.cut_messages("flowchart LR\n  A -->|a; b| B"), [])

    def test_with_no_browser_the_static_check_still_runs(self):
        code, out, _ = run(FLOW, CHROME_PATH="/nonexistent/chrome")
        self.assertEqual(code, 2, out)
        self.assertIn("not drawn", out)
        code, out, _ = run("```mermaid\nsequenceDiagram\n  A->>B: a; b\n```\n", CHROME_PATH="/nonexistent/chrome")
        self.assertEqual(code, 1, out)

    def test_no_diagrams_is_clean(self):
        self.assertEqual(run("# RFC\n")[0], 0)


class Drawing(unittest.TestCase):
    def setUp(self):
        render, why = c.engine()
        if render is None or not render.mermaid_source([])[0].startswith("file:"):
            self.skipTest("no Chrome, or no local copy of the pinned Mermaid")

    def test_each_block_gets_a_picture(self):
        code, out, folder = run("# RFC\n\n" + FLOW + "\n```mermaid\nsequenceDiagram\n  A->>B: hello\n```\n")
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["line-3.png", "line-8.png"])
        self.assertTrue(all(p.stat().st_size > 500 for p in folder.iterdir()))

    def test_a_block_that_does_not_parse(self):
        code, out, _ = run(FLOW + "\n```mermaid\nflowchart LR\n  A --> -->\n```\n")
        self.assertEqual(code, 1, out)
        self.assertIn("error  line 6: flowchart does not draw", out)
        self.assertIn("drawn  line 1", out)


if __name__ == "__main__":
    unittest.main(verbosity=0)
