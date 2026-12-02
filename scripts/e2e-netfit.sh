#!/bin/bash
# Spec 17 end to end inside a private user + network namespace (nothing outside this PC, nothing outside the namespace is reachable). Output -> docs/e2e-netfit-last.log
exec 9>/tmp/tt-test.lock; flock 9
cd "$(dirname "$0")/.." || exit 1
unshare -Urn python3 scripts/e2e_netfit.py 2>&1 | tee docs/e2e-netfit-last.log
exit ${PIPESTATUS[0]}
