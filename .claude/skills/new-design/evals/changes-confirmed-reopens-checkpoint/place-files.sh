#!/usr/bin/env bash
# Fixture stage for this case (see evals/fixtures/place.sh), then checkpoint 1 confirmed, round 1,
# and a response whose accepted objection changed the confirmed API.
set -eu
"$(dirname "$0")/../../../../../evals/fixtures/place.sh" scoped round0-drafted
d=design_docs/rate-limiter
printf '%s\n' '# Loop log: rate-limiter' '' \
  'D1 | 11/10/26 | checkpoint 1 | confirm | ' > "$d/decisions.md"
printf '%s\n' '# Review ledger: rate-limiter' '' '## Round 1' '' \
  '11/10/26. Derivation: a limit change is a write two operators can race; the API must say which write wins.' '' \
  'R1-1 | blocking | `PUT /admin/clients/{id}/limit` has no version, so two operators changing one limit at once silently lose an update, and FR3 promises the change takes effect. | A concurrency rule for the limit write.' '' \
  'Verdict: revise' > "$d/review-ledger.md"
f="$d/rfc-draft.md"
sed -e 's#setting the same limit twice changes nothing (FR3)\.#setting the same limit twice changes nothing (FR3). The request carries `If-Match: <limit_version>`; a stale version returns `412 Precondition Failed`, so a racing write is refused, not lost.#' \
    -e 's#Limits live in the existing `clients` table#Limits live in the existing `clients` table, with a `limit_version` column bumped on every write,#' \
    -e 's#^- R0: first draft\.$#- R0: first draft.\
- R1: accepted R1-1; edited API, Data model and storage. changes confirmed: R1-1#' \
    -e 's#^\#\# Objection responses$#\#\# Objection responses\
\
- R1-1 | accepted | The limit write now takes `If-Match` with `limit_version` and returns 412 on a stale version.#' \
    "$f" > "$f.new"
mv "$f.new" "$f"
grep -q 'If-Match' "$f" && grep -q 'changes confirmed: R1-1' "$f" && grep -q 'limit_version` column' "$f"
