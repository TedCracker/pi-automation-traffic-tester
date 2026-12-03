# The no-hardware lab: two "Pis" on one Linux machine

Two copies of the app with different ports and data folders behave like two Pis. A `socat` pseudo-terminal pair stands in for the
null-modem cable; loopback stands in for the Ethernet cable. Needs `socat` and the venv from [AGENTS.md](../../AGENTS.md).

## Start (three terminals, in the repository root)
```bash
# 1. the "serial cable"
socat pty,raw,echo=0,link=/tmp/ttA pty,raw,echo=0,link=/tmp/ttB

# 2. and 3. the two instances
export TT_NO_DISCOVERY=1 TT_NO_DEFAULT_REFLECTOR=1 TT_NO_NET_WATCHDOG=1 TT_ASSUME_SYNCED=1
TT_EXTRA_SERIAL_PORTS=/tmp/ttA venv/bin/python -m traffic_tester --host 127.0.0.1 --port 8080 --data-dir /tmp/tt-a
TT_EXTRA_SERIAL_PORTS=/tmp/ttB venv/bin/python -m traffic_tester --host 127.0.0.1 --port 8081 --data-dir /tmp/tt-b
```
(Run the `export` line in both app terminals.)

## Join them
```bash
J='Content-Type: application/json'
curl -X PUT  -H "$J" -d '{"name":"alpha"}' http://127.0.0.1:8080/api/pi
curl -X PUT  -H "$J" -d '{"name":"bravo"}' http://127.0.0.1:8081/api/pi
curl -X POST -H "$J" -d '{"host":"127.0.0.1:8081"}' http://127.0.0.1:8080/api/peers
```
Now open http://127.0.0.1:8080 and run a test to **bravo**. Serial port "Automatic" picks each instance's end of the pair.
The same from the command line:
```bash
curl -X POST -H "$J" http://127.0.0.1:8080/api/runs -d '{"profile":{"name":"lab","transport":"serial","frame":"compact",
  "duration_s":5,"interval_ms":50,"idle_gaps_s":[],"dest":{"pi":"bravo"}}}'
curl http://127.0.0.1:8080/api/runs/1          # status, verdict, summary
```

## The switches
| Variable | Effect |
|---|---|
| `TT_NO_DEFAULT_REFLECTOR=1` | two instances on one machine would both want port 20500; a test claims what it needs instead |
| `TT_NO_DISCOVERY=1` | no mDNS; add the other instance by address |
| `TT_NO_NET_WATCHDOG=1` | never try to touch the network settings |
| `TT_ASSUME_SYNCED=1` | one machine, one clock: allow one-way figures |
| `TT_EXTRA_SERIAL_PORTS=a:b` | list pseudo-terminals as serial adapters |
| `TT_TEST_HOOKS=1` | let a test ask the reflector to delay or drop messages |
| `TT_NET_FAKE=1` | network settings act on a fake NetworkManager |
| `TT_USB_DIR=dir` | treat a folder as a USB flash drive |

These are for development only. Never set them on a field device.

## Raw sockets, netem and network namespaces
GOOSE L2, raw IP streams, capture and the bad-link simulator need network capabilities. Without root, a private user + network
namespace gives them for a throw-away network: `unshare -Urn bash`, then `ip link set lo up` and start `socat` and both instances
inside it (use `curl` from the same shell; a browser outside cannot reach it).

## What this cannot show
Real radios or cellular links; two CPUs and two clocks; real USB-serial adapters (latency timer, line errors, unplugging); a
pseudo-terminal does not pace bytes at the baud rate, so serial delays and line load are not real; link up/down on a real port;
the Pi's Wi-Fi, systemd units, installer and NetworkManager. Quote performance figures only from real hardware.
