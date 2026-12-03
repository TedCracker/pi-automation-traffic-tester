// "Ethernet + serial baseline": one click for two Pis joined directly (Ethernet cable + null-modem cable): three tests one after another on the
// server (traffic_tester/baseline.py), then "Save as baseline". The page only shows the state it reads; closing the browser changes nothing.
import { $, api, esc, toast, bindOnce, confirmBox } from './ui.js';
import { S, serialWords } from './state.js';
import { EP, loadPeers } from './endpoints.js';

const B = { open: undefined, root: null, nav: null, d: null, ports: [], timer: 0, pick: { pi: '', iface: 'auto', serial_only: false }, sig: '' };   // open: undefined = follow the server (show while it runs)

export const baselineCardHtml = () => `<div class="card blcard" data-testid="baseline-card"><h3>Ethernet + serial baseline</h3>
  <p class="muted">Two Pis joined directly: serial back-to-back, small UDP messages and a throughput test in one go, about 3 minutes. Run it before the Pis go on the network under test.</p>
  <div class="acts"><button type="button" class="btn primary" data-baseline="open" data-testid="baseline-open">▶ Run</button></div></div>`;

export async function wantsBaseline() {
  if (B.open !== undefined) return B.open;
  try { return !!(await api('/baseline')).running; } catch { return false; }
}
export function openBaseline(nav) { B.open = true; return nav('tests'); }

export async function renderBaseline(root, nav) {
  B.root = root; B.nav = nav; B.open = true; B.sig = '';
  await loadPeers().catch(() => { });
  try { B.ports = (await api('/testports')).ports.filter(p => p.kind === 'eth' || p.kind === 'usb_eth'); } catch { B.ports = []; }
  bindOnce(root, 'click', onClick); bindOnce(root, 'change', onChange);
  await refresh();
}

async function refresh() {
  clearTimeout(B.timer);
  if (!B.root || !B.root.isConnected) return;
  try { B.d = await api('/baseline'); draw(); } catch (e) { if (!B.d) B.root.innerHTML = `<div class="card"><p>${esc(e.message)}</p></div>`; }
  if (B.root.isConnected) B.timer = setTimeout(refresh, B.d && B.d.running ? 1000 : 4000);
}

const WORDS = { waiting: 'Waiting', running: 'Running…', finished: 'Done', stopped: 'Stopped', failed: 'Could not run', skipped: 'Not run' };
const SECTIONS = [['what', 'What it tests'], ['how', 'How it works'], ['need', 'What you need'], ['pass_means', 'What “pass” means'], ['typical', 'Typical use']];

function partHtml(x) {
  const verdict = x.status === 'finished' && x.pass != null ? `<b class="${x.pass ? 'b-better' : 'b-worse'}">${x.pass ? '✓ PASS' : '✕ FAIL'}</b>` : `<b>${WORDS[x.status] || esc(x.status)}</b>`;
  const ser = x.serial ? serialWords(x.serial, 'This Pi', (B.d.set || {}).pi) : '';
  return `<li data-testid="baseline-part-${x.n}"><div class="row sp"><span>${x.n}. ${esc(x.label)}</span>${verdict}</div>
    ${x.numbers ? `<div class="muted">${esc(x.numbers)}</div>` : ''}${ser ? `<div class="muted mono">${esc(ser)}</div>` : ''}${x.error ? `<p class="why">${esc(x.error)}</p>` : ''}
    ${x.vs ? `<div data-testid="baseline-vs-${x.n}">${esc(x.vs)}</div>` : ''}${x.is_baseline ? '<span class="tag base">Baseline</span>' : ''}
    ${x.run_id && x.status !== 'running' ? `<button type="button" class="btn small ghost" data-bl="result" data-id="${x.run_id}" data-testid="baseline-result-${x.n}">Open result</button>` : ''}</li>`;
}

