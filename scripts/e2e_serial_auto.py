#!/usr/bin/env python3
"""Two app instances in a private network namespace, joined by a socat pty pair ("the null-modem cable") and loopback ("the Ethernet cable").
Each instance sees only its own end as a serial adapter, so "auto" really resolves on each side. Drives the browser: New test defaults, a
the baseline set's serial only run, and the whole "Ethernet + serial baseline" set twice at its real lengths (about 3 minutes each).
Prints 'CHECK name | pass/FAIL | evidence'. Screenshots -> docs/dev/serial-auto-shots/"""
import json, os, signal, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "docs", "dev", "serial-auto-shots"); os.makedirs(SHOTS, exist_ok=True)
TMP = tempfile.mkdtemp(prefix="tt-serauto-"); procs, results = [], []
A, B = 18890, 18891


def check(name, ok, ev=""):
    results.append((name, bool(ok))); print(f"CHECK {name} | {'pass' if ok else 'FAIL'} | {str(ev)[:500]}", flush=True)


def http(port, method, path, body=None, raw=False):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as f:
        d = f.read()
        if raw: return d
        return json.loads(d) if d else None


def cable():
    p = subprocess.Popen(["socat", "-d", "-d", "pty,raw,echo=0", "pty,raw,echo=0"], stderr=subprocess.PIPE, text=True, start_new_session=True)
    procs.append(p); paths = []
    while len(paths) < 2:
        line = p.stderr.readline()
        if "PTY is" in line: paths.append(line.split("PTY is")[1].strip())
    return paths


def app(role, port, serial):
    env = dict(os.environ, TT_TEST_HOOKS="1", TT_ASSUME_SYNCED="1", PYTHONPATH=ROOT, TT_NO_DISCOVERY="1", TT_NO_NET_WATCHDOG="1", TT_PORT=str(port), TT_EXTRA_SERIAL_PORTS=serial)
    p = subprocess.Popen([os.path.join(ROOT, "venv/bin/python"), "-m", "traffic_tester", "--role", role, "--port", str(port), "--host", "127.0.0.1", "--data-dir", f"{TMP}/{role}"],
                         env=env, stdout=open(f"{TMP}/{role}.log", "w"), stderr=subprocess.STDOUT, start_new_session=True)
    procs.append(p)
    for _ in range(80):
        try: http(port, "GET", "/api/status"); return
        except Exception: time.sleep(0.25)
    raise RuntimeError("app did not start")


def txt(pg, sel):
    return pg.inner_text(sel).strip()


def tests_page(pg):
    pg.goto(f"http://127.0.0.1:{A}/"); pg.wait_for_selector("[data-testid=home-links]", timeout=15000)
    pg.locator("[data-tab=tests]:visible").first.click(); pg.wait_for_selector("[data-testid=baseline-card]", timeout=10000)


def run_set(pg, tag):
    pg.click("[data-testid=baseline-start]"); pg.wait_for_selector("[data-testid=baseline-set][data-state=run]", timeout=20000)
    time.sleep(6)
    pg.screenshot(path=f"{SHOTS}/set-running-{tag}.png", full_page=True)
    pg.wait_for_selector("[data-testid=baseline-set][data-state=done]", timeout=400000); time.sleep(1.5)
    return http(A, "GET", "/api/baseline")["set"]


