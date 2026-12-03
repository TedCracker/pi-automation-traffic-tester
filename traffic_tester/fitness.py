"""Built-in "Fitness for purpose" test sets (docs/SPEC.md 17, items 1, 3, 4): requirement-class targets, long soaks and a failover test, written for a
network engineer. Every limit is an EXAMPLE target the user can edit. Standards are named so the engineer knows where a number came from; the values
were written from memory and nothing here claims compliance with any of them."""
from __future__ import annotations

from typing import List, Optional

from .profiles import SOAK_24H, validate_profile

CHECK = "The value was written from memory: check it against the current edition of the standard before you rely on it. This test does not show compliance with any standard."
NEED = "Two Pis, one on each side of the network or link you are judging (pick them under Path). Nothing else is needed: no clock sync, no GPS, no devices."
ONE_WAY = "Delay is a ONE-WAY ESTIMATE (RTT/2): half of the round-trip time of probe packets that the far Pi echoes, so no clock sync is needed. It assumes both directions are about equal; on cellular and other asymmetric links the slower direction can be worse than the figure."
MEASURE = ("The result also shows availability: errored seconds (any packet lost), severely errored seconds (30 % or more of the packets lost), unavailable time (starts after 10 "
           "severely errored seconds in a row, ITU-T G.826 style applied to packets), the longest run of lost packets and every outage (a silence of more than 3 send intervals, at least 20 ms) with its length.")


def _stream(name: str, rate: dict, size: int, probes: float, **target) -> dict:
    return {"name": name, "type": "udp", "rate": rate, "size": {"mode": "fixed", "size": size}, "rtt_probe_pps": probes,
            "target": {"example": True, "latency_basis": "half_rtt", **target}}


def _set(name: str, description: str, streams: List[dict], info: dict, duration_s: int = 600, lengths=(60, 600, 3600, 86400), avail: Optional[dict] = None) -> dict:
    return validate_profile({"name": name, "description": description, "builtin": True, "kind": "generator", "duration_s": 3600, "info": info,
                             "gen": {"streams": streams, "duration_s": duration_s, "rule": {"max_loss_pct": None}, "avail": avail or {},
                                     "testset": {"enabled": True, "group": "fit", "alone": False, "lengths": list(lengths)}}})


def _trip(ms: Optional[float], **extra) -> dict:
    t = {"max_loss_pct": 0.1, "latency_percentile": 99, **extra}
    if ms is not None:
        t["max_latency_ms"] = ms
    return _stream("Trip-like stream", {"pps": 100}, 80, 20, **t)


# (class, milliseconds, what the standard's class is typically used for)
TT_CLASSES = [("TT1", 1000, "events and low-speed messages"), ("TT2", 500, "operator commands and slower automation"), ("TT3", 100, "slow automatic interactions"),
              ("TT4", 20, "automation interactions about one power cycle long"), ("TT5", 10, "releases, status changes and slower trips"), ("TT6", 3, "the fastest trips and blockings")]


def _tt_preset(cls: str, ms: int, use: str) -> dict:
    return _set(f"IEC 61850-5 {cls} · transfer time {ms:g} ms",
                f"Can this network carry messages of transfer-time class {cls}? A trip-like UDP stream: network-only one-way delay (estimated as RTT/2, Pi to Pi) p99 against {ms:g} ms, and packet loss against 0.1 %. Example target: edit it.",
                [_trip(ms)],
                {"what": f"Whether the network delivers a small, frequent message fast enough for IEC 61850-5 transfer-time class {cls} ({ms:g} ms; typically {use}). "
                         "It measures the network between the two Pis (Pi to Pi), not relay application to application: the standard's transfer time also covers the devices' own processing.",
                 "how": f"One Pi sends 80-byte UDP frames 100 times a second and the far Pi echoes 20 of them a second. {ONE_WAY} {MEASURE}",
                 "need": NEED,
                 "pass_means": f"Pass = 99 out of 100 probes show a one-way delay estimate (RTT/2) of {ms:g} ms or less (p99) AND no more than 0.1 % of the packets sent are lost. Both are example targets; the loss figure is ours, not part of the class. "
                               f"The standard's transfer time also includes the processing inside the sending and receiving devices, so the network's own share is smaller than {ms:g} ms: "
                               "lower the limit to the network budget you have been given. " + CHECK,
                 "typical": "An automation engineer says \"this scheme needs class " + cls + "\"; you check whether the radio, MPLS or fibre path can offer it before anything is installed. "
                            "Class TT0 has no upper limit, so it has no test."},
                avail={})


