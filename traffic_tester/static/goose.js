// GOOSE-style layer: same API, same flows. Header pills, test categories, Home test library,
// run-screen path strip / KPI tiles / network-event chips, sniffer field guide. Only numbers the app already measures are shown.
import { $, $$, esc, api, toast, sheetBox, ms, num } from './ui.js';
import { S, isTestset } from './state.js';
import { lampList } from './lamps.js';
import { loadedProfile, isRunning, runKind } from './transport.js';

// ---------------------------------------------------------------- test categories
export const CATS = [['substation', 'Substation (IEC 61850)', 'Substation'], ['serial', 'Serial / Mirrored Bits', 'Serial / MB'], ['scada', 'SCADA / DNP3', 'SCADA / DNP3'],
  ['fit', 'Fitness for purpose · can this network carry it?', 'Fitness'], ['fan', 'FAN · many apps, one link', 'FAN'], ['da', 'DA · distribution automation', 'DA'], ['link', 'Link basics', 'Link basics'], ['mine', 'My tests', 'Mine']];
export function category(p) {
  if (!p.builtin) return 'mine';
  const n = p.default_name || p.name || '';
  if (isTestset(p)) return /recloser|scada|dnp3/i.test(n) && p.gen.testset.group === 'da' ? 'scada' : p.gen.testset.group;
  if (/^goose/.test(p.transport || '')) return 'substation';
  if (p.transport === 'serial' && (p.mode === 'mirrored' || /^(DER|Mirrored)/i.test(n))) return 'serial';
  if (/^(DER|Recloser)/i.test(n)) return 'da';
  return /^FAN/i.test(n) ? 'fan' : 'link';
}
export const chipsHtml = (present, cur) => `<div class="gchips" role="group" aria-label="Show test group" data-testid="tests-chips">${[['all', '', 'All'], ...CATS.filter(c => present.has(c[0]))].map(([k, , s]) =>
  `<button type="button" data-gchip="${k}" ${k === 'all' ? '' : `data-gcat="${k}"`} aria-pressed="${k === cur}" data-testid="tests-chip-${k}">${s}</button>`).join('')}</div>`;
export function applyChip(root, k) {
  S.wizard.chip = k;
  $$('[data-gchip]', root).forEach(b => b.setAttribute('aria-pressed', b.dataset.gchip === k));
  $$('#testGrid > h3.grp', root).forEach(h => { const off = k !== 'all' && h.dataset.gcat !== k; h.hidden = off; h.nextElementSibling.hidden = off; });
}

// ---------------------------------------------------------------- Home: test library
const LIB = [[/^Utility DTT/i, '60 ms one-way, loss, availability'], [/TT4/, '20 ms transfer time'], [/^GOOSE trip test - L2/i, 'Layer 2 round trip'],
  [/^DER trip test$/i, 'serial trip message'], [/^Recloser/i, 'DNP3 poll, unsolicited'], [/^Failover/i, 'pull a link mid-run'], [/24 h/, 'unavailable seconds'], [/^Quick link check/i, 'run this first']];
export function libraryHtml(profiles) {
  const cards = LIB.map(([re, sub]) => { const p = (profiles || []).find(x => !x.hidden && re.test(x.default_name || x.name)); return p ? `<button type="button" data-glib="${p.id}" data-gcat="${category(p)}" data-testid="home-lib-${p.id}" title="${esc(p.name)}"><b>${esc(/24 h/.test(p.name) ? 'Soak 24 h' : p.name.split(' · ')[0])}</b><small>${esc(sub)}</small></button>` : ''; }).join('');
  return cards ? `<section class="panel glib" data-testid="home-library"><header><span>Test library</span><a href="#tests">All ›</a></header><div class="pbody">${cards}</div></section>` : '';
}
export function bindLibrary(root, nav) {
  $$('[data-glib]', root).forEach(b => b.onclick = async () => { const id = +b.dataset.glib; await nav('tests'); const m = await import('./setup.js'); if (!isRunning()) m.openTest(id); });
}

