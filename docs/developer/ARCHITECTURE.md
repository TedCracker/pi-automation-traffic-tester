# Architecture

Version 1.14.0. Start with [AGENTS.md](../../AGENTS.md); formal detail is in [SPEC.md](../SPEC.md).

## Data flow
```
Browser (phone / laptop)
  │  HTTP /api/*  +  WebSocket /ws/live            (no build step, no CDN: traffic_tester/static/)
FastAPI + uvicorn  (server.py)
  ├─ RunManager (runmgr.py): one test at a time
  │    ├─ trip test ──── plan.py → orchestrate.py → engine.Tester thread ── transports (serial / UDP / TCP / GOOSE)
  │    │                                            remote.RemoteTester when another Pi is the sender
  │    ├─ Mirrored Bits ─ mbrun.py → mbemu.Emulator ── mbemu/links (serial / UDP / TCP)
  │    ├─ generator ──── gen/run.py → gen/node.py on each Pi (own node directly, others over HTTP)
  │    └─ sniffer ────── sniff/session.py → dumpcap / tcpdump child, or sniff/serialtap.py
  ├─ Reflector (reflector.py): always answers; claims serial ports / interfaces per test
  ├─ Peers (peers.py): mDNS + manual list, HTTP clients to the other Pis
  ├─ Store (store.py): SQLite
  └─ report.py (PDF), CSV / JSON / ZIP export, copy to a USB drive
```

An engine thread produces events (per message, per interval, state changes). The run manager stores them and the server pushes
throttled live updates to browsers. When the WebSocket is down the UI polls instead.

## One test between two Pis
1. The Pi whose page you use is the **controller**. `POST /api/runs`.
2. `plan.py` turns From / To / Direction into one or two **legs** ("this Pi sends, that Pi reflects").
3. The controller checks every Pi taking part and prepares the reflecting end through that Pi's API (`/api/peer/reflect/ensure`).
4. A `HELLO` exchange on the test port pairs the ends; then the sender runs. The reflector echoes each frame (`frames.py`).
5. Results are stored on the controller; claims on the far Pi are released, also after a failure or Stop.

Generator runs use `/api/gen/node/*` on each Pi. Test traffic never goes through the web API.

## Processes on an installed Pi
`scripts/install-pi.sh` creates:

| Unit | Runs as | Job |
|---|---|---|
| `traffic-tester.service` | user `traffic-tester` | the app (`/opt/traffic-tester/venv/bin/python -m traffic_tester`), with only the network and scheduling capabilities |
| `traffic-tester-update.service` | root, one-shot | installs a verified update; applies network and clock changes the app requests (polkit allows starting exactly this) |
| `traffic-tester-netwatch.service` | root | brings the Pi's access point up when it has no network at all |
| `traffic-tester-firstboot.service` | root | ready-made card image only |
| `tt-wifi-helper@<command>.service` | root | built-in Wi-Fi monitor mode (optional) |

Paths: app `/opt/traffic-tester`, data `/var/lib/traffic-tester` (database, captures, app log), settings
`/etc/traffic-tester/config.env`. The root helpers run a root-owned copy of their code.

## Ports
| Port | Use | When |
|---|---|---|
| TCP 8080 | web UI and control API (`--port` / `TT_PORT`) | always |
| UDP + TCP 20500 | always-on reflector | always (configurable) |
| UDP 5353 | mDNS discovery (`_pitester._tcp`) | always |
| 20600 and up | generator data | during a test |
| UDP 102, EtherType 0x88B8 | R-GOOSE, GOOSE | during a test |

Only `GET /api/status` and `GET /api/peer/info` are open when a web password is set.

## Data model
SQLite tables: `profiles` (saved tests; built-ins carry `preset_key` and `override_json`), `sessions`, `runs` (profile snapshot,
`summary_json`, verdict; two-direction tests share `group_id`), `messages`, `intervals`, `gen_intervals`, `settings`. Schema changes
are additive, in `Store._migrate()`.
