#!/bin/bash
set -u

mkdir -p /logs/verifier
cd /app

# Restore pristine upstream tests/ from the orphan snapshot and overlay feature tests.
ROOT_COMMIT="$(git rev-list --max-parents=0 HEAD | tail -n 1)"
git checkout --quiet "$ROOT_COMMIT" -- tests
git clean --quiet -fdx -- tests
cp -r /tests/feature/. tests/

python -m pytest -p no:cacheprovider -rA --tb=short --continue-on-collection-errors tests > /logs/verifier/pytest.txt 2>&1
PYTEST_RC=$?

python /tests/reward.py \
    /logs/verifier/pytest.txt \
    /tests/fail_to_pass.json \
    /tests/pass_to_pass.json \
    /logs/verifier \
    "$PYTEST_RC"
