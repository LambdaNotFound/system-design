#!/usr/bin/env bash
# Fixture stage for this case (see evals/fixtures/place.sh), plus the user's checkpoint correction.
set -eu
"$(dirname "$0")/../../../../../evals/fixtures/place.sh" scoped round0-drafted
printf '%s\n' '# Loop log: rate-limiter' '' 'D1 | 11/10/26 | checkpoint 1 | correct | Change a limit with PATCH /admin/clients/{id} and a limit field in the body, not a PUT on a /limit subresource.' > design_docs/rate-limiter/decisions.md
