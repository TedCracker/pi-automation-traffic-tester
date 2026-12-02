// Availability and outages (SPEC 17): the block shown on a result (Tests, Generator, Results) and the "link down" line of the live view.
import { esc, num, dur } from './ui.js';

const pct = v => v == null ? '–' : `${+Number(v).toFixed(v >= 99.9995 || v === 0 ? 0 : 3)} %`;
export const outageText = ms => ms == null ? '–' : ms >= 60000 ? dur(ms / 1000) : ms >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${Math.round(ms)} ms`;
const at = (v) => v == null ? '–' : `${(+v).toFixed(v >= 100 ? 0 : 1)} s`;

export function linkDownHtml(g, streams) {
  const list = ((g && g.streams_now) || []).filter(x => x.down_s != null);
  if (!list.length) return '';
  const worst = list.reduce((a, b) => b.down_s > a.down_s ? b : a);
  const names = list.map(x => (streams && streams[x.i] && streams[x.i].name) || `stream ${x.i + 1}`);
  return `<div class="banner fail" data-testid="link-down" role="alert"><div class="big">LINK DOWN</div><div><b>link down for ${Math.round(worst.down_s)} s</b><small> · nothing arriving: ${esc(names.join(', '))}</small></div></div>`;
}

export const outagesSoFar = x => x && x.outages ? `${num(x.outages)} outage${x.outages === 1 ? '' : 's'} · longest ${outageText(x.max_outage_ms)}` : '';

export function availHtml(sum, { open = false } = {}) {
  const sts = ((sum && sum.streams) || []).filter(x => x.avail);
  if (!sts.length || sum.steps) return '';
  const failover = open || sts.some(x => x.outages && x.outages.count);
  const rows = sts.map((x, i) => {
    const a = x.avail, o = x.outages || {};
    return `<tr data-testid="av-row-${i + 1}"><td class="nm"><b>${esc(x.name)}</b></td><td class="r" data-testid="av-pct-${i + 1}">${pct(a.availability_pct)}</td><td class="r">${num(a.es)}</td><td class="r">${num(a.ses)}</td><td class="r">${num(a.uas)}</td>
      <td class="r">${num(a.longest_loss_pkts)}</td><td class="r" data-testid="av-count-${i + 1}">${num(o.count)}</td><td class="r" data-testid="av-max-${i + 1}">${o.count ? outageText(o.max_ms) : '–'}</td><td class="r">${o.count ? outageText(o.total_ms) : '–'}</td></tr>`;
  }).join('');
  const detail = sts.map((x, i) => {
    const o = x.outages;
    if (!o || !o.count) return '';
    const hist = o.hist_labels.map((l, k) => o.hist[k] ? `${esc(l)}: <b>${num(o.hist[k])}</b>` : '').filter(Boolean).join(' · ');
    const list = o.list.slice(0, 50).map((e, k) => `<tr data-testid="av-outage-${i + 1}-${k + 1}"><td>${k + 1}</td><td class="r">${at(e.start_s)}</td><td class="r">${e.open ? 'not back' : at(e.end_s)}</td><td class="r"><b>${outageText(e.ms)}</b></td><td class="r">${e.lost == null ? '–' : num(e.lost)}</td><td>${e.at ? new Date(e.at * 1000).toLocaleTimeString() : ''}</td></tr>`).join('');
    return `<details ${failover ? 'open' : ''}><summary>${esc(x.name)}: ${num(o.count)} outage${o.count === 1 ? '' : 's'}</summary><p class="muted">By length: ${hist}</p>
      <div class="scroll"><table class="ptable"><thead><tr><th>#</th><th class="r">Start</th><th class="r">End</th><th class="r">Lasted</th><th class="r">Packets lost</th><th>Clock time</th></tr></thead><tbody>${list}</tbody></table></div>
      ${o.count > 50 ? `<p class="muted">The first 50 of ${num(o.count)} are listed here; Everything (JSON) has up to ${o.list.length}.</p>` : ''}</details>`;
  }).join('');
  const a0 = sts[0].avail, o0 = sts[0].outages || {};
  return `<section class="panel avpanel" data-testid="avail"><header><span>Availability and outages</span><small>${dur(a0.measured_s)} measured</small></header><div class="pbody">
    <div class="gscroll"><table class="ptable gtab"><thead><tr><th>Stream</th><th class="r">Available</th><th class="r">Errored s</th><th class="r">Severely errored s</th><th class="r">Unavailable s</th><th class="r">Longest lost run</th><th class="r">Outages</th><th class="r">Longest</th><th class="r">Total</th></tr></thead><tbody>${rows}</tbody></table></div>
    ${detail}
    <p class="muted">Errored = a second with any loss; severely errored = ${g(a0.ses_loss_pct)} % or more lost. Unavailable time starts with 10 severely errored seconds in a row and ends with 10 that are not (ITU-T G.826 style); errored seconds are counted in available time. An outage = nothing arrived for more than ${outageText(o0.threshold_ms)}.</p></div></section>`;
}
const g = v => String(+Number(v).toFixed(1));
