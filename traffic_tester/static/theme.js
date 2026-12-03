// Light / dark theme. A classic script in <head>, so the page is painted in the right colours from the first frame.
// The choice is kept in localStorage ('tt-theme'). With nothing stored (first visit only) the system's "prefers light" wins, else dark.
(function () {
  var KEY = 'tt-theme', root = document.documentElement;
  var BAR = { dark: '#161b22', light: '#ffffff' };      // browser / phone status bar: the header colour
  function stored() { try { var v = localStorage.getItem(KEY); return v === 'light' || v === 'dark' ? v : null; } catch (e) { return null; } }
  function keep(t) { try { localStorage.setItem(KEY, t); } catch (e) { } }
  // show the state on the header switch
  function sync() {
    var t = root.dataset.theme;
    var b = document.getElementById('themeBtn'); if (b) b.setAttribute('aria-checked', String(t === 'dark'));
  }
  function apply(t) {
    root.dataset.theme = t; root.style.colorScheme = t;
    var m = document.querySelector('meta[name=theme-color]'); if (m) m.content = BAR[t];
    sync();
  }
  function set(t) {
    if (t === root.dataset.theme) return;
    keep(t); apply(t); window.dispatchEvent(new CustomEvent('tt-theme', { detail: t }));
  }
  var first = stored();
  if (!first) { first = window.matchMedia && matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'; keep(first); }
  apply(first);
  document.addEventListener('DOMContentLoaded', sync);
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('#themeBtn');
    if (b) set(root.dataset.theme === 'dark' ? 'light' : 'dark');
  });
  window.addEventListener('storage', function (e) { if (e.key === KEY && stored() && stored() !== root.dataset.theme) { apply(stored()); window.dispatchEvent(new CustomEvent('tt-theme', { detail: stored() })); } });      // another tab changed it
  window.ttTheme = { sync: sync, set: set };
})();
