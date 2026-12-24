#!/usr/bin/env python3
"""Render a deck written in make-deck's Markdown to a 16:9 PDF. Standard library only.

    render_deck.py deck.md                 writes deck.pdf beside it
    render_deck.py deck.md --out x.pdf     writes x.pdf
    render_deck.py deck.md --notes         also writes deck.notes.pdf: each slide's title and notes
    render_deck.py deck.md --html-only     writes deck.html and stops (no browser needed)

The deck format is in references/deck-spec.md. The PDF is printed by a local Chrome or
Chromium in headless mode: set CHROME_PATH to pick one, or the script looks in the usual
places. Before printing it loads the page once more to find slides whose content overflows
the page or whose code lines are cut off at the right, and reports them; it prints the PDF
either way, so the warning is the signal.

A mermaid block is drawn by Mermaid itself, in the same browser, at one pinned version.
The page loads it from a local copy when MERMAID_JS names one or the cache path below holds
one, and otherwise from the jsDelivr CDN, which the browser checks against the pinned hash.
A local copy is checked against the same hash before use. Offline, with no local copy, a
diagram prints as its source and the script says so. To work offline, fetch the copy once:

    mkdir -p ~/.cache/make-deck && curl -sL https://registry.npmjs.org/mermaid/-/mermaid-11.4.1.tgz \
      | tar -xzO package/dist/mermaid.min.js > ~/.cache/make-deck/mermaid-11.4.1.min.js

Each diagram is scaled to fill the space its slide leaves, up to 1.6 times its natural size.
One whose smallest text then prints below 10 pt is reported, because it is too small to read.
Notes that overfill their page are set smaller, down to 12 pt; past that they are reported.

Exit codes: 0 rendered with no overflow; 1 rendered, but a slide or its notes overflow, a code
line is cut off, or a diagram does not parse; 2 could not render (no browser, bad input).
"""
import argparse
import base64
import hashlib
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PAGE_W, PAGE_H = "13.333in", "7.5in"   # 16:9
MIN_DIAGRAM_PT = 10   # the smallest diagram text that still reads on a slide whose body is 25 pt

MERMAID_VERSION = "11.4.1"
MERMAID_SHA384 = "rbtjAdnIQE/aQJGEgXrVUlMibdfTSa4PQju4HDhN3sR2PmaKFzhEafuePsl9H/9I"
MERMAID_CDN = f"https://cdn.jsdelivr.net/npm/mermaid@{MERMAID_VERSION}/dist/mermaid.min.js"
MERMAID_CACHE = Path.home() / ".cache" / "make-deck" / f"mermaid-{MERMAID_VERSION}.min.js"

