import { $, $$, esc, api, toast, tip, ms, num, pct, dur, confirmBox, sheetBox, stateBar, setStateBar, GLOSSARY } from './ui.js';
import { S, onLive, resetLive, loadLegs, serialWords, legBasis, legPath } from './state.js';
import { renderMonitor } from './monitor.js';
import { mountMB } from './mblive.js';
import { barHtml, bindBar, setRefreshTarget } from './refresh.js';
import { pullLive } from './state.js';
import { pathInfo, mountEvents } from './goose.js';

let off = null, go = () => { };
// a Mirrored Bits test: known from the profile this page started it with, or (page opened mid-run, test started elsewhere) from the running test's own status
const isMb = () => !!((S.live.profile && S.live.profile.mode === 'mirrored') || (S.status && S.status.run && S.status.run.mode === 'mirrored') || (S.live.done && S.live.done.summary && S.live.done.summary.mirrored && S.live.done.summary.mirrored.emulator));

export function renderRun(root, nav) {
  go = nav; if (off) off();
  const L = S.live;
  // keeps itself current: live events normally, polling when the live connection is down (refresh.js); a test started elsewhere appears here by itself
  setRefreshTarget(async () => { await pullLive(); if (!$('#runBanner') && (S.live.running || S.live.done)) renderRun(root, nav); });
  if (!L.running && !L.done) { root.innerHTML = `${barHtml()}<div class="card empty"><h2>No test is running</h2><p>Load a test on Tests and press Start.</p><div class="row" style="justify-content:center"><a class="btn primary" href="#tests">Go to Tests</a></div></div>`; bindBar(root); return; }
  // One live screen: verdict / progress, the key numbers, then the link diagram, delay chart and message bits (the former Monitor tab).
  root.innerHTML = `${barHtml()}<div id="runBanner"></div><div id="lampLine" data-testid="run-lamp"></div>
    <div class="card runhead"><div class="row sp"><div><b id="phaseTxt">Starting…</b><div class="muted" id="timeTxt"></div><div class="muted mono" id="portTxt" data-testid="run-serial-port"></div></div><div class="row" id="runActs"></div></div></div>
    <div id="gpathHost"></div><div id="sinceSw"></div><div class="tiles t5" id="stats"></div>
    <div id="monHost"></div>`;
  bindBar(root);
  renderMonitor($('#monHost'), { mirrored: isMb() });
  // GOOSE layout: the link diagram becomes the path strip on top; the network-event chips sit right under the live trend
  const link = $('#monHost .link'), events = '<div class="gevents" id="gevents" data-testid="g-events" aria-label="Network events"></div>';
  if (link) { const card = link.closest('.card'); card.classList.add('gpath'); card.insertAdjacentHTML('beforeend', '<div class="ghops" id="ghops" data-testid="g-hops"></div>'); $('#gpathHost').appendChild(card); $('#monHost .card').insertAdjacentHTML('afterend', events); }
  else $('#monHost').insertAdjacentHTML('beforebegin', events);
  mountEvents($('#gevents'), isMb() ? 'mirrored' : 'trip');
  off = onLive(e => { if (['state', 'legstate', 'done', '_batch', 'mark', 'lamp'].includes(e.ev)) update(); });
  update();
  loadLegs().then(() => { if ($('#runBanner')) { update(); drawNames(); drawPorts(); } }).catch(() => { });      // who sends and who answers, by name (from the stored run rows)
}

// Setup -> Demo, no cable: the Mirrored Bits self-test (two emulators inside this Pi, joined by an in-process wire).
export function renderDemo(root) {
  const host = $('#mbSelfHost', root); if (!host) return;
  host.insertAdjacentHTML('beforebegin', `<div class="row" style="margin:0 0 12px"><button class="btn primary" id="mbSelf" data-testid="mb-selftest" title="Two Mirrored Bits emulators inside this Pi, joined by an in-process wire: try the screen without a second Pi">Start the Mirrored Bits self-test</button></div>`);
  let mbOff = null; const showMb = () => { if (mbOff) mbOff(); mbOff = mountMB(host); };
  $('#mbSelf', root).onclick = async () => { try { await api('/mb/selftest', { method: 'POST', body: { duration_s: 600, baud: 38400 } }); showMb(); } catch (e) { toast(e.message, true, 7000); } };
  api('/mb/live').then(d => { if (d && d.running_any && !mbOff) showMb(); }).catch(() => { });      // a self-test (or the answering side) is already running here: show it
}