// ---------------------------------------------------------------- header status pills
const mmss = s => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
function portWords() {
  const live = isRunning() || (S.live.done && S.showDone), p = live ? S.live.profile : loadedProfile();
  if (!p) return '';
  if (isTestset(p)) return `${p.gen.interface && p.gen.interface !== 'auto' ? p.gen.interface : 'network'} · test set`;
  if (p.kind === 'sniffer') return 'capture';
  if (p.kind === 'generator') return 'generator';
  if (p.transport === 'serial') { const l = live && S.live.legs && S.live.legs[0], port = (l && l.serial && l.serial.port) || (p.serial.port !== 'auto' ? p.serial.port : 'serial auto'); return `${port} · ${p.serial.baud} ${p.serial.bytesize}${p.serial.parity}${p.serial.stopbits}`; }
  return p.transport === 'udp' || p.transport === 'tcp' ? `${p.transport.toUpperCase()} ${p.net.port}` : p.transport === 'goose_l2' ? 'GOOSE L2' : p.transport === 'goose_l3' ? 'GOOSE L3' : p.transport || '';
}
let lastPills = '';
function paintPills() {
  const box = $('#gpills'); if (!box || !S.status) return;
  const run = isRunning(); let kind = run ? runKind() : '';
  if (kind === 'generator' && (isTestset(S.live.profile) || (S.status.run || {}).testset)) kind = 'testset';
  const peer = lampList().find(l => l.key === 'peer');
  const e = kind === 'generator' ? S.gen.last : kind === 'sniffer' ? S.sniff.last : S.live.state;
  const pill = (cls, text, id, extra = '') => `<span class="gpill ${cls} ${extra}" data-testid="gpill-${id}"><i></i>${esc(text)}</span>`;
  const port = portWords();
  const html = pill(run ? 'ok' : '', run ? (kind === 'sniffer' ? 'Capturing' : kind === 'generator' ? 'Generator running' : 'Sender running') : 'Sender idle', 'state')
    + (port ? pill('', port, 'port', 'port') : '')
    + pill(peer.level === 'ok' ? 'ok' : peer.level === 'bad' ? 'bad' : '', peer.level === 'ok' ? `${peer.value} answering` : peer.level === 'bad' ? `${peer.value} not answering` : 'no far end found', 'peer')
    + (run && e && e.elapsed_s != null ? pill('warn', `${mmss(e.elapsed_s)}${e.total_s ? ' / ' + mmss(e.total_s) : ''}`, 'timer') : '');
  if (html !== lastPills) { lastPills = html; box.innerHTML = html; }
}
export function initGoose() {
  const c = $('#content'); if (!c || $('#gpills')) return;
  c.insertAdjacentHTML('afterbegin', '<div class="ghead" id="ghead"><div class="gpills" id="gpills" data-testid="gpills"></div></div>');
  // the theme switch sits in the top bar; a phone's top bar is full of status lamps, so there it ends the pill row right under it
  const phone = matchMedia('(max-width:820px), (max-height:480px) and (max-width:1000px)'), sw = $('#themeBtn');
  const place = () => { if (sw) $(phone.matches ? '#ghead' : '.top-right').appendChild(sw); };
  place(); phone.addEventListener('change', place);
  paintPills(); setInterval(paintPills, 1000);
}