def serial_soak() -> dict:
    """The serial form of the 24 h soak (it took over from the "Overnight soak" preset). A starting point for the New test page, not a saved test:
    availability / unavailable seconds are worked out for network traffic only."""
    return validate_profile({
        "name": "Soak · serial cable or radio",
        "description": "Serial soak: a message every 100 ms with quiet-period checks (up to 10 minutes) mixed in, summaries every 10 s. Pass = round-trip time (RTT) p99 "
                       "of 60 ms or less and no more than 0.1 % of messages lost. Times every message; it does not work out unavailable seconds.",
        "transport": "serial", "serial": {"baud": 38400}, "interval_ms": 100, "duration_s": 24 * 3600, "length_choices": [3600, 12 * 3600, 24 * 3600],
        "threshold_ms": 60, "idle_gaps_s": [5, 30, 120, 600], "idle_repeats": 3, "idle_mode": "interleaved", "summary_interval_s": 10})


def fitness_presets() -> List[dict]:
    out = [_tt_preset(*c) for c in TT_CLASSES]
    out.append(_set(
        "IEEE 1646 · protection, SCADA and monitoring latency",
        "Three kinds of substation-to-outside traffic on one link at once, each against a latency class: protection 8 ms, monitoring and control 1 s, operations and maintenance 10 s. Example targets: edit them.",
        [_stream("Protection information", {"pps": 100}, 80, 20, max_loss_pct=0.1, max_latency_ms=8, latency_percentile=99),
         _stream("SCADA (monitoring and control)", {"pps": 20}, 200, 5, max_loss_pct=0.5, max_latency_ms=1000, latency_percentile=99),
         _stream("Monitoring (operations and maintenance)", {"mbps": 1}, 1000, 5, max_loss_pct=1.0, max_latency_ms=10000, latency_percentile=99)],
        {"what": "Whether one network link meets the information delivery times of IEEE 1646 for communication EXTERNAL to a substation, with all three kinds of traffic on it together.",
         "how": f"Three UDP streams run together: protection (80-byte frames, 100 packets/s), SCADA (200-byte frames, 20 packets/s) and monitoring (1 Mbit/s offered, 1,000-byte frames). {ONE_WAY} {MEASURE}",
         "need": NEED,
         "pass_means": "Each stream is judged on its own example limit, as one-way delay estimate (RTT/2) p99 and packet loss: protection 8 ms (the stricter end of the standard's 8 to 12 ms) and 0.1 %; monitoring and control 1 s and 0.5 %; "
                       "operations and maintenance 10 s and 1 %. The delay limits come from IEEE 1646; the loss limits are our own examples. " + CHECK,
         "typical": "Judging a field-area or backhaul network that has to carry protection signals and SCADA side by side."}))
    out.append(_set(
        "Utility DTT ask · 60 ms one-way est., loss, availability",
        "What a utility typically asks of a transfer-trip path: one-way delay estimate (RTT/2) 60 ms or less, 0.1 % packet loss or less, 99.9 % availability. Example targets: edit them.",
        [_trip(60, min_availability_pct=99.9)],
        {"what": "Whether a network path is fit to carry a direct transfer trip (DTT): fast enough, almost no loss, and up when it is needed.",
         "how": f"One Pi sends 80-byte UDP frames 100 times a second and the far Pi echoes 20 of them a second. {ONE_WAY} {MEASURE}",
         "need": NEED,
         "pass_means": "Pass = 99 out of 100 probes show a one-way delay estimate (RTT/2) of 60 ms or less (p99), no more than 0.1 % of the packets sent are lost and availability is at least 99.9 % of the test time. These are example "
                       "figures, not from a standard: use the ones in the utility's specification. A short run cannot prove availability: outages under 10 seconds do not count as unavailable "
                       "time (see the outage list), so run 24 h or more before quoting a figure. This is a network test, not an IEC 60834-1 teleprotection test.",
         "typical": "First answer to \"can this cellular / private LTE / radio path carry our DER transfer trip?\""}))
    soak_how = (f"A light trip-like stream (80-byte frames, 20 packets/s, about 13 kbit/s) runs for the whole time, with 2 echo probes a second. {ONE_WAY} {MEASURE}")
    soak_need = (NEED + " Both Pis need steady power for the whole run. If the link under test is also the only way the two Pis talk to each other, it must be working when the test ends so the far Pi's numbers can be collected.")
    soak_pass = ("Pass = availability at least 99.9 % of the test time, no more than 0.1 % of the packets sent lost and 99 out of 100 probes at 60 ms (one-way delay estimate, RTT/2) or less. Example targets: edit them. "
                 "99.9 % allows about 86 seconds of unavailable time in a day and 10 minutes in a week. Unavailable time follows the ITU-T G.826 idea (10 severely errored seconds in a row "
                 "start it), here applied to packets: the standard itself is written for transmission paths. " + CHECK)
    for label, secs, lengths in (("24 h", 86400, (3600, 43200, 86400)), ("7 days", 7 * 86400, (86400, 3 * 86400, 7 * 86400))):
        out.append(_set(
            SOAK_24H if secs == 86400 else f"Soak · availability over {label}",
            f"Leave it running for {label}: errored and severely errored seconds, unavailable time, availability and every outage. Example targets: edit them.",
            [_stream("Trip-like stream", {"pps": 20}, 80, 2, max_loss_pct=0.1, max_latency_ms=60, latency_percentile=99, min_availability_pct=99.9)],
            {"what": f"How available the network really is over {label}: fades, cell re-selections, night-time maintenance and other events a ten-minute test never sees.",
             "how": soak_how + (" Serial line instead: \u201cSerial cable or radio instead\u201d on this page opens a serial trip test (a message every 100 ms for 24 h or 12 h, "
                                "quiet checks up to 10 minutes mixed in); it times every message but does not work out unavailable seconds." if secs == 86400 else "") + (" Charts of runs longer than a day keep one point every 10 seconds; availability is still worked out from every second." if secs > 86400 else ""),
             "need": soak_need, "pass_means": soak_pass,
             "typical": "Acceptance of a new link before it is put into service."},
            duration_s=secs, lengths=lengths))
    out.append(_set(
        "Failover / recovery time",
        "Start it, then pull a link, reboot a radio or force a path switch. Every outage (silence at the receiver) is timed and the longest is judged against a maximum recovery time of 1 s (example target).",
        [_stream("Trip-like stream", {"pps": 100}, 80, 20, max_outage_ms=1000)],
        {"what": "How long traffic stops when something in the network fails or switches over: a cable pulled, a radio rebooted, a route or ring protection switch, a cellular fall-back.",
         "how": "A steady trip-like UDP stream (80-byte frames, 100 packets/s) with 20 echo probes a second. WHILE IT RUNS, pull a link, reboot a radio or force a path switch, then let it recover "
                "and, if you like, switch back. An outage is any time longer than 3 send intervals (30 ms here) in which the receiving Pi gets nothing. The screen says "
                "\"link down for X s\" while it lasts; the result lists every outage with its start, end, length and lost packets. Times are good to about one send interval.",
         "need": NEED + " Restore the link before the run ends, or the far Pi's numbers may not be collectable. Do not unplug the path you are using to watch this page.",
         "pass_means": "Pass = no outage longer than the maximum recovery time (1,000 ms here, an example target: use your own requirement). Loss during the switch-over is expected and is "
                       "not judged. On a link with a lot of delay variation, short \"outages\" with no lost packets are late deliveries: raise the number of send intervals in an exported "
                       "copy if they get in the way.",
         "typical": "Proving that a redundant path, dual-SIM router or ring really recovers as fast as the design says."},
        duration_s=120, lengths=(60, 120, 300, 600), avail={"failover": True}))
    return out
