#!/usr/bin/env python3
"""Spec 17 end to end on this PC: two app instances inside a private network namespace (scripts/e2e-netfit.sh), the Failover test and a short soak run
from the browser, and a REAL outage injected by dropping the stream's UDP port with iptables. Never talks to anything outside the namespace.
Prints 'CHECK name | pass/FAIL | evidence'. Screenshots -> docs/dev/netfit-shots/"""
import json, os, signal, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "docs", "dev", "netfit-shots"); os.makedirs(SHOTS, exist_ok=True)
TMP = tempfile.mkdtemp(prefix="tt-netfit-"); procs, results = [], []
A, B, PORT = 18790, 18791, 20600


def check(name, ok, ev=""):
    results.append((name, bool(ok))); print(f"CHECK {name} | {'pass' if ok else 'FAIL'} | {str(ev)[:400]}", flush=True)


def http(port, method, path, body=None, raw=False):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as f:
        d = f.read()
        if raw: return d
        return json.loads(d) if d else None


def app(role, port):
    env = dict(os.environ, TT_TEST_HOOKS="1", TT_ASSUME_SYNCED="1", PYTHONPATH=ROOT, TT_NO_DISCOVERY="1", TT_NO_DEFAULT_REFLECTOR="1", TT_NO_NET_WATCHDOG="1")
    p = subprocess.Popen([os.path.join(ROOT, "venv/bin/python"), "-m", "traffic_tester", "--role", role, "--port", str(port), "--host", "127.0.0.1", "--data-dir", f"{TMP}/{role}"],
                         env=env, stdout=open(f"{TMP}/{role}.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    procs.append(p)
    for _ in range(80):
        try: http(port, "GET", "/api/status"); return
        except Exception: time.sleep(0.25)
    raise RuntimeError("app did not start")


def block(chain, on):
    subprocess.run(["iptables", "-A" if on else "-D", chain, "-p", "udp", "--dport", str(PORT), "-j", "DROP"], check=True)


def outage(chain, secs):
    t = time.monotonic(); block(chain, True); time.sleep(secs); block(chain, False)
    return time.monotonic() - t


def txt(pg, sel):
    return pg.inner_text(sel).strip()


def open_test(pg, name, seconds):
    pg.goto(f"http://127.0.0.1:{A}/"); pg.wait_for_selector("[data-testid=home-links]", timeout=15000)
    pg.locator("[data-tab=tests]:visible").first.click(); pg.wait_for_selector("[data-testid=tests-group-fit]", timeout=10000)
    pg.locator(f".pcard:has-text('{name}') [data-act=pick]").first.click(); pg.wait_for_selector("[data-testid=ts-page][data-state=setup]", timeout=10000); time.sleep(1.0)
    pg.click("[data-testid=ts-len-custom]"); pg.wait_for_selector("#mIn"); pg.fill("#mIn", str(round(seconds / 60, 4))); pg.click("#mYes"); time.sleep(0.5)


def start(pg):
    pg.click("#tbStart"); pg.wait_for_selector("[data-testid=ts-page][data-state=run]", timeout=15000)


def finished(pg, secs):
    pg.wait_for_selector("[data-testid=ts-verdict]", timeout=secs * 1000)
    time.sleep(1.0)
    return http(A, "GET", f"/api/runs/{http(A, 'GET', '/api/runs')[0]['id']}")


def main():
    subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
    app("A", A); app("B", B)
    http(A, "PUT", "/api/pi", {"name": "pi1"}); http(B, "PUT", "/api/pi", {"name": "pi2"})
    http(A, "POST", "/api/peers", {"host": f"127.0.0.1:{B}"})
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--no-sandbox"])
        for tag, w, h in (("phone", 390, 844), ("desktop", 1280, 800)):
            pg = br.new_page(viewport={"width": w, "height": h})
            pg.goto(f"http://127.0.0.1:{A}/"); pg.wait_for_selector("[data-testid=home-links]", timeout=15000)
            pg.locator("[data-tab=tests]:visible").first.click(); pg.wait_for_selector("[data-testid=tests-group-fit]", timeout=10000)
            n = pg.locator("[data-testid=tests-group-fit] + .grid .pcard").count()
            check(f"[{tag}] Tests shows the Fitness for purpose group with 11 tests", n == 11, n)
            pg.locator("[data-testid=tests-group-fit]").scroll_into_view_if_needed(); pg.screenshot(path=f"{SHOTS}/list-{tag}.png")
            pg.locator(".pcard:has-text('Utility DTT') .pinfo").click(); time.sleep(0.6)
            body = txt(pg, "body")
            check(f"[{tag}] the info panel has the five sections and says RTT/2", all(s in body.lower() for s in ("what it tests", "how it works", "what you need", "typical use")) and "one-way estimate" in body.lower(), body[-300:].replace("\n", " "))
            check(f"[{tag}] no horizontal page scroll", pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
            pg.close()

        pg = br.new_page(viewport={"width": 1280, "height": 900}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        # ------------------------------------------------ failover: 30 s, the port dropped for 5 s at the far end, later 2 s at the sending end
        open_test(pg, "Failover / recovery time", 30)
        check("failover setup shows the outage limit on the row", "outage ≤ 1.00 s" in txt(pg, "[data-testid=ts-row-1]"), txt(pg, "[data-testid=ts-row-1]").replace("\n", " "))
        start(pg); time.sleep(6)
        block("INPUT", True); t = time.monotonic(); time.sleep(3.5)
        banner = txt(pg, "[data-testid=link-down]") if pg.locator("[data-testid=link-down]").count() else ""
        pg.screenshot(path=f"{SHOTS}/failover-link-down.png")
        time.sleep(1.5); block("INPUT", False); len1 = time.monotonic() - t
        check("live view says 'link down for X s' during the outage", "link down for" in banner, banner.replace("\n", " "))
        time.sleep(3)
        check("the banner goes away when the link is back", pg.locator("[data-testid=link-down]").count() == 0)
        time.sleep(2); len2 = outage("OUTPUT", 2.0)
        r = finished(pg, 60); s = r["summary"]; x = s["streams"][0]; o = x["outages"]
        ls = [e["ms"] / 1000 for e in o["list"]]
        check("failover: two outages detected", o["count"] == 2, o["list"])
        check(f"failover: outage 1 duration within 1 s of the {len1:.2f} s injected", ls and abs(ls[0] - len1) <= 1.0, ls)
        check(f"failover: outage 2 (send side blocked) within 1 s of {len2:.2f} s, and the run survived it", len(ls) > 1 and abs(ls[1] - len2) <= 1.0 and x["avail"]["unsent"] > 50, (ls, x["avail"]["unsent"]))
        check("failover: judged FAIL on the 1 s maximum recovery time", r["verdict"] == "FAIL" and "maximum recovery time" in " ".join(s["verdict"]["reasons"]), s["verdict"])
        check("failover: no unavailable time for outages under 10 s", x["avail"]["uas"] == 0 and x["avail"]["ses"] >= 5, x["avail"])
        check("failover result lists every outage on screen", pg.locator("[data-testid^=av-outage-1-]").count() == 2 and pg.locator("[data-testid=avail]").count() == 1, pg.locator("[data-testid=avail]").inner_text().replace("\n", " "))
        pg.screenshot(path=f"{SHOTS}/failover-result.png", full_page=True)
        first = r["id"]
        # ------------------------------------------------ soak: 40 s, 15 s of it dropped -> unavailable time
        pg.evaluate("sessionStorage.clear()")
        open_test(pg, "Soak · availability over 24 h", 40)
        start(pg); time.sleep(8)
        len3 = outage("INPUT", 15.0)
        r = finished(pg, 75); s = r["summary"]; x = s["streams"][0]; a = x["avail"]
        want = 100.0 * (a["measured_s"] - a["uas"]) / a["measured_s"]
        check(f"soak: unavailable seconds match the {len3:.1f} s outage (±1 s)", abs(a["uas"] - len3) <= 1.0, a)
        check("soak: availability = (measured - unavailable) / measured", abs(a["availability_pct"] - want) < 0.001 and 38 <= a["measured_s"] <= 43, (a["availability_pct"], want, a["measured_s"]))
        check("soak: longest lost run is about 15 s of 20 packets/s", abs(a["longest_loss_pkts"] - len3 * 20) <= 20, a["longest_loss_pkts"])
        check("soak: FAIL on availability", r["verdict"] == "FAIL" and "availability was" in " ".join(s["verdict"]["reasons"]), s["verdict"]["reasons"])
        pg.screenshot(path=f"{SHOTS}/soak-result.png", full_page=True)
        second = r["id"]
        pdf = http(A, "GET", f"/api/report.pdf?run_ids={second}", raw=True)
        open(f"{SHOTS}/soak-report.pdf", "wb").write(pdf)
        check("PDF report builds", pdf[:4] == b"%PDF", len(pdf))
        c = http(A, "GET", f"/api/compare?run_ids={first},{second}")
        keys = [row["key"] for row in c["rows"]]
        check("compare shows availability and outage rows", {"avail", "uas", "outages", "outage"} <= set(keys), keys)
        pg.goto(f"http://127.0.0.1:{A}/#results"); time.sleep(1.5)
        pg.locator(f"tr[data-id='{second}'], [data-run='{second}']").first.click(); pg.wait_for_selector("[data-testid=avail]", timeout=10000)
        check("Results shows the availability block", "unavailable s" in txt(pg, "[data-testid=avail]").lower(), txt(pg, "[data-testid=avail]")[:200].replace("\n", " "))
        check("no page errors", not errs, errs)
        br.close()


try:
    main()
finally:
    for p in procs:
        try: os.killpg(p.pid, signal.SIGTERM)
        except Exception: pass
    bad = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(bad)}/{len(results)} checks passed" + (f"; FAILED: {bad}" if bad else ""), f"(logs {TMP})")
sys.exit(1 if bad or not results else 0)