// ---------------------------------------------------------------- run screen: path strip (trip tests)
export function pathInfo() {
  const box = $('#ghops'); if (!box) return;
  const L = S.live, st = L.state, l = L.legs && L.legs[0], p = L.profile;
  const bits = [];
  if (l && l.serial && l.serial.port) bits.push(`<span>${esc(l.tester || 'sender')} port <b>${esc(l.serial.port)}</b></span>`);
  if (l && l.serial && l.serial.far_port) bits.push(`<span>${esc(l.reflector || 'far end')} port <b>${esc(l.serial.far_port)}</b></span>`);
  if (p && p.transport === 'serial') bits.push(`<span><b>${p.serial.baud}</b> baud</span>`);
  if (p && (p.transport === 'udp' || p.transport === 'tcp')) bits.push(`<span><b>${p.transport.toUpperCase()} ${p.net.port}</b></span>`);
  bits.push(st && st.now_ms != null ? `<span>end to end round trip <b>${ms(st.now_ms)}</b> measured</span>` : '<span>end to end: waiting</span>');
  if (st && st.sent) bits.push(`<span>lost <b>${num(st.lost)}</b> of ${num(st.sent)}</span>`);
  bits.push('<span><em>radios and single hops: not measured</em></span>');
  const html = bits.join(''); if (box.innerHTML !== html) box.innerHTML = html;
}

// ---------------------------------------------------------------- run screen: network-event chips
const EV = { congestion: 'Congestion', failover: 'Failover timer', delay: '+50 ms delay', burst: 'Burst loss' };
const chip = (k, sub, { on = false, off = false } = {}) => `<button type="button" data-ev="${k}" class="${off ? 'off' : ''}" aria-pressed="${on}" data-testid="gev-${k}"><b>${EV[k]}</b><small>${esc(sub)}</small></button>`;
const explain = (title, text) => sheetBox(title, `<p>${esc(text)}</p>`, [{ id: 'ok', label: 'OK', cls: 'primary' }], 'gev-sheet');
let evTimer = 0, evBroke = 0;
export function mountEvents(host, mode) {
  clearInterval(evTimer); if (!host) return;
  if (mode === 'mirrored') return mirroredEvents(host);
  const p = S.live.profile, ts = mode === 'testset' && p && p.gen.testset;
  const draw = () => {
    host.innerHTML = ts
      ? chip('congestion', ts.fill ? `fill step: ${ts.fill_mbps} Mb/s` : 'set Plus fill before start', { off: true }) + chip('failover', 'pull a link: outage is timed', { off: true }) + chip('delay', 'trip tests only, before start', { off: true }) + chip('burst', 'trip tests only, before start', { off: true })
      : chip('congestion', 'needs a test set with fill', { off: true }) + chip('failover', S.live.running ? 'flag the moment you pull the link' : 'open the Failover test', {}) + chip('delay', 'set before start', { off: true }) + chip('burst', 'set before start', { off: true });
  };
  draw();
  host.onclick = async ev => {
    const b = ev.target.closest('[data-ev]'); if (!b) return; const k = b.dataset.ev;
    if (k === 'congestion') explain(EV[k], ts ? (ts.fill ? `This test set adds ${ts.fill_mbps} Mb/s of fill traffic in its last step.` : 'Fill traffic cannot be added to a running test set. Switch on "3 · Plus fill" before you start.') : 'A trip test cannot add load while it runs. Use a test set (for example Utility DTT ask) with "Plus fill" switched on.');
    else if (k === 'failover') {
      if (ts) explain(EV[k], 'Pull or block the link now. The outage is timed automatically and shown as Longest outage.');
      else if (S.live.running) { const m = await import('./run.js'); m.dropMark(); }
      else location.hash = 'tests';
    } else explain(EV[k], `${EV[k]} cannot be changed while this test runs. Trip tests: Edit the test, "Simulate a bad link" (needs the full install). Mirrored Bits tests have a live switch.`);
  };
}
function mirroredEvents(host) {
  let imp = {};
  const DEF = { delay: [{ latency_ms: 50 }, { latency_ms: 0 }, i => i.latency_ms > 0], burst: [{ burst_len_ms: 100, burst_every_s: 5 }, { burst_len_ms: 0, burst_every_s: 0 }, i => i.burst_len_ms > 0], failover: [{ break_link: true }, { break_link: false }, i => !!i.break_link] };
  const draw = () => {
    const down = DEF.failover[2](imp);
    const html = chip('congestion', 'not on a Mirrored Bits run', { off: true }) + chip('failover', down ? `link broken ${evBroke ? Math.round((Date.now() - evBroke) / 1000) + ' s' : ''}: tap to restore` : 'break the link, then restore', { on: down })
      + chip('delay', DEF.delay[2](imp) ? 'on: tap to remove' : 'live, both ends', { on: DEF.delay[2](imp) }) + chip('burst', DEF.burst[2](imp) ? 'on: tap to remove' : '100 ms every 5 s (about 2 %)', { on: DEF.burst[2](imp) });
    if (host.innerHTML !== html) host.innerHTML = html;
  };
  const poll = async () => { if (!host.isConnected) return clearInterval(evTimer); try { const d = await api('/mb/live'); imp = (d.local && d.local.impair) || {}; draw(); } catch { } };
  draw(); poll(); evTimer = setInterval(poll, 1000);
  host.onclick = async ev => {
    const b = ev.target.closest('[data-ev]'); if (!b) return; const k = b.dataset.ev, d = DEF[k];
    if (!d) return explain(EV[k], 'A Mirrored Bits run cannot add load traffic.');
    if (!S.live.running) return toast('Start the test first.', true);
    const on = d[2](imp);
    try { await api('/mb/impair', { method: 'POST', body: { scope: 'both', cfg: on ? d[1] : d[0] } }); if (k === 'failover') evBroke = on ? 0 : Date.now(); await poll(); } catch (e) { toast(e.message, true); }
  };
}

