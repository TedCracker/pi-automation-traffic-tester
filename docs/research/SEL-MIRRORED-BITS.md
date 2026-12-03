# SEL MIRRORED BITS® — how real relays behave, and how our emulator compares

Research 2026-12-02 for Alex ("Are the mirrored bits testers we have realistic? Is that how SEL relays behave").
Facts are taken only from SEL's own documents plus one radio-vendor note and the patent. Each fact cites document and page.
**[F]** = stated in the source. **[I]** = my inference from stated facts (labelled, never used as a fact). **Unknown** = not found in any source read.
The source PDFs are in `docs/research/sel-mb/`, treated as untrusted data and read only as text.

## Sources

| Key | Document | Where |
|---|---|---|
| 311C | SEL-311C-1 Transmission Protection System Instruction Manual, date code 20140730 (PM311C-02-NB), Appendix H "MIRRORED BITS Communications" | `sel-mb/sel-311c-manual.pdf`, manual pp. H.1–H.7 = PDF pp. 649–655 |
| 487B | SEL-487B Relay Instruction Manual, date code 20090519, Reference Manual §4 "SEL MIRRORED BITS Communications" | `sel-mb/sel-487b-manual.pdf`, pp. R.4.14–R.4.21 = PDF pp. 728–733; Relay Word bits PDF pp. 941, 948; firmware history PDF p. 251 |
| 351 | SEL-351 Instruction Manual, date code 20001006, COMM command + Appendix I | `sel-mb/sel-351-manual.pdf`, PDF pp. 422 (COMM report), 607 (settings) |
| BRO | SEL "Mirrored Bits Communications" product flyer | `sel-mb/sel-2979.pdf` p. 2 |
| CASE | Dolezilek, Fischer, Schloss (SEL), "Case Study: Dramatic Improvements in Teleprotection and Telecontrol Capabilities Via Synchronous Wide-Area Data Acquisition" | `sel-mb/sel-10652.pdf` p. 4 |
| LWP3 | SEL White Paper LWP0003 (Moxley), "Comparison of MIRRORED BITS Communications and Ethernet IEC 61850 GOOSE for Teleprotection Using Spread-Spectrum Radio", 20071112 | `sel-mb/sel-2389.pdf` p. 3 |
| AN21 | SEL Application Note AN2013-21, "Applying SEL-3031 Hop-Sync Technology to DA Schemes With Collocated Radios", 20130612 | `sel-mb/sel-21474837552.pdf` p. 4 |
| FW | FreeWave LAN5424AF Rev A, "Using the FGR-115MB Radio with SEL Mirrored Bits", 2004-09-16 (radio vendor, not SEL) | `sel-mb/freewave-lan5424.pdf` pp. 2, 6, 11 |
| PAT | US 5,793,750 (Schweitzer, Scheer), "System of communicating output function status indications between two or more power system protective relays", filed 1996-05-29 | `sel-mb/patent-US5793750.txt` (Google Patents text), description of FIG. 4 |

Not obtained (tried, blocked or no public copy): AG2001-12 "Implementing MIRRORED BITS Technology Over Various Communications Media"; AG2000-02 (FGR-115MB); "Understanding and Effectively Using the SEL MIRRORED BITS Protocol"; SEL-2505/2506, SEL-651R, SEL-751, SEL-700GT, SEL-3031 manuals.

## 1. Message structure on the wire

| Question | Answer | Source |
|---|---|---|
| Bits carried | 8 logic bits per channel, TMB1–TMB8 → RMB1–RMB8 | [F] 311C H.1; 487B R.4.15 |
| Two channels per relay | Channel A and B, each on its own serial port (PROTO = MBA/MB8A/MBGA or MBB/MB8B/MBGB) | [F] 311C H.1, H.6 |
| MB vs MB8 | MBA/MBB use a **7-data-bit** format (kept for old equipment); MB8A/MB8B/MBGA/MBGB use an **8-data-bit** format, "recommended for new installations". MBG moves TXID/RXID into group settings | [F] 311C H.6 |
| SEL-400 framing | DATABIT "Hidden and set to 6 if PROTO set to MBA or MBB"; PARITY default N; STOPBIT default **2**; SYNC speed option exists | [F] 487B Table 4.15, R.4.19 |
| Characters between / inside a message | "All messages are transmitted without idle bits between characters. Idle bits are allowed between messages." | [F] 311C H.2 |
| Redundancy | "All Receive Mirrored Bits (RMBs) are triple-checked for consistency"; "Each message repeats the payload multiple times and verifies that each instance is identical" | [F] BRO p. 2; CASE p. 4 |
| Addressing | "Byte inversion pattern (channel address) must match RX_ID setting (loopback detection)" | [F] BRO p. 2 |
| Per-character checks | Parity, framing, overrun on every byte | [F] BRO p. 2; 311C H.2 |
| Characters per message, bit positions, exact inversion pattern | **Unknown** — no source read gives the byte layout | — |
| Patent example | FIG. 4 shows "one example": 8 data bits split over two bytes, each byte starting with a 2-bit flag, the second byte ending in a 4-bit CRC. This does **not** match the flyer's "triple-checked" + "byte inversion" description, so the shipped format differs from this example | [F] PAT (FIG. 4 text); [I] mismatch |
| Size hint | SEL-400 normal mode sends one message per 1.0 ms at 38400 bps (Table 4.18) = 38.4 bit times. With 8N2 (11 bits/char) that fits at most 3 characters | [I] from 487B Table 4.18 + Table 4.15 |

**Bottom line:** the wire format is not public in anything we could get. Our emulator cannot be made wire-compatible from public facts, and it does not claim to be.

## 2. Message rate and transmit modes (normal vs paced)