// A serial test: which port each end really opened ("automatic" is resolved when the run starts).
function drawPorts() { const e = $('#portTxt'), l = S.live.legs && S.live.legs[0]; if (e) e.textContent = l ? serialWords(l.serial, l.tester, l.reflector) : ''; }

// The names on the link diagram: the first direction's sender on the left, its reflector on the right.
function drawNames() {
  const l = S.live.legs && S.live.legs[0], a = $('#nodeA b'), b = $('#nodeB b');
  if (l && a && b) { a.textContent = l.tester || 'Sender'; b.textContent = l.reflector || 'Other end'; const m = $('#nodeA small'), n = $('#nodeB small'); if (m) m.textContent = 'sends'; if (n) n.textContent = 'answers'; }
}
const multi = () => (S.live.legs || []).length > 1 || (S.live.runIds || []).length > 1 || !!(S.live.done && S.live.done.legs && S.live.done.legs.length > 1) || !!(S.status.run && S.status.run.legs);
// A test with two or more links: ONE table, a row per link (Link · Now · p99 · Lost), the worst in red; tap a row for its own tiles (docs/SPEC.md 7.7).
function linkRows() {
  const L = S.live, dl = (L.done && L.done.legs) || [], legs = L.legs.length > 1 ? L.legs : dl;
  return legs.map((l, i) => { const st = i === 0 ? L.state : L.legStates[i]; return { i, l, st: since(st), d: dl[i], name: l.label || (l.tester ? `${l.tester} → ${l.reflector}` : 'Link ' + (i + 1)) }; });
}
const over = (x, thr) => !!(x.st && (x.st.p99_ms > thr || x.st.lost));
// The words for what link i's delay numbers are: RTT, or the one-way delay from the sender to the answering Pi (named by direction).
function dw(i = 0) {
  const up = legBasis(i) === 'up', path = legPath(i);
  return { up, path, q: up ? 'one-way' : 'RTT', now: up ? `One-way delay${path ? ' ' + path : ''}, latest` : 'RTT, latest', p99: up ? 'One-way p99' : 'RTT p99', max: up ? 'One-way max' : 'RTT max',
    lim: up ? 'one-way' : 'RTT', tipNow: up ? owdTip() : 'rtt', late: up ? 'one-way delay' : 'RTT' };
}
// the one-way tooltip also says how far off this Pi's own clock is, when that is known
function owdTip() { const c = (S.status || {}).clock || {}; return GLOSSARY.owd + (c.offset_ms != null ? ` This Pi's clock is ${Math.abs(c.offset_ms).toFixed(2)} ms off its time source.` : ''); }
function linkTable() {
  const L = S.live, thr = L.thr, rows = linkRows(); if (!rows.length) return '';
  const kinds = [...new Set(rows.map(x => dw(x.i).q))], q = kinds.length === 1 ? kinds[0] : 'delay', Q = q === 'RTT' ? 'RTT' : q === 'one-way' ? 'One-way' : 'Delay';
  const worst = rows.reduce((w, x) => (x.st && x.st.p99_ms != null && (!w || !w.st || x.st.p99_ms > w.st.p99_ms)) ? x : w, null);
  const bad = rows.filter(x => over(x, thr) || (x.d && x.d.pass === false)).length;
  const dot = x => x.d ? (x.d.status === 'failed' ? 'bad' : x.d.pass === false ? 'bad' : x.d.pass ? 'ok' : 'na') : !x.st ? 'wait' : over(x, thr) ? 'bad' : 'ok';
  return `<div class="card linktbl" data-testid="run-links"><div class="row sp"><b data-testid="run-links-banner" class="${bad ? 'bad' : 'ok'}">${bad ? `${bad} of ${rows.length} links over the limit` : `All ${rows.length} links within ${thr} ms${kinds.length === 1 ? ' ' + q : ''}`}</b><small class="muted">Tap a link for its numbers · p99 over ${S.live.sinceView && (S.live.marks || []).length ? 'the messages since the mark' : 'the last 2,000 messages'}</small></div>
    <table><thead><tr><th>Link</th><th>${Q}, latest</th><th>${Q} p99</th><th>Lost messages</th></tr></thead><tbody>${rows.map(x => `<tr data-leg="${x.i}" data-testid="run-leg-card" class="${L.pickLeg === x.i ? 'sel' : ''}${worst === x && rows.length > 1 && over(x, thr) ? ' worst' : ''}" tabindex="0">
      <td><span class="sdot ${dot(x)}"></span>${esc(x.name)}${kinds.length > 1 ? `<small class="muted"> · ${dw(x.i).q}</small>` : ''}</td><td class="${x.st && x.st.now_ms > thr ? 'red' : ''}">${x.st ? ms(x.st.now_ms) : '–'}</td><td class="${x.st && x.st.p99_ms > thr ? 'red' : ''}">${x.st ? ms(x.st.p99_ms) : '–'}</td><td class="${x.st && x.st.lost ? 'red' : ''}">${x.st ? `${num(x.st.lost)}<small> / ${num(x.st.sent)}</small>` : '–'}</td></tr>`).join('')}</tbody></table></div>`;
}
// "Since mark" view: the numbers from the last ⚑ mark on (the server sends them with each state); the verdict is always the whole test.
function since(st) {
  if (!st || !st.since || !S.live.sinceView || !(S.live.marks || []).length) return st;
  const v = st.since; return { ...st, now_ms: v.now_ms ?? st.now_ms, p99_ms: v.p99_ms, max_ms: v.max_ms, lost: v.lost, sent: v.sent, late: v.late, _whole: st };
}
function sinceSwitch() {
  const L = S.live, m = (L.marks || []).at(-1), box = $('#sinceSw'); if (!box) return;
  if (!m) { box.innerHTML = ''; return; }
  box.innerHTML = `<div class="row sincesw" data-testid="run-since"><div class="seg" role="radiogroup" aria-label="Numbers shown"><button type="button" role="radio" aria-checked="${L.sinceView}" class="${L.sinceView ? 'on' : ''}" data-since="1" data-testid="run-since-mark" title="${esc(m.name || 'Mark ' + m.n)} at ${dur(m.t_s)}">Since ⚑${m.n}</button><button type="button" role="radio" aria-checked="${!L.sinceView}" class="${L.sinceView ? '' : 'on'}" data-since="0" data-testid="run-since-whole">Whole test</button></div><small class="muted">⚑${m.n}${m.name ?  + esc(m.name) : ''} at ${dur(m.t_s)} · the verdict is always the whole test</small></div>`;
  $$('[data-since]', box).forEach(b => b.onclick = () => { L.sinceView = b.dataset.since === '1'; update(); });
}
// The line under a PASS banner when nothing is borderline: the number that was judged, with its quantity, its statistic and its limit (whole test).
function passLine(d) {
  const s = d.summary || {}, pr = S.live.profile, pc = (pr && pr.rule && pr.rule.percentile) || 99, key = pc === 100 ? 'max' : pc === 99.9 ? 'p999' : 'p' + Math.floor(pc), stat = pc === 100 ? 'max' : 'p' + pc;
  const m = s.mirrored, up = s.basis === 'up' && s.up_ms, r = (up ? s.up_ms : s.rtt_ms) || {}, v = r[key], thr = s.threshold_ms;
  if (m && !m.frame_mode) return `Bit transfer time ${stat} was ${ms(v)} (limit ${thr} ms, whole test).`;
  if (m) return `RTT ${stat} was ${ms(v)} (limit ${thr} ms RTT${m.limit_basis === 'one_way_est' ? `, = ${thr / 2} ms one-way est. (RTT/2)` : ''}, whole test).`;
  const ep = s.leg || s.endpoints || {}, path = up && ep.source ? ` ${ep.source} → ${ep.dest}` : '';
  return up ? `One-way delay${path} ${stat} was ${ms(v)} (limit ${thr} ms one-way, whole test).` : `RTT ${stat} was ${ms(v)} (limit ${thr} ms RTT, whole test).`;
}
export async function dropMark() {
  const L = S.live; if (!L.running) return;
  const t0 = L.state ? L.state.elapsed_s : null;
  const pr = sheetBox('⚑ Mark this moment', `<label class="f"><span>Name (optional)</span><input id="markName" data-testid="run-mark-name" maxlength="40" autocomplete="off" placeholder="e.g. antenna moved"></label><p class="muted" style="margin-top:8px">The flag goes on the chart, the event log, the PDF and the CSV. The numbers since the mark show next to the whole test.</p>`, [{ id: 'no', label: 'Cancel' }, { id: 'go', label: '⚑ Mark', cls: 'primary' }], 'mark-sheet');
  const inp = $('#markName'); inp.focus(); let name = ''; inp.oninput = () => { name = inp.value; }; inp.onkeydown = e => { if (e.key === 'Enter') $('#sb-go').click(); };
  if (await pr !== 'go') return;
  try { const m = await api(`/runs/${L.runId}/mark`, { method: 'POST', body: { name: name.trim() } }); if (!(L.marks || []).some(x => x.n === m.n)) (L.marks ||= []).push(m); L.sinceView = true; toast(`⚑ Mark ${m.n} at ${dur(m.t_s)}${m.name ? ' · ' + m.name : ''}${t0 != null ? '' : ''}.`); update(); }
  catch (e) { toast(e.message, true, 6000); }
}
// Tester lamp: is the Pi itself (not the link) the limit? One line under the banner, naming the Pi and the reason (docs/SPEC.md 7.6).
export function lampLine() {
  const box = $('#lampLine'), lp = S.live.lamp; if (!box) return;
  if (!lp || !lp.level) { box.innerHTML = ''; return; }
  const ic = { ok: '●', warn: '!', limit: '✕' }[lp.level] || '●';
  box.innerHTML = `<div class="tlamp ${esc(lp.level)}" title="Is the Pi itself keeping up? (sending rate, processor, receive drops, clocks, Wi-Fi power saving, USB adapter delay)"><span class="lic">${ic}</span><b>${esc(lp.title || '')}</b>${lp.text ? `<span>${esc(lp.text)}</span>` : ''}</div>`;
}

