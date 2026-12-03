// The Mirrored Bits channel settings (spec section 6) as form fields, shared by Setup -> Advanced settings (data-path / data-type)
// and the custom-test form (data-k / data-t).  Everything lives in profile.mirrored.settings; an empty field means "use the default"
// (the default is shown as the placeholder), so a saved test only carries what was changed.
export const MB_DEF = { proto: 'A', tx_id: 1, rx_id: 2, rok_n: 2, rbad_pu_s: 10, cbad_pu_pct: 2, cbad_window_s: 60, realism: 'sel', resync: 'true', rmb_fl: 'PPPPPPPP', k_timing: 1.5, late_floor_ms: 5, rate_mode: 'max', line_hz: 60, per_cycle: 4, relay_model: '', timed_match: 'rate',
  echo: 'auto', echo_bit: 8, rtt_max_ms: 40, trip_bit: 1, rmb_pu: [1, 1, 1, 1, 1, 1, 1, 1], rmb_do: [1, 1, 1, 1, 1, 1, 1, 1], rmb_default: [0, 0, 0, 0, 0, 0, 0, 0] };
export const MB_TYPES = ['snum', 'sstr', 'sbool', 'sints'];
const e = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const get = (o, path) => path.split('.').reduce((a, k) => a == null ? a : a[k], o);

