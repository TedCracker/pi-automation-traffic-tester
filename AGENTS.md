# AGENTS.md — start here (for AI coding tools and new developers)

## What this is
**Pi Automation Traffic Tester** turns two or more Raspberry Pi 5s into a network / serial-link tester for utility protection and
automation links: trip-message round-trip delay, jitter and loss over serial, UDP, TCP and GOOSE; a Mirrored-Bits-style channel
emulator; a traffic generator with availability/outage figures; a packet and serial sniffer; stored results, comparison and PDF
reports. Every Pi runs the same app (Python, FastAPI) with a browser UI (plain ES modules, no build step). The users are **network
engineers, not automation engineers**: plain words, pass/fail, one obvious next action. This file describes version 1.14.0.

## Code map
Entry points: `python -m traffic_tester` (`traffic_tester/__main__.py`) → `server.create_app(data_dir)` (`server.py`: every REST
route, `/ws/live`, static files). Installer: `scripts/install-pi.sh`.

| Path (under `traffic_tester/`) | Responsibility |
|---|---|
| `server.py` | FastAPI app, `AppState`, password gate, routes |
| `runmgr.py` | one test at a time; legs, persistence, live events, bad-link simulation |
| `plan.py`, `orchestrate.py`, `remote.py` | From/To/Direction → legs; check and prepare the Pis; run a sender on another Pi |
| `engine.py`, `frames.py`, `metrics.py` | trip-test sender/responder, wire format, statistics and pass/fail |
| `transports.py`, `factory.py`, `goose.py` | serial / UDP / TCP / GOOSE transports; building one from a profile; "auto" serial port |
| `reflector.py` | always-on echo (UDP + TCP 20500); per-test claims on serial ports and interfaces |
| `peers.py`, `clock.py` | mDNS discovery + add-by-IP, which Pi serves time |
| `profiles.py`, `apps.py`, `fitness.py` | test schema (pydantic), built-in presets, application library, fitness-for-purpose presets |
| `store.py` | SQLite (`<data-dir>/traffic-tester.db`): profiles, sessions, runs, messages, intervals, settings; migrations |
| `mbemu/` | Mirrored Bits emulator (below) |
| `mbrun.py` | glue between a test profile and the emulator |
| `gen/` | traffic generator: `node.py` senders/receivers, `run.py` orchestration + verdict, `net.py` sendmmsg/recvmmsg, `proto.py` packet format, `avail.py` availability/outages, `testset.py` utility test sets |
| `sniff/` | capture (`dumpcap`/`tcpdump`, serial tap), decoders (DNP3, Modbus, GOOSE, SNMP, IEC 104, PTP), display filter, workbench, pcapng, built-in Wi-Fi (Nexmon) helper |
| `compare.py`, `baseline.py`, `marks.py`, `report.py` | job info, side-by-side compare, baselines, the "Ethernet + serial baseline" set, marks, PDF |
| `radio.py`, `repeats.py`, `health.py`, `system.py` | radio facts / data use, scheduled repeats, "is the Pi the limit?" lamp, host helpers (ports, clock, USB, netem) |
| `netcfg/`, `update/` | Wi-Fi / Ethernet settings; signed `.ptt` updates. `update/netops.py` and `update/helper.py` run **as root**, standard library only |
| `aiguide/` | the in-app `/ai-guide`, `/ai-guide.txt`, `/llms.txt` (for an AI sidebar *operating* the app, not for developing it) |
| `changelog.py` | parses `CHANGELOG.md` (About page, update notes) |
| `static/` | the web UI. `index.html`, `app.js` (routing), `state.js` (shared state + WebSocket), `ui.js` (helpers). Screens: `home.js`, `setup.js` (test list), `newtest.js`, `run.js` + `monitor.js`, `mblive.js`, `results.js`, `compare.js`, `generator.js`, `testset.js`, `sniffer.js`, `config.js` + `network.js` / `peers.js` / `update.js`. Look: `style.css`, `instrument.css`, `goose.css` (loaded last), `theme.js`. `vendor/uPlot` is the only library |