const lvl = (v, thr) => v == null ? '' : v > thr ? 'bad' : v > thr * 0.7 ? 'warn' : '';      // colour rule: ink; amber past 70 % of the limit; red only when over
const stat = (label, val, sub, cls = '', t = '') => `<div class="stat ${cls}"><small>${label} ${t ? tip(t) : ''}</small><b>${val}</b><span>${sub}</span></div>`;

// Mirrored Bits live tiles: what the numbers are depends on the message format. Trip frame: the full RTT of each numbered frame (whole test); the limit may be
// held against half of it (one-way estimate). Real Mirrored Bits load (SimCodec): half the RTT of the echo bit (the last 2,000 echoes).
function mbKind() {
  const L = S.live, leg = (L.legs || [])[0], m = ((L.profile || L.runProfile) && (L.profile || L.runProfile).mirrored) || (leg && leg.mb) || null, sm = L.done && L.done.summary && L.done.summary.mirrored;
  const frame = m ? m.codec === 'trip' : sm ? !!sm.frame_mode : /^Trip frame/.test((S.mbA || {}).codec || '');
  const half = frame && (m ? m.limit_basis === 'one_way_est' : sm ? sm.limit_basis === 'one_way_est' : false);
  return { frame, half };
}
function tiles(st, thr, mbm, li = 0) {
  const lossP = st.sent ? st.lost / st.sent * 100 : 0, w = st._whole, small = (v, f, lab = 'whole test') => w ? ` · ${lab} ${f(v)}` : '', d = dw(li);
  if (mbm) {
    const k = mbKind(), lim = k.half ? thr * 2 : thr, rok = stat('ROK now', st.rok === 0 ? '0' : st.rok === 1 ? '1' : '–', `RBAD ${st.rbad ? 'ON' : 'off'} · CBAD ${st.cbad ? 'ON' : 'off'}`, st.rok === 0 ? 'bad' : '', 'rok');
    return k.frame ?
      stat('RTT (frame echo), latest', ms(st.now_ms), `limit ${lim} ms RTT${k.half ? ` (${thr} ms one-way est., RTT/2)` : ''}`, lvl(st.now_ms, lim), `Round-trip time of the latest numbered frame, from the echo carried in the frames: one clock, no time sync. ${k.half ? 'The limit is held against half of it, an estimate of the one-way delay (RTT/2); true one-way needs GPS time.' : 'The limit is held against the full round trip.'}`) +
      stat('RTT p99', ms(st.p99_ms), 'whole test', lvl(st.p99_ms, lim), 'p99') +
      stat('RTT max', ms(st.max_ms), 'whole test', st.max_ms > lim ? 'warn' : '', 'max') +
      stat('Lost frames', num(st.lost), 'numbered frames that never arrived intact', st.lost ? 'bad' : '', 'Counted exactly from the frame numbers; a damaged frame (CRC) counts as lost.') + rok :
      stat('Bit transfer time (≈ RTT/2), latest', ms(st.now_ms), `limit ${thr} ms (one-way est.)`, lvl(st.now_ms, thr), 'bit_transfer') +
      stat('Bit transfer p99', ms(st.p99_ms), 'last 2,000 echoes', lvl(st.p99_ms, thr), 'p99') +
      stat('Bit transfer max', ms(st.max_ms), 'last 2,000 echoes', st.max_ms > thr ? 'warn' : '', 'max') +
      stat('Echo alarms', num(st.lost), 'RTT above RTT_MAX', st.lost ? 'bad' : '', 'echo_alarm') + rok;
  }
  const sub99 = w ? 'since the mark' + small(w.p99_ms, ms, 'last 2,000:') : 'last 2,000 messages', subMax = w ? 'since the mark' + small(w.max_ms, ms, 'last 2,000:') : 'last 2,000 messages';
  return stat(d.now, ms(st.now_ms), `limit ${thr} ms ${d.lim}`, lvl(st.now_ms, thr), d.tipNow) +
      stat(d.p99, ms(st.p99_ms), sub99, lvl(st.p99_ms, thr), 'p99') +
      stat(d.max, ms(st.max_ms), subMax, st.max_ms > thr ? 'warn' : '', 'max') +
      stat('Lost messages', num(st.lost), pct(lossP) + ' of ' + num(st.sent) + ' sent' + small(w && w.lost, num), st.lost ? 'bad' : '', 'lost_msgs') +
      stat('Late messages', num(st.late), `${d.late} > ${thr} ms`, st.late ? 'warn' : '', 'late');
}
function bindRows() { $$('#stats tr[data-leg]').forEach(tr => tr.onclick = tr.onkeydown = ev => { if (ev.type === 'keydown' && ev.key !== 'Enter') return; const i = +tr.dataset.leg; S.live.pickLeg = S.live.pickLeg === i ? null : i; update(); }); }

