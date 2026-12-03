"""Light / dark theme and a click-through of every screen in BOTH themes, desktop 1440 and phone 390, against two local instances and a serial pty pair:
the header switch (the only theme control), persistence, first visit follows the system, no flash; every tab and Setup page (no console errors, no 4xx/5xx,
no sideways scroll, WCAG AA text contrast, controls on screen); a real run started and stopped, its result, a comparison, both PDFs; a serial capture
started and stopped; a setting saved; printing is light. Prints 'CHECK name | pass/FAIL | evidence'. Run: scripts/e2e-theme.sh
Screenshots -> docs/dev/goose-adopt-shots/ (TT_THEME_SHOTS overrides). TT_THEME_URL=http://host:port runs only the read-only screen checks against a live instance."""
import json, os, re, signal, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.environ.get("TT_THEME_SHOTS") or os.path.join(ROOT, "docs", "dev", "goose-adopt-shots"); os.makedirs(SHOTS, exist_ok=True)
TMP = tempfile.mkdtemp(prefix="tt-theme-"); procs, results = [], []
LIVE = os.environ.get("TT_THEME_URL", "").rstrip("/")
A, B = 19080, 19081
PTY = []                                      # the serial line the capture listens on
BASE = LIVE or f"http://127.0.0.1:{A}"
SIZES = (("desktop", 1440, 900), ("phone", 390, 844))
PAGES = ["home", "tests", "generator", "sniffer", "results", "config", "config/pis", "config/network", "config/time", "config/update", "config/password", "config/help"]


def check(name, ok, ev=""):
    results.append((name, bool(ok))); print(f"CHECK {name} | {'pass' if ok else 'FAIL'} | {str(ev)[:400]}", flush=True)


def http(port, method, path, body=None):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=60) as f:
        d = f.read()
        return json.loads(d) if d else None


def app(port, data, extra):
    env = dict(os.environ, TT_TEST_HOOKS="1", TT_ASSUME_SYNCED="1", PYTHONPATH=ROOT, TT_NO_DISCOVERY="1", TT_NO_DEFAULT_REFLECTOR="1", **extra)
    p = subprocess.Popen([os.path.join(ROOT, "venv/bin/python"), "-m", "traffic_tester", "--role", "A", "--port", str(port), "--host", "127.0.0.1", "--data-dir", f"{TMP}/{data}"],
                         env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, start_new_session=True)
    procs.append(p)
    for _ in range(80):
        try: http(port, "GET", "/api/status"); return
        except Exception: time.sleep(0.25)
    raise RuntimeError("app did not start")


def pty_pair():
    p = subprocess.Popen(["socat", "-d", "-d", "pty,raw,echo=0", "pty,raw,echo=0"], stderr=subprocess.PIPE, text=True, start_new_session=True); procs.append(p)
    ptys = []
    while len(ptys) < 2:
        m = re.search(r"PTY is (\S+)", p.stderr.readline())
        if m: ptys.append(m.group(1))
    return ptys


