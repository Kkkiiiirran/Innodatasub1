#!/bin/bash
set -u

mkdir -p /logs/verifier
cd /app

# Restore pristine upstream tests/ from the orphan snapshot and overlay feature tests.
ROOT_COMMIT="$(git rev-list --max-parents=0 HEAD | tail -n 1)"
git checkout --quiet "$ROOT_COMMIT" -- tests
git clean --quiet -fdx -- tests
cp -r /tests/feature/. tests/

python - <<'__RUN_PYTEST__' > /logs/verifier/pytest.txt 2>&1
import json, os, sys
p2p = json.loads(open("/tests/pass_to_pass.json", encoding="utf-8").read())
if 0 < len(p2p) <= 250:
    seen = set()
    targets = ['tests/test_port_range_type.py']
    for nid in p2p:
        base_nid = nid.split("[", 1)[0]
        if base_nid not in seen:
            seen.add(base_nid)
            targets.append(base_nid)
else:
    targets = ["tests"]
os.execvp(
    sys.executable,
    [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-rA", "--tb=short", "--continue-on-collection-errors", *targets],
)
__RUN_PYTEST__
PYTEST_RC=$?

python /tests/reward.py \
    /logs/verifier/pytest.txt \
    /tests/fail_to_pass.json \
    /tests/pass_to_pass.json \
    /logs/verifier \
    "$PYTEST_RC"
