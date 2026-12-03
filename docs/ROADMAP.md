# Roadmap

What is being worked on and what may come next. No dates and no promises: order can change.
Released changes are in [CHANGELOG.md](../CHANGELOG.md); known bugs and unverified hardware in [developer/TODO.md](developer/TODO.md).

## Now (in progress)
- **Serial-line tuning for trip traffic over cellular radios** — a trip result is only as good as the serial path under it.

## Next
- **Fix: UDP reflector with two senders at once** — a reply can go to the wrong Pi, which spoils both results.
- **Mirrored Bits trip-over-background test** — real trip pulses on a continuous stream: how many arrived, how late, any false trips.
- **Real-time Mirrored Bits soak coverage** — automated tests now check timing on a simulated clock; real-time speed needs its own check.
- **Verify the automatic serial port and the baseline set on real hardware** — so far only tried with simulated links.

## Later
- **GOOSE data sets shaped like real IED logical nodes** — test frames should match the size and content of the real traffic.
- **GOOSE fault scenarios** (overcurrent, earth fault, breaker failure) — real events change state several times in a burst.
- **GOOSE subscriber monitor with a "stale" (time allowed to live) alarm** — shows when a real IED's messages stop on time.
- **Passive serial-sniffer tap, verified** — needs tap hardware; watching a live serial link without being part of it.
- **DNP3 and Modbus request/response timing tests** — the sniffer decodes both, but no test judges their timing.
- **Serial trip running together with IP load** (risky: two engines at once, timing) — answers whether other traffic delays a trip.
- **Capture during a test, kept with its result** — the packets behind a failure would be at hand.
- **Change a generator rate during a run** (timing risk) — find a link's limit without restarting.
- **Link counters on Home while idle** — see the link's state before starting anything.

## Ideas
- **Real SEL Mirrored Bits codec** — needs the wire format or captures from a real device; today's formats are emulator-to-emulator only.
- **Both directions on one chart** — an uneven link is obvious at a glance.
- **Amber "marginal" note when a pass is within 10 % of its limit** — a thin pass is worth a second look.
- **Live event log for every test kind** — when the link was lost, when it came back.
- **Send saved tests to the other Pis** — set up once, use everywhere.
- **Multi-service priority test and MTU black-hole check** — common causes of "it passed on the bench".
- **Replay a sniffer capture as traffic** — test with the site's own traffic.
- **Higher small-packet rates, IPv6 and VLAN stacks in the generator** — today the Pi's CPU is the limit.

## Recently shipped
- **1.14.3** — every delay, rate and limit says what it measures (RTT or one-way with direction, window, unit).
- **1.14.2** — one theme switch (top of the screen); the duplicate Light / Dark knob on Home is gone.
- **1.14.1** — fewer, clearer built-in tests; a restarted Pi finds the other again; Pi clocks stay in step, with warnings.
- **1.14.0** — new look in light and dark, test library, SEL relay-model presets, closer SEL channel behaviour.
- **1.13.0** — "Fitness for purpose" tests, availability and outage figures, failover test, automatic serial port.
- **1.12.3** — Mirrored Bits tests default to the Timed format: every message's round trip is measured.
- **1.12.2** — correct Mirrored Bits round trip over links that replay old serial data.
- **1.12.1** — fixed dead taps on the Tests list; a clear Run button on each test page.
