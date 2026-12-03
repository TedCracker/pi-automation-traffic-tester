// A strip above every screen when one-way delay between this Pi and another cannot be trusted (/api/peers: clock_check). "bad" (the clocks
// plainly differ) shows everywhere; "approximate" only where one-way numbers are set up (Generator, test sets, Tests).
import { esc, api } from './ui.js';

const ONE_WAY_SCREENS = /^#(generator|tests|config)/;
let peers = [];

function paint() {
  const el = document.getElementById('clockWarn'); if (!el) return;
  const up = peers.filter(p => p.reachable && p.clock_check && p.clock_check.text);
  const hit = up.find(p => p.clock_check.level === 'bad') || (ONE_WAY_SCREENS.test(location.hash) ? up.find(p => p.clock_check.level === 'warn') : null);
  el.hidden = !hit;
  const html = hit ? `<div class="check ${hit.clock_check.level === 'bad' ? 'bad' : 'warn'}" data-testid="clock-warning" role="status"><div class="ic">!</div><div><b>${hit.clock_check.level === 'bad' ? 'Clocks not in step: one-way delay is invalid' : 'One-way delay is approximate'}</b><small>${esc(hit.clock_check.text)} <a href="#config/time">Setup → Time</a></small></div></div>` : '';
  if (el.innerHTML !== html) el.innerHTML = html;
}

async function load() {
  if (!document.hidden) { try { peers = (await api('/peers')).peers || []; } catch (e) { /* signed out or offline: keep the last answer */ } paint(); }
}

export function startClockWarn() {
  addEventListener('hashchange', paint);
  load();
  setInterval(load, 15000);
}