# WCAG 2.1 contrast of every visible piece of text against what is really behind it (translucent layers composited). Disabled controls are exempt, as in WCAG.
CONTRAST = r"""() => {
  const rgba = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (m) { const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; }
    const c = s.match(/color\(srgb ([^)]+)\)/); if (c) { const p = c[1].split(/[ \/]+/).filter(Boolean).map(Number); return [p[0]*255, p[1]*255, p[2]*255, p.length > 3 ? p[3] : 1]; } return null; };
  const over = (top, bot) => [0, 1, 2].map(i => top[i] * top[3] + bot[i] * (1 - top[3])).concat(1);
  const lum = c => { const v = [0, 1, 2].map(i => { const x = c[i] / 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const bad = new Map(); let seen = 0;
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) {
    const text = n.textContent.trim(); if (!/[A-Za-z0-9]/.test(text)) continue;
    const el = n.parentElement; if (!el || el.closest('script,style,svg,option,#aiContext,[disabled],[aria-disabled=true],[inert]')) continue;
    const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); if (b.width < 2 || b.height < 2) continue;
    if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const cs = getComputedStyle(el); let fg = rgba(cs.color); if (!fg) continue;
    const chain = []; let op = 1, grad = false;
    for (let e = el; e; e = e.parentElement) { const s = getComputedStyle(e); op *= +s.opacity; const bg = rgba(s.backgroundColor); if (bg && bg[3] > 0) { chain.push(bg); if (bg[3] === 1) break; } if (s.backgroundImage !== 'none' && !(bg && bg[3] === 1)) grad = true; }
    if (grad || op < 0.5) continue;
    let back = rgba(getComputedStyle(document.body).backgroundColor) || [255, 255, 255, 1];
    for (let i = chain.length - 1; i >= 0; i--) back = over(chain[i], back);
    fg = over([fg[0], fg[1], fg[2], fg[3] * op], back);
    const [hi, lo] = [lum(fg), lum(back)].sort((x, y) => y - x), ratio = (hi + 0.05) / (lo + 0.05);
    const px = parseFloat(cs.fontSize), large = px >= 24 || (px >= 18.66 && +cs.fontWeight >= 700); seen++;
    if (ratio < (large ? 3 : 4.5) - 0.01) { const key = `${el.tagName.toLowerCase()}.${(el.className || '').toString().split(' ')[0]}`; if (!bad.has(key)) bad.set(key, `${key} "${text.slice(0, 30)}" ${ratio.toFixed(2)}`); }
  }
  return { seen, bad: [...bad.values()] };
}"""


def watch(pg, errs):
    pg.on("pageerror", lambda e: errs.append("pageerror " + str(e)))
    pg.on("console", lambda m: errs.append("console " + m.text) if m.type == "error" else None)
    pg.on("response", lambda r: errs.append(f"{r.status} {r.request.method} {r.url.split('/', 3)[-1]}") if r.status >= 400 else None)


def theme_of(pg):
    return pg.evaluate("document.documentElement.dataset.theme")


def screen(pg, label, shot=None):
    over = pg.evaluate("document.documentElement.scrollWidth - innerWidth")
    check(f"{label}: no sideways page scroll", over <= 1, f"overflow {over}px")
    c = pg.evaluate(CONTRAST)
    check(f"{label}: text contrast meets WCAG AA ({c['seen']} texts)", c["seen"] > 3 and not c["bad"], c["bad"][:6])
    box = pg.locator("#themeBtn").bounding_box()
    check(f"{label}: header theme switch is on screen, at least 40x40", bool(box) and box["x"] >= 0 and box["x"] + box["width"] <= pg.viewport_size["width"] + 1 and box["width"] >= 40 and box["height"] >= 40, box)
    if shot: pg.screenshot(path=os.path.join(SHOTS, shot + ".png"))


def go(pg, page):
    pg.evaluate(f"location.hash = '{page}'"); time.sleep(0.9)


def lamps_fit(pg):
    return pg.evaluate("(() => { const s = document.querySelector('#lamps'); return [s.scrollWidth, s.clientWidth]; })()")


