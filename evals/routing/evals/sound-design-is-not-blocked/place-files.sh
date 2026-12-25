#!/usr/bin/env bash
# The approved delivery-service design, with its loop history taken out (see evals/fixtures/place.sh).
set -eu
"$(dirname "$0")/../../../../evals/fixtures/place.sh" delivery-reviewed
d=design-doc/delivery-service
awk '/^<!-- loop state below: not part of the RFC -->$/{exit} {print}' $d/design.md > $d/rfc.md
