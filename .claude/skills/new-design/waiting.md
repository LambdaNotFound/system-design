# When the loop waits for the user

Read by the lead whenever the loop stops for a decision, and on a resume that finds one pending.

Six things stop the loop for a decision. Put the matter to the user in one message: the escalation paragraph, the finding, or the reason, with the options below. Then record their answer as one line in `decisions.md`, so a resume knows it was given:

`D<n> | <date> | <what it answers> | continue or accept or stop | <note>`

At a design checkpoint the answer is `confirm` or `correct` instead of `continue` or `accept`, and a correction's note is the user's words, verbatim.

| Waiting on | `continue` | `accept` |
| --- | --- | --- |
| `Design checkpoint <k>`: the revision log's last entry is `R0:`, a `C<k-1>:` entry, or an `R<N>:` entry that reads `changes confirmed`, and no `checkpoint <k>` line answers it | `confirm`: dispatch the bar-raiser with `review round <N+1>`, N being the last round reviewed. | `correct`: dispatch the investigator with `revise for checkpoint <k>`, unless the revision log already has `C<k>:`; then put checkpoint k+1. |
| `R0: not answerable` | Once the user has amended the requirement doc, dispatch `round 0` again. | Not offered. |
| `Round <N> escalate`, or a `revise` or `reject-approach` in the budget's last round | The verdict counts as `revise`. Note `rounds through <N+2>`, then step 3. | The user approves over the bar-raiser: the verdict counts as `approve-with-risks`, the escalation paragraph or the round's open blocking objections travel as a residual risk, then step 4. |
| `Editorial check <k>` not approved | Dispatch the investigator with `respond to editorial check <k>`, unless the revision log already has `E<k>:`, then the bar-raiser with `editorial check <k+1>`. | Close as it stands, and report the finding as a residual risk. |
| `Amendment A<n> check <p>` escalates, or says `revise` when `<p>` is 2 or more | The verdict counts as `revise`: the investigator answers in one more pass, and the bar-raiser checks again. | The user approves over the bar-raiser: the verdict counts as `approve-with-risks`, the escalation paragraph travels as a residual risk, then the amendment's Close. |
| `A<n>` or `V<k>` reopens the design | Delete that pass's snapshot, note `rounds through <N+2>`, and dispatch the bar-raiser with `review round <N+1>` and `Reopened by:`. | Not offered. To decline the reopening, the user drops the fix or withdraws the amendment with another one: record `stop`. |

`stop` ends the loop where it is, and a resume leaves it there: it reports where the loop stopped and what is open, dispatches nothing, and does not run Close. So a design that was never approved is not exported, and when you record that `stop` its row in the root `README.md` goes back to `Scoped`; a later `continue` sets it to `Drafting` again. The loop starts again only when the user answers that stop anew, in a later decision line. A `stop` on a reopening is different: the design stays closed as it was approved, and a resume reads on past it.

One decision line answers one occurrence: a second escalation needs its own line.

## The design checkpoint

The user confirms the design's API, data model and data flow before the bar-raiser reviews it: after round 0, and again after any response whose `R<N>:` entry reads `changes confirmed`. It is numbered `checkpoint <k>` from 1 across the loop.

1. **Show the text.** Quote from `rfc-draft.md`, verbatim: the `### API` and `### Data model and storage` subsections, and the request flows, which are every `sequenceDiagram` block or, in a design with none, the Overview's paragraph and its `*Diagram:` line. From the second checkpoint on, quote only what changed since the last one the user saw, and say the rest is unchanged. Then list the key choices in what you quoted, at most eight lines, each with the alternative it beat in Alternatives Considered and the requirement IDs that force it, and last the two deep dives the Overview's roadmap names, with why each is the risk, so the user can swap one. Quoting is reading: you still write no design.
2. **Ask** the user to confirm it, or to correct any part in their own words. Record the answer in `decisions.md` as `D<n> | <date> | checkpoint <k> | confirm | <note>`, or `D<n> | <date> | checkpoint <k> | correct | <the user's words, verbatim>`, and commit.
3. **On `correct`:** dispatch the investigator with `revise for checkpoint <k>`. It revises `rfc-draft.md` to the correction and logs `C<k>:`. Then put checkpoint k+1, showing what changed. There is no cap: the checkpoint repeats until the user confirms. A correction the investigator reports as breaking a requirement goes to the user with the next checkpoint, with the `## Amendment` that would allow it.
4. **On `confirm`:** dispatch the bar-raiser with `review round <N+1>`, where N is the last round reviewed (0 after round 0).

A confirmed choice is the user's preference, not a requirement. The bar-raiser may still challenge it, and the investigator answers on the merits. When an accepted objection changes a confirmed choice, the `R<N>:` entry says `changes confirmed`, and the next checkpoint puts the change to the user before the next round.