CSS = """
@page { size: %(w)s %(h)s; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #fff; }
body { font-family: -apple-system, "Helvetica Neue", "Segoe UI", Arial, sans-serif;
       color: #1a1a1a; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.slide { width: %(w)s; height: %(h)s; padding: 0.6in 0.85in 0.75in; position: relative;
         overflow: hidden; page-break-after: always; break-after: page;
         display: flex; flex-direction: column; }
.slide:last-child { page-break-after: auto; break-after: auto; }
.body { flex: 1; min-height: 0; overflow: hidden; display: flex; flex-direction: column; }
/* Nothing but a figure shrinks: a shrunk code block clips itself, and the overflow check
   would not see it. */
.body > * { flex-shrink: 0; }
.body > figure, .body > .diagram { flex-shrink: 1; }
.diagram { flex: 1; min-height: 1.5in; display: flex; flex-direction: column; align-items: center;
           justify-content: center; }
.diagram > pre { flex-shrink: 0; align-self: stretch; }
.diagram svg { max-width: none !important; }
h1 { font-size: 46pt; font-weight: 650; margin: 0 0 0.25in; line-height: 1.15; }
h2 { font-size: 34pt; font-weight: 650; margin: 0 0 0.3in; padding-bottom: 0.12in;
     border-bottom: 2px solid #d0d0d0; line-height: 1.2; }
h3 { font-size: 25pt; font-weight: 600; margin: 0.1in 0 0.08in; color: #333; }
p, li { font-size: 25pt; line-height: 1.35; }
p { margin: 0 0 0.14in; }
ul, ol { margin: 0 0 0.14in; padding-left: 0.4in; }
li { margin: 0 0 0.12in; }
li li { font-size: 21pt; color: #333; }
li ul, li ol { margin: 0.06in 0 0; }
code { font-family: "SF Mono", Menlo, Consolas, "DejaVu Sans Mono", monospace; font-size: 0.88em;
       background: #f2f2f2; padding: 0.02in 0.06in; border-radius: 3px; }
pre { background: #f6f6f6; border: 1px solid #e2e2e2; border-radius: 4px; padding: 0.14in 0.2in;
      margin: 0 0 0.14in; overflow: hidden; }
pre code { background: none; padding: 0; font-size: 16pt; line-height: 1.35; white-space: pre; }
table { border-collapse: collapse; margin: 0 0 0.2in; font-size: 20pt; }
th, td { border-bottom: 1px solid #dcdcdc; padding: 0.1in 0.3in 0.1in 0; text-align: left;
         vertical-align: top; }
th { font-weight: 650; border-bottom: 2px solid #999; }
img, svg.diagram { max-width: 100%%; max-height: 4.6in; object-fit: contain; align-self: center; }
figure { margin: 0; display: flex; flex-direction: column; min-height: 0; flex: 1; }
figcaption { font-size: 12pt; color: #666; margin-top: 0.06in; text-align: center; }
.caption { font-size: 12pt; color: #777; }
.footer { position: absolute; left: 0.85in; right: 0.85in; bottom: 0.3in; font-size: 12pt;
          color: #888; display: flex; justify-content: space-between; }
.title-slide { justify-content: center; }
.title-slide .sub { font-size: 26pt; color: #444; margin: 0 0 0.1in; }
.title-slide .meta { font-size: 17pt; color: #777; }
.notes-page h2 { font-size: 22pt; }
.notes-page p, .notes-page li { font-size: var(--notes-size, 18pt); margin-bottom: 0.5em; }
""" % {"w": PAGE_W, "h": PAGE_H}

