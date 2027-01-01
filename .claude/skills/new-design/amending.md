# Amending after approval

Read by the lead when the user amends a requirement after a round has approved, and on a resume that finds an amendment pass or check pending.

Once a round approves, an amendment the user makes gets a scoped edit, not a reopened loop. Append it to `requirements.md` headed `## Amendment <date> (after approval)`. It is `A<n>`, the doc's n-th `## Amendment` section.

1. **Snapshot.** Copy `rfc-draft.md` to `rfc-draft.pre-A<n>.md`. The bar-raiser checks the pass against it.
2. **Pass.** Dispatch the investigator with `amendment A<n> pass 1`. It edits only what the amendment touches and logs `A<n>.1:`, naming every section it edited. If honoring the amendment needs more, it edits nothing and logs `A<n>.1: reopens the design`: the loop waits for the user.
3. **Check.** Dispatch the bar-raiser with `amendment A<n> check 1`. It appends `## Amendment A<n> check 1` to `review-ledger.md`, ending in a `Verdict:` line. On `revise`, the investigator answers in pass 2 and the bar-raiser checks again; the second check lands approve, approve-with-risks, or escalate. An `escalate` waits for the user, and so does a `revise` from the second check on.
4. **Close.** Run Close and delete the snapshot. An edit this small gets no second editorial pass.
