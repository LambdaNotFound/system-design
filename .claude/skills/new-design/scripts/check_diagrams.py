#!/usr/bin/env python3
"""Draw every Mermaid block of a Markdown file, and save a picture of each to look at.

    check_diagrams.py design_docs/<slug>/rfc-draft.md               pictures in a new temp folder
    check_diagrams.py <file.md> --out <dir>                     or in this one

It prints one line per block: its line number, its type, and where its picture is, or the
error. A rfc-draft.md is checked down to its loop-state marker. An error is a block Mermaid can't
parse, or a `;` inside a sequence message: that ends the statement, so what follows is read as
another one, and the diagram can still draw with the message cut short. A block that draws can
still be wrong, with lines through boxes or labels on top of each other: look at each picture.

The drawing is /make-deck's: its Chrome lookup, and the one Mermaid version it pins, from
MERMAID_JS, the cache (~/.cache/make-deck/) or the CDN. `render_deck.py --help` there says how
to fetch the cached copy.

Exit 0 when every block draws, 1 on an error, 2 when nothing could be drawn (no browser, no
Mermaid, no /make-deck beside this skill): the `;` check has run, and nothing else has.
Standard library only.
"""
import argparse
import html
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
MARKER = "<!-- loop state below: not part of the RFC -->"
ENGINE = Path(__file__).resolve().parents[2] / "make-deck" / "scripts"
MESSAGE = re.compile(r"^\s*[^:%]+?(?:-?-[>x)]{1,2}|<<-?->>)\s*[+-]?[^:]+:(.*)$")
MAX_SIDE = 2400

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
body { margin: 0; padding: 20px; background: #fff; font-family: Arial, sans-serif; }
svg { max-width: none !important; }</style></head><body><div id="slot"></div>
<script src="%(src)s"%(check)s></script><script>
window.addEventListener('load', async () => {
  const b = document.body, slot = document.getElementById('slot');
  if (!window.mermaid) { b.setAttribute('data-state', 'missing'); return; }
  mermaid.initialize({ startOnLoad: false, securityLevel: 'strict' });
  try {
    const { svg } = await mermaid.render('m', %(source)s);
    slot.innerHTML = svg;
    const el = slot.querySelector('svg'), box = el.viewBox.baseVal;
    el.setAttribute('width', box.width); el.setAttribute('height', box.height);
    b.setAttribute('data-size', Math.ceil(box.width) + 'x' + Math.ceil(box.height));
    b.setAttribute('data-state', 'ok');
  } catch (e) {
    b.setAttribute('data-error', String(e && e.message || e).slice(0, 300));
    b.setAttribute('data-state', 'error');
  }
});
</script></body></html>"""


def blocks(text):
    """[(line number, source)] for every ```mermaid fence, above the loop-state marker."""
    out, start, body = [], None, []
    for number, line in enumerate(text.split("\n"), 1):
        if start is None and line.strip() == MARKER:
            break
        if start is None and re.match(r"^\s*```mermaid\s*$", line):
            start, body = number, []
        elif start is not None and re.match(r"^\s*```\s*$", line):
            out.append((start, "\n".join(body)))
            start = None
        elif start is not None:
            body.append(line)
    return out


def kind(source):
    first = next((l.strip() for l in source.split("\n") if l.strip() and not l.strip().startswith("%%")), "")
    return first.split()[0] if first else "empty"


def cut_messages(source):
    """The sequence messages a `;` cuts short. `#59;` and the like are characters, and a `;`
    that ends the line ends nothing."""
    if kind(source) != "sequenceDiagram":
        return []
    out = []
    for line in source.split("\n"):
        m = MESSAGE.match(line)
        if m and re.search(r";\s*\S", re.sub(r"#\w+;", "", m.group(1))):
            out.append(line.strip())
    return out


def engine():
    """(module, chrome) of /make-deck's renderer, or a reason why nothing can be drawn."""
    if not (ENGINE / "render_deck.py").exists():
        return None, "the make-deck skill is not beside this one, and its renderer draws the blocks"
    sys.path.insert(0, str(ENGINE))
    import render_deck
    chrome = render_deck.find_chrome()
    return (render_deck, chrome) if chrome else (None, "no Chrome or Chromium found; set CHROME_PATH to its binary")


def draw(render, chrome, source, name, out):
    """Return (state, detail): ok with the picture's path, error with Mermaid's words, or missing."""
    warnings = []
    src, integrity = render.mermaid_source(warnings)
    page = out / f"{name}.html"
    page.write_text(PAGE % {
        "src": html.escape(src), "source": json.dumps(source).replace("</", "<\\/"),
        "check": f' integrity="{integrity}" crossorigin="anonymous"' if integrity else ""}, encoding="utf-8")
    run = [*render.chrome_args(chrome), f"--user-data-dir={tempfile.mkdtemp(prefix='chrome-')}", "--virtual-time-budget=15000"]
    dom = subprocess.run([*run, "--dump-dom", page.as_uri()], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, universal_newlines=True, timeout=120).stdout
    state = re.search(r'data-state="(\w+)"', dom)
    if not state:
        return "missing", "the browser did not run the page"
    if state.group(1) == "error":
        return "error", html.unescape(re.search(r'data-error="([^"]*)"', dom).group(1)).split("\n")[0]
    if state.group(1) == "missing":
        return "missing", "Mermaid did not load; `render_deck.py --help` in the make-deck skill says how to fetch it"
    width, height = (min(int(v) + 40, MAX_SIDE) for v in re.search(r'data-size="(\d+)x(\d+)"', dom).groups())
    picture = out / f"{name}.png"
    subprocess.run([*run, f"--window-size={max(width, 500)},{height}", f"--screenshot={picture}", page.as_uri()],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    page.unlink()
    return ("ok", str(picture)) if picture.exists() else ("missing", "the browser wrote no picture")


def main():
    ap = argparse.ArgumentParser(description="Draw every Mermaid block of a Markdown file.")
    ap.add_argument("file")
    ap.add_argument("--out", help="folder for the pictures; default: a new temp folder")
    a = ap.parse_args()
    if not Path(a.file).exists():
        print(f"check_diagrams: no such file: {a.file}")
        return 2
    found = blocks(Path(a.file).read_text(encoding="utf-8").replace("\r\n", "\n"))
    errors = 0
    for line, source in found:
        for message in cut_messages(source):
            errors += 1
            print(f"  error  line {line}: a `;` ends this message, and Mermaid reads the rest as another "
                  f"statement: `{message}`. Write a comma or a period")
    render, why = engine() if found else (None, "")
    if found and render is None:
        print(f"  not drawn: {why}")
    elif found:
        out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="diagrams-"))
        out.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda b: draw(render, why, b[1], f"line-{b[0]}", out), found))
        for (line, source), (state, detail) in zip(found, results):
            if state == "ok":
                print(f"  drawn  line {line}: {kind(source)}, {detail}")
            elif state == "error":
                errors += 1
                print(f"  error  line {line}: {kind(source)} does not draw: {detail}")
            else:
                render = None
                print(f"  not drawn  line {line}: {detail}")
    drawn = "" if render or not found else ", not drawn"
    print(f"{len(found)} diagrams{drawn}, {errors} errors" + ("" if errors or not render else "; now look at each picture"))
    return 1 if errors else 2 if found and render is None else 0


if __name__ == "__main__":
    sys.exit(main())
