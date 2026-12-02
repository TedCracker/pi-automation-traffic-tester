#!/bin/bash
# Auto serial port + 38400 default + "Ethernet + serial baseline" end to end inside a private user + network namespace (nothing outside this PC is
# reachable). Two app instances, a socat pty pair as the null-modem cable. Output -> docs/e2e-serial-auto-last.log
exec 9>/tmp/tt-test.lock; flock 9
cd "$(dirname "$0")/.." || exit 1
unshare -Urn python3 scripts/e2e_serial_auto.py 2>&1 | tee docs/e2e-serial-auto-last.log
exit ${PIPESTATUS[0]}
