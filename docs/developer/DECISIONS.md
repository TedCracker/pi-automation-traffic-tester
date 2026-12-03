# Design decisions

A short, current distillation. Format: decision — why.

## Product
- Users are network engineers: plain words, presets and pass/fail — they should not need protocol knowledge.
- The app judges whether a link meets a protection or automation need; it does not replace relays or teleprotection test sets and claims no standards compliance.
- Built-in tests can be edited, hidden and reset; stored as the difference from the code default — updates keep improving untouched fields.
- Raspberry Pi 5, 64-bit Raspberry Pi OS only — one target to support. The official 5 A supply: a smaller one limits USB current.

## Architecture
- One app on every Pi, no fixed roles; every Pi reflects on port 20500 — nothing to set up at the far end.
- Serial ports, GOOSE and Mirrored Bits mode are claimed per test — a port cannot send and reflect for two users at once.
- Discovery with python-zeroconf plus add-by-IP — pure Python, and many radio links drop multicast.
- Remote control honours the password of the Pi being controlled.
- No build step in the UI; vendored uPlot; no web fonts — works on a Pi with no internet.
- Own generator in Python with `sendmmsg`/`recvmmsg` — no licence cost, no C compiler on the Pi.
- `dumpcap` as a supervised child for capture; capture filters starting with `-` are refused — never let user text become an option.
- The web app is not root; root actions go through fixed systemd units allowed by polkit.
- Updates: one signed `.ptt` format for USB and online; the helper verifies, installs, health-checks and rolls back.

## Measurement
- One-way figures only when both Pis follow the same time source; otherwise refused or shown as RTT/2, labelled an estimate. No GPS support.
- Jitter and latency use every unique packet, including late and reordered ones, in arrival order.
- Availability is counted per second of the sender's clock — loss per second needs no clock agreement.
- An outage is silence longer than max(3 send intervals, 20 ms) — below that is scheduling jitter on a Pi.
- Tune the USB-serial latency timer to 1 ms — the 16 ms default would swamp a 60 ms budget.
- Serial default speed 38400; "Automatic" picks USB-serial adapters only, never the Pi's own UARTs.

## Mirrored Bits
- Our own message formats, never claimed to be SEL's — the wire layout is not available to us.
- Two formats: Timed (default, every frame measured) and Real Mirrored Bits load (channel availability) — they answer different questions.
- A returned echo bit counts only after it holds — cellular links can replay old serial data.
- Real load follows documented SEL relay behaviour (`docs/research/SEL-MIRRORED-BITS.md`); older saved tests are pinned to the previous rules.
- Relay-based tests send at the relay's message rate, not back to back — filling the line is a stress test, not a realistic load.

## Process
- Flaky timing tests are fixed with a simulated clock, never by loosening thresholds or skipping — a check keeps meaning what it says.
- The real-time soak is opt-in (`MB_SOAK=1`) — it measures the build machine as much as the code.