# Draws the Mermaid diagrams, fits each to its slot and records its smallest text, shrinks long
# notes to their page, then marks every slide whose content does not fit, so --dump-dom can
# report them. The top-level `fontSize` is the sequence diagram's: Mermaid copies it over
# actorFontSize and messageFontSize, so setting those does nothing. At 26 px with no repeated
# actor row, eight messages and an `alt` print above 10 pt. A timeline colors each period from `cScale`, whose greys hide the text: one light
# grey with dark text replaces them.
PAGE_JS = """
<script>
const timeline = {};
for (let i = 0; i < 12; i++) {
  timeline['cScale' + i] = '#e4e4e4'; timeline['cScaleLabel' + i] = '#1a1a1a';
}
function smallestText(svg, k) {
  let least = Infinity;
  svg.querySelectorAll('text, tspan, foreignObject *').forEach(e => {
    if (Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())) {
      least = Math.min(least, parseFloat(getComputedStyle(e).fontSize) * k * 0.75);
    }
  });
  return least;
}
async function drawDiagrams() {
  const slots = Array.from(document.querySelectorAll('.diagram'));
  if (!slots.length) return;
  if (!window.mermaid) {
    slots.forEach(d => { d.setAttribute('data-mermaid', 'missing');
      d.insertAdjacentHTML('beforeend', '<p class="caption">Mermaid source: the library did not load</p>'); });
    return;
  }
  mermaid.initialize({ startOnLoad: false, theme: 'neutral', securityLevel: 'strict', fontSize: 26,
    fontFamily: getComputedStyle(document.body).fontFamily,
    themeVariables: { ...timeline, fontSize: '20px', xyChart: { plotColorPalette: '#7a8594' } },
    flowchart: { wrappingWidth: 320, nodeSpacing: 40, rankSpacing: 55, padding: 12 },
    sequence: { mirrorActors: false, messageMargin: 22, boxMargin: 14, noteMargin: 10,
      labelBoxWidth: 60, labelBoxHeight: 28,
      diagramMarginX: 10, diagramMarginY: 6, wrap: false },
    er: { fontSize: 18 },
    state: { fontSize: 20 },
    timeline: { padding: 12 },
    xyChart: { width: 1000, height: 430, titleFontSize: 22, showTitle: true,
      xAxis: { labelFontSize: 20, titleFontSize: 20 }, yAxis: { labelFontSize: 18, titleFontSize: 18 } } });
  for (let i = 0; i < slots.length; i++) {
    const slot = slots[i];
    const src = slot.querySelector('code').textContent;
    try {
      const { svg } = await mermaid.render('mmd' + i, src);
      slot.innerHTML = svg;
      const el = slot.querySelector('svg');
      const vb = el.viewBox && el.viewBox.baseVal;
      const w = vb && vb.width ? vb.width : el.getBBox().width;
      const h = vb && vb.height ? vb.height : el.getBBox().height;
      const k = Math.min(slot.clientWidth / w, slot.clientHeight / h, 1.6);
      el.setAttribute('width', w * k); el.setAttribute('height', h * k);
      el.style.width = (w * k) + 'px'; el.style.height = (h * k) + 'px';
      slot.setAttribute('data-mermaid', 'ok');
      slot.setAttribute('data-textpt', smallestText(el, k).toFixed(1));
    } catch (e) {
      slot.setAttribute('data-mermaid', 'error');
      slot.setAttribute('data-error', String(e && e.message || e).slice(0, 160));
      document.querySelectorAll('[id^="dmmd' + i + '"]').forEach(n => n.remove());
    }
  }
}
window.addEventListener('load', async () => {
  try { await drawDiagrams(); } catch (e) {}
  document.querySelectorAll('.notes-page').forEach((s) => {
    const b = s.querySelector('.body');
    for (let pt = 17.5; pt >= 12 && b.scrollHeight > b.clientHeight + 2; pt -= 0.5) {
      s.style.setProperty('--notes-size', pt + 'pt');
    }
  });
  document.querySelectorAll('.slide').forEach((s) => {
    const b = s.querySelector('.body') || s;
    if (b.scrollHeight > b.clientHeight + 2 || b.scrollWidth > b.clientWidth + 2) {
      s.setAttribute('data-overflow', 'yes');
    }
    // A code block hides what overflows it, so a line too long for the slide never widens
    // the body: measure each block. A diagram's source is left out; its warning covers it.
    if (Array.from(b.querySelectorAll('pre')).some(p =>
        !p.closest('.diagram') && p.scrollWidth > p.clientWidth + 2)) {
      s.setAttribute('data-clipped', 'yes');
    }
  });
  document.body.setAttribute('data-checked', 'yes');
});
</script>
"""


def mermaid_source(warnings):
    """Return (src, integrity) for the script tag: a verified local copy, else the CDN."""
    local = os.environ.get("MERMAID_JS")
    path = Path(local).expanduser() if local else MERMAID_CACHE
    if path.exists():
        digest = base64.b64encode(hashlib.sha384(path.read_bytes()).digest()).decode()
        if digest == MERMAID_SHA384:
            return path.resolve().as_uri(), None
        warnings.append(f"{path} is not Mermaid {MERMAID_VERSION} (hash mismatch); using the CDN")
    elif local:
        warnings.append(f"MERMAID_JS names no file: {local}; using the CDN")
    return MERMAID_CDN, "sha384-" + MERMAID_SHA384


CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome",
    "/opt/pw-browsers/chromium/chrome-linux/chrome",
]


# ---------------------------------------------------------------- parsing

def split_front_matter(text):
    """Return (fields, rest). Front matter is a leading block between two `---` lines."""
    fields = {}
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            for line in text[4:end].splitlines():
                m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
                if m:
                    fields[m.group(1)] = m.group(2).strip().strip("\"'")
            return fields, text[end + 5:]
    return fields, text


def split_slides(text):
    """Split on lines that are exactly `---`, outside fenced code."""
    slides, current, fenced = [], [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if not fenced and line.strip() == "---":
            slides.append("\n".join(current))
            current = []
        else:
            current.append(line)
    slides.append("\n".join(current))
    return [s for s in slides if s.strip()]


def split_notes(slide):
    """A line `Notes:` starts the speaker notes, which run to the end of the slide."""
    lines = slide.splitlines()
    fenced = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if not fenced and re.match(r"^Notes:\s*", line):
            first = re.sub(r"^Notes:\s*", "", line)
            return "\n".join(lines[:i]), "\n".join([first] + lines[i + 1:]).strip()
    return slide, ""


def parse_deck(text):
    fields, rest = split_front_matter(text)
    slides = []
    for raw in split_slides(rest):
        body, notes = split_notes(raw)
        slides.append({"body": body.strip("\n"), "notes": notes})
    return fields, slides


def slide_title(body):
    fenced = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        m = None if fenced else re.match(r"^(#{1,2})\s+(.*)$", line)
        if m:
            return m.group(2).strip()
    return ""


# ---------------------------------------------------------------- Markdown subset to HTML

def inline(text):
    """Escape, then apply `code`, **bold**, *em* and [text](url) links (rendered as text;
    an image inside a line of text leaves its caption). Code spans are set aside first, so bold or emphasis may wrap them."""
    spans = []

    def keep(m):
        spans.append("<code>" + html.escape(m.group(1)) + "</code>")
        return "\x00%d\x00" % (len(spans) - 1)

    s = re.sub(r"`([^`]+)`", keep, text)
    s = html.escape(s)
    s = re.sub(r"!?\[([^\]]+)\]\(([^)\s]+)\)", r"\1", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], s)


def render_list(lines):
    """Two levels of `-`, `*` or `1.` items; an indent of two or more spaces nests. A numbered
    list starts at its first item's number, so it can go on from the slide before."""
    html_out, stack = [], []   # stack of (indent, tag)
    for line in lines:
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if not m:
            if html_out:   # a continuation line joins the previous item
                html_out[-1] = html_out[-1][:-5] + " " + inline(line.strip()) + "</li>"
            continue
        indent, marker, item = len(m.group(1).expandtabs(2)), m.group(2), m.group(3)
        tag = "ol" if marker[0].isdigit() else "ul"
        while stack and indent < stack[-1][0]:
            entry = stack.pop()
            html_out.append(f"</{entry[1]}>" + ("</li>" if entry[2] else ""))
        if not stack or indent > stack[-1][0]:
            if stack and html_out and html_out[-1].endswith("</li>"):
                html_out[-1] = html_out[-1][:-5]   # open the nested list inside the last item
                stack.append((indent, tag, True))
            else:
                stack.append((indent, tag, False))
            start = f' start="{int(marker[:-1])}"' if tag == "ol" and int(marker[:-1]) != 1 else ""
            html_out.append(f"<{tag}{start}>")
        html_out.append(f"<li>{inline(item)}</li>")
    while stack:
        entry = stack.pop()
        html_out.append(f"</{entry[1]}>" + ("</li>" if entry[2] else ""))
    return "\n".join(html_out)


def split_row(line):
    """A table row's cells. `\\|` is a pipe inside a cell, as in GitHub's Markdown."""
    cells = re.sub(r"^\||(?<!\\)\|$", "", line.strip())
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", cells)]