// ---------------------------------------------------------------- run screen: test sets (path, KPI tiles, trend)
const worst = (a, f) => a.reduce((w, x) => { const v = f(x); return v == null ? w : w == null || v > w ? v : w; }, null);
let hist = { run: null, at: null, v: [] };
export function testsetDash(root, p, cur, ends) {
  const box = $('#gdash', root); if (!box) return;
  if (!box.firstChild) box.innerHTML = `<div class="card gpath" data-testid="g-path"><div class="link"><div class="node"><b>${esc(ends[0])}</b><small>sends</small></div><div class="wire"><span class="lane"><i></i></span><span class="lane rev"><i class="rev"></i></span></div><div class="node"><b>Network</b><small>under test</small></div><div class="wire"><span class="lane"><i></i></span><span class="lane rev"><i class="rev"></i></span></div><div class="node"><b>${esc(ends[1])}</b><small>answers</small></div></div><div class="ghops"><span><em>single hops are not measured: all numbers are end to end</em></span></div></div>
    <div class="gk" data-testid="g-kpis"></div><div class="card gtrend"><h2>Latency, worst application</h2><div data-gtrend></div></div>`;
  const rows = Object.entries(cur).map(([i, n]) => ({ n, t: p.gen.streams[i].target || p.gen.rule || {} })).filter(x => x.n.has && x.n.on !== false);
  const half = rows.some(x => x.t.latency_basis === 'half_rtt');
  const lat = worst(rows, x => x.n.lat), loss = worst(rows, x => x.n.loss), jit = worst(rows, x => x.n.jit), out = worst(rows, x => x.n.maxOut);
  const av = rows.reduce((m, x) => x.n.av == null ? m : m == null ? x.n.av : Math.min(m, x.n.av), null);
  const limits = rows.map(x => x.t.max_latency_ms).filter(v => v != null), lim = limits.length ? Math.min(...limits) : null;
  const over = rows.some(x => x.t.max_latency_ms != null && x.n.lat > x.t.max_latency_ms), lossBad = rows.some(x => x.t.max_loss_pct != null && x.n.loss > x.t.max_loss_pct);
  const tile = (k, v, sub, cls = '') => `<div><small>${k}</small><b class="${cls}">${v}</b><span>${sub}</span></div>`;
  const kh = tile(half ? 'One-way est. now' : 'Latency now', lat == null ? '–' : `${lat.toFixed(1)}`, half ? 'ms · round trip / 2' : 'ms · worst application', lat == null ? '' : over ? 'bad' : 'ok')
    + tile('Jitter', jit == null ? '–' : jit.toFixed(1), 'ms · worst') + tile('Loss', loss == null ? '–' : loss.toFixed(2), '% · worst', loss == null ? '' : lossBad ? 'bad' : 'ok')
    + tile('Availability', av == null ? '–' : av.toFixed(1), av == null ? '% · after a step ends' : '% · last finished step') + tile('Longest outage', out == null ? '–' : (out / 1000).toFixed(out ? 1 : 0), 's');
  const k = $('.gk', box); if (k.innerHTML !== kh) k.innerHTML = kh;
  // history of exactly the number in the first tile, so the limit line means the same thing
  if (hist.run !== S.live.runId) hist = { run: S.live.runId, at: null, v: [] };
  const at = S.gen.last && S.gen.last.elapsed_s;
  if (at != null && at !== hist.at) { hist.at = at; hist.v.push(lat); if (hist.v.length > 120) hist.v.shift(); }
  const n = 120, merged = hist.v;
  const top = Math.max(...merged.filter(v => v != null), lim ? lim * 1.2 : 0, 0.1) * 1.1;
  const pts = merged.map((v, i) => v == null ? null : `${(i / (n - 1) * 1000).toFixed(1)},${(140 - v / top * 130).toFixed(1)}`).filter(Boolean).join(' ');
  const ly = lim != null ? 140 - lim / top * 130 : null;
  const svg = `<svg viewBox="0 0 1000 145" preserveAspectRatio="none" role="img" aria-label="Latency over the last samples">${ly != null ? `<line x1="0" x2="1000" y1="${ly}" y2="${ly}" stroke="var(--fail)" stroke-dasharray="8 6" vector-effect="non-scaling-stroke"/>` : ''}<polyline points="${pts}" fill="none" stroke="var(--accent)" stroke-width="2" vector-effect="non-scaling-stroke"/></svg><small>${pts ? `scale 0 – ${top.toFixed(top < 10 ? 1 : 0)} ms · ${half ? 'one-way estimate (RTT/2)' : 'measured latency'}${ly != null ? ` · dashed = tightest limit ${lim} ms` : ''}` : 'waiting for samples (one-way delay needs synced clocks)'}</small>`;
  const t = $('[data-gtrend]', box); if (t.innerHTML !== svg) t.innerHTML = svg;
}