Elsewhere: `tests/` (pytest), `scripts/` (installer, packaging, `e2e_*.py` browser/system tests), `docs/`.

### Mirrored Bits emulator (`traffic_tester/mbemu/`)
- `status.py` — **the ROK logic**. `class Channel`: `good()`, `bad()`, `attention()`, `tick()`, `_rok_up()`, `_rok_down()`; ROK, RBAD,
  CBAD, LBOK. `class Settings`: `rok_n` (good messages needed to re-assert, default 2), `late_limit_ns()` (gap that drops ROK),
  `realism` (`sel` or `legacy`). `class RxBits`: pickup/dropout counts and fail states. Pure logic: time is passed in.
- `engine.py` — one `Emulator` per end: send loop, receive validation, calls into `Channel`, SEL-style attention/re-sync, echo round trip.
- `codec.py` — `SimCodec` (4 characters, "Real Mirrored Bits load") and `TripCodec` (19-byte numbered, time-stamped frame, "Timed").
- `links.py` (serial/UDP/TCP/in-process), `impair.py`, `io.py` (virtual/GPIO contacts), `pairing.py`, `registry.py`, `relays.py` (relay-model rates and defaults).

Spec: `docs/MIRRORED-BITS-SPEC.md` (its "Notes" at the end say where `sel` behaviour replaces §3-5: **don't "fix" the code back**); relay behaviour and sources: `docs/research/SEL-MIRRORED-BITS.md`.

## Set up and run without any Pi
Linux, Python 3.10+. The venv **must be named `venv`** in the repo root (some tests and scripts expect it).
```bash
sudo apt install -y python3-venv socat tcpdump openssl iproute2     # nodejs is optional (one JS test)
python3 -m venv venv && venv/bin/pip install -r requirements-dev.txt
TT_NO_DISCOVERY=1 TT_NO_NET_WATCHDOG=1 venv/bin/python -m traffic_tester --host 127.0.0.1 --port 8080 --data-dir ./data
```
Open http://127.0.0.1:8080. `--data-dir` matters: the default `/var/lib/traffic-tester` is the installed location.
Two instances + a virtual serial cable (the no-hardware lab): **`docs/developer/LAB.md`**.

## Tests
```bash
venv/bin/python -m pytest tests -q          # ~830 tests, 10-20 min on a fast PC (real timers, socat ptys); give it a long timeout
venv/bin/python -m pytest tests/test_mb_sel.py -q       # one file while you work
```
- `tests/test_tests_page_ui.py` drives a real browser when the **system** `python3` has Playwright (not in `requirements-dev.txt`); it can be slow, `--deselect` it while iterating.
- Inside `unshare` there is no internet, so the clean-venv WebSocket test (`tests/test_clean_venv_ws.py`) skips.
- The browser test and the `e2e` scripts rewrite files under `docs/screenshots/` and `docs/`: don't commit those by accident (`git status`).
- Missing tools skip their tests (`socat`, `node`, `openssl`, `tcpdump`, Playwright). `-rs` lists what was skipped and why.
- Needs root-like rights: network-namespace tests skip without passwordless `sudo`. Some loopback-bound-socket tests only run inside
  `unshare -Urn bash -c 'ip link set lo up; venv/bin/python -m pytest tests -q'` (also isolates the run from your real network).
- `MB_SOAK=1` adds the real-time Mirrored Bits soak (quiet machine only; `MB_SOAK_S` seconds per baud).
- No test needs a Raspberry Pi. Browser and system tests (`scripts/e2e*.sh`) are separate: `docs/developer/TESTING.md`.
- Timing tests react to a loaded host: rerun a lone failure on a quiet machine, but fix the cause; never loosen the check.

## Versions and releases
- The version is `__version__` in `traffic_tester/__init__.py`.
- `CHANGELOG.md` is user-facing and is the source for About, update notes and release notes. Newest first, `## X.Y.Z — YYYY-MM-DD`,
  one `- ` bullet per change in plain English. Work not yet released may go under a top `## Unreleased` heading (the parser ignores it);
  rename it at release. `tests/test_changelog.py` requires an entry for the current version, with a date.
- `scripts/publish-update.sh` bumps the version, runs the tests, builds and **signs** a `.ptt` bundle and pushes it to a releases
  repository. It is wired to the maintainer's private channel and key: a fork needs its own (`scripts/release-keys.py`,
  `TT_RELEASES_REMOTE`, the public key in `update/pubkey.py`). Without that, update a Pi by re-running `sudo bash scripts/install-pi.sh`.
