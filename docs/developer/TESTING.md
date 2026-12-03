# Testing

## Unit and integration tests
```bash
venv/bin/python -m pytest tests -q -rs
```
About 830 tests, 10-20 minutes on a fast PC. One test drives a real browser if the system `python3` has Playwright. No Raspberry Pi needed. `tests/conftest.py` turns off the always-on reflector, discovery and the network watchdog.
Optional tools: `socat` (virtual serial cable), `node` (form logic), `openssl`, `tcpdump`, Playwright for Python. Network-namespace
tests need passwordless `sudo`; see [AGENTS.md](../../AGENTS.md) for the `unshare` form. `MB_SOAK=1` adds the real-time soak.
Mirrored Bits timing tests use a simulated clock (`tests/mbsim.py`) so host load does not decide the result.

## End-to-end scripts (`scripts/`)
Each `e2e-*.sh` (or `e2e_*.py`) prints `CHECK name | pass/fail | evidence` lines and writes a log under `docs/`. Run them one at a
time: they use fixed ports. Most browser scripts need **system** `python3` with Playwright and Chromium
(`pip install playwright && playwright install chromium`), and the venv.

| Script | Covers | Needs |
|---|---|---|
| `e2e-local.sh` (`E2E_REVERSE=1` for the other direction) | two instances: serial, UDP, TCP drop/reconnect, profiles, export, netem, GOOSE, generator, PDF | `socat`; passwordless `sudo` for the raw/namespace parts |
| `e2e-full.sh` (`--arm64`) | unit tests plus the native suites in turn, one summary | what those suites need |
| `e2e-ui-sweep.sh`, `e2e-ui-review.sh`, `e2e-mobile-sweep.sh` | every screen and API read, short click paths, phone/tablet/desktop layout | Playwright |
| `e2e-theme.sh` | light/dark on every screen, real runs, PDF, serial capture | Playwright, `socat` |
| `e2e-newtest.sh`, `e2e-testlist.sh`, `e2e-testspage.sh`, `e2e-compare.sh`, `e2e-settings-peers.sh` | New test page, test list and info sheets, Run button regressions, compare/baseline, Settings | Playwright |
| `e2e_shell.py`, `e2e_instrument.py`, `e2e_genui.py`, `e2e_testset.py`, `e2e_workbench.py` | menu and transport bar, lamps, generator screen, test sets, sniffer workbench | Playwright |
| `e2e-aiguide.sh` | the in-app AI guide against the real screens | Playwright |
| `e2e-netfit.sh`, `e2e-serial-auto.sh` | outage/failover figures; auto serial port and the baseline set | Linux user namespaces (`unshare`), Playwright, `socat` |
| `e2e-netsplit.sh` | management traffic never uses the test port | passwordless `sudo` |
| `e2e-netcfg-ui.sh` | network card in a browser on a fake NetworkManager | Playwright |
| `e2e-netcfg.sh`, `e2e-sniff.sh`, `e2e-roles.sh` | real installer and network helper; real capture tools; three Pis | Docker (some privileged) |
| `e2e-update.sh` | publish, install, roll back, tamper refusal in systemd containers | Docker (privileged) |
| `e2e-image.sh` | boots the SD-card image in QEMU | Docker, an image from `scripts/pkg/build-image.sh` |

Some scripts and logs refer to the maintainer's private notes; that does not affect the checks.

## What only real hardware can show
Gigabit rates and NIC offloads, USB-serial / RS-485 adapters, link state on real ports, Wi-Fi monitor mode, radios and cellular,
clock sync between two Pis, systemd boot behaviour. Say so when a result comes only from simulation.
