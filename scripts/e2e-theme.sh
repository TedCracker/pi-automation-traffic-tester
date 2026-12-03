#!/bin/bash
# Light / dark theme + every screen in both themes, desktop and phone, with real runs, PDFs and a serial capture. Output -> docs/e2e-theme-last.log
exec 9>/tmp/tt-test.lock; flock 9
cd "$(dirname "$0")/.." || exit 1
[ -x venv/bin/python ] || { python3 -m venv venv && venv/bin/pip install -q -r requirements-dev.txt; }
python3 scripts/e2e_theme.py 2>&1 | tee docs/e2e-theme-last.log
exit ${PIPESTATUS[0]}