def render_table(lines):
    rows = [split_row(l) for l in lines]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]
    if not rows:
        return ""
    head, body = rows[0], rows[1:]
    out = ["<table><thead><tr>"] + [f"<th>{inline(c)}</th>" for c in head] + ["</tr></thead><tbody>"]
    for r in body:
        out += ["<tr>"] + [f"<td>{inline(c)}</td>" for c in r] + ["</tr>"]
    out.append("</tbody></table>")
    return "".join(out)


def render_mermaid(source, workdir, index, warnings):
    """A slot the page script replaces with the drawn diagram; until then, the source."""
    return ('<div class="diagram"><pre><code>' + html.escape(source) + "</code></pre></div>")


LIST_LINE = re.compile(r"^\s*([-*]|\d+\.)\s+")
BLOCK_START = re.compile(r"^\s*(```|\||[-*]\s|\d+\.\s)|^#{1,6}\s|^\s*!\[[^\]]*\]\([^)\s]+\)\s*$")


def render_body(body, base, workdir, warnings, counter):
    """Every line prints: one that starts no block below is a paragraph."""
    lines = body.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        fence = re.match(r"^\s*```\s*([\w-]*)", line)
        if fence:
            lang, block = fence.group(1), []
            i += 1
            while i < len(lines) and not lines[i].lstrip().startswith("```"):
                block.append(lines[i])
                i += 1
            i += 1
            source = "\n".join(block)
            if lang == "mermaid":
                counter[0] += 1
                out.append(render_mermaid(source, workdir, counter[0], warnings))
            else:
                out.append("<pre><code>" + html.escape(source) + "</code></pre>")
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            level = min(len(heading.group(1)), 3)
            out.append(f"<h{level}>{inline(heading.group(2))}</h{level}>")
            i += 1
            continue
        image = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)\)\s*$", line.strip())
        if image:
            alt, target = image.group(1), image.group(2)
            path = (base / target).resolve()
            if not path.exists():
                warnings.append(f"image not found: {target}")
            cap = f"<figcaption>{inline(alt)}</figcaption>" if alt else ""
            out.append(f'<figure><img src="{path.as_uri()}" alt="{html.escape(alt)}">{cap}</figure>')
            i += 1
            continue
        if line.lstrip().startswith("|"):
            block = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                block.append(lines[i])
                i += 1
            out.append(render_table(block))
            continue
        if LIST_LINE.match(line):
            numbered = line.lstrip()[0].isdigit()
            block = []
            while i < len(lines):
                cur = lines[i]
                if not cur.strip():   # blank lines between items of one list do not end it
                    after = next((k for k in range(i, len(lines)) if lines[k].strip()), None)
                    if after is None or not LIST_LINE.match(lines[after]) or \
                            (not lines[after][0].isspace() and lines[after][0].isdigit() != numbered):
                        break
                    i = after
                    continue
                if BLOCK_START.match(cur) and not LIST_LINE.match(cur):
                    break
                block.append(cur)
                i += 1
            out.append(render_list(block))
            continue
        para = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not BLOCK_START.match(lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


def build_html(fields, slides, base, workdir, warnings, notes=False):
    title = fields.get("title", "") or (slide_title(slides[0]["body"]) if slides else "")
    total = len(slides)
    pages = []
    counter = [0]
    for n, slide in enumerate(slides, 1):
        body = slide["body"]
        first = n == 1 and re.match(r"^\s*#\s", body or "")
        footer = "" if first else (f'<div class="footer"><span>{html.escape(title)}</span>'
                                   f"<span>{n} / {total}</span></div>")
        if notes:
            content = (f"<h2>{inline(slide_title(body) or 'Slide %d' % n)}</h2>"
                       + render_body(slide["notes"] or "(no notes)", base, workdir, warnings, counter))
            pages.append(f'<section class="slide notes-page"><div class="body">{content}</div>'
                         f'<div class="footer"><span>Notes</span><span>{n} / {total}</span></div></section>')
            continue
        if first:
            lines = body.splitlines()
            head = [l for l in lines if re.match(r"^\s*#\s", l)][0]
            rest = "\n".join(l for l in lines if l is not head)
            sub = "".join(f'<p class="sub">{inline(l.strip())}</p>' for l in rest.splitlines() if l.strip())
            meta = " · ".join(html.escape(fields[k]) for k in ("author", "date") if fields.get(k))
            pages.append(f'<section class="slide title-slide"><h1>{inline(head.lstrip("# ").strip())}</h1>'
                         f'{sub}<p class="meta">{meta}</p></section>')
            continue
        content = render_body(body, base, workdir, warnings, counter)
        pages.append(f'<section class="slide"><div class="body">{content}</div>{footer}</section>')
    script = ""
    if counter[0]:
        src, integrity = mermaid_source(warnings)
        check = f' integrity="{integrity}" crossorigin="anonymous"' if integrity else ""
        script = f'<script src="{html.escape(src)}"{check}></script>'
    return ("<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body>"
            + "\n".join(pages) + script + PAGE_JS + "</body></html>")


# ---------------------------------------------------------------- browser

def find_chrome():
    env = os.environ.get("CHROME_PATH")
    if env:
        return env if (os.path.exists(env) or shutil.which(env)) else None
    for c in CHROME_CANDIDATES:
        if os.path.isabs(c) and os.path.exists(c):
            return c
        found = shutil.which(c)
        if found:
            return found
    for p in sorted(Path("/opt/pw-browsers").glob("chromium*/chrome-linux*/chrome")):
        return str(p)
    return None


def chrome_args(chrome):
    args = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--allow-file-access-from-files", "--no-first-run", "--no-default-browser-check"]
    if sys.platform.startswith("linux") and hasattr(os, "geteuid") and os.geteuid() == 0:
        args.append("--no-sandbox")   # Chrome refuses to run as root with its sandbox on
    return args


def inspect(chrome, html_path):
    """Load the page once and report what its script found, or None if it did not run."""
    done = subprocess.run(chrome_args(chrome) + ["--virtual-time-budget=15000", "--dump-dom",
                                                 html_path.as_uri()],
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True,
                          timeout=180)
    dom = done.stdout
    if 'data-checked="yes"' not in dom:
        return None
    found = {"overflow": [], "clipped": [], "small": [], "missing": [], "errors": []}
    parts = re.split(r'(<section class="slide[^"]*"[^>]*>)', dom)
    n = 0
    for i in range(1, len(parts), 2):
        n += 1
        tag, inner = parts[i], parts[i + 1] if i + 1 < len(parts) else ""
        if 'data-overflow="yes"' in tag:
            found["overflow"].append(n)
        if 'data-clipped="yes"' in tag:
            found["clipped"].append(n)
        for attrs in re.findall(r'<div class="diagram"([^>]*)>', inner):
            state = re.search(r'data-mermaid="(\w+)"', attrs)
            state = state.group(1) if state else "missing"
            if state == "missing":
                found["missing"].append(n)
            elif state == "error":
                err = re.search(r'data-error="([^"]*)"', attrs)
                found["errors"].append((n, html.unescape(err.group(1)) if err else "unknown error"))
            else:
                size = re.search(r'data-textpt="([\d.]+)"', attrs)
                if size and float(size.group(1)) < MIN_DIAGRAM_PT:
                    found["small"].append((n, float(size.group(1))))
    return found


def overflowing(chrome, html_path):
    found = inspect(chrome, html_path)
    return None if found is None else found["overflow"]


def print_pdf(chrome, html_path, pdf_path):
    done = subprocess.run(chrome_args(chrome) + ["--no-pdf-header-footer", "--virtual-time-budget=15000",
                                                 f"--print-to-pdf={pdf_path}", html_path.as_uri()],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                          timeout=180)
    return pdf_path.exists() and pdf_path.stat().st_size > 0, done.stdout


def main():
    ap = argparse.ArgumentParser(description="Render a make-deck Markdown deck to PDF.")
    ap.add_argument("deck")
    ap.add_argument("--out")
    ap.add_argument("--notes", action="store_true")
    ap.add_argument("--html-only", action="store_true")
    a = ap.parse_args()

    deck = Path(a.deck).resolve()
    if not deck.exists():
        print(f"render_deck: no such file: {a.deck}")
        return 2
    fields, slides = parse_deck(deck.read_text(encoding="utf-8"))
    if not slides:
        print("render_deck: the deck has no slides")
        return 2
    out = Path(a.out).resolve() if a.out else deck.with_suffix(".pdf")
    warnings = []
    workdir = tempfile.mkdtemp(prefix="deck-")
    html_path = Path(workdir) / "deck.html"
    html_path.write_text(build_html(fields, slides, deck.parent, workdir, warnings), encoding="utf-8")
    if a.html_only:
        target = deck.with_suffix(".html")
        shutil.copyfile(html_path, target)
        print(f"render_deck: wrote {target.name}, {len(slides)} slides")
        for w in warnings:
            print(f"  warn   {w}")
        return 0

    chrome = find_chrome()
    if not chrome:
        print("render_deck: no Chrome or Chromium found. Install one, or set CHROME_PATH to its binary.")
        return 2
    found = inspect(chrome, html_path)
    ok, log = print_pdf(chrome, html_path, out)
    if not ok:
        print("render_deck: the browser wrote no PDF:\n" + log.strip()[-600:])
        return 2
    notes_ok, notes_found, notes_pdf = False, None, out.with_suffix(".notes.pdf")
    if a.notes:
        notes_html = Path(workdir) / "notes.html"
        notes_html.write_text(build_html(fields, slides, deck.parent, workdir, [], notes=True), encoding="utf-8")
        notes_found = inspect(chrome, notes_html)
        notes_ok, _ = print_pdf(chrome, notes_html, notes_pdf)

    print(f"render_deck: wrote {out.name}, {len(slides)} slides"
          + (f", and {notes_pdf.name}" if notes_ok else ""))
    for w in sorted(set(warnings)):
        print(f"  warn   {w}")
    status = 0
    if a.notes and not notes_ok:
        print(f"  error  the browser wrote no {notes_pdf.name}")
        status = 1
    if notes_found:
        cut = sorted(set(notes_found["overflow"] + notes_found["clipped"]))
        if cut:
            print(f"  error  the notes of slide {', '.join(map(str, cut))} are cut off in {notes_pdf.name},"
                  " even at 12 pt: shorten them")
            status = 1
    if found is None:
        print("  warn   the page checks did not run; look at every slide in the PDF")
        return status
    if found["missing"]:
        slides_ = ", ".join(map(str, sorted(set(found["missing"]))))
        print(f"  warn   Mermaid did not load, so the diagrams on slide {slides_} printed as source:"
              " go online, or set MERMAID_JS (see the script's help)")
    for n, err in found["errors"]:
        print(f"  error  slide {n}: the Mermaid diagram does not parse: {err}")
        status = 1
    for n, k in found["small"]:
        print(f"  warn   slide {n}: the diagram's text prints at {k:.1f} pt, too small to read (the least is"
              f" {MIN_DIAGRAM_PT}): cut nodes or messages, shorten labels, or give it the slide alone")
    if found["overflow"]:
        print(f"  error  content overflows the page on slide {', '.join(map(str, found['overflow']))}:"
              " cut it or split the slide")
        status = 1
    if found["clipped"]:
        print(f"  error  a code line is cut off at the right on slide {', '.join(map(str, found['clipped']))}:"
              " wrap or shorten it")
        status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