def switching(br):
    for scheme, want in (("light", "light"), ("dark", "dark"), ("no-preference", None)):
        ctx = br.new_context(viewport={"width": 1440, "height": 900}, color_scheme=scheme); pg = ctx.new_page()
        pg.goto(BASE + "/"); pg.wait_for_selector("[data-testid=home-library]")
        got = theme_of(pg)
        if want: check(f"first visit with the system set to {scheme}: opens {want}", got == want, got)
        else: check("first visit with no preference reported: a theme is chosen and stored", got in ("light", "dark") and pg.evaluate("localStorage.getItem('tt-theme')") == got, got)
        ctx.close()
    for tag, w, h in SIZES:
        ctx = br.new_context(viewport={"width": w, "height": h}, color_scheme="dark", has_touch=tag == "phone", is_mobile=tag == "phone"); pg = ctx.new_page(); errs = []; watch(pg, errs)
        pg.goto(BASE + "/"); pg.wait_for_selector("[data-testid=home-library]")
        check(f"[{tag}] Home has no second theme control", pg.locator("[data-testid^=home-theme], [data-theme-set]").count() == 0 and pg.locator("[data-testid=top-switch-theme]").count() == 1)
        box = pg.locator("[data-testid=top-switch-theme]").bounding_box()
        check(f"[{tag}] the top switch is in the first screenful of Home", box and box["y"] < 260, box)
        sw = lambda: pg.get_attribute("#themeBtn", "aria-checked")
        check(f"[{tag}] dark: the switch says so", theme_of(pg) == "dark" and sw() == "true")
        bg_dark = pg.evaluate("getComputedStyle(document.body).backgroundColor")
        pg.click("[data-testid=top-switch-theme]"); time.sleep(0.5)
        bg_light = pg.evaluate("getComputedStyle(document.body).backgroundColor")
        head = pg.evaluate("[getComputedStyle(document.querySelector('.top')).backgroundColor, getComputedStyle(document.querySelector('#transport')).backgroundColor, document.querySelector('meta[name=theme-color]').content]")
        check(f"[{tag}] the top switch turns the whole app light (page, header, transport bar, browser bar)", bg_dark != bg_light and theme_of(pg) == "light" and sw() == "false" and head == ["rgb(255, 255, 255)", "rgb(255, 255, 255)", "#ffffff"], f"{bg_dark} -> {bg_light} {head}")
        pg.emulate_media(color_scheme="dark"); pg.reload(); pg.wait_for_selector("[data-testid=home-library]")
        check(f"[{tag}] the choice survives a reload and beats the system setting", theme_of(pg) == "light" and sw() == "false", theme_of(pg))
        pg.click("#themeBtn"); time.sleep(0.5)
        check(f"[{tag}] the header switch turns it back", theme_of(pg) == "dark" and sw() == "true" and pg.evaluate("localStorage.getItem('tt-theme')") == "dark")
        go(pg, "tests"); pg.click("#themeBtn"); time.sleep(0.4)
        check(f"[{tag}] the header switch works away from Home and stays on that screen", theme_of(pg) == "light" and pg.get_attribute("[data-tab=tests]", "aria-selected") == "true")
        pg.focus("#themeBtn"); pg.keyboard.press("Space"); time.sleep(0.4)
        check(f"[{tag}] the header switch works from the keyboard", theme_of(pg) == "dark")
        pg.click(".pcard [data-act=pick] >> nth=0"); pg.wait_for_selector("[data-testid=nt-page], [data-testid=ts-page]"); time.sleep(0.6)
        before = pg.evaluate("document.querySelector('#main').firstElementChild.dataset.mark = 'same'")
        pg.click("#themeBtn"); time.sleep(0.5)
        check(f"[{tag}] switching on a form does not rebuild it (what is typed stays)", pg.evaluate("document.querySelector('#main').firstElementChild.dataset.mark") == "same", before)
        pg.click("#themeBtn"); go(pg, "home")
        fit = lamps_fit(pg)
        check(f"[{tag}] header: no status lamp is cut off", fit[0] <= fit[1] + 1, fit)
        if tag == "phone":
            for width in (360, 375):
                pg.set_viewport_size({"width": width, "height": 780}); time.sleep(0.5)
                box = pg.locator("#themeBtn").bounding_box()
                # the lamp strip itself is not touched by the switch here (at these widths it is already a few px tight on master)
                check(f"[phone {width}] switch on screen and outside the lamp bar", box["x"] + box["width"] <= width + 1 and pg.locator(".top #themeBtn").count() == 0, box)
        check(f"[{tag}] switching: no console errors, no failed requests", not errs, errs[:4])
        ctx.close()