export function update() {
  const L = S.live, st = L.state; if (!$('#runBanner')) return;
  const thr = L.thr;
  if (st) {
    setStateBar(st.elapsed_s, st.total_s);
    $('#phaseTxt').textContent = { steady: isMb() ? 'Both ends sending continuously — Mirrored Bits channel' : 'Sending trip messages', idle: 'Quiet-period check (waiting, then one message)', finishing: 'Finishing up…', starting: 'Starting…' }[st.phase] || st.phase;
    $('#timeTxt').textContent = `${dur(st.elapsed_s)} of ${dur(st.total_s)} · ${dur(Math.max(0, st.total_s - st.elapsed_s))} left`;
    const lossP = st.sent ? st.lost / st.sent * 100 : 0, mbm = isMb();
    const two = multi();
    $('#stats').className = two ? 'legcards' : 'tiles t5';
    const pick = two && L.pickLeg != null ? linkRows().find(x => x.i === L.pickLeg) : null;
    if (two) { $('#stats').innerHTML = linkTable() + (pick && pick.st ? `<div class="tiles t5" data-testid="run-leg-tiles">${tiles(pick.st, thr, false, pick.i)}</div>` : ''); bindRows(); } else
    $('#stats').innerHTML = tiles(since(st), thr, mbm);
  }
  else if (multi() && (!$('#stats').firstChild || L.done)) { $('#stats').className = 'legcards'; $('#stats').innerHTML = linkTable() || '<div class="card"><span class="muted">Waiting for the first message…</span></div>'; bindRows(); }
  else if (!$('#stats').firstChild) {      // before the first numbers arrive (up to a second): the five tiles are there already, so nothing jumps
    const d = dw(0);
    $('#stats').innerHTML = isMb() ? tiles({}, thr, true) : stat(d.now, '–', `limit ${thr} ms ${d.lim}`, '', d.tipNow) + stat(d.p99, '–', 'last 2,000 messages', '', 'p99') + stat(d.max, '–', 'last 2,000 messages', '', 'max') +
      stat('Lost messages', '–', 'waiting for the first message', '', 'lost_msgs') + stat('Late messages', '–', `${d.late} > ${thr} ms`, '', 'late');
  }
  sinceSwitch(); lampLine(); pathInfo();
  
  const b = $('#runBanner');
  if (L.done) {
    const d = L.done, v = d.summary && d.summary.verdict, dl = d.legs && d.legs.length > 1 ? d.legs : null;
    if (dl && d.status !== 'failed') {
      const pass = dl.every(l => l.pass === true), rows = dl.map(l => `<li><b>${esc(l.label)}</b>: ${l.status === 'failed' ? 'could not run' : l.pass == null ? esc(l.status) : l.pass ? 'PASS' : 'FAIL'}</li>`).join('');
      const nb = dl.filter(l => l.pass !== true).length;
      b.innerHTML = `<div class="banner ${pass ? 'pass' : 'fail'}"><div class="big">${pass ? '✓ PASS' : '✕ FAIL'}</div><div><b>${pass ? `All ${dl.length} links meet the requirement.` : `${nb} of ${dl.length} links do not meet the requirement.`}</b>${d.status === 'stopped' ? ' <small>(stopped early)</small>' : ''}<ul>${rows}</ul></div></div>`;
    } else if (d.status === 'failed') b.innerHTML = `<div class="banner fail"><div class="big">✕ COULD NOT RUN</div><div>${esc(d.error || 'The test failed to start.')}</div></div>`;
    else if (v) b.innerHTML = `<div class="banner ${v.pass ? 'pass' : 'fail'}"><div class="big">${v.pass ? '✓ PASS' : '✕ FAIL'}</div><div><b>${v.pass ? 'The link meets the requirement.' : 'The link does not meet the requirement.'}</b>${d.status === 'stopped' ? ' <small>(stopped early)</small>' : ''}${v.reasons.length ? '<ul>' + v.reasons.map(r => `<li>${esc(r)}</li>`).join('') + '</ul>' : `<div>${esc(passLine(d))}</div>`}</div></div>`;
    if (!$('#seeRes')) {           // finished: everything the user does next is one click away
      $('#phaseTxt').textContent = d.status === 'failed' ? 'Did not run' : d.status === 'stopped' ? 'Stopped' : 'Finished';
      $('#runActs').innerHTML = `<button class="btn primary" id="seeRes">See full results →</button>${d.status === 'failed' ? '' : `<a class="btn" id="runPdf" href="/api/report.pdf?run_ids=${dl ? dl.map(l => l.run_id).join(',') : L.runId}" download>📄 PDF report</a>`}
        ${L.profile ? '<button class="btn" id="again" title="Start the same test again with the same settings">↻ Run again</button>' : ''}<button class="btn" id="chg">Change setup</button>`;
      $('#seeRes').onclick = () => { S.openRun = L.runId; go('results'); };
      $('#chg').onclick = () => { S.live.done = null; S.showDone = false; go('tests'); };
      if ($('#again')) $('#again').onclick = async ev => {
        ev.target.disabled = true; const p = L.profile;
        try { const x = await api('/runs', { method: 'POST', body: { profile: p } }); resetLive(p, x.run_id, x.run_ids); S.showDone = false; go('tests'); } catch (e) { toast(e.message, true, 8000); ev.target.disabled = false; }
      };
    }
  } else {
    if (!$('[data-state-time]')) { b.innerHTML = stateBar('RUNNING', 'you can leave this page; it keeps going'); if (st) setStateBar(st.elapsed_s, st.total_s); }
  }
}