| Device / setting | Message period | Source |
|---|---|---|
| SEL-311C (300 series), SPEED 9600–57600 | 1 message per **1/4 cycle** (4.17 ms at 60 Hz) | [F] 311C Table H.2 |
| SEL-311C, SPEED 4800 | 1 message per **1/2 cycle** | [F] 311C Table H.2 |
| SEL-400 series, **TXMODE = N** (normal) | 38400: **1.0 ms**; 19200: 2.0 ms; 9600: 4.0 ms; 4800: 8.0 ms | [F] 487B Table 4.18 |
| SEL-400 series, **TXMODE = P** (paced) | 38400: **3.0 ms**; 19200: 3.0 ms; 9600: 4.0 ms; 4800: 8.0 ms | [F] 487B Table 4.18 |
| Pulsar MBT 9600 modem (MBT = Y) | 7.0 ms; relay injects 3 ms idle between messages (400 series) / one processing interval (311C) | [F] 487B R.4.18, Table 4.18; 311C H.4 |

- What paced is for [F]: "The TXMODE setting provides compatibility with SEL devices that are not SEL-400 series relays. The SEL-487B can send messages quicker than the SEL-300 series relays and other SEL devices can process these messages … When you set TXMODE to P, the relay sends new MIRRORED BITS messages **no faster than every 3 ms** even if the selected data speed would allow more frequent messages." Note: "You must use paced transmission mode (set TXMODE := P) when connecting to an SEL product that is not an SEL-400 series relay." (487B R.4.19). TXMODE range N/P, default **N** (487B Table 4.17).
- Prerequisites for 300↔400 links: TXMODE = P, MBNUM = 8 (487B Table 4.16).
- MBNUM (0–8, default 8) = how many of the 8 data channels carry logic bits; the rest carry analog values, time sync, virtual terminal (400 series only) (487B R.4.15–R.4.16, Table 4.17).
- Firmware note: "MIRRORED BITS communications underrun value changed from 1 in 3 to 1 in 7 for paced mode" (487B firmware R103, PDF p. 251). [I] In paced mode the 400-series tolerates more missing message slots before "underrun"; the exact rule is unknown.
- **Paced is not a radio throttle.** [F] The slowest SEL period at 38400 is 3 ms (≈333 messages/s); 300-series relays send 240 messages/s at 60 Hz. **No SEL source shows a mode near 60 messages/s.** [I] The only documented way to send fewer messages is a lower SPEED (9600 → 4 ms, 4800 → 8 ms or 1/2 cycle).
- [I] Our "per_cycle 1" run over the Orbit (93 ms RTT, ~/orbit-latency/SERIAL-PROPOSAL.md §5) used a rate no SEL relay uses. A real SEL relay at 38400 would load the Orbit link like our "max"/paced modes do.

## 3. Receive checks and channel status bits

ROKc clears on any of (311C H.2; 487B R.4.17) [F]:
- parity, framing or overrun errors;
- receive **data redundancy** error;
- receive **message identification** error (the TX/RX ID check);
- "**No message received in the time three messages have been sent**".

| Item | Behaviour | Source |
|---|---|---|
| ROK re-assert | "only after successful synchronization … and **two consecutive messages** pass all of the data checks" | [F] 311C H.2; 487B R.4.17; CASE p. 4 |
| While ROK = 0 | No new RMB data goes to the security counters; **the default value is fed to the security-counter inputs instead** (so it also passes PU/DO) | [F] 311C H.3; 487B R.4.17 |
| Fail / default state, 300 series | RXDFLT: 8-character mask of 1, 0 or **X** (= last valid value), order 87654321; default **XXXXXXXX** | [F] 311C Table H.1, H.7 |
| Fail state, 400 series | RMBnFL per bit: 0, 1 or **P** (= last valid value); default **P** | [F] 487B Table 4.17 |
| Security counters | RMBnPU / RMBnDO, separate per bit, **1–8 messages**, default **1**. Counted in received messages, not time. "Meets IEC-834-1 recommendations for direct tripping when the security counter … is set to 2" | [F] 311C Table H.1, H.3; 487B Table 4.17 |
| RBADc | Asserts when one outage lasts longer than **RBADPU** (1–10000 s; default **60** on 311C/351, **10** on 487B); ±1 s; deasserts as soon as the error clears | [F] 311C Table H.1, H.6; 487B Table 4.17, R.4.19 |
| CBADc | Asserts when channel unavailability (down time / total time from the COM records; 487B: "short-term channel down time ratio") exceeds **CBADPU** in ppm (311C 1–10000, default **1000** ppm = 0.1 %; 487B 1–100000, default **20000** ppm = 2 %). Window length: **unknown** | [F] 311C Table H.1, H.6; 487B Table 4.17, R.4.19 |
| LBOKc | Loopback (LOO / LOOP command): ROKc is deasserted; LBOKc asserts/deasserts on the same data checks. Definition: "normal status while in loopback mode" | [F] 311C H.4; 487B R.4.18, PDF p. 948 |
| ROKc | "Normal MIRRORED BITS communications Channel A status **while not in loopback mode**" | [F] 487B PDF p. 948 |
| DOKc, ANOKc | 400 series only. DOKA "Normal MIRRORED BITS communications Channel A status" (no further definition found); ANOKA "Analog transfer OK" | [F] 487B PDF pp. 941 (ANOKA), 944 (DOKA) |
| DBAD | **Not found in any source.** There is no "DBAD" bit in the 311C, 351 or 487B manuals | — |
| COM report causes | Relay Disabled, Data error, Re-Sync, Underrun, Overrun, Parity error, Framing error, Loopback; plus Unavailability and Longest Failure; up to 255 records | [F] 351 PDF p. 422; 311C H.4 |

## 4. Addressing, synchronization, loopback

