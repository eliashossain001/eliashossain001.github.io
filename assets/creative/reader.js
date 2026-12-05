/* Comic reader for /creative/comics/<slug>/ (shared by every chapter).
   The HTML lays out the chapter as a vertical column (Scroll View, and the
   no-JavaScript fallback). This script adds the immersive Page View, zoom/pan,
   fullscreen, the progress track and filmstrip, keyboard and touch navigation,
   auto-hiding controls, sharing, and remembers the reader's position. */
(function () {
  'use strict';
  var body = document.body, rd = document.getElementById('reader');
  if (!rd) return;
  var $ = function (s) { return document.querySelector(s); };
  var $$ = function (s) { return Array.prototype.slice.call(document.querySelectorAll(s)); };
  var slug = body.dataset.slug, N = +body.dataset.pages;
  var slides = Array.prototype.slice.call(rd.children);         // [intro, p1..pN, end]
  var END = slides.length - 1;
  var countEl = $('.rd-count'), track = $('.rd-track'), fill = $('.rd-track-fill');
  var live = $('.rd-live'), toast = $('.rd-toast'), strip = $('#rd-strip');
  var prevBtn = $('.rd-prev'), nextBtn = $('.rd-next'), fsBtn = $('.rd-fs'), thumbsBtn = $('.rd-thumbs');
  var zinBtn = $('.rd-zoom-in'), zoutBtn = $('.rd-zoom-out');
  var modeBtns = $$('.rd-modes button'), thumbBtns = $$('.rd-strip button');
  var KEY = 'cw-reader:' + slug;
  var COVER = body.hasAttribute('data-cover');   // a dedicated cover sits before page 1 (slide 0) and is not counted
  var mode = null, cur = 1;

  var store = {
    get: function () { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; } },
    put: function (patch) {
      try { var o = store.get(); for (var k in patch) o[k] = patch[k]; localStorage.setItem(KEY, JSON.stringify(o)); } catch (e) { }
    }
  };
  var saved = store.get();

  function isPage(i) { return i >= 1 && i <= N; }
  function imgOf(i) { return isPage(i) ? slides[i].querySelector('img') : null; }
  function first() { return mode === 'page' && !COVER ? 1 : 0; }
  function clampSlide(i) { return Math.max(first(), Math.min(END, i)); }

  /* ------------------------------------------------------ status/progress */
  function update(announce) {
    var zero = COVER ? 'Cover' : 'Title';
    countEl.textContent = cur === END ? 'End' : cur === 0 ? zero : cur + ' / ' + N;
    var pct = cur >= END ? 100 : 100 * Math.max(0, cur) / N;
    fill.style.width = pct + '%';
    var p = Math.max(1, Math.min(N, cur));
    track.setAttribute('aria-valuenow', p);
    track.setAttribute('aria-valuetext', cur === END ? 'End of chapter' : 'Page ' + p + ' of ' + N);
    prevBtn.disabled = cur <= first();
    nextBtn.disabled = cur >= END;
    thumbBtns.forEach(function (b) { b.setAttribute('aria-current', String(+b.dataset.go === cur)); });
    if (announce) live.textContent = cur === END ? 'End of chapter' : cur === 0 ? zero : 'Page ' + cur + ' of ' + N;
    if (mode === 'page') {
      try { history.replaceState(null, '', isPage(cur) ? '#page-' + cur : cur === END ? '#end' : location.pathname); } catch (e) { }
    }
    if (cur >= 1) store.put({ slide: cur });
  }

  function setSizes(img, scale) {
    if (!img) return;
    var w = Math.min(window.innerWidth, window.innerHeight * (img.width / img.height || 0.8));
    img.sizes = Math.max(320, Math.round(w * (scale || 1))) + 'px';
  }
  function warm(i) { var im = imgOf(i); if (im) { im.loading = 'eager'; setSizes(im, 1); } }

  /* arrows sit just outside the artwork when there is room */
  function placeArrows() {
    if (mode !== 'page') return;
    var im = imgOf(cur), vw = window.innerWidth, l = 12, r = 12;
    if (im && im.complete && im.naturalWidth) {
      var b = im.getBoundingClientRect(), z0 = zoom.s === 1;
      if (z0) { l = Math.max(4, b.left - 64); r = Math.max(4, vw - b.right - 64); }
    }
    body.style.setProperty('--art-l', l + 'px');
    body.style.setProperty('--art-r', r + 'px');
  }

  /* ------------------------------------------------------------ page view */
  function show(i, quiet) {
    i = clampSlide(i);
    if (mode !== 'page') { cur = i; scrollToSlide(i); return; }
    resetZoom();
    if (slides[cur]) slides[cur].classList.remove('is-current');
    cur = i;
    var el = slides[cur], im = imgOf(cur);
    if (im) { im.loading = 'eager'; setSizes(im, 1); if (!im.complete) im.addEventListener('load', placeArrows, { once: true }); }
    el.classList.add('is-current');
    if (el.classList.contains('rd-card')) { el.scrollTop = 0; showUI(true); } else { poke(); }
    warm(cur + 1); warm(cur - 1);
    update(!quiet);
    placeArrows();
    scrollThumb();
  }
  function go(i) { mode === 'page' ? show(i) : scrollToSlide(clampSlide(i)); }
  function next() { go(cur + 1); }
  function prev() { go(cur - 1); }

  /* ---------------------------------------------------------- scroll view */
  function scrollToSlide(i) {
    var el = slides[i];
    if (!el) return;
    var top = el.getBoundingClientRect().top + window.pageYOffset - (i === 0 ? 0 : $('.rd-bar').offsetHeight);
    window.scrollTo(0, Math.max(0, top));
  }
  var io = null;
  function watchScroll(on) {
    if (io) { io.disconnect(); io = null; }
    if (!on || !('IntersectionObserver' in window)) return;
    io = new IntersectionObserver(function () {
      var mid = window.innerHeight / 2, best = cur;
      for (var k = 0; k <= END; k++) {
        var r = slides[k].getBoundingClientRect();
        if (r.top <= mid && r.bottom >= mid) { best = k; break; }
      }
      if (best !== cur) { cur = best; update(false); scrollThumb(); }
    }, { threshold: [0, .25, .5, .75, 1] });
    slides.forEach(function (s) { io.observe(s); });
  }
  var lastY = 0;
  window.addEventListener('scroll', function () {
    if (mode !== 'scroll') return;
    var y = window.pageYOffset;
    if (y < 80 || y < lastY - 4 || cur === END) showUI(false);
    else if (y > lastY + 4 && !stripOpen()) body.classList.add('ui-hidden');
    lastY = y;
  }, { passive: true });

  /* --------------------------------------------------------------- modes */
  function setMode(m, byUser) {
    if (m === mode) return;
    var keep = cur;
    mode = m;
    body.dataset.mode = m; rd.dataset.mode = m;
    modeBtns.forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.mode === m)); });
    slides.forEach(function (s) { s.classList.remove('is-current'); });
    if (byUser) store.put({ modeChosen: m });
    if (m === 'page') {
      watchScroll(false);
      window.scrollTo(0, 0);
      cur = Math.max(first(), keep);
      show(cur, !byUser);
    } else {
      resetZoom();
      slides.forEach(function (s) { var im = s.querySelector('img'); if (im) im.sizes = '(max-width: 960px) 100vw, 900px'; });
      try { history.replaceState(null, '', location.pathname); } catch (e) { }
      showUI(false);
      cur = keep;
      requestAnimationFrame(function () { scrollToSlide(keep); lastY = window.pageYOffset; watchScroll(true); update(!!byUser); });
    }
  }
  modeBtns.forEach(function (b) { b.addEventListener('click', function () { setMode(b.dataset.mode, true); }); });

  /* ------------------------------------------------ immersive controls --- */
  var hideTimer = null, chromeHover = false;
  function stripOpen() { return !strip.hidden; }
  function canHide() {
    if (mode !== 'page' || stripOpen() || chromeHover || !isPage(cur)) return false;
    var a = document.activeElement;
    return !(a && a.closest && a.closest('.rd-toolbar, .rd-bar, .rd-strip'));
  }
  function showUI(stay) {
    body.classList.remove('ui-hidden');
    clearTimeout(hideTimer);
    if (!stay) hideTimer = setTimeout(function () { if (canHide()) body.classList.add('ui-hidden'); }, 2600);
  }
  function poke() { if (mode === 'page') showUI(false); }   // scroll view: visibility follows scroll direction
  function hideUI() { if (canHide()) { clearTimeout(hideTimer); body.classList.add('ui-hidden'); } }
  $$('.rd-bar, .rd-toolbar, .rd-strip, .rd-arrow').forEach(function (el) {
    el.addEventListener('mouseenter', function () { chromeHover = true; showUI(true); });
    el.addEventListener('mouseleave', function () { chromeHover = false; poke(); });
    el.addEventListener('focusin', function () { showUI(true); });
    el.addEventListener('focusout', function () { setTimeout(poke, 0); });
  });
  var lastMove = 0;
  document.addEventListener('mousemove', function (ev) {
    if (mode !== 'page' || Date.now() - lastMove < 80 || (ev.movementX === 0 && ev.movementY === 0)) return;
    lastMove = Date.now(); poke();
  });

  /* ----------------------------------------------------- progress track --- */
  function trackTo(x) {
    var r = track.getBoundingClientRect();
    var p = Math.max(1, Math.min(N, Math.ceil(((x - r.left) / r.width) * N)));
    if (p !== cur) go(p);
  }
  var trackDrag = false;
  track.addEventListener('pointerdown', function (ev) {
    trackDrag = true; trackTo(ev.clientX);
    try { track.setPointerCapture(ev.pointerId); } catch (e) { }
    ev.preventDefault();
  });
  track.addEventListener('pointermove', function (ev) { if (trackDrag) trackTo(ev.clientX); });
  track.addEventListener('pointerup', function () { trackDrag = false; });
  track.addEventListener('pointercancel', function () { trackDrag = false; });

  /* --------------------------------------------------------- filmstrip --- */
  function scrollThumb() {
    if (strip.hidden) return;
    var b = strip.querySelector('[aria-current="true"]');
    if (b && b.scrollIntoView) b.scrollIntoView({ block: 'nearest', inline: 'center' });
  }
  function toggleStrip(open) {
    open = open == null ? strip.hidden : open;
    strip.hidden = !open;
    thumbsBtn.setAttribute('aria-expanded', String(open));
    thumbsBtn.setAttribute('aria-label', open ? 'Hide page thumbnails' : 'Show page thumbnails');
    if (open) { showUI(true); scrollThumb(); } else poke();
  }
  thumbsBtn.addEventListener('click', function () { toggleStrip(); });
  thumbBtns.forEach(function (b) { b.addEventListener('click', function () { go(+b.dataset.go); }); });

  /* --------------------------------------------------------------- zoom --- */
  var zoom = { s: 1, x: 0, y: 0 };
  function applyZoom() {
    var im = imgOf(cur);
    if (!im) return;
    im.style.transform = zoom.s === 1 ? '' : 'translate(' + zoom.x + 'px,' + zoom.y + 'px) scale(' + zoom.s + ')';
    rd.classList.toggle('is-zoomed', zoom.s > 1);
    zoutBtn.disabled = zoom.s <= 1;
    zinBtn.disabled = zoom.s >= 4 || !isPage(cur);
  }
  function clampPan() {
    var im = imgOf(cur);
    if (!im) return;
    var W = window.innerWidth, H = window.innerHeight;
    var mx = Math.max(0, (im.offsetWidth * zoom.s - W) / 2 + 24), my = Math.max(0, (im.offsetHeight * zoom.s - H) / 2 + 24);
    if (im.offsetWidth * zoom.s <= W) mx = 0;
    if (im.offsetHeight * zoom.s <= H) my = 0;
    zoom.x = Math.max(-mx, Math.min(mx, zoom.x));
    zoom.y = Math.max(-my, Math.min(my, zoom.y));
  }
  function zoomTo(s, cx, cy) {
    var im = imgOf(cur);
    if (!im || mode !== 'page') return;
    s = Math.max(1, Math.min(4, s));
    var px = (cx == null ? window.innerWidth / 2 : cx) - window.innerWidth / 2;
    var py = (cy == null ? window.innerHeight / 2 : cy) - window.innerHeight / 2;
    var k = s / zoom.s;
    zoom.x = px - (px - zoom.x) * k;
    zoom.y = py - (py - zoom.y) * k;
    zoom.s = s;
    if (s === 1) { zoom.x = 0; zoom.y = 0; }
    if (s > 1) setSizes(im, s);            // fetch the full-resolution page
    clampPan(); applyZoom(); placeArrows();
  }
  function resetZoom() {
    zoom = { s: 1, x: 0, y: 0 };
    slides.forEach(function (s) { var im = s.querySelector('img'); if (im) im.style.transform = ''; });
    rd.classList.remove('is-zoomed');
    zoutBtn.disabled = true;
  }
  var STEPS = [1, 1.5, 2, 3, 4];
  function zoomStep(dir) {
    var s = zoom.s, t = null;
    if (dir > 0) { for (var i = 0; i < STEPS.length; i++) if (STEPS[i] > s + .01) { t = STEPS[i]; break; } }
    else { for (var j = STEPS.length - 1; j >= 0; j--) if (STEPS[j] < s - .01) { t = STEPS[j]; break; } }
    zoomTo(t == null ? (dir > 0 ? 4 : 1) : t);
  }
  zinBtn.addEventListener('click', function () { zoomStep(1); });
  zoutBtn.addEventListener('click', function () { zoomStep(-1); });

  var lastPtr = 'mouse';
  function onImage(x, y) {
    var im = imgOf(cur), r = im && im.getBoundingClientRect();
    return r && x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  }
  rd.addEventListener('dblclick', function (ev) {
    if (mode !== 'page' || !isPage(cur) || lastPtr !== 'mouse' || !onImage(ev.clientX, ev.clientY)) return;
    zoomTo(zoom.s > 1 ? 1 : 2.2, ev.clientX, ev.clientY);
  });
  rd.addEventListener('wheel', function (ev) {
    if (mode !== 'page' || !isPage(cur)) return;
    if (ev.ctrlKey) { ev.preventDefault(); zoomTo(zoom.s * Math.exp(-ev.deltaY * 0.01), ev.clientX, ev.clientY); }
    else if (zoom.s > 1) { ev.preventDefault(); zoom.x -= ev.deltaX; zoom.y -= ev.deltaY; clampPan(); applyZoom(); }
  }, { passive: false });

  /* ------------------------------------- pointer: swipe / pan / pinch / tap */
  var pts = {}, gest = null, lastTap = 0, tapTimer = null;
  function dist(a, b) { return Math.hypot(a.x - b.x, a.y - b.y); }
  rd.addEventListener('pointerdown', function (ev) {
    if (mode !== 'page' || ev.target.closest('button, a')) return;
    lastPtr = ev.pointerType;
    pts[ev.pointerId] = { x: ev.clientX, y: ev.clientY };
    var ids = Object.keys(pts);
    if (ids.length === 1) {
      gest = { type: zoom.s > 1 ? 'pan' : 'swipe', x0: ev.clientX, y0: ev.clientY, zx: zoom.x, zy: zoom.y, t0: Date.now(), moved: false };
      if (gest.type === 'pan') rd.classList.add('is-panning');
    } else if (ids.length === 2 && isPage(cur)) {
      gest = { type: 'pinch', d0: dist(pts[ids[0]], pts[ids[1]]), s0: zoom.s, moved: true };
    }
    try { rd.setPointerCapture(ev.pointerId); } catch (e) { }
  });
  rd.addEventListener('pointermove', function (ev) {
    if (!gest || !pts[ev.pointerId]) return;
    pts[ev.pointerId] = { x: ev.clientX, y: ev.clientY };
    var far = Math.abs(ev.clientX - (gest.x0 || 0)) + Math.abs(ev.clientY - (gest.y0 || 0));
    if (gest.type === 'pan') {
      zoom.x = gest.zx + (ev.clientX - gest.x0); zoom.y = gest.zy + (ev.clientY - gest.y0);
      if (far > 6) gest.moved = true;
      clampPan(); applyZoom();
    } else if (gest.type === 'pinch') {
      var ids = Object.keys(pts);
      if (ids.length < 2) return;
      var a = pts[ids[0]], b = pts[ids[1]];
      zoomTo(gest.s0 * dist(a, b) / gest.d0, (a.x + b.x) / 2, (a.y + b.y) / 2);
    } else if (far > 10) gest.moved = true;
  });
  function endPointer(ev) {
    if (!pts[ev.pointerId]) return;
    delete pts[ev.pointerId];
    rd.classList.remove('is-panning');
    var g = gest;
    if (!g) return;
    if (Object.keys(pts).length) { gest = null; return; }
    gest = null;
    if (g.type === 'swipe' && ev.pointerType !== 'mouse') {
      var dx = ev.clientX - g.x0, dy = ev.clientY - g.y0;
      if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.3) { dx < 0 ? next() : prev(); return; }
    }
    if (!g.moved && ev.pointerType !== 'mouse' && Date.now() - g.t0 < 300) {
      // touch: double-tap zooms, single tap shows/hides the controls
      var now = Date.now();
      if (now - lastTap < 320 && isPage(cur)) {
        clearTimeout(tapTimer); lastTap = 0;
        zoomTo(zoom.s > 1 ? 1 : 2.2, ev.clientX, ev.clientY);
      } else {
        lastTap = now;
        tapTimer = setTimeout(function () { body.classList.contains('ui-hidden') ? poke() : hideUI(); }, 330);
      }
    }
  }
  rd.addEventListener('pointerup', endPointer);
  rd.addEventListener('pointercancel', endPointer);

  /* ----------------------------------------------------------- keyboard --- */
  document.addEventListener('keydown', function (ev) {
    if (ev.altKey || ev.metaKey || ev.ctrlKey) return;
    var t = ev.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    var k = ev.key;
    if (k === 'Tab') { showUI(false); return; }
    if (k === 'f' || k === 'F') { toggleFs(); ev.preventDefault(); return; }
    if (k === 't' || k === 'T') { toggleStrip(); ev.preventDefault(); return; }
    if (k === 'Escape' && stripOpen()) { toggleStrip(false); return; }
    var onButton = t && t.tagName === 'BUTTON' && (k === ' ' || k === 'Enter');
    if (onButton) return;
    if (mode === 'page') {
      if (k === 'ArrowRight' || k === 'PageDown' || (k === ' ' && !ev.shiftKey && zoom.s === 1)) { next(); ev.preventDefault(); }
      else if (k === 'ArrowLeft' || k === 'PageUp' || (k === ' ' && ev.shiftKey && zoom.s === 1)) { prev(); ev.preventDefault(); }
      else if (k === 'Home') { show(1); ev.preventDefault(); }
      else if (k === 'End') { show(END); ev.preventDefault(); }
      else if (k === '+' || k === '=') { zoomStep(1); ev.preventDefault(); }
      else if (k === '-' || k === '_') { zoomStep(-1); ev.preventDefault(); }
      else if (k === '0' || (k === 'Escape' && zoom.s > 1)) zoomTo(1);
      else if (zoom.s > 1 && (k === 'ArrowUp' || k === 'ArrowDown')) { zoom.y += k === 'ArrowUp' ? 90 : -90; clampPan(); applyZoom(); ev.preventDefault(); }
    } else if (k === 'ArrowRight' || k === 'ArrowLeft') {
      scrollToSlide(clampSlide(cur + (k === 'ArrowRight' ? 1 : -1))); ev.preventDefault();
    }
  });
  prevBtn.addEventListener('click', prev);
  nextBtn.addEventListener('click', next);

  /* --------------------------------------------------------- fullscreen --- */
  var root = document.documentElement;
  var canFs = !!(root.requestFullscreen || root.webkitRequestFullscreen);
  function fsEl() { return document.fullscreenElement || document.webkitFullscreenElement; }
  function toggleFs() {
    if (!canFs) return;
    if (fsEl()) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
    else (root.requestFullscreen || root.webkitRequestFullscreen).call(root);
  }
  if (!canFs) fsBtn.hidden = true;
  fsBtn.addEventListener('click', toggleFs);
  function onFs() {
    var on = !!fsEl();
    body.classList.toggle('is-fs', on);
    fsBtn.setAttribute('aria-label', on ? 'Exit fullscreen' : 'Enter fullscreen');
    setTimeout(function () { if (mode === 'page') { setSizes(imgOf(cur), zoom.s); clampPan(); applyZoom(); placeArrows(); } poke(); }, 150);
  }
  document.addEventListener('fullscreenchange', onFs);
  document.addEventListener('webkitfullscreenchange', onFs);

  /* -------------------------------------------------------------- toast --- */
  var toastTimer;
  function showToast(text, action, fn) {
    toast.innerHTML = '';
    var sp = document.createElement('span'); sp.textContent = text; toast.appendChild(sp);
    if (action) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = action;
      b.addEventListener('click', function () { toast.hidden = true; fn(); });
      toast.appendChild(b);
    }
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.hidden = true; }, 6000);
  }

  /* -------------------------------------------------- end card buttons --- */
  $('.rd-begin').addEventListener('click', function () { go(1); });
  $('.rd-again').addEventListener('click', function () { go(first()); });
  $('.rd-share').addEventListener('click', function () {
    var url = location.origin + location.pathname;
    var data = { title: body.dataset.title, text: body.dataset.shareText, url: url };
    if (navigator.share) { navigator.share(data).catch(function () { }); return; }
    function done() { showToast('Link copied to clipboard.'); }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(done, function () { window.prompt('Copy this link:', url); });
    else window.prompt('Copy this link:', url);
  });

  window.addEventListener('hashchange', function () {
    var h = /^#page-(\d+)$/.exec(location.hash);
    if (h) go(Math.max(1, Math.min(N, +h[1])));
    else if (location.hash === '#end') go(END);
  });
  window.addEventListener('resize', function () {
    if (mode === 'page') { setSizes(imgOf(cur), zoom.s); clampPan(); applyZoom(); placeArrows(); }
  });

  /* ---------------------------------------------------------------- boot --- */
  var m = /^#page-(\d+)$/.exec(location.hash), start = COVER ? 0 : 1, resumed = false;
  if (m) start = Math.max(1, Math.min(N, +m[1]));
  else if (location.hash === '#end') start = END;
  else if (saved.slide > 1 && saved.slide < END) { start = saved.slide; resumed = true; }
  var startMode = saved.modeChosen === 'scroll' ? 'scroll' : 'page';
  if (startMode === 'scroll' && !m && !resumed && location.hash !== '#end') start = 0;   // scroll view opens on the title
  cur = start;
  setMode(startMode, false);
  if (resumed) showToast('Resumed at page ' + start + '.', 'Start over', function () { go(first()); });
})();