- Do not release, publish or change a real device unless the person you work for asks.

## Rules
1. **Saved tests keep their meaning.** When a default or behaviour changes, pin the old behaviour into stored tests once, in
   `store._migrate()`, like `_pin_old_mirrored_codec`, `_pin_old_mb_realism`, `_pin_old_mb_rate`. Edited built-ins are stored as a
   difference from the code default, so a new default reaches them unless pinned.
2. **Never claim SEL wire compatibility.** Both Mirrored Bits formats are our own, emulator-to-emulator only. Do not invent a layout and
   label it SEL. The UI, PDF and docs say so; keep it that way.
3. **"Timed" is not "Real Mirrored Bits load".** Timed (`codec="trip"`, default) measures every frame's round trip. Real load
   (`codec="sim"`) shows whether the channel stays up. They have different rules (SEL behaviour applies to `sim` only); say which one a number came from.
4. **Honest measurements.** One-way figures need a shared clock, otherwise they are RTT/2 and labelled an estimate. Standard-based
   limits are labelled "example target". Say when the Pi, not the link, was the limit. No compliance claims.
5. **Keep tests green; never weaken a check** (no loosened thresholds, new skips or deleted asserts to make a run pass). Add a test with each fix.
6. **UI:** light and dark (dark default; use the CSS variables, not literal colours); printing and PDF stay light; phone first (no
   sideways scroll, touch targets ≥ 44 px); paths are worded "From → To / Swap / Both ways" (`tests/test_no_roles_wording.py`).
   Vendor any asset: the app must work with no internet.
7. **Keep the descriptions true:** UI labels changed → update `aiguide/content.py`; behaviour changed → `docs/SPEC.md`, `CHANGELOG.md`.
8. **No fixed roles:** every Pi is the same; a test says who sends and who reflects. `--role` is accepted and ignored.
9. **Privilege:** the web app is not root. Root work goes through `netcfg/client.py` → systemd → `update/netops.py` (stdlib only, validate every input).
10. **No secrets in the repository** (signing keys, passwords, real addresses or site names).
11. **Keep the roadmap in step:** every release and every roadmap change updates `docs/ROADMAP.md` in the same commit.

## Design decisions (one line each; more in `docs/developer/DECISIONS.md`)
- Python threads for engines, asyncio only for the web layer — simple, and fast enough with batched socket calls.
- One app on every Pi with an always-on reflector — nothing to set up at the far end.
- Own generator (no Ostinato/TRex) — licence cost and no C compiler needed on the Pi.
- Capture is `dumpcap` as a child process — never per-packet Python on the capture path.
- Built-in tests = code defaults + stored user differences — updates improve untouched fields; Reset is trivial.
- Updates are Ed25519-signed bundles installed by a root helper with health check and rollback.

## Known limits and open items
What to work on next: **[docs/ROADMAP.md](docs/ROADMAP.md)**.

Summary (details: `docs/developer/TODO.md`): UDP reflector can answer the wrong sender when two Pis send to one at once
(`UdpTransport.read` keeps one peer per batch); no real SEL codec; R-GOOSE not verified against an IED; no DNP3/Modbus timing tests;
generator small-packet rate is limited by the Pi's CPU; several hardware paths are only simulated.

## Where to read more
`README.md`, `INSTALL.md` · `docs/developer/` (ARCHITECTURE, LAB, TESTING, DECISIONS, TODO) · `docs/SPEC.md` (formal spec; older
sections can lag the code, the code and `CHANGELOG.md` win) · `docs/DETAILS.md` · `docs/INSTALL-PI.md` · `docs/MIRRORED-BITS-SPEC.md` · `CHANGELOG.md`.