// attr(path, type) -> the attribute text that makes the host form bind the field (e.g. ` data-path="x" data-type="snum"`)
export function mbFieldsHtml(p, attr, serial) {
  const S = (p.mirrored && p.mirrored.settings) || {}, I = (p.mirrored && p.mirrored.impair) || {};
  const num = (k, label, hint, ph = MB_DEF[k], base = 'settings', src = S) => `<label class="f"><span>${label}</span><input type="number" step="any" inputmode="decimal" placeholder="${e(ph)}" value="${e(src[k] ?? '')}"${attr(`mirrored.${base}.${k}`, 'snum')}><small class="muted">${hint}</small></label>`;
  const sel = (k, label, opts, hint = '') => `<label class="f"><span>${label}</span><select${attr(`mirrored.settings.${k}`, 'sstr')}><option value="" ${S[k] == null ? 'selected' : ''}>Default (${e(opts.find(o => o[0] === MB_DEF[k])?.[1] ?? MB_DEF[k])})</option>${opts.map(([v, l]) => `<option value="${e(v)}" ${S[k] === v ? 'selected' : ''}>${e(l)}</option>`).join('')}</select>${hint ? `<small class="muted">${hint}</small>` : ''}</label>`;
  const ints = (k, label, hint) => `<label class="f"><span>${label}</span><input placeholder="${MB_DEF[k].join(', ')}" value="${e((S[k] || []).join(', '))}"${attr(`mirrored.settings.${k}`, 'sints')}><small class="muted">${hint}</small></label>`;
  const txt = (k, label, hint) => `<label class="f"><span>${label}</span><input placeholder="${e(MB_DEF[k])}" value="${e(S[k] ?? '')}"${attr(`mirrored.settings.${k}`, 'sstr')}><small class="muted">${hint}</small></label>`;
  return `<details class="mbadv" data-testid="mb-advanced"><summary>Mirrored Bits channel settings <span class="muted">(PROTO, IDs, ROK, RBAD, CBAD, per-bit counts, echo, impairment)</span></summary>
    <p class="muted">Both ends of the channel are set up from this one form: the Pi that answers gets the mirror image (PROTO B, TX_ID and RX_ID swapped). Names are the ones SEL uses; they vary by model, and can be renamed on the live screen. Message format: Timed (numbered, time-stamped frames) or Real Mirrored Bits load (SimCodec), chosen in the test settings — emulator-to-emulator only, not SEL wire-compatible.</p>
    <h4>Relay behaviour <span class="muted">(Real Mirrored Bits load only)</span></h4><div class="grid g3" data-testid="mb-sel">
      ${sel('realism', 'Behaviour', [['sel', 'Like an SEL relay (documented in SEL manuals)'], ['legacy', 'Older emulator rules (tests saved before Dec 2026)']], 'Like an SEL relay: ROK drops after 3 silent message times, the fail state goes through the PU/DO counts, attention / re-sync after 2 errors, IDs 1–4. Still OUR message format: emulator-to-emulator only, not wire-compatible with SEL relays. The Timed format always keeps its own rules.')}
      ${sel('resync', 'Attention / re-sync', [['true', 'On (SEL)'], ['false', 'Off']], 'SEL relays send an attention message after 2 errors in a row, so a fault in one direction takes both directions down until both ends answer. Only with the SEL behaviour.')}
      ${txt('rmb_fl', 'RMB1–8 fail state [RMBnFL]', '8 characters, RMB1 first: 0, 1 or P (hold the last value). Fed through the PU/DO counts while ROK=0. SEL default P.')}</div>
    <h4>Channel</h4><div class="grid g3">
      ${sel('proto', 'PROTO (this end)', [['A', 'A'], ['B', 'B']], 'The two ends must be opposite. The answering Pi is set to the other letter.')}
      ${num('tx_id', 'TX_ID [TXID]', 'Sender ID in every message (1–4 with the SEL behaviour, 0–31 otherwise).')}${num('rx_id', 'RX_ID [RXID]', 'The ID this end accepts. Must be the other end’s TX_ID.')}
      ${num('rok_n', 'ROK after N good messages (in a row)', 'ROK (receive OK) comes back after this many good messages in a row, counted per message received. SEL documents 2.')}
      ${num('rbad_pu_s', 'RBAD_PU [RBADPU] (s)', 'RBAD asserts when ROK has been 0 for this long without a break. SEL-487B default 10 s (SEL-311C 60 s).')}${num('cbad_pu_pct', 'CBAD_PU [CBADPU] (%)', 'CBAD asserts when ROK was 0 for more than this share of the time in the window below. SEL sets it in ppm: 2 % = 20000 ppm (SEL-487B default). Older rules / Timed: 10 %.')}
      ${num('cbad_window_s', 'CBAD window (s)', 'The rolling window (seconds) over which the share of time with ROK = 0 is measured.')}${num('k_timing', 'K (timing)', 'Older rules only: a message later than K × the nominal message time is rejected (SEL: ROK drops only after 3 silent message times).')}
      ${num('late_floor_ms', 'Timing floor (ms)', 'The late-message limit K × nominal message time is never tighter than this: a normal Linux host cannot honour 1 ms.')}</div>
    <h4>Message rate</h4><div class="grid g3">
      ${sel('relay_model', 'Relay model', [['sel300', 'SEL-351 / 751 / 651R class (300 series): 1/4 cycle'], ['sel400n', 'SEL-400 series, TXMODE=N (1 ms)'], ['sel400p', 'SEL-400 series, TXMODE=P (3 ms)']], 'Shown in the results. The relay presets set the matching rate below; change the rate and the result says “custom rate”.')}
      ${sel('rate_mode', 'Rate [TXMODE]', [['max', 'Normal: back to back (stress: 100 % line, matches SEL-400 normal only)'], ['paced', 'Paced: no faster than every 3 ms (SEL-400 TXMODE=P)'], ['per_cycle', 'Capped: messages per power-system cycle (4 = SEL-300 series)']], 'SEL-400 relays: N = 1 ms at 38400, P = 3 ms (needed when the other end is not an SEL-400). SEL-300 series: 1 message per 1/4 cycle. No SEL relay sends slower at 38400.')}
      ${sel('line_hz', 'Power system', [[50, '50 Hz'], [60, '60 Hz']], 'Used by the cap.').replace('<select', '<select data-num="1"')}${num('per_cycle', 'Messages per cycle', 'With the cap: 4 = SEL-300 class (240 a second at 60 Hz, 200 at 50 Hz).')}
      ${sel('timed_match', 'Timed format rate', [['rate', 'Same message period as above'], ['line', 'Same line load as the relay']], 'Timed format only. A 19-byte timed frame cannot go 240 times a second at 38400, so “same line load” sends it less often to load the line like the relay (about 25 % at 38400).')}
      ${serial ? `<label class="chk"><input type="checkbox"${attr('mirrored.settings.rtscts', 'sbool')} ${S.rtscts ? 'checked' : ''}> RTS/CTS hardware handshake</label><small class="muted">Data bits, parity and the extra stop bit (2 stop bits for 10-bit characters) are in the serial settings above.</small>` : ''}</div>
    <h4>Echo bit (round trip)</h4><p class="muted" style="margin:0 0 6px">Not used with the Trip frame format: there the echo travels inside every frame and all 8 bits are yours.</p><div class="grid g3">
      ${sel('echo', 'Echo', [['auto', 'Automatic (PROTO A near, B far)'], ['near', 'Near end (flips it back)'], ['far', 'Far end (copies it)'], ['off', 'Off (all 8 bits are yours)']], 'One end copies the bit, the other flips it each time it returns: every flip is one round trip.')}
      ${num('echo_bit', 'Echo bit (1–8)', 'Reserved: not available for your own signals.')}${num('rtt_max_ms', 'RTT_MAX (ms, round trip)', 'The echo alarm fires when the round trip of the echo (RTT, there and back, not RTT/2) takes longer than this. A live-screen alarm, separate from the pass limit.')}
      ${num('trip_bit', 'Test bit (1–8)', 'The bit the test flips every few seconds to time a bit change (the bit transfer time).')}</div>
    <h4>Each received bit</h4><div class="grid g3">
      ${ints('rmb_pu', 'RMB1–8 PU [RMBnPU]', '8 numbers: good messages before 0→1 (SEL 1–8, default 1; 2 meets IEC 60834-1 for direct trip).')}${ints('rmb_do', 'RMB1–8 DO [RMBnDO]', '8 numbers: good messages before 1→0 (SEL 1–8, default 1).')}${ints('rmb_default', 'RMB1–8 default (older rules)', '8 values (0/1): where each bit jumps while ROK=0 with the older rules. The SEL behaviour uses the fail state [RMBnFL] above.')}</div>
    <h4>Impairment injector at the start <span class="muted">(can be changed live)</span></h4><div class="grid g3">
      ${num('latency_ms', 'Fixed delay (ms, one way)', 'Added to every message the starting Pi sends (starting Pi → far Pi only), so the RTT grows by this much.', 0, 'impair', I)}${num('jitter_ms', '± delay variation (ms)', 'Each message the starting Pi sends is delayed by a random amount between minus and plus this value, around the fixed delay.', 0, 'impair', I)}${num('drop_pct', 'Random drop (% of messages sent)', 'Share of the messages the starting Pi sends that are thrown away.', 0, 'impair', I)}
      ${num('burst_len_ms', 'Burst outage (ms)', 'The starting Pi drops everything it sends for this long ...', 0, 'impair', I)}${num('burst_every_s', '... every (s)', 'Start of one burst to the start of the next.', 0, 'impair', I)}${num('bit_error_pct', 'Bit errors (% of messages sent)', 'Share of the messages sent that have one bit flipped.', 0, 'impair', I)}</div></details>`;
}

// the value a bound field holds, or undefined = "remove the setting (default)"
export function parseMb(el, type) {
  if (type === 'sbool') return el.checked ? true : undefined;
  const v = el.value.trim();
  if (v === '') return undefined;
  if (type === 'snum') { const n = Number(v); return Number.isFinite(n) ? n : undefined; }
  if (type === 'sints') { const a = v.split(/[,\s]+/).filter(Boolean).map(Number); return a.length === 8 && a.every(Number.isFinite) ? a : undefined; }
  if (el.dataset.num) return Number(v);
  return v;
}
export function putMb(obj, path, v) {
  const k = path.split('.'); let t = obj;
  for (const x of k.slice(0, -1)) t = (t[x] ??= {});
  if (v === undefined) delete t[k.at(-1)]; else t[k.at(-1)] = v;
}