- TXID / RXID (487B: TX_ID / RX_ID): **1–4**, defaults TXID **2**, RXID **1**; set the local RXID equal to the remote TXID (two-terminal: X = 1/2, Y = 2/1; three-terminal ring X 1/3, Y 2/1, Z 3/2). 487B: RX_ID "must be different than TX_ID" (311C Table H.1, H.6; 487B Tables 4.17, 4.19) [F].
- **Re-sync / attention** (311C H.3) [F]: after **two consecutive communications errors** a node transmits an **attention message** containing its TXID instead of data.
  - Receives attention containing its own TXID **and** at least one other → transmits data.
  - Own TXID not included → deasserts ROK, adds its TXID, transmits the new attention.
  - Only its own TXID → assumes corruption unless loopback is enabled (then transmits data); otherwise deasserts ROK and keeps sending attention.
  - "This method … temporarily defeats communications over the entire loop for a receive error at any node in the loop … and also makes one-way communications impossible."
  - 487B (R.4.17): transmits attention "until it receives an attention message that includes a match to the TX_ID setting value".
  - **Unknown:** how the node that did *not* start the attention leaves the attention state in a two-relay link (the manual's rules only cover the originator).

## 5. Channels: radios, serial-over-IP, cellular

- FreeWave FGR-115MB with SEL relays: radio serial port at **38,400** (FW p. 2); repeater chain uses 230400 between radios, 38400 at the relay ends (FW p. 11); relay pairs RXID=1/TXID=2 and RXID=2/TXID=1 (FW p. 6) [F, radio vendor].
- A search result quoting AG2000-02 said "Set TXMODE equal to P (Paced)" for the FGR-115MB with a 400-series relay — **not verified** (the guide could not be fetched).
- AN2013-21: dedicated serial radio links with MIRRORED BITS give "a very low-latency, deterministic channel operating at **6 milliseconds per link or less**" (AN21 p. 4) [F].
- Serial-over-IP, terminal servers, cellular: **no recommendation found** in the sources read (AG2001-12 likely covers this but could not be fetched).

## 6. Published latency figures

| Figure | Value | Source |
|---|---|---|
| Channel latency over spread-spectrum radio, SEL-311 and SEL-421 POTT | **4 ms** | LWP3 p. 3, Table 1 |
| POTT scheme operating time, both ends, over radio | SEL-311: 28 ms; SEL-421: 22 ms | LWP3 p. 3, Table 1 |
| 1/8-cycle IEDs (2 ms processing), short cable | transmission 2–3 ms, transfer 3–4 ms | CASE p. 4 |
| 1/4-cycle IEDs (4 ms processing), short cable | transmission 3–5 ms, transfer 4–6 ms | CASE p. 4 |
| Serial radio link (SEL-3031) | ≤ 6 ms per link | AN21 p. 4 |
| Security counter delay | count 2 ≈ 1/2 cycle on 311C↔311C; ≈ 1/4 cycle on 487B↔487B (8 messages/cycle) | 311C H.3; 487B R.4.17 |
| Maximum bit rate quoted | "asynchronously at rates of up to 38400 bps" | CASE p. 4 |

## 7. Gap table — SEL behaviour vs our emulator (before this change)

Code refs are to master at 2b81383. "Real Mirrored Bits load" = `codec="sim"` (SimCodec); "Timed" = TripCodec (our measurement frame, not compared).

| SEL behaviour | Ours | Verdict |
|---|---|---|
| 8 bits, each sent redundantly, all copies must agree ("triple-checked") | 3 copies, all must agree — `traffic_tester/mbemu/codec.py:80`, `engine.py:539` | **Match** (layout differs; real layout unknown) |
| ID / address check against RX_ID, loopback detection | ID in char 0, `address` / `loopback` rejects — `engine.py:542-550` | **Match** in function; SEL ID range 1–4, ours 0–31 (`status.py:94`) |
| Parity / framing / overrun → ROK drop | Same reasons — `status.py:10`, `engine.py:530-536` | **Match** |
| ROK after 2 consecutive good messages | `rok_n = 2`, labelled "ASSUMPTION" — `status.py:36` | **Match**, now documented (311C H.2) |
| ROK drop only after "no message in the time three messages have been sent" | ROK drops on one message later than K × period (K 1.5, floor 5 ms): "timing" reject + "missing" — `status.py:34`, `status.py:244-251`, `engine.py:554` | **Differs**: ours is stricter |
| While ROK = 0, the default is fed **through** the PU/DO counters | Bits jump to default at once — `status.py:143`, `engine.py:622-630` | **Differs** |
| Fail state 0 / 1 / **hold last value** (X / P); default hold | 0 / 1 only, default 0 — `status.py:42` | **Differs** (no hold option, other default) |
| RMBnPU / RMBnDO 1–8 messages, default 1 | Same idea, default 1, no upper limit — `status.py:40-41`, `status.py:106` | **Match** (range differs) |
| RBADPU seconds (default 60 on 311C, 10 on 487B) | 10 s — `status.py:37` | **Match** (487B default) |
| CBADPU ppm (1000 on 311C, 20000 on 487B); window unknown | 10 % over 60 s — `status.py:38-39` | **Differs**: default 10× looser than 487B, 100× looser than 311C |
| Message period: 300 series 1/4 cycle; 400 normal 1 ms @38400; 400 paced ≥ 3 ms | "max" (back-to-back ≈ 1.04 ms @38400) and "per_cycle" (N per cycle) — `status.py:31`, `status.py:116` | "max" ≈ 400 normal, per_cycle 4 = 300 series; **paced missing** |
| Attention / re-sync handshake after 2 consecutive errors (one-sided error takes both directions down) | Not modelled | **Missing** |
| LBOK in loopback, ROK held 0 | `loopback_test` → LBOK — `status.py:43`, `engine.py:542` | **Match** |
| COM causes (Data error, Re-Sync, Underrun …) | Our names: consistency, missing, timing … | Naming differs |
| DBAD | — | Not an SEL bit (not found) — nothing to build |
| Analog / virtual terminal / time sync (MBNUM < 8, 400 series) | Not modelled | Out of scope (8 logic bits only) |
| Wire format (chars per message, inversion pattern) | Our own 4-char SimCodec | **Unknowable** from public sources |

### What we cannot know without a real relay (or SEL's protocol guide)
- The byte layout, the inversion pattern, how 7-bit MB and 8-bit MB8 differ on the wire, and how the attention message is encoded.
- How the second relay leaves the attention state in a two-relay link.
- The CBAD window length and the exact paced-mode "underrun" rule (1 in 7).
- Processing-interval timing inside the relay (when a received bit reaches logic).
- How a real relay behaves over the Orbit link at 38400 (only measurable with a relay or a 2505 on the link).

## 8. After the alignment (2026-12-02)

With Behaviour = "Like an SEL relay" (default for new Real-load tests; `Settings.realism = "sel"`, `traffic_tester/mbemu/status.py`):

| SEL behaviour | Now |
|---|---|
| ROK after 2 good / drop after 3 silent message times, no "timing" reject | `Settings.late_limit_ns`, `engine._candidate` (timing check skipped when `sel`) |
| Fail state 0/1/P through the PU/DO counts | `Settings.rmb_fl`, `RxBits.feed_fail` (one feed per message slot while ROK = 0) |
| TXMODE = P | `rate_mode = "paced"`, `PACED_MS` (Table 4.18) |
| Attention / re-sync | `engine._comm_error`, `_attention_rx`; SimCodec attention message `0b110 00000` + TXID mask ×3. Leaving attention after 2 good data messages is **our assumption** (SEL does not say) |
| IDs 1–4, PU/DO 1–8, CBAD 2 % | `Settings.validate`, `Settings.cbad_pct` |
| Saved tests | pinned once to `realism = "legacy"` (`store._pin_old_mb_realism`); the Timed codec never uses the SEL rules |

Checks: the maintainer's private notes. Still not modelled: SEL's byte layout, analog / virtual-terminal channels (MBNUM < 8), the paced "underrun 1 in 7" rule, the CBAD window, relay processing intervals.
The source PDFs (`docs/research/sel-mb/`) are kept on the dev box only (git-ignored: third-party manuals, 49 MB).

Research 2026-12-02. Adds to `SEL-MIRRORED-BITS.md` (not repeated here). Tags: **[F]** stated in the source, **[I]** my inference, **Unknown** = not found.
"PDF p." = page index of the PDF file. Existing PDFs: `docs/research/sel-mb/` (main checkout `/home/bob/pi-traffic-tester/...`). New downloads: `docs/research/sel-mb/new/` (untrusted, read as text only, git-ignore them).

### Top-up sources

| Key | Document | File / URL |
|---|---|---|
| 751 | SEL-751 Instruction Manual, 20240329, App. J (J.1–J.6) | `new/751.pdf` |
| 751A | SEL-751A Instruction Manual, 20090501, App. I | `new/751A.pdf` |
| 700G | SEL-700G Instruction Manual, 20240329, App. J (covers SEL-700GT / 700GT+; "700GT+" appears 74x) | `new/700g.pdf` |
| 351S | SEL-351S Instruction Manual, 20230831, App. H (FW 6 and 7) | `new/351S.pdf` |
| 351 | SEL-351 Instruction Manual, 20001006, App. I (FW 1–4) | `sel-mb/sel-351-manual.pdf` |
| 311C | SEL-311C-1 Instruction Manual, 20140730, App. H | `sel-mb/sel-311c-manual.pdf` |
| 487B | SEL-487B Reference Manual, 20090519, §4 (400 series) | `sel-mb/sel-487b-manual.pdf` |
| 411L | SEL-411L Communications Manual, 20151029, §C.2 (400 series) | manualzz copy (text saved `new/411L-manualzz.md`); https://manualzz.com/doc/28233794/sel--411l-relay-protection-and-automation-system-instruct... |
| 421U | SEL-421 User's Guide, 20090715 (Reference Manual body NOT in this file) | `new/421.pdf` |
| 2505 / 2506 | SEL-2505 IM 20010214; SEL-2506 IM 20070219 | `new/2505.pdf`, `new/2506.pdf` |
| 651DS | SEL-651R / 651R-2 data sheets | `new/651R-ds3026.pdf`, `new/651R-2-ds100135.pdf` |
| PAPER | Dolezilek, Kalra (SEL), "Lessons Learned … Standardized Protocols …", Relay Protection and Automation 2017, St. Petersburg | `new/sel-119757.pdf` |
| ORNL | SPaRC "Direct Underreaching Transfer Trip Test Methodology and Results" (DOE national labs), 260 pp | `new/ornl-sparc.pdf`; https://securecomms.ornl.gov/publications/SPaRC_Direct_Underreaching_Transfer_Trip_Test_Methodology_and_Results.pdf |
| FW1 / FW2 | FreeWave LAD0006AA Rev A addendum (FGR-115MB Mirrored Bit radio); FreeWave App Note #5452 "Linking SEL-421 units via FGR-115MB", 2004-09-08 | `new/fw-lad0006-adden.pdf`, `new/fw-lan5452-421.pdf` |
| DECK | SEL "SEL Leased Line Alternatives", © 2019 (PSEG Long Island copy) | https://www.psegliny.com/aboutpseglongisland/ratesandtariffs/sgip/-/media/54C94878141E4A6CB255A6EB4AD4BA80.ashx |

## 9. Transmit rate and settings per relay (top-up, 2026-12-02 evening)

### 9.1 Message period (the "per cycle vs ms" question)

| Relay | Rate by SPEED | Cited at |
|---|---|---|
| SEL-351 (FW 1–4, 2000) | 4800: 1 msg per 1/2 cycle; 9600: 1/4 cycle; 19200 and 38400: 1/4 cycle for a 351 (1/8 cycle for a SEL-321) [F]. SPEED setting "controls the rate at which the MIRRORED BITS messages are transmitted, in power system cycles" [F] | 351 PDF pp.603, 606 (I-1, I-4) |
| SEL-351S (2023) | 57600, 38400, 19200, 9600: 1 msg per 1/4 cycle; 4800: 1/2 cycle [F]. SPEED range 300–57600 [F] | 351S PDF pp.799–801 (Table H.1, H.2) |
| SEL-311C (2014) | 57600, 38400, 19200, 9600: 1/4 cycle; 4800: 1/2 cycle; "every 1/4 to 1/2 of an electrical cycle" [F] | 311C PDF pp.650, 654 (Table H.2) |
| SEL-751 (2024) | 2400: 15 ms; 4800: 7.5 ms; 9600/19200/38400: "4 times per power system cycle (automatic pacing mode)" [F] | 751 PDF p.1072 (Table J.1) |
| SEL-751A (2009) | Same table: 2400 15 ms; 4800 7.5 ms; 9600+ 4 per power system cycle [F] | 751A PDF p.592 (Table I.1) |
| SEL-700GT / 700GT+ (700G manual 2024) | Same table as 751 [F] | 700G PDF p.1048 (Table J.1) |
| SEL-487B (2009), TXMODE=N | 38400: 1.0 ms; 19200: 2.0 ms; 9600: 4.0 ms; 4800: 8.0 ms [F] | 487B PDF p.733 (Table 4.18) |
| SEL-487B, TXMODE=P | 38400: 3.0 ms; 19200: 3.0 ms; 9600: 4.0 ms; 4800: 8.0 ms [F]. MBT=Y (Pulsar): 9600 = 7.0 ms [F] | 487B PDF p.733 |
| SEL-411L (2015), N and P | Identical numbers to the 487B table (Table 2.12) [F]. Text says P sends "every 3 ms" (487B says "no faster than every 3 ms") [F] | 411L §C.2.16–C.2.17 |
| SEL-421 | **Unknown from the manual**: the 421 file obtained is the User's Guide only; its TOC lists "Table 5.17 Message Transmission Period" (PDF p.14) but the body is not in the file. [I] Same 400-series table as 487B/411L. [F] ORNL tested SEL-421s: "message-transmission period is 4 msec at 9600 baud", port default 9600 8N1, TXMODE exists | 421U PDF p.14; ORNL PDF p.38 |
| SEL-651R / 651R-2 | **Not found.** The instruction manual is behind an SEL login (HTTP 307 to /login); not retrieved. Data sheets say only 8 TMB + 8 RMB per serial port, one or two ports | 651DS PDF p.10 |
| SEL-2505 / 2506 | **No message rate stated.** Fixed to MB8 at 38400/19200/9600 by DIP switches [F] | 2505 PDF p.7 (Table 3); 2506 PDF p.11 |

- 300/700 series wording [F]: "the MIRRORED BITS transmission rate is a function of both the data rate and the power system cycle. At data rates slower than 9600 bps, the SEL-751 transmits MIRRORED BITS as fast as possible … At rates of 9600 bps and faster, the SEL-751 self-paces … automatically" (751 PDF p.1071; same sentence for the 700G, 700G PDF p.1047).
- So the manuals say **"per power system cycle"** (and the 751 text calls it "approximately 1/4-cycle processing interval", PDF p.1073) for 9600 and up; the low rates (2400, 4800) are fixed milliseconds. [F]
- 50 Hz vs 60 Hz: **no manual gives a 50 Hz number.** [I] Per-cycle rates scale: 4/cycle = 240 msg/s (4.17 ms) at 60 Hz, 200 msg/s (5.0 ms) at 50 Hz; 1/2 cycle = 120 vs 100 msg/s. [I] The 751 states 4.15 ms at 60 Hz ("4 times per power system cycle at 60 Hz", 751 PDF p.1073). The SEL-351 manual even cites a 65 Hz case for idle-bit timing (351 PDF p.606).
- The 751 warns the pacing "operate[s] under the assumption that both relays are protecting systems of similar frequency"; for unsynchronized systems "best to use a data rate of either 2400 or 4800" [F] (751 PDF p.1072; 700G PDF p.1048). [I] This implies the pacing follows each relay's own nominal frequency.
- 400 series: Table 4.18 is in **ms, not cycles** [F] (487B p.733). [I] So a 400-series link does not change between 50 and 60 Hz. Caveat [F]: the 487B also says two 487Bs "typically" exchange "eight times per power system cycle" (487B PDF p.729) = 2.08 ms at 60 Hz, which matches the 19200 normal value (2.0 ms), not the 38400 value (1.0 ms). Unknown which applies at 38400.
- SEL paper [F]: phasor-based IEDs "operate every one-eighth of a power system cycle, which is every 2.08 ms for a 60 Hz system"; time-domain IEDs "operate every 2 ms regardless of power system frequency"; message = 4 bytes, "three copies of the payload plus a cyclic redundancy check (CRC)" (PAPER PDF pp.3–4). [F] ORNL: "sent every relay processing interval (i.e., 4–8 times per power cycle [4–2 msec] depending on relay)" (ORNL PDF p.76, secondary).
- Message rate at 60 Hz [I]: 300-series/700 at 9600+ = 240/s; 400 N: 1000/s @38400, 500/s @19200, 250/s @9600; 400 P: 333/s @38400/19200; 751 at 2400 = 67/s, at 4800 = 133/s.

### 9.2 Settings per relay

All values [F] unless marked. "–" = setting not present in that manual (searched; 0 hits for MBNUM in 751, 751A, 700G, 351S).

| Item | 351 (2000) | 351S (2023) | 311C (2014) | 751 / 751A / 700G | 487B (2009) / 411L (2015) | 2505 / 2506 |
|---|---|---|---|---|---|---|
| MBNUM | – | – | – | – | 0–8, default 8 (rest = analog / time / virtual terminal). 421 also has MBNUM, MBNUMAN (FW2 p.2) | – (8 bits fixed) |
| SPEED (baud) list for the port | 300–38400, default 9600 (PDF p.606) | 300, 1200, 2400, 4800, 9600, 19200, 38400, 57600; default 9600 | 300 … 38400, 57600; default 9600 | 300, 1200, 2400, 4800, 9600, 19200, 38400 (751 PDF p.495); MB rates in Table J.1 | 300, 600, 1200, 2400, 4800, 9600, 19200, 38400, SYNC; default 9600 (SYNC = external clock, rear ports) | 38400 / 19200 / 9600 by switches 9, 10 |
| PROTO choices | – | MBA, MBB, MB8A, MB8B | + MBGA, MBGB | MBA/MBB (6-data-bit), MB8A/MB8B (8-data-bit); MBTA/MBTB for Pulsar | MBA, MBB (+ MBGA, MBGB in 411L) | MB8 only |
| Default / fail state | RXDFLT prompt shows `00000X11` | RXDFLT `XXXXXXXX` (X = last valid) | `XXXXXXXX` | `XXXXXXXX` | RMBnFL per bit 0, 1, P (P = last valid); default **P** | Outputs "deasserted" on channel fault or power loss (no setting) |
| RMBnPU / RMBnDO | 1–8, default 1 | 1–8, default 1 | 1–8, default 1 | 1–8 msgs, default 1 | 1–8, default 1 | 1 or 2 messages per output pair (switches 5–8) |
| RBADPU default | 60 s | 60 s (1–10000) | 60 s (1–10000) | 60 s (0–10000) | **10 s** (1–10000) | none (alarm contact; 2506: 100 ms delay) |
| CBADPU default | 1000 ppm | 1000 ppm (1–10000) | 1000 ppm (1–10000) | 1000 ppm (1–10000) | **20000 ppm** (1–100000) | none |
| TXID / RXID | TX_ID 1 / RX_ID 2 (1–4) | 2 / 1 (1–4) | 2 / 1 (1–4) | 2 / 1 (1–4) | 2 / 1 (1–4; RX_ID must differ from TX_ID) | TX 1–4, RX 1–4 (switches 1–4); loopback seen when own TX address received |
| TXMODE | – | – | – | – (751 manual: set the 400 series to P when talking to a 751) | N (default) or P | – |
| Pages | 351 PDF pp.603–607 | 351S PDF pp.799–801 | 311C PDF pp.653–655 | 751 PDF pp.1075–1076; 751A PDF p.595; 700G PDF pp.1051–1052 | 487B PDF pp.731–733; 411L C.2.15–C.2.17 | 2505 PDF pp.5–7; 2506 PDF pp.6, 10–11 |

- 751 RBADPU range reads "0–10000 seconds" (751 p.1075, 700G p.1051) vs 1–10000 on the 300-series manuals. [F] (difference in the text only)
- 751 manual [F]: "When communicating with an SEL-400 series relay, be sure to set the transmission mode setting in the SEL-400 series relay to paced transmission (TXMODE := P)" (751 PDF p.1071). 487B R.4.19 says the same for any non-400-series SEL product (existing doc §2).
- 2505 [F]: the SEL-2505 "uses the MB8 MIRRORED BITS protocol"; the relay port must be MB8 ("the MB protocol is incompatible"); SPEED must match; "For applications where a multiplexer or other communications device is between the two MIRRORED BITS devices, baud rates 19200 or 9600 are recommended … If the channel is operating intermittently, lowering the baud rate will provide more stable performance" (2505 PDF p.7). Fiber: 38400 recommended.
- 2505 back-to-back operate time, contact in to contact out [F]: 38400 5–10 ms; 19200 8–13 ms; 9600 14–19 ms (2505 PDF pp.9, 11). 2506 average: standard outputs 10 / 12 / 18 ms, high-speed outputs 4 / 6 / 12 ms at 38400 / 19200 / 9600 (2506 PDF p.18).
- 351S RTSCTS=MBT (Pulsar) forces 9600 and the relay injects one processing interval of idle (351S PDF p.799). 487B: 3 ms idle (existing doc).

## 10. Field reports (ANECDOTAL — practitioner accounts, vendor and lab material, unverified unless marked)

Anecdotal = a person's account, unverified. Lab and vendor material is labelled as such. SEL's own claims are vendor claims.

### 10.1 Practitioner forums (anecdotal)

1. **Eng-Tips, "SEL mirrored bits and relay failure"** (thread started 2011-12-03). https://www.eng-tips.com/threads/sel-mirrored-bits-and-relay-failure.311807/
   - Setup: wind park, two substations, SEL-2506 pair over fiber carrying line-protection trips and breaker status; relay at the far end wired NC to trip the main breaker if MB is lost.
   - Problem: station tripped three times on "missing packets"; one coincided with a camera flash next to yellow fiber (ST connectors). Poster: "The time delay for a communication fault was 1.5mSeconds, I have changed that to 3 mSeconds … The SEL 2506 relay alarms in 100mSeconds".
   - Fix: "changed the SEL 2506 so it requires 2 packets in a row to trip" (no trip since); plan to add a 6-cycle delay through an SEL-351.
   - Another poster: "there is a default setting so when there is a dropout of the communications, the default output will be pushed to the output contacts … It's better to set the delay to the maximum you can live with, for securty reasons."
   - Matches the manuals: 2506 alarm delay 100 ms (2506 PDF p.6), security count 1 or 2 (2506 PDF p.10).
2. **Eng-Tips, "SEL Mirrored Bits"** (2013-11-04). https://www.eng-tips.com/threads/sel-mirrored-bits.354573/
   - jghrist: an RTAC collected feeder-relay outputs and sent a blocking bit to an SEL-351S over fiber by MB. "We initially had the processing interval at 100ms and the blocking signal was delayed too much, causing a trip of the station for a feeder fault." Fixed by lowering the RTAC processing interval.
   - Original poster: "Looking through the manual, it is slower than just paralleling physical contacts." Another: MB is "going to be point-to-point unless you use some kind of processor."
3. **Reddit** (read-only via u/JamalAnton, `reddit-browse`, 2026-12-02). Searched r/PowerSystemsEngineering and r/ElectricalEngineering ("mirrored bits", "SEL mirrored bits radio", "… cellular", "… latency"), plus r/SubstationTechnician, r/PowerSystemsEE and all of Reddit. **Not found:** no thread on Mirrored Bits over radio, cellular, terminal servers or multiplexers. Only passing mentions: r/PLC/comments/12g6r76 ("The 2505 speaks mirrored bits only") and r/SubstationTechnician/comments/h0q38d ("I've done mirrored bits in the RTAC"); no timings or settings. r/PowerSystemsEngineering returned nothing relevant.
4. **Control.com, SEL support/knowledge pages:** nothing specific found in the searches run. The SEL application guide AG2001-12 ("Implementing MIRRORED BITS Technology Over Various Communications Media") exists only as a Scribd copy / pdfcoffee page I could not read (503 / paywall); a web-search summary of it (unverified) says TXMODE Normal for 400-to-400, Paced otherwise, and 2 stop bits where the channel needs a 10-bit character. Unknown / not verified.

### 10.2 Radios (vendor / lab, not forum)

- **FreeWave FGR-115MB** (FW1, LAD0006AA Rev A, undated; FW2 2004): MB baud on the radio "must be set to either 9,600 or 38,400 … the only baud rate selections that are valid for Mirrored Bit operation. … For optimum Mirrored Bit performance, a baud rate of 38,400 is recommended" (FW1 PDF p.3). Both radios must match the relay baud. Settings: slave must hold master serial number, same FreqKey on pair, 1 PPS Enable/Delay = 255 (no repeater) or 0 (repeater), MCU Speed 1 (FW1 pp.6–7, 11–12). One repeater max, built from two radios back to back (FW1 pp.10, 12). Troubleshooting is by LED table; check `TAR ROKx` on a 421 (FW2 p.2). **Packet size / "MB mode" latency: no figures given.**
- **SEL-3031 radio** (vendor claim): "less than 6-millisecond latency at up to 20 miles" (SEL AN2013-16, `new/sel-21474837213.pdf` PDF p.1). Contact-in to contact-out over MB: 9600 8.9 ms (9.7 encrypted), 19200 5.6 ms (7.4), 38400 4.8 ms (n/a) (DECK, slide "SEL-3031 Latencies Are Less Than Traditional Tone and Carrier"); 8.8 ms unencrypted / 13.4 ms encrypted in the "Transfer Contacts Fast" slide.
- **GE MDS:** only a 2003 press release that TransNET 900 "emulates a high-speed, full-duplex link … range of up to 30 miles" with store-and-forward (https://www.renewableenergyworld.com/power-grid/transmission/sel-mirrored-bitstrade-communications-supported-by-mds-transnet-900trade/). **No MDS Orbit / TD / SD Mirrored Bits app note found; no packetization or "MB mode" settings found.** (Ubiik Mimomax Tornado radios: says MB works over their RS-232 ports, no numbers: https://ubiikmimomax.com/mirrored-bits/, 2024-12-16.)
- **ORNL microwave test** (lab, ORNL PDF p.95): no interference: trip about 17 ms (10 % and 90 % line faults); light interference: ROKA de-asserted on 5 faults, which relied on the Zone 2 timer (about 82–112 ms); heavy interference: ROKA de-asserted for every fault (10 % and 90 % faults about 363 ms). [I] ROK dropping under radio fade removes MB-assisted tripping entirely, falling back to timers.

### 10.3 Serial-over-IP, terminal servers, cellular, multiplexers

- **ORNL lab** (ORNL PDF pp.80, 85–88, 96): baseline SEL-421 to SEL-421 on a 5 ft null-modem cable, 9600 8N1: TMB-to-RMB "average latency 9.6 msec" (relays time-synced); TC Communications serial/IP over a switch: "identical to the limit of the relay's measurement, i.e., hundreds of microseconds" (as measured on the lab path). Dropping packets at 0.075% for 1 min gave 8 data errors on one relay, 8 re-syncs on the other, 8 ROKA drop/reassert cycles; RBADPU = 10 s, CBADPU = 20000 ppm in the test. ORNL's words: packet-network degradation "is NOT a one-to-one translation to data errors and loss of synchronization"; MB "was written for an underlying serial connection that has certain properties that do not translate to a packet-based network".
- **TC Communications app note** (vendor): ordinary serial/Ethernet converters buffer and packetize and "may not" cope with the proprietary format; their TC3847 samples the waveform at 4x baud instead of decoding it; link latency = Ethernet latency + PDV buffer + digitization (0.2 ms for 8 bytes, 0.83 ms for 32 bytes at 38400 sample rate); "A network latency of around 2ms is ideal"; "statistically likely that Mirrored Bits data will be split between Ethernet packets" (https://www.tccomm.com/Literature/Literature/Ethernet-Network-Application-Notes/Teleprotection-Relay-Compatibility-Over-Ethernet).
- **SEL leased-Ethernet test** (DECK, vendor): leased Ethernet 5 ms latency, 3 ms jitter; "Ethernet is not deterministic enough on its own … Delays compound until synchronization is lost"; live DTT test 13.1 ms analog vs 4.5–5 ms Ethernet over ~4 months with "only one interval … with missing packets". Cellular (SEL-3061) is shown only for "low-speed distribution automation and manual remote switching", **not** for Mirrored Bits.
- **RuggedCom RS400** (vendor manual p.82): has a "Mirrored Bits" serial protocol mode over IP; transport TCP or UDP, default UDP, local port 61001, remote 61000 (https://audio.manualsonline.com/manuals/mfg/ruggedcom/rs400_1.html?p=82). No latency or settings advice on that page.
- **Moxa / Digi / Lantronix terminal servers, cellular modems, GE MDS multiplexers:** **not found** (no practitioner or vendor report with numbers).
- **SEL paper** (PAPER PDF pp.4–5, vendor): MB "travel[s] over direct or multiplexed serial channels or tunneled Ethernet connections"; with 2.08 ms messages the typical Boolean transfer time is 2–3 ms (transmission 3–4 ms), a 32-bit analog value 12–14 ms.

### 10.4 Recurring problems seen across the sources

- ROK chatter / CBAD: ORNL shows ROK dropping on each errored message and re-syncing (8 cycles per 8 drops); the SEL Eng-Tips case shows trips from single dropouts when the default state was a trip; fix pattern = security count 2, longer delay, careful RXDFLT / RMBnFL.
- Attention / resync: all SEL manuals say a receive error at one node takes both directions down (existing doc §4); ORNL's drop test confirms errors on one relay produce re-syncs on the other.
- Rate mismatch: the 751 text says to avoid the automatic-pacing rates for unsynchronized systems and use 2400 or 4800; the 400-series note says use TXMODE=P toward non-400 devices.

### Still not found / open

- SEL-651R message rate and settings (manual behind login); SEL-421 Reference Manual body (421 table is [I] from 487B/411L).
- Any manual statement about 50 Hz for Mirrored Bits.
- AG2001-12 and AG2000-02 full text; GE MDS Mirrored Bits app notes; terminal-server and cellular field reports; Reddit field reports.
- Firecrawl credits ran out during this session, so later searches used the built-in web search.

## 11. What the tester now does with this (relay-model presets, 2026-12-02)

| Preset | Rate (38400, 60 Hz) | Line share each way | Channel defaults | Basis |
|---|---|---|---|---|
| SEL-351 / 751 / 651R class (300 series) — 240 msg/s @60 Hz | 1 per 1/4 cycle = 240/s (200/s at 50 Hz via the "Power system" field) | 25 % | RBADPU 60 s, CBADPU 1000 ppm, fail X (hold), PU/DO 1 | 311C Table H.2, 351S Table H.2, 751 / 751A / 700G Table J.1 [F]; 651R **[I]** (manual not obtained); 50 Hz **[I]** |
| SEL-400 series — normal (1 ms) | 1.0 ms in SEL's table; our 4-character message takes 1.04 ms, so 960/s | 100 % | RBADPU 10 s, CBADPU 20000 ppm, RMBnFL P, PU/DO 1 | 487B Table 4.18, 411L Table 2.12 [F] |
| SEL-400 series — paced TXMODE=P (3 ms) | 3 ms = 333/s | 34.7 % | as above | 487B Table 4.18, 411L [F] |
| DER trip — Mirrored Bits mode / Orbit DER transfer trip | the SEL-300 rate (was: back to back = 100 % of the line) | 25 % at 38400, 50 % at 19200 | unchanged | same as the 300-series row |

- No separate SEL-700GT preset: the SEL-700G manual (covers 700GT / 700GT+) gives the same 4 messages per cycle as the 751 (Table J.1) [F].
- The Timed format (19-byte frames) cannot be sent 240 times a second at 38400, so with these presets it sends the **same line load** as the relay (about 50 frames/s at 38400) [design choice, not an SEL fact].
- Still our own message format: emulator-to-emulator only, not wire-compatible with SEL relays.

### 11.1 One live run over the MDS Orbits at the SEL-300 rate (2026-12-02 17:14, pi1 → pi2, run 625)
- pi1 still ran 1.13.0 (this build was not installed), so this used Real Mirrored Bits load at 4 messages per cycle (240/s, 25 % of 38400) with the **older** ROK rules; Orbit serial config unchanged (start config: vmin 19, vtime 2, 38400, UDP over the GRE tunnel).
- Measured: 240.0 messages/s sent, 14,572 good messages received in 60 s (≈ all of them), availability 65.1 %, 2,111 ROK drops (1,027 "late" + 1,084 "missing"), longest outage 91 ms. Round trip / bit transfer: **not measurable** (every echo sample was discarded because the channel kept dropping).
- Arrival gaps: 55 % of messages arrive < 1.5 ms after the previous one, 1,667 gaps are > 15 ms, the longest 86 ms.
- [I] The radio delivers the messages in bunches: with vmin 19 an Orbit packet waits for 19 bytes ≈ 5 relay messages ≈ 20 ms at this rate, so the far end sees ~20 ms silences. SEL drops ROK after 3 silent message times (12.5 ms at 240/s), so a real SEL-300 relay pair would also lose the channel on this setting, at ANY message rate the relay can use. The fix would be on the radio (packet = one message, e.g. vmin 4 or a character timeout below 3 message times), not on the relay; **not tried** (the task forbids changing the Orbits).