def screens(br, run_ids=()):
    for theme in ("dark", "light"):
        for tag, w, h in SIZES:
            ctx = br.new_context(viewport={"width": w, "height": h}, color_scheme=theme, has_touch=tag == "phone", is_mobile=tag == "phone", accept_downloads=True); pg = ctx.new_page(); errs = []; watch(pg, errs)
            pg.goto(BASE + "/"); pg.wait_for_selector("[data-testid=home-library]"); time.sleep(0.8)
            for page in PAGES:
                go(pg, page)
                screen(pg, f"[{theme} {tag}] {page}", f"{theme}-{tag}-{page.replace('/', '-')}")
            # the filter chips, a test's information sheet and a test page
            go(pg, "tests")
            for chip in pg.eval_on_selector_all("[data-gchip]", "els => els.map(e => e.dataset.gchip)"):
                pg.click(f"[data-gchip={chip}]"); time.sleep(0.15)
            pg.click("[data-gchip=all]")
            pg.click(".pcard >> nth=0"); pg.wait_for_selector("#modal .box"); time.sleep(0.3)
            screen(pg, f"[{theme} {tag}] test information sheet"); pg.keyboard.press("Escape"); time.sleep(0.3)
            pg.click(".pcard:has-text('DER trip test') [data-act=pick] >> nth=0"); pg.wait_for_selector("[data-testid=nt-page]"); time.sleep(1.0)
            screen(pg, f"[{theme} {tag}] test page (serial trip)", f"{theme}-{tag}-testpage")
            pg.click("[data-tab=tests]"); pg.wait_for_selector(".pcard"); pg.click(".pcard:has-text('Utility DTT') [data-act=pick] >> nth=0"); pg.wait_for_selector("[data-testid=ts-page]"); time.sleep(1.0)
            screen(pg, f"[{theme} {tag}] test set page", f"{theme}-{tag}-testset")
            if run_ids:
                go(pg, "results"); pg.wait_for_selector("tr[data-run]"); pg.click("tr[data-run] >> nth=0"); time.sleep(1.5)
                screen(pg, f"[{theme} {tag}] results with an open result", f"{theme}-{tag}-result")
            # every library card on Home opens its test
            go(pg, "home"); pg.wait_for_selector("[data-testid=home-library]")
            ids = pg.eval_on_selector_all("[data-glib]", "els => els.map(e => e.dataset.glib)")
            opened = 0
            for i in ids:
                go(pg, "home"); pg.click(f"[data-glib='{i}']"); pg.wait_for_selector("[data-testid=nt-page], [data-testid=ts-page]", timeout=10000); opened += 1; time.sleep(0.2)
            check(f"[{theme} {tag}] every Home library card opens its test", ids and opened == len(ids), f"{opened}/{len(ids)}")
            go(pg, "home")
            check(f"[{theme} {tag}] click-through: theme held, no console errors, no 4xx/5xx", theme_of(pg) == theme and not errs, errs[:5])
            if theme == "dark":
                pg.emulate_media(media="print"); time.sleep(0.3)
                pr = pg.evaluate("[getComputedStyle(document.body).backgroundColor, getComputedStyle(document.body).color]")
                check(f"[{tag}] printing the page from the dark theme comes out dark ink on white", pr == ["rgb(255, 255, 255)", "rgb(31, 35, 40)"], pr)
                pg.emulate_media(media="screen")
            ctx.close()