def main():
    subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
    ends = cable()
    app("A", A, ends[0]); app("B", B, ends[1])
    http(A, "PUT", "/api/pi", {"name": "pi1"}); http(B, "PUT", "/api/pi", {"name": "pi2"})
    http(A, "POST", "/api/peers", {"host": f"127.0.0.1:{B}"})
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=["--no-sandbox"])
        errs = []
        pg = br.new_page(viewport={"width": 1280, "height": 900}); pg.on("pageerror", lambda e: errs.append(str(e)))
        # ------------------------------------------------ a new serial test
        tests_page(pg)
        pg.click("[data-testid=setup-create-custom-test]"); pg.wait_for_selector("[data-testid=nt-page]"); time.sleep(1.0)
        pg.click("[data-testid=nt-port-serialauto]"); time.sleep(1.5)
        line = txt(pg, "[data-testid=nt-line-port]")
        check("new serial test: the port line says automatic, 38400 baud", "Automatic — the USB-serial adapter plugged in" in line and "38400" in line, line)
        check("new serial test: the 38400 chip is the chosen one", pg.get_attribute("[data-testid=nt-baud-38400]", "aria-pressed") == "true")
        time.sleep(2.0)
        pg.screenshot(path=f"{SHOTS}/new-test.png", full_page=True)
        # ------------------------------------------------ serial only (it replaced the Back-to-back baseline preset): live view, result, report
        tests_page(pg)
        pg.click("[data-testid=baseline-open]"); pg.wait_for_selector("[data-testid=baseline-start]:not([disabled])", timeout=10000)
        pg.check("[data-testid=baseline-serial-only]"); pg.click("[data-testid=baseline-start]")
        pg.wait_for_selector("[data-testid=baseline-set][data-state=run]", timeout=20000)
        pg.screenshot(path=f"{SHOTS}/live.png", full_page=True)
        pg.wait_for_selector("[data-testid=baseline-set][data-state=done]", timeout=150000)
        s = http(A, "GET", "/api/baseline")["set"]
        check("serial only: one part, finished", [p["status"] for p in s["parts"]] == ["finished"] and s["serial_only"], s["parts"])
        rid = http(A, "GET", "/api/runs")[0]["id"]; r = http(A, "GET", f"/api/runs/{rid}")
        check("serial only at 38400 over the pair passes and records the ports", r["verdict"] == "PASS" and r["profile"]["serial"]["baud"] == 38400
              and r["summary"]["serial_ports"] == {"port": ends[0], "auto": True, "far_port": ends[1]}, (r["verdict"], r["summary"].get("serial_ports"), r["summary"].get("rtt_ms")))
        pg.goto(f"http://127.0.0.1:{A}/#results"); time.sleep(1.0); pg.locator(f"tr[data-run='{rid}']").click()
        pg.wait_for_selector("[data-testid=result-serial-port]", timeout=10000)
        shown = txt(pg, "[data-testid=result-serial-port]")
        check("the result shows the port picked", ends[0] in shown and ends[1] in shown, shown)
        pdf = http(A, "GET", f"/api/report.pdf?run_ids={rid}", raw=True)
        open(f"{TMP}/r.pdf", "wb").write(pdf)
        text = subprocess.run(["pdftotext", f"{TMP}/r.pdf", "-"], capture_output=True, text=True).stdout
        check("the PDF report names the serial ports used", "Serial ports used" in text and ends[0] in text, [l for l in text.splitlines() if "Serial ports" in l])
        # ------------------------------------------------ 24 h soak page -> "Serial cable or radio instead" (it took over from the Overnight soak preset)
        tests_page(pg)
        n_profiles = len(http(A, "GET", "/api/profiles"))
        pg.locator(".pcard:has-text('Soak · availability over 24 h') [data-act=pick]").first.click(); pg.wait_for_selector("[data-testid=ts-serial]", timeout=15000)
        time.sleep(1.0); pg.evaluate("window.scrollTo(0,0)"); pg.screenshot(path=f"{SHOTS}/soak-page.png", full_page=False)
        pg.click("[data-testid=ts-serial]"); pg.wait_for_selector("[data-testid=nt-page]", timeout=15000); time.sleep(1.5)
        line = txt(pg, "[data-testid=nt-line-port]")
        check("serial soak opens a filled-in New test page: serial, 38400, nothing saved", "38400" in line and len(http(A, "GET", "/api/profiles")) == n_profiles, line)
        pg.wait_for_selector("[data-nt=start]:not([disabled])", timeout=20000); time.sleep(1.0)
        pg.screenshot(path=f"{SHOTS}/soak-serial.png", full_page=True)
        pg.click("[data-nt=start]"); pg.wait_for_selector("[data-testid=run-serial-port]:has-text('/dev/')", timeout=20000); time.sleep(8)
        run = http(A, "GET", "/api/runs")[0]; r = http(A, "GET", f"/api/runs/{run['id']}")
        got = {k: r["profile"][k] for k in ("name", "transport", "interval_ms", "duration_s", "idle_gaps_s", "idle_mode")}
        check("it runs as the serial soak: 100 ms, 24 h, quiet checks up to 10 min mixed in", got == {"name": "Soak · serial cable or radio", "transport": "serial", "interval_ms": 100,
              "duration_s": 86400, "idle_gaps_s": [5, 30, 120, 600], "idle_mode": "interleaved"}, got)
        http(A, "POST", f"/api/runs/{run['id']}/stop", {})
        for _ in range(60):
            if not http(A, "GET", "/api/status")["run"]["running"]: break
            time.sleep(0.5)
        # ------------------------------------------------ the set, twice, real lengths
        tests_page(pg); pg.screenshot(path=f"{SHOTS}/tests-list.png", full_page=True)
        pg.click("[data-testid=baseline-open]"); pg.wait_for_selector("[data-testid=baseline-start]:not([disabled])", timeout=10000)
        pg.uncheck("[data-testid=baseline-serial-only]")
        pg.screenshot(path=f"{SHOTS}/set-setup.png", full_page=True)
        s = run_set(pg, "first")
        got = [(p["status"], p["pass"], p.get("numbers"), p.get("serial"), p["error"]) for p in s["parts"]]
        check("set: all three parts finished", [p["status"] for p in s["parts"]] == ["finished"] * 3, got)
        check("set: serial part used each side's own adapter", (s["parts"][0].get("serial") or {}) == {"port": ends[0], "auto": True, "far_port": ends[1]}, s["parts"][0].get("serial"))
        pg.screenshot(path=f"{SHOTS}/set-done.png", full_page=True)
        pg.click("[data-testid=baseline-save]"); pg.wait_for_selector("[data-testid=baseline-saved]", timeout=10000)
        check("set: Save as baseline marks all three", all(p["is_baseline"] for p in http(A, "GET", "/api/baseline")["set"]["parts"]))
        s = run_set(pg, "second")
        vs = [p.get("vs") for p in s["parts"]]
        check("set run again: every part shows its change against the baseline", all(v and v.startswith("vs baseline:") for v in vs) and pg.locator("[data-testid^=baseline-vs-]").count() == 3, vs)
        pg.screenshot(path=f"{SHOTS}/set-compared.png", full_page=True)
        before = [p["is_baseline"] for p in http(A, "GET", "/api/baseline")["set"]["parts"]]
        label = txt(pg, "[data-testid=baseline-save]")
        pg.click("[data-testid=baseline-save]"); pg.wait_for_selector("#mYes", timeout=5000); pg.screenshot(path=f"{SHOTS}/set-replace-confirm.png")
        pg.click("#mNo"); time.sleep(1.0)
        after = [p["is_baseline"] for p in http(A, "GET", "/api/baseline")["set"]["parts"]]
        check("a later run offers 'Replace the baseline', asks first, and cancelling keeps the old one", "Replace the baseline" in label and before == after == [False] * 3, (label, before, after))
        pg.click("[data-testid=baseline-result-1]"); pg.wait_for_selector("[data-testid=result-vs-baseline]", timeout=10000)
        check("Open result shows the run with its vs-baseline line", "vs baseline" in txt(pg, "[data-testid=result-vs-baseline]"), txt(pg, "[data-testid=result-vs-baseline]"))
        pg.close()
        ph = br.new_page(viewport={"width": 390, "height": 844}); ph.on("pageerror", lambda e: errs.append(str(e)))
        tests_page(ph); ph.click("[data-testid=baseline-open]"); ph.wait_for_selector("[data-testid=baseline-set]", timeout=10000); time.sleep(1.0)
        check("phone: no horizontal page scroll on the set page", ph.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
        ph.screenshot(path=f"{SHOTS}/set-phone.png", full_page=True)
        ph.click("[data-testid=baseline-close]"); ph.wait_for_selector("[data-testid=baseline-card]", timeout=8000)
        check("← Tests returns to the list", True)
        br.close()
    check("no script errors in the browser", not errs, errs)


try:
    main()
finally:
    for p in procs:
        try: os.killpg(p.pid, signal.SIGKILL)
        except Exception: pass
bad = [n for n, ok in results if not ok]
print(f"{len(results) - len(bad)}/{len(results)} checks passed", flush=True)
sys.exit(1 if bad or not results else 0)
