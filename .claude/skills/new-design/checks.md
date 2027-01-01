# The two checks

Read by the lead before every export of `rfc.md`. The investigator and the bar-raiser get the scripts' paths in their prompts, and their role files say when to run them.

```sh
python3 ${CLAUDE_SKILL_DIR}/scripts/check_rfc.py <dir>/rfc-draft.md
python3 ${CLAUDE_SKILL_DIR}/scripts/check_diagrams.py <dir>/rfc-draft.md
```

- **`check_rfc.py`** checks the shape. An error is something the published Design page would drop, misread or show empty: a rival's bullet with words between its bold name and `Pro:` shows as a loose note, not an option. A warning is one of the RFC spec's other mechanical rules. The warning that the architecture is still the `*Diagram:` brief is expected until Close embeds the drawing.
- **`check_diagrams.py`** draws every Mermaid block with a local Chrome, and prints where each picture is. An error is a block that doesn't draw, or a `;` that cuts a sequence message short. Exit 2 means it couldn't draw here: say so, and go on, since the `;` check has run.

A review reads past both kinds of break, because the text still says the right thing: on 12/16/26 a broken bullet passed two rounds, the audit and an editorial check, and was published.

## Before an export

1. Run both on `rfc-draft.md`. With no error, export.
2. **On an error,** keep a copy of `rfc-draft.md` in a fresh `mktemp -d` directory, and dispatch the investigator with `fix the shape: <each error, as printed>`. This needs no go-ahead, even as the session's first dispatch: it changes no claim. It edits only what the errors name and logs `shape:`.
3. Run both again, and diff `rfc-draft.md` against the copy. No error, and no change outside the lines the errors named: export. Otherwise don't export: show the user the errors or the diff.

No line in `decisions.md` records this. A resume that lands on Close runs the checks again.