def flows(br, tap):
    """Start / stop a real run twice, open the result, compare, both PDFs, serial capture start / stop, save a setting. Once per theme."""
    ids = []
    for theme, tag, w, h in (("dark", "desktop", 1440, 900), ("light", "phone", 390, 844), ("light", "desktop", 1440, 900), ("dark", "phone", 390, 844)):
        t = f"[{theme} {tag}]"
        ctx = br.new_context(viewport={"width": w, "height": h}, color_scheme=theme, has_touch=tag == "phone", is_mobile=tag == "phone", accept_downloads=True); pg = ctx.new_page(); errs = []; watch(pg, errs)
        pg.goto(BASE + "/#tests"); pg.wait_for_selector(".pcard")
        mine = []
        for n in range(2):
            pg.click("[data-tab=tests]"); pg.wait_for_selector(".pcard")
            pg.click(".pcard:has-text('Quick link check') >> nth=0 >> [data-act=pick]"); pg.wait_for_selector("[data-testid=nt-page]")
            pg.wait_for_selector("[data-testid=tb-start]:not([disabled])", timeout=25000)
            pg.click("[data-testid=tb-start]"); pg.wait_for_selector("#runBanner", timeout=10000); pg.wait_for_selector("#chart canvas", timeout=10000); time.sleep(4)
            if n == 0:
                screen(pg, f"{t} run screen while running", f"{theme}-{tag}-run")
                check(f"{t} run screen has the path strip, the five tiles and the trend chart", pg.locator("#ghops").count() == 1 and pg.locator("#stats .stat").count() == 5 and pg.locator("#chart canvas").count() >= 1)
                pg.click("#themeBtn"); time.sleep(2)
                check(f"{t} switching mid-run keeps the run going and redraws the chart", pg.inner_text("[data-testid=tb-word]") == "RUNNING" and pg.locator("#chart canvas").count() >= 1 and pg.locator("#stats .stat").count() == 5)
                pg.click("#themeBtn"); time.sleep(1.5)
            if pg.inner_text("[data-testid=tb-word]") == "RUNNING":
                pg.click("[data-testid=tb-start]"); pg.wait_for_selector("#modal .box"); pg.click("#modal .box .btn.primary, #modal .box .btn.danger >> nth=0")
            pg.wait_for_function("document.querySelector('[data-testid=tb-word]').textContent !== 'RUNNING'", timeout=20000); time.sleep(1.5)
            runs = http(A, "GET", "/api/runs?limit=1"); mine.append(runs[0]["id"])
        check(f"{t} two real runs started and stopped from the transport bar", len(set(mine)) == 2, mine); ids += mine
        screen(pg, f"{t} finished run", f"{theme}-{tag}-done")
        go(pg, "results"); pg.wait_for_selector(f"tr[data-run='{mine[1]}']"); pg.click(f"tr[data-run='{mine[1]}']"); time.sleep(1.5)
        screen(pg, f"{t} the result", f"{theme}-{tag}-result-run")
        with pg.expect_download() as dl: pg.click(f"a[href='/api/report.pdf?run_ids={mine[1]}'] >> nth=0")
        pdf = open(dl.value.path(), "rb").read()
        check(f"{t} PDF report downloads", pdf[:5] == b"%PDF-" and len(pdf) > 2000, len(pdf))
        pg.goto(BASE + "/#results"); pg.reload(); pg.wait_for_selector("[data-testid=results-select]"); pg.click("[data-testid=results-select]")
        for i in mine: pg.check(f"[data-testid=results-pick-{i}]")
        pg.click("[data-testid=results-compare]"); pg.wait_for_selector("[data-testid=compare-pdf]"); time.sleep(1.5)
        screen(pg, f"{t} comparison", f"{theme}-{tag}-compare")
        with pg.expect_download() as dl: pg.click("[data-testid=compare-pdf]")
        pdf = open(dl.value.path(), "rb").read()
        check(f"{t} comparison PDF downloads", pdf[:5] == b"%PDF-" and len(pdf) > 2000, len(pdf))
        pg.click("#themeBtn"); time.sleep(1.2)
        screen(pg, f"{t} comparison after switching")
        pg.click("#themeBtn"); time.sleep(0.8)
        # sniffer: serial tap, start and stop from the screen
        go(pg, "sniffer"); pg.wait_for_selector("[data-testid=sniff-tap]"); pg.select_option("[data-testid=sniff-tap]", "serial"); time.sleep(0.8)
        pg.select_option("select[data-ch='0'][data-k='port']", PTY[0]); time.sleep(0.4)
        screen(pg, f"{t} sniffer setup (serial)", f"{theme}-{tag}-sniffer-setup")
        pg.click("[data-testid=tb-start]"); pg.wait_for_selector("[data-testid=sniff-wb]", timeout=15000)
        tap()
        pg.wait_for_selector("#pkList .pr", timeout=15000); time.sleep(1)
        pg.click("#pkList .pr >> nth=0"); time.sleep(0.8)
        if tag == "desktop": check(f"{t} sniffer field guide is shown beside the decode", pg.locator("[data-testid=sniff-wb] .gguide:visible, .gguide:visible").count() >= 1)
        screen(pg, f"{t} sniffer capturing", f"{theme}-{tag}-sniffer-live")
        pg.click("[data-testid=tb-start]")
        if pg.locator("#modal .box").count(): pg.click("#modal .box .btn.primary, #modal .box .btn.danger >> nth=0")
        pg.wait_for_function("document.querySelector('[data-testid=tb-word]').textContent !== 'CAPTURING'", timeout=20000); time.sleep(1.5)
        check(f"{t} capture started and stopped from the screen", pg.inner_text("[data-testid=tb-word]") != "CAPTURING", pg.inner_text("[data-testid=tb-word]"))
        # settings save
        name = f"pi1-{theme[0]}{tag[0]}"
        go(pg, "config/pis"); pg.wait_for_selector("[data-testid=thispi-name-input]"); pg.fill("[data-testid=thispi-name-input]", name); pg.click("[data-testid=thispi-name-save]"); time.sleep(1.5)
        check(f"{t} a setting saves (Pi name)", http(A, "GET", "/api/status")["pi"]["name"] == name, http(A, "GET", "/api/status")["pi"]["name"])
        http(A, "PUT", "/api/pi", {"name": "pi1"})
        check(f"{t} flows: no console errors, no 4xx/5xx", not errs, errs[:5])
        ctx.close()
    return ids


