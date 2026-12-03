# Open items (as of 1.14.0)

## Known bugs
- UDP reflector: when two Pis send to one Pi at once, a reply can go to the wrong sender (`transports.UdpTransport.read` keeps one peer per batch).
- After a restart a Pi can keep trying another Pi's old address; starting the test from the other end works around it.

- `tests/test_clean_venv_ws.py` has failed once with HTTP 422 and passed on reruns; cause unknown.

## Not built
- A real SEL Mirrored Bits codec (needs the published wire format or captures from a real device).
- Mirrored Bits trip messages on top of a continuous background stream, with latency and availability of the trips.
- DNP3 and Modbus request/response timing tests (the sniffer decodes both).
- Multi-service priority test (Y.1564 style) and MTU black-hole path check (SPEC section 17, items 2 and 6).
- GOOSE data sets shaped like real IED logical nodes; fault-event scenarios.
- Generator: C helper for higher small-packet rates, IPv6, VLAN stacks, custom payloads. Report e-mail.
- Sniffer: IPv6 detail decoding, more DNP3 object groups, live Wi-Fi beacon view.

## Not verified on hardware
- R-GOOSE and GOOSE against a real IED.
- Passive serial tap, inline tap with a second NIC, Wi-Fi monitor mode (USB adapters and built-in).
- "Automatic" serial port with several real adapters; the baseline set over a real direct cable.
- 24-hour and 7-day soaks; ready-made card image on every Pi model/OS; a wide range of real phones.

## Performance and measurement notes
- Generator on a Pi 5: large frames reach line rate; small frames are limited by the Python sender (roughly 150-170 thousand packets/s). The lamp says when the Pi is the limit.
- A capture running on the receiving Pi lowers generator receive capacity at very high packet rates.
- An SD card sustains about 20 MB/s of capture writing; use a USB drive for faster lines.
- One-way readings over Wi-Fi time sync can be off by a few ms.
- Limits taken from standards (IEC 61850-5, IEEE 1646, G.826) are example values written from memory: check the current editions.
- The AI guide check and some old screenshot scripts may lag the UI.