// ---------------------------------------------------------------- sniffer field guide
const GUIDE = {
  'VLAN priority': [/^802\.1Q/, 'Priority tag. If it changes or disappears between the Pis, the network is not honoring QoS.'],
  'VLAN id': [/^802\.1Q/, 'The virtual LAN the frame travels in. A wrong id usually means the frame is dropped at the next switch.'],
  'Destination MAC': [/^Ethernet/, 'GOOSE uses multicast addresses (01:0C:CD:01:…). Switches must forward them to the receiver.'],
  'Since previous': [/^Frame/, 'Gap from the last frame of this conversation. Jumps show queueing or loss.'],
  'stNum': [/GOOSE/, 'State number. Goes up when the publisher’s data changes; a jump you did not cause is worth checking.'],
  'sqNum': [/GOOSE/, 'Repeat counter. A gap means a frame was lost on the way.'],
  'timeAllowedToLive': [/GOOSE/, 'The receiver alarms if the next frame is later than this.'],
  'TTL': [/^IPv4/, 'Hops left. A lower value than expected means the path got longer.'],
  'Ports': [/^(UDP|TCP)$/, 'Which application the packet belongs to.'],
  'Response time': [/^Frame/, 'Time from the request to this answer: what the device and the network took together.'],
};
export function guideHtml(d) {
  const names = d ? (d.layers || []).map(l => l.name) : [];
  const keys = Object.keys(GUIDE).filter(k => d ? names.some(n => GUIDE[k][0].test(n)) && (k !== 'Response time' || d.resp_ms != null) : ['VLAN priority', 'Since previous', 'timeAllowedToLive'].includes(k));
  return `<dl>${keys.map(k => `<dt>${k}</dt><dd>${GUIDE[k][1]}</dd>`).join('')}</dl>`;
}