def mb_events(br):
    """The network-event buttons on a LIVE Mirrored Bits run (pi1 -> pi2 over UDP): each one changes the impairment the app reports, and a second tap removes it."""
    for theme, tag, w, h in (("dark", "desktop", 1440, 900), ("light", "phone", 390, 844)):
        t = f"[{theme} {tag}]"
        ctx = br.new_context(viewport={"width": w, "height": h}, color_scheme=theme, has_touch=tag == "phone", is_mobile=tag == "phone"); pg = ctx.new_page(); errs = []; watch(pg, errs)
        pg.goto(BASE + "/#tests"); pg.wait_for_selector(".pcard")
        pg.locator(".pcard", has=pg.locator("h3 .pname", has_text="SEL-351 / 751 / 651R class (300 series) — 240 msg/s @60 Hz")).first.locator(".acts [data-act=edit]").click(); pg.wait_for_selector("[data-testid=nt-page]")
        pg.click("[data-testid=nt-head-port]"); pg.click("[data-testid=nt-port-auto]"); time.sleep(0.4)
        if not pg.locator("[data-testid=nt-row-proto].open").count(): pg.click("[data-testid=nt-head-proto]")
        pg.click("[data-testid=nt-proto-udp-mb]"); time.sleep(0.4)
        if not pg.locator("[data-testid=nt-row-ends].open").count(): pg.click("[data-testid=nt-head-ends]")
        pg.check("[data-testid=nt-far-pi2]"); time.sleep(0.3)
        pg.click("[data-testid=nt-head-traffic]"); pg.click("[data-testid=nt-more] summary"); pg.fill("[data-k='net.port']", "19190")
        pg.fill("[data-k='mirrored.rate_baud']", "38400"); pg.fill("[data-k='mirrored.trip_every_s']", "1"); pg.select_option("[data-k=ui\\.lenUnit]", "seconds"); pg.fill("[data-k=ui\\.len]", "60"); time.sleep(0.5)
        pg.wait_for_selector("[data-testid=tb-start]:not([disabled])", timeout=25000); pg.click("[data-testid=tb-start]")
        pg.wait_for_selector("[data-testid=mb-live] [data-testid=mb-rok]", timeout=15000); pg.wait_for_selector("[data-testid=gev-delay]"); time.sleep(2)
        imp = lambda: (http(A, "GET", "/api/mb/live")["local"] or {}).get("impair") or {}
        for key, field, want in (("delay", "latency_ms", 50), ("burst", "burst_len_ms", 100), ("failover", "break_link", True)):
            pg.click(f"[data-testid=gev-{key}]"); time.sleep(1.8)
            on = imp().get(field); pressed = pg.get_attribute(f"[data-testid=gev-{key}]", "aria-pressed")
            if key == "failover": screen(pg, f"{t} Mirrored Bits run with the link broken", f"{theme}-{tag}-mb-run")
            pg.click(f"[data-testid=gev-{key}]"); time.sleep(1.8)
            off = imp().get(field)
            check(f"{t} event button '{key}' applies on a live run and a second tap removes it", on == want and pressed == "true" and not off, f"on={on} pressed={pressed} off={off}")
        pg.click("[data-testid=gev-congestion]"); time.sleep(0.5)
        check(f"{t} 'congestion' says in words that a Mirrored Bits run cannot add load", pg.locator("#modal .box").count() == 1 and "cannot add load" in pg.inner_text("#modal .box"))
        pg.keyboard.press("Escape"); time.sleep(0.3)
        pg.click("[data-testid=tb-mark]"); time.sleep(0.8)
        if pg.locator("#modal .box").count(): pg.click("#modal .box .btn.primary >> nth=0")
        pg.click("[data-testid=tb-start]"); pg.wait_for_selector("#modal .box"); pg.click("#modal .box .btn.primary, #modal .box .btn.danger >> nth=0")
        pg.wait_for_function("document.querySelector('[data-testid=tb-word]').textContent !== 'RUNNING'", timeout=20000); time.sleep(2)
        screen(pg, f"{t} Mirrored Bits finished", f"{theme}-{tag}-mb-done")
        pg.click("[data-testid=tb-clear]"); time.sleep(1)
        check(f"{t} Clear readies the bar again", pg.inner_text("[data-testid=tb-word]") == "READY", pg.inner_text("[data-testid=tb-word]"))
        check(f"{t} Mirrored Bits run: no console errors, no 4xx/5xx", not errs, errs[:5])
        ctx.close()