function draw() {
  const d = B.d, set = d.set;
  const sig = JSON.stringify([d.running, set, EP.peers.map(p => [p.id, p.name, p.reachable]), B.ports.map(p => [p.id, p.state])]);
  if (sig === B.sig) return;                                  // nothing changed: leave the page (and an open picker) alone
  B.sig = sig;
  if (!B.pick.pi || !EP.peers.some(p => p.id === B.pick.pi)) B.pick.pi = (EP.peers.find(p => p.reachable) || EP.peers[0] || {}).id || '';
  const peers = EP.peers.map(p => `<option value="${esc(p.id)}" ${p.id === B.pick.pi ? 'selected' : ''}>${esc(p.name)}${p.reachable ? '' : ' (not answering)'}</option>`).join('');
  const ports = [['auto', 'Automatic (the cable to the other Pi)'], ...B.ports.map(p => [p.id, `${p.name} · ${p.state}`])].map(([v, t]) => `<option value="${esc(v)}" ${v === B.pick.iface ? 'selected' : ''}>${esc(t)}</option>`).join('');
  const form = d.running ? '' : `<div class="card"><div class="grid g2">
      <label class="f"><span>The other Pi</span><select data-bl-k="pi" data-testid="baseline-pi">${peers || '<option value="">No other Pi found</option>'}</select></label>
      <label class="f"><span>Ethernet port on this Pi</span><select data-bl-k="iface" data-testid="baseline-iface">${ports}</select></label></div>
    <label class="row"><input type="checkbox" data-bl-k="serial_only" data-testid="baseline-serial-only" ${B.pick.serial_only ? 'checked' : ''}><span>Serial only (no Ethernet cable): just the serial back-to-back test</span></label>
    <p class="muted">Serial port on each Pi: automatic, the USB-serial adapter plugged in.</p>
    <div class="row"><button type="button" class="btn primary big" data-bl="start" data-testid="baseline-start" ${B.pick.pi ? '' : 'disabled'}>▶ ${set ? 'Run again' : 'Start'}</button></div></div>`;
  const result = !set ? '' : `<div class="card" data-testid="baseline-set" data-state="${d.running ? 'run' : 'done'}"><h2>${d.running ? 'Running' : 'Last run'} · with ${esc(set.pi)}</h2>
    <p class="muted">${esc(set.started_at)}${set.iface ? ` · Ethernet ${esc(set.iface)} → ${esc(set.address)}` : ''}</p>${set.note ? `<p class="why" data-testid="baseline-note">${esc(set.note)}</p>` : ''}
    <ol class="blparts">${set.parts.map(partHtml).join('')}</ol>
    <div class="row">${d.running ? '<button type="button" class="btn danger" data-bl="stop" data-testid="baseline-stop">■ Stop the set</button>'
      : set.saved ? '<span data-testid="baseline-saved">✓ Saved as baseline. Later runs of this set show their change against it.</span>'
        : set.can_save ? `<button type="button" class="btn ${set.replaces ? '' : 'primary'}" data-bl="save" data-testid="baseline-save">${set.replaces ? 'Replace the baseline with this run' : 'Save as baseline'}</button>${set.replaces ? '<span class="muted">An earlier run is the baseline. Keep it if this run went through the network.</span>' : ''}` : ''}</div></div>`;
  B.root.innerHTML = `<div class="listhead"><h1 style="margin:0">${esc(d.name)}</h1><button type="button" class="btn" data-bl="close" data-testid="baseline-close">← Tests</button></div>
    ${result}${form}<details class="card" ${set ? '' : 'open'}><summary>What this set does</summary>${SECTIONS.map(([k, t]) => `<h3>${t}</h3><p>${esc(d.info[k])}</p>`).join('')}</details>`;
}

async function onClick(ev) {
  const a = ev.target.closest('[data-bl]'); if (!a) return;
  const act = a.dataset.bl;
  if (act === 'save' && B.d.set.replaces && !await confirmBox('Replace the baseline?', 'The results saved as baseline before are no longer compared against: this run takes their place. No result is deleted.', 'Replace', true)) return;
  if (act === 'close') { B.open = false; clearTimeout(B.timer); return B.nav('tests'); }
  if (act === 'result') { B.open = false; clearTimeout(B.timer); S.openRun = +a.dataset.id; return B.nav('results'); }
  a.disabled = true;
  try {
    if (act === 'start') await api('/baseline/start', { method: 'POST', body: B.pick });
    else if (act === 'stop') await api('/baseline/stop', { method: 'POST' });
    else if (act === 'save') { const r = await api('/baseline/save', { method: 'POST' }); toast(r.missing.length ? `Saved. Not saved (did not finish): ${r.missing.join(', ')}.` : 'Saved as baseline.', false, 7000); }
  } catch (e) { toast(e.message, true, 9000); }
  a.disabled = false; B.sig = ''; refresh();
}
function onChange(ev) { const el = ev.target.closest('[data-bl-k]'); if (el) B.pick[el.dataset.blK] = el.type === 'checkbox' ? el.checked : el.value; }