def main():
    tap = None
    if not LIVE:
        a = pty_pair(); PTY.append(a[1])
        app(A, "A", {"TT_EXTRA_SERIAL_PORTS": a[1]}); app(B, "B", {})
        http(A, "PUT", "/api/pi", {"name": "pi1"}); http(B, "PUT", "/api/pi", {"name": "pi2"}); http(A, "POST", "/api/peers", {"host": f"127.0.0.1:{B}"})
        wire = os.open(a[0], os.O_RDWR)

        def tap():                                   # a few Modbus-like frames on the tapped line
            for i in range(8):
                os.write(wire, bytes.fromhex("010300000002c40b")); time.sleep(0.25)
    with sync_playwright() as pw:
        br = pw.chromium.launch()
        switching(br)
        ids = flows(br, tap) if not LIVE else []
        screens(br, ids or (LIVE and [1]) or ())
        if not LIVE: mb_events(br)
        br.close()


try:
    main()
except Exception as e:
    check("script ran to the end", False, f"{type(e).__name__}: {e}")
    import traceback; traceback.print_exc()
finally:
    for p in procs:
        try: os.killpg(p.pid, signal.SIGKILL)
        except Exception: pass
bad = [n for n, ok in results if not ok]
print(f"SUMMARY {len(results) - len(bad)}/{len(results)} checks passed")
sys.exit(1 if bad else 0)
