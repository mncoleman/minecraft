// Map tab client: the world map (terrain tiles + features) and the area view
// (floor plans + live redstone + levers). Plain JS on Leaflet, no build step.
(function () {
  'use strict';
  // People, shared by Home and the map: each player keeps one colour everywhere.
  var PC = ['#7fd0ff', '#ffb454', '#9be37d', '#ff8f8f', '#d3a6ff', '#ffe07a', '#6fe0c8', '#ff9fd2', '#b9c6ff', '#e0b48a'];
  function hash(s) { var h = 2166136261; for (var i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619); return h >>> 0; }
  var NAMES0 = [];
  // By place in the alphabetical player list (the same list everywhere), so nobody shares a colour until there are more than ten.
  function meet(list) { NAMES0 = list.map(function (p) { return p.name.toLowerCase(); }).sort(); }
  function colorFor(name) { var i = NAMES0.indexOf(name.toLowerCase()); return PC[(i < 0 ? hash(name) : i) % PC.length]; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function avatar(p) { return '<span class="av' + (p.online ? '' : ' off') + '" style="background:' + colorFor(p.name) + '" aria-hidden="true">' + esc(p.name.charAt(0).toUpperCase()) + '</span>'; }
  function since(t) {
    if (!t) return '';
    var s = Math.max(0, Date.now() / 1000 - t);
    return s < 90 ? 'just now' : s < 3600 ? Math.round(s / 60) + 'm ago' : s < 86400 ? Math.round(s / 3600) + 'h ago' : s < 86400 * 60 ? Math.round(s / 86400) + 'd ago' : new Date(t * 1000).toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
  }
  function mapUrl(srv, mv, who) { return '/map/' + srv + '/' + encodeURIComponent(mv) + (who ? '?p=' + encodeURIComponent(who) : ''); }
  if (window.UNI) { universe(window.UNI); return; }
  var B = window.MAP_BOOT;
  if (!B || !window.L) return;
  var $ = function (id) { return document.getElementById(id); };
  // Minecraft axes: x east, z SOUTH. On Leaflet's plain CRS lat = -z, lng = x, so
  // north is up and the tile maths (pixel y = z * 2^zoom) lines up with the tiles.
  var CRS = L.CRS.Simple;
  function P(x, z) { return [-z, x]; }
  var EMPTY = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';

  function getJ(url) {
    return fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      .then(function (r) { return r.json().catch(function () { return { error: 'HTTP ' + r.status }; }).then(function (j) { if (!r.ok && !j.error) j.error = 'HTTP ' + r.status; return j; }); });
  }
  function postJ(url, body) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(body || {}) })
      .then(function (r) { return r.json().catch(function () { return { error: 'HTTP ' + r.status }; }).then(function (j) { if (!r.ok && !j.error) j.error = 'HTTP ' + r.status; return j; }); });
  }
  // The panel's own form routes (Command Center teleport, saved places) answer a
  // from=map request by redirecting to /map/api/ack?msg|err, which fetch follows.
  function postForm(url, form) {
    form.from = 'map';
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: new URLSearchParams(form) })
      .then(function (r) { return r.json().catch(function () { return { err: "That didn't work (HTTP " + r.status + ')' }; }); })
      .catch(function () { return { err: 'Network error.' }; });
  }
  function who(list, name) { return list.filter(function (p) { return p.name === name; })[0]; }
  // Going somewhere in the game: straight there if you're in it, else the trip is queued and the game opens.
  function hopTo(btn, url, form, srv, where, me) {
    var out = !(me && me.online && me.srv === srv);
    // Open the tab during the click itself, or the browser blocks it.
    if (out) { var play = document.getElementById(srv === '26' ? 'play-26' : 'play-primary'); window.open(play ? play.href : srv === '26' ? '/26' : '/js/', '_blank', 'noopener'); }
    btn.disabled = true; btn.blur(); form.server = srv;
    postForm(url, form).then(function (j) { btn.disabled = false; toast(j.err || (out ? 'Opening the game. You\'ll land in ' + where + '.' : j.msg) || 'Done.', !!j.err); });
  }
  var toastEl, toastT;
  function toast(msg, isErr) {
    if (!toastEl) { toastEl = document.createElement('div'); toastEl.className = 'mp-toast'; toastEl.setAttribute('role', 'status'); document.body.appendChild(toastEl); }
    toastEl.textContent = msg; toastEl.className = 'mp-toast show' + (isErr ? ' err' : '');
    clearTimeout(toastT); toastT = setTimeout(function () { toastEl.className = 'mp-toast'; }, isErr ? 6000 : 3500);
  }
  function ago(t) {
    if (!t) return 'never';
    var s = Math.max(0, Math.floor(Date.now() / 1000 - t));
    if (s < 60) return 'just now';
    if (s < 3600) return Math.floor(s / 60) + ' min ago';
    if (s < 86400) return Math.floor(s / 3600) + ' h ago';
    var d = new Date(t * 1000);
    return d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) + ' ' + d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  }
  function layerBtn(L0, on, count) {
    return '<button type="button" class="mp-layer" data-layer="' + L0[0] + '" aria-pressed="' + (on ? 'true' : 'false') + '">' +
      '<span class="sw" style="background:' + L0[2] + '"></span><span class="lb">' + esc(L0[1]) + '</span>' +
      '<span class="ct">' + (count ? count : '') + '</span><span class="on">' + (on ? 'On' : 'Off') + '</span></button>';
  }
  function coordsReadout(map, el, fmt) {
    map.on('mousemove', function (e) { el.textContent = fmt(Math.floor(e.latlng.lng), Math.floor(-e.latlng.lat)); });
    map.on('click', function (e) { el.textContent = fmt(Math.floor(e.latlng.lng), Math.floor(-e.latlng.lat)) + '  (tapped)'; });
  }
  // A light grid: blocks when close, chunks, then 64s, then regions.
  var Grid = L.GridLayer.extend({
    createTile: function (c) {
      var t = document.createElement('canvas'), size = this.getTileSize();
      t.width = size.x; t.height = size.y;
      var g = t.getContext('2d'), scale = Math.pow(2, c.z), step = c.z >= 3 ? 1 : c.z >= 1 ? 16 : c.z >= -1 ? 64 : 512;
      var bx0 = c.x * size.x / scale, bz0 = c.y * size.y / scale, bw = size.x / scale;
      g.lineWidth = 1;
      for (var v = Math.ceil(bx0 / step) * step; v <= bx0 + bw; v += step) {
        var px = Math.round((v - bx0) * scale) + 0.5; g.strokeStyle = v % 512 === 0 ? 'rgba(255,255,255,.35)' : 'rgba(255,255,255,.14)';
        g.beginPath(); g.moveTo(px, 0); g.lineTo(px, size.y); g.stroke();
      }
      for (var w = Math.ceil(bz0 / step) * step; w <= bz0 + bw; w += step) {
        var py = Math.round((w - bz0) * scale) + 0.5; g.strokeStyle = w % 512 === 0 ? 'rgba(255,255,255,.35)' : 'rgba(255,255,255,.14)';
        g.beginPath(); g.moveTo(0, py); g.lineTo(size.x, py); g.stroke();
      }
      return t;
    }
  });

  // Floating cards: each header collapses its card (remembered per page); one
  // button hides them all. On a phone they start collapsed so the map shows.
  var PHONE = window.matchMedia && window.matchMedia('(max-width: 700px)').matches;
  function cardKey(id) { return 'mp-card2:' + B.mode + ':' + id; }
  function setCard(el, open, remember) {
    el.classList.toggle('collapsed', !open);
    el.querySelector('.mpc-h').setAttribute('aria-expanded', open ? 'true' : 'false');
    if (remember) try { localStorage.setItem(cardKey(el.getAttribute('data-card')), open ? '1' : '0'); } catch (e) { /* private mode */ }
  }
  function openCard(id) { var el = document.querySelector('.mpc[data-card="' + id + '"]'); if (el) setCard(el, true, false); }
  document.querySelectorAll('.mpc').forEach(function (el) {
    var saved = null;
    try { saved = localStorage.getItem(cardKey(el.getAttribute('data-card'))); } catch (e) { /* private mode */ }
    // Only the main card starts open (People on the map, Lever on floor plans); Selected opens when you pick something.
    var dflt = !PHONE && (el.getAttribute('data-card') === 'people' || el.getAttribute('data-card') === 'lever');
    setCard(el, saved === null ? dflt : saved === '1', false);
    el.querySelector('.mpc-h').addEventListener('click', function () { setCard(el, el.classList.contains('collapsed'), true); });
  });
  var helpBtn = $('mp-help-btn');
  if (helpBtn) helpBtn.addEventListener('click', function () {
    var el = document.querySelector('.mpc[data-card="help"]'); if (!el) return;
    $('mpf').classList.remove('nocards'); if ($('mpf-cards')) { $('mpf-cards').textContent = 'Hide cards'; $('mpf-cards').setAttribute('aria-pressed', 'false'); }
    setCard(el, true, true); el.scrollIntoView({ block: 'nearest' }); el.querySelector('.mpc-h').focus();
  });
  var cardsBtn = $('mpf-cards');
  if (cardsBtn) cardsBtn.addEventListener('click', function () {
    var hide = !$('mpf').classList.contains('nocards');
    $('mpf').classList.toggle('nocards', hide);
    cardsBtn.setAttribute('aria-pressed', hide ? 'true' : 'false');
    cardsBtn.textContent = hide ? 'Show cards' : 'Hide cards';
  });
  // Phones start with just the People card, so the map has the screen; the button brings back the rest.
  if (PHONE && cardsBtn && B.mode === 'world') { $('mpf').classList.add('nocards'); cardsBtn.textContent = 'Show cards'; cardsBtn.setAttribute('aria-pressed', 'true'); }
  // The top bar wraps on narrow screens: keep the floor tabs and card columns just below it.
  function layoutCols() {
    var t = document.querySelector('.mpf-top'); if (!t) return;
    var h = t.offsetTop + t.offsetHeight + 8, fl = $('mp-floors');
    if (fl) { fl.style.top = h + 'px'; if (fl.offsetHeight) h += fl.offsetHeight + 8; }
    document.querySelectorAll('.mpf-col').forEach(function (c) {
      if (PHONE && c.classList.contains('mpf-right') && document.querySelector('.mpf-left')) return; // bottom-anchored on phones
      c.style.top = h + 'px';
    });
  }
  window.addEventListener('resize', layoutCols);
  if (window.ResizeObserver) { var top0 = document.querySelector('.mpf-top'); if (top0) new ResizeObserver(layoutCols).observe(top0); var fl0 = $('mp-floors'); if (fl0) new ResizeObserver(layoutCols).observe(fl0); }
  layoutCols();
  function sidePad(map) { return PHONE ? 8 : Math.round(Math.min(340, map.getSize().x * 0.28)); }
  function baseMap(opts, fit) {
    var map = L.map('mp-map', L.extend({ crs: CRS, attributionControl: false, zoomControl: false, keyboard: true }, opts));
    L.control.zoom({ position: 'bottomleft' }).addTo(map);
    var Fit = L.Control.extend({
      options: { position: 'bottomleft' },
      onAdd: function () {
        var d = L.DomUtil.create('div', 'leaflet-bar'), a = L.DomUtil.create('a', 'mp-fit', d);
        a.href = '#'; a.title = 'Fit to view'; a.setAttribute('role', 'button'); a.setAttribute('aria-label', 'Fit to view'); a.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 3H5a2 2 0 0 0-2 2v3M16 3h3a2 2 0 0 1 2 2v3M8 21H5a2 2 0 0 1-2-2v-3M16 21h3a2 2 0 0 0 2-2v-3"/></svg>';
        L.DomEvent.on(a, 'click', function (e) { L.DomEvent.preventDefault(e); L.DomEvent.stopPropagation(e); fit(); });
        L.DomEvent.disableClickPropagation(d);
        return d;
      }
    });
    new Fit().addTo(map);
    return map;
  }
  var sel = document.getElementById('mp-world');
  if (sel) sel.addEventListener('change', function () { location.href = sel.value; });

  if (B.mode === 'world') worldView(); else areaView();

  // ═══════════════════════════════════════════════════════════════ world map
  function worldView() {
    // [colour, layer, size px, radius, label priority (lower shows first)]
    var KIND = {
      gate: ['#46d17f', 'gates', 10, '2px', 1], wall: ['#46d17f', 'gates', 7, '2px', 5],
      area: ['#ffb454', 'buildings', 9, '3px', 2], building: ['#ffb454', 'buildings', 9, '50%', 2],
      saved: ['#5aa9ff', 'places', 7, '50%', 3], place: ['#5aa9ff', 'places', 7, '50%', 3],
      tower: ['#e6e9ee', 'towers', 7, '2px', 4], control: ['#e3b34a', 'controls', 7, '1px', 5],
      passage: ['#c08cff', 'underground', 7, '50%', 6], rail: ['#c08cff', 'underground', 7, '50%', 6], road: ['#d9c9a3', 'roads', 6, '2px', 5],
      planned: ['#ffd166', 'planned', 8, '2px', 6], keepclear: ['#ff6b6b', 'keepclear', 8, '50%', 6]
    };
    var SECRET = '#ff8ad8';
    // [id, label, swatch, default ('on' | 'off' | 'auto'), zoom at which 'auto' shows it]
    var LAYERS = [['people', 'People', '#46d17f', 'on'], ['gates', 'Gates and walls', '#46d17f', 'on'], ['roads', 'Roads', '#d9c9a3', 'on'], ['buildings', 'Buildings and areas', '#ffb454', 'on'], ['places', 'Places', '#5aa9ff', 'on'],
      ['towers', 'Towers', '#e6e9ee', 'auto', 2], ['controls', 'Controls (levers, buttons)', '#e3b34a', 'auto', 4], ['underground', 'Underground and rails', '#c08cff', 'auto', 3],
      ['planned', 'Planned', '#ffd166', 'auto', 2], ['keepclear', 'Keep clear', '#ff6b6b', 'auto', 2], ['secret', 'Secret passages', SECRET, 'auto', 3],
      ['labels', 'Labels', '#e6e9ee', 'on'], ['grid', 'Grid', '#8b95a3', 'off']];
    var KEY = [['Grass', 'rgb(112,157,49)'], ['Trees', 'rgb(0,109,0)'], ['Cherry trees', 'rgb(213,112,145)'], ['Water', 'rgb(56,56,224)'], ['Sand and birch', 'rgb(217,205,143)'],
      ['Stone and cobble', 'rgb(99,99,99)'], ['Snow', 'rgb(224,224,224)'], ['Dirt and paths', 'rgb(133,96,68)'], ['Deepslate (walls)', 'rgb(88,88,88)'], ['Copper and lamps', 'rgb(190,112,45)']];
    var LKEY = 'mp-layers2:' + B.srv + '/' + B.mv, show = {}, REVEAL = {};
    LAYERS.forEach(function (L0) { show[L0[0]] = L0[3]; if (L0[4] != null) REVEAL[L0[0]] = L0[4]; });
    try { var savedL = JSON.parse(localStorage.getItem(LKEY) || 'null'); if (savedL) for (var k0 in savedL) if (k0 in show && /^(on|off|auto)$/.test(savedL[k0])) show[k0] = savedL[k0]; } catch (e) { /* private mode */ }
    function visible(layer) { var v = show[layer]; return v === 'on' || (v === 'auto' && REVEAL[layer] != null && map.getZoom() >= REVEAL[layer]); }
    var data = null, selId = null, tiles = null, gridLayer = null, featureGroup = L.layerGroup(), markers = {}, fitted = false, pollT = null;

    $('mp-key').innerHTML = KEY.map(function (k) { return '<span><i style="background:' + k[1] + '"></i>' + esc(k[0]) + '</span>'; }).join('');
    var map = baseMap({ minZoom: -5, maxZoom: 5, zoomSnap: 1 }, function () { fitView(); });
    featureGroup.addTo(map);
    map.setView(P(150, 150), -1);
    coordsReadout(map, $('mp-coords'), function (x, z) { return 'x ' + x + '  ·  z ' + z; });
    function zoomLabel() { var z = map.getZoom(); $('mp-zoom').textContent = z >= 0 ? Math.pow(2, z) + ' px per block' : '1 px = ' + Math.pow(2, -z) + ' blocks'; }
    map.on('zoomend', function () { zoomLabel(); drawFeatures(); if (data) renderLayers(); });
    zoomLabel();

    function layerOf(f) {
      if (f.saved) return 'places';
      if (f.secret) return 'secret';
      var l = (KIND[f.kind] || KIND.place)[1];
      if (f.underground && l !== 'planned' && l !== 'keepclear' && l !== 'controls') return 'underground';
      return l;
    }
    function colorOf(f) { return f.secret ? SECRET : (KIND[f.kind] || KIND.place)[0]; }

    // ── 3D view (BlueMap, proxied at /map/3d/) over the same cards ──
    var view = null, frame = null, bmStyle = null, clean = false;
    // BlueMap draws real blocks only this far out (its own default is 120, kept on touch
    // devices); past it there is only a stretched height map. Never replaces a distance
    // the player picked. BlueMap can also save an untouched 120, so that is raised once.
    function seedHires() {
      if (PHONE || (window.matchMedia && window.matchMedia('(pointer: coarse)').matches)) return;
      try {
        var k = 'bluemap-hiresViewDistance', have = localStorage.getItem(k);
        if (have === null || (have === '120' && !localStorage.getItem('mp-hires-seeded'))) localStorage.setItem(k, '300');
        localStorage.setItem('mp-hires-seeded', '1');
      } catch (e) { /* private mode */ }
    }
    function setView(v) {
      view = v;
      try { localStorage.setItem('mp-view:' + B.srv + '/' + B.mv, v); } catch (e) { /* private mode */ }
      var three = v === '3d';
      if (three && !frame) {
        seedHires();
        frame = document.createElement('iframe');
        frame.id = 'mp-3d'; frame.className = 'mpf-3d'; frame.title = '3D map of ' + (data ? data.world.name : B.mv);
        var anchor = null;
        (data ? data.features : []).forEach(function (f) { if (!anchor && f.kind === 'area' && f.x != null) anchor = f; });
        var who = person(want);
        if (who && who.x != null) frame.src = '/map/3d/#' + B.mv + ':' + (who.x + 0.5) + ':' + who.y + ':' + (who.z + 0.5) + ':90:0:0.9:0:0:perspective';
        else frame.src = '/map/3d/#' + B.mv + (anchor ? ':' + (anchor.x + 0.5) + ':' + (anchor.y || 80) + ':' + (anchor.z + 0.5) + ':450:0:0.75:0:0:perspective' : '');
        frame.addEventListener('load', function () {
          try {
            var d = frame.contentDocument, st = d.createElement('style'), lastPop = null;
            // BlueMap's own control bar moves to the bottom, clear of the floating cards.
            st.textContent = '#app .control-bar{top:auto!important;bottom:8px!important;left:8px!important;right:56px!important}.bm-marker-poi-label{width:max-content;max-width:280px;white-space:normal}';
            var jn = d.createElement('style'); d.head.appendChild(jn);
            jn.textContent = '.bm-marker-player{pointer-events:auto!important}.mk-join{position:absolute;width:max-content;left:50%;top:100%;transform:translateX(-50%);height:26px;padding:0 12px;border:0;border-radius:8px;background:#46d17f;color:#06140c;font:750 12.5px/26px system-ui,sans-serif;cursor:pointer;opacity:0;pointer-events:none}.bm-marker-player:hover .mk-join,.mk-join:focus-visible{opacity:1;pointer-events:auto}@media (hover:none){.mk-join{opacity:1;pointer-events:auto}}';
            d.head.appendChild(st); bmStyle = st; st.disabled = clean;
            // Marker details carry data-mp-f=<feature id>: a click on a marker (POI) or a
            // line/area popup shows that feature in the Selected card.
            var pickSlug = function (slug) {
              if (!slug || !data || clean) return;   // clean view: BlueMap's own popups only
              data.features.forEach(function (f) { if (f.slug === slug) { selId = f.id; renderSel(); openCard('sel'); } });
            };
            d.addEventListener('click', function (e) {
              var m = e.target && e.target.closest && e.target.closest('.bm-marker-html');
              var el = m && m.querySelector('[data-mp-f]');
              if (el) pickSlug(el.getAttribute('data-mp-f'));
            }, true);
            join3d(d);
            new MutationObserver(function () {
              join3d(d);
              var el = d.querySelector('.bm-marker-popup [data-mp-f]'), slug = el ? el.getAttribute('data-mp-f') : null;
              if (slug === lastPop) return;
              lastPop = slug; pickSlug(slug);
            }).observe(d.body, { childList: true, subtree: true });
          } catch (e) { /* not same-origin (should not happen) */ }
        });
        $('mpf').insertBefore(frame, $('mp-map').nextSibling);
      }
      if (frame) frame.hidden = !three;
      $('mpf').classList.toggle('three', three);
      $('mp-clean').hidden = !three;
      applyClean();
      renderStatus3d();
      var b = $('mp-view'); b.hidden = !data || !data.bluemap;
      b.textContent = three ? 'Top-down' : '3D';
      b.setAttribute('aria-label', three ? 'Switch to the top-down map' : 'Switch to the 3D map');
      if (!three) setTimeout(function () { map.invalidateSize(); }, 50);
    }
    $('mp-view').addEventListener('click', function () { setView(view === '3d' ? '2d' : '3d'); });
    // Clean view: only BlueMap on screen, with its controls in their native place.
    try { clean = localStorage.getItem('mp-clean') === '1'; } catch (e) { /* private mode */ }
    function applyClean() {
      $('mpf').classList.toggle('clean', clean);
      if (bmStyle) bmStyle.disabled = clean;
    }
    function setClean(on) {
      clean = on;
      try { localStorage.setItem('mp-clean', on ? '1' : '0'); } catch (e) { /* private mode */ }
      applyClean();
      if (!on) renderStatus3d();
    }
    $('mp-clean').addEventListener('click', function () { setClean(true); });
    $('mp-clean-exit').addEventListener('click', function () { setClean(false); });
    function fly(x, y, z, dist) {
      if (view !== '3d' || !frame) return false;
      try { frame.contentWindow.location.hash = B.mv + ':' + (x + 0.5) + ':' + (y == null ? 80 : y) + ':' + (z + 0.5) + ':' + (dist || 120) + ':0:0.9:0:0:perspective'; return true; } catch (e) { return false; }
    }
    function load(first) {
      return getJ(B.api).then(function (j) {
        if (j.error) { $('mp-status').textContent = j.error; $('mp-status').className = 'mp-status err'; return; }
        data = j;
        if (first) { var pref = null; try { pref = localStorage.getItem('mp-view:' + B.srv + '/' + B.mv); } catch (e) { /* private mode */ } setView(data.bluemap && pref !== '2d' ? '3d' : '2d'); }
        var openGroups = [].map.call(document.querySelectorAll('.mp-cg[open] summary span:first-child'), function (x) { return x.textContent; });
        renderStatus(); renderTiles(); renderLayers(); drawFeatures(); renderUpdates(); renderControls(); renderSel();
        document.querySelectorAll('.mp-cg').forEach(function (d) { if (openGroups.indexOf(d.querySelector('summary span').textContent) >= 0) d.open = true; });
        if (first && !fitted) fitView();
        if (first && person(want)) goTo(want);
      });
    }
    function fitView() {
      var pts = [];
      data.features.forEach(function (f) { if (f.x != null && f.z != null && !f.secret) pts.push(P(f.x, f.z)); });
      here().forEach(function (p) { if (p.online && p.x != null) pts.push(P(p.x, p.z)); });
      var pad = { animate: fitted, paddingTopLeft: [sidePad(map), PHONE ? 120 : 70], paddingBottomRight: [sidePad(map), 12] };
      if (pts.length >= 2) { map.fitBounds(L.latLngBounds(pts), pad); fitted = true; return; }
      var b = data.map && data.map.bounds;
      if (b) { map.fitBounds([P(b.x0, b.z0), P(b.x1 + 1, b.z1 + 1)], pad); fitted = true; }
    }
    function fmtSecs(n) { if (n < 90) return n + ' s'; var m = Math.round(n / 60); return m < 90 ? m + ' min' : (Math.round(m / 6) / 10) + ' h'; }
    function busy2d(m) { return !!m && (m.status === 'queued' || m.status === 'rendering' || m.status === 'partial' || m.pending > 0); }
    function busy3d(b) { return !!b && (b.state === 'rendering' || b.state === 'queued' || b.state === 'missing' || b.state === 'unknown'); }
    function status2d() {
      var m = data.map2d || data.map;
      if (!m) return { t: 'Top-down: not mapped yet', busy: false };
      if (m.status === 'queued' && m.queue_pos) return { t: 'Top-down: queued' + (m.ahead ? ' behind ' + m.ahead : '') + (m.queue_pos > 1 ? ' (' + m.queue_pos + ' in line)' : ''), busy: true };
      if (busy2d(m)) return { t: 'Top-down: rendering' + (m.pending ? ' · ' + m.pending + ' regions left' : '') + (m.eta_s ? ' · about ' + fmtSecs(m.eta_s) : ''), busy: true };
      if (/^error/.test(m.status)) return { t: 'Top-down: last render failed' + (m.error ? ' (' + m.error + ')' : '') + ' · ' + ago(m.rendered_at), err: true };
      return { t: 'Top-down: from the world save · ' + ago(m.rendered_at) };
    }
    function status3d() {
      var b = data.bluemap3d;
      if (!b) return data.bluemap ? { t: '3D: ready' } : null;
      switch (b.state) {
        case 'ready': return { t: '3D: up to date' };
        case 'rendering': return { t: '3D: rendering ' + Math.floor(b.progress || 0) + '%' + (b.eta ? ' · ' + b.eta + ' left' : ''), busy: true };
        case 'queued': return { t: '3D: queued' + (b.behind ? ' behind ' + b.behind : '') + (b.tasks ? ' · ' + b.tasks + ' tasks' : ''), busy: true };
        case 'stopped': case 'paused': return { t: '3D: renderer ' + b.state, err: true };
        case 'frozen': return { t: '3D: frozen (not updating)', err: true };
        case 'missing': return { t: '3D: not on BlueMap yet', busy: true };
        default: return { t: '3D: status unavailable', err: true };
      }
    }
    var bannerHidden = false;
    function renderStatus3d() {
      var el = $('mp-3dmsg'); if (!el || !data) return;
      var b = data.bluemap3d, h = '';
      if (b && b.state !== 'ready' && !bannerHidden) {
        var mv = data.world.name;
        if (b.state === 'rendering') {
          var pc = Math.floor(b.progress || 0);
          h = '<b>The 3D view of ' + esc(mv) + ' is still rendering: ' + pc + '% done' + (b.eta ? ', about ' + esc(b.eta) + ' left' : '') + '.</b> Black areas just aren\'t drawn yet; they fill in as each region finishes' + (b.region ? ' (now on region ' + esc(b.region) + ')' : '') + '. <i>Top-down</i> is ready now.<div class="mp-bar"><i style="width:' + pc + '%"></i></div>';
        } else if (b.state === 'queued') {
          h = '<b>Waiting its turn.</b> BlueMap draws one world at a time' + (b.behind ? ' and is working on <b>' + esc(b.behind) + '</b> right now' : '') + '. ' + esc(mv) + ' starts as soon as that finishes. <i>Top-down</i> works meanwhile.';
        } else if (b.state === 'stopped' || b.state === 'paused') {
          h = '<b>BlueMap\'s renderer is ' + b.state + ',</b> so nothing new is being drawn. An admin can restart it in the game or console with <code>/bluemap start</code>.';
        } else if (b.state === 'frozen') {
          h = '<b>This 3D map is frozen</b> and won\'t pick up changes. An admin can run <code>/bluemap unfreeze ' + esc(B.mv) + '</code>.';
        } else if (b.state === 'missing') {
          h = '<b>' + esc(mv) + ' isn\'t on the 3D map yet.</b> It\'s added about a minute after the map is switched on, then BlueMap starts drawing it. This message updates by itself.';
        } else {
          h = '<b>Couldn\'t reach BlueMap</b> to check its progress. The 3D view may still be fine.';
        }
        h += ' <button type="button" class="mpf-btn" id="mp-3dmsg-x" style="min-height:0;padding:.15rem .5rem;margin-left:.3rem" aria-label="Hide this message">Hide</button>';
      }
      el.innerHTML = h;
      el.classList.toggle('on', !!h);
      el.classList.toggle('err', !!b && /stopped|paused|frozen|unknown/.test(b.state));
      var x = $('mp-3dmsg-x'); if (x) x.addEventListener('click', function () { bannerHidden = true; renderStatus3d(); });
      var t = document.querySelector('.mpf-top'); if (t) el.style.top = (t.offsetTop + t.offsetHeight + 8) + 'px';
    }
    function renderStatus() {
      var el = $('mp-status'), btn = $('mp-render'), m = data.map;
      el.className = 'mp-status';
      if (!m) { el.textContent = 'Not mapped yet'; btn.textContent = 'Map this world'; btn.hidden = false; return; }
      btn.textContent = 'Render now';
      var s2 = status2d(), s3 = status3d(), show = view === '3d' && s3 ? s3 : s2;
      el.innerHTML = (show.busy ? '<span class="spinner"></span> ' : '') + esc(show.t);
      if (show.err) el.className = 'mp-status err';
      el.title = s2.t + (s3 ? '\n' + s3.t : '');
      btn.disabled = busy2d(data.map2d || m);
      if (m.bounds && $('mp-extent')) $('mp-extent').textContent = 'x ' + m.bounds.x0 + ' … ' + m.bounds.x1 + ' · z ' + m.bounds.z0 + ' … ' + m.bounds.z1;
      renderStatus3d();
      clearTimeout(pollT);
      if (busy2d(data.map2d || m) || busy3d(data.bluemap3d)) pollT = setTimeout(pollStatus, 10000);
    }
    function pollStatus() {
      getJ(B.api + '/status').then(function (j) {
        if (j.error) { pollT = setTimeout(pollStatus, 30000); return; }
        var was = busy2d(data.map2d || data.map), was3 = data.bluemap3d && data.bluemap3d.state;
        data.map2d = j.map2d; data.bluemap3d = j.bluemap3d;
        if (j.bluemap3d && j.bluemap3d.state !== 'missing') data.bluemap = true;
        if (was && !busy2d(j.map2d)) { load(false); return; }          // fresh tiles
        if (was3 === 'missing' && j.bluemap3d && j.bluemap3d.state !== 'missing') { var vb = $('mp-view'); vb.hidden = false; }
        renderStatus();
      });
    }
    $('mp-render').addEventListener('click', function () {
      var btn = $('mp-render'); btn.disabled = true;
      postJ(B.api + '/render', {}).then(function (j) {
        if (j.error) { toast(j.error, true); btn.disabled = false; return; }
        toast('Rendering. The map refreshes when it\'s done.');
        setTimeout(function () { load(false); }, 1500);
      });
    });
    function renderTiles() {
      var m = data.map;
      if (!m) return;
      if (!tiles) {
        var Layer = L.TileLayer.extend({
          getTileUrl: function (c) {
            var v = data.map && data.map.tiles[c.z + '/' + c.x + '/' + c.y];
            return v ? '/map/tiles/' + B.srv + '/' + B.mv + '/' + c.z + '/' + c.x + '_' + c.y + '.png?v=' + v : EMPTY;
          }
        });
        tiles = new Layer('', { tileSize: 512, minNativeZoom: m.min_zoom, maxNativeZoom: 0, minZoom: -5, maxZoom: 5, noWrap: true, keepBuffer: 2, errorTileUrl: EMPTY });
        tiles.addTo(map); tiles.bringToBack();
        tiles._mpKey = JSON.stringify(m.tiles);
      } else {
        var key = JSON.stringify(m.tiles);
        if (key !== tiles._mpKey) { tiles._mpKey = key; tiles.options.minNativeZoom = m.min_zoom; tiles.redraw(); }
      }
      if (show.grid === 'on' && !gridLayer) gridLayer = new Grid({ tileSize: 256, minZoom: -5, maxZoom: 5 }).addTo(map);
      if (show.grid !== 'on' && gridLayer) { map.removeLayer(gridLayer); gridLayer = null; }
    }
    function renderLayers() {
      var counts = {};
      allItems().forEach(function (f) { var l = layerOf(f); counts[l] = (counts[l] || 0) + 1; });
      counts.people = here().length;
      $('mp-layers').innerHTML = LAYERS.filter(function (L0) { return L0[0] !== 'secret' || counts.secret; }).map(function (L0) {
        var v = show[L0[0]], on = visible(L0[0]);
        var word = v === 'auto' ? (on ? 'Auto · on' : 'Auto') : v === 'on' ? 'On' : 'Off';
        return '<button type="button" class="mp-layer" data-layer="' + L0[0] + '" aria-pressed="' + (on ? 'true' : 'false') + '" title="' +
          (v === 'auto' ? 'Shows by itself once you zoom in close. Click to turn it on everywhere.' : 'Click to change') + '"><span class="sw" style="background:' + L0[2] + '"></span><span class="lb">' + esc(L0[1]) + '</span>' +
          '<span class="ct">' + (counts[L0[0]] || '') + '</span><span class="on">' + word + '</span></button>';
      }).join('');
    }
    $('mp-layers').addEventListener('click', function (e) {
      var b = e.target.closest('.mp-layer'); if (!b) return;
      var k = b.getAttribute('data-layer'), L0 = LAYERS.filter(function (x) { return x[0] === k; })[0];
      var cyc = L0[4] != null ? ['auto', 'on', 'off'] : ['on', 'off'];
      show[k] = cyc[(cyc.indexOf(show[k]) + 1) % cyc.length];
      try { localStorage.setItem(LKEY, JSON.stringify(show)); } catch (err) { /* private mode */ }
      renderLayers(); renderTiles(); drawFeatures(); drawPeople();
    });

    function allItems() {
      var list = data.features.slice();
      data.places.forEach(function (p) { list.push({ id: 'place:' + p.id, saved: true, kind: 'saved', kindLabel: 'Your saved place', name: p.name, x: p.x, y: p.y, z: p.z, detail: 'One of your saved places (also in the Command Center).', status: '' }); });
      return list;
    }
    // Markers: small dots; nearby ones merge into a numbered bubble when zoomed out;
    // labels only where they don't overlap, most important first.
    function drawFeatures() {
      if (!data) return;
      featureGroup.clearLayers(); markers = {};
      var z = map.getZoom(), pts = [];
      allItems().forEach(function (f) {
        var layer = layerOf(f), isSel = selId === f.id;
        if (!visible(layer) && !isSel) return;
        var col = f.saved ? KIND.saved[0] : colorOf(f);
        var pick = function () { select(f.id, false); };
        if (f.points && f.points.length > 1) {
          var ll = f.points.map(function (p) { return P(p[0] + 0.5, p[p.length - 1] + 0.5); });
          var dash = f.kind === 'wall' || f.kind === 'road' ? null : f.kind === 'planned' ? '6 5' : f.secret ? '2 4' : '7 5';
          L.polyline(ll, { color: col, weight: f.kind === 'wall' || f.kind === 'road' ? 2.5 : 2, opacity: isSel ? 1 : 0.7, dashArray: dash, lineCap: 'round', lineJoin: 'round' }).on('click', pick).addTo(featureGroup);
        }
        if (f.box) {
          var b = f.box;
          L.rectangle([P(b.from[0], b.from[2]), P(b.to[0] + 1, b.to[2] + 1)], {
            color: col, weight: isSel ? 2 : 1, opacity: isSel ? 0.9 : 0.55, fillColor: col, fillOpacity: isSel ? 0.12 : 0.05,
            dashArray: f.kind === 'keepclear' || f.kind === 'planned' || f.secret ? '6 4' : null
          }).on('click', pick).addTo(featureGroup);
        }
        if (f.x == null || f.z == null) return;
        if ((f.kind === 'wall' || f.kind === 'rail' || f.kind === 'passage' || f.kind === 'road') && f.points && f.points.length > 1 && !isSel) return; // the line is the feature
        pts.push({ f: f, col: col, isSel: isSel, k: KIND[f.saved ? 'saved' : f.kind] || KIND.place, px: map.project(P(f.x + 0.5, f.z + 0.5), z) });
      });
      // cluster: below 2 px per block, markers within ~30 px share one bubble
      var singles = [], clusters = {};
      if (z < 1) {
        var CELL = 30;
        pts.forEach(function (p) {
          if (p.isSel) { singles.push(p); return; }
          var key = Math.floor(p.px.x / CELL) + ':' + Math.floor(p.px.y / CELL);
          (clusters[key] = clusters[key] || []).push(p);
        });
        Object.keys(clusters).forEach(function (key) { if (clusters[key].length === 1) { singles.push(clusters[key][0]); delete clusters[key]; } });
      } else singles = pts;
      var boxes = [];
      function hits(r) { for (var i = 0; i < boxes.length; i++) { var o = boxes[i]; if (r.x < o.x + o.w && o.x < r.x + r.w && r.y < o.y + o.h && o.y < r.y + r.h) return true; } return false; }
      Object.keys(clusters).forEach(function (key) {
        var g = clusters[key], sx = 0, sy = 0;
        g.forEach(function (p) { sx += p.px.x; sy += p.px.y; });
        var c = L.point(sx / g.length, sy / g.length);
        boxes.push({ x: c.x - 14, y: c.y - 14, w: 28, h: 28 });
        var m = L.marker(map.unproject(c, z), {
          icon: L.divIcon({ className: 'mk-cl', iconSize: [44, 44], iconAnchor: [22, 22], html: '<span>' + g.length + '</span>' }),
          title: g.length + ' places here: ' + g.slice(0, 6).map(function (p) { return p.f.name; }).join(', ') + (g.length > 6 ? '…' : '') + '. Click to zoom in.', keyboard: true
        });
        m.on('click', function () { map.fitBounds(L.latLngBounds(g.map(function (p) { return P(p.f.x + 0.5, p.f.z + 0.5); })).pad(0.4), { maxZoom: Math.max(z + 2, 1) }); });
        m.addTo(featureGroup);
      });
      singles.forEach(function (p) { boxes.push({ x: p.px.x - 6, y: p.px.y - 6, w: 12, h: 12 }); });
      singles.sort(function (a, b) { return (b.isSel - a.isSel) || (a.k[4] - b.k[4]) || a.f.name.localeCompare(b.f.name); });
      singles.forEach(function (p) {
        var f = p.f, k = p.k, s = k[2];
        var pick = function () { select(f.id, false); };
        var icon = L.divIcon({ className: 'mk' + (p.isSel ? ' sel' : ''), iconSize: [32, 32], iconAnchor: [16, 16],
          html: '<span class="dot" style="width:' + s + 'px;height:' + s + 'px;background:' + p.col + ';border-radius:' + k[3] + (f.kind === 'control' ? ';transform:rotate(45deg)' : '') + '"></span>' });
        var m = L.marker(P(f.x + 0.5, f.z + 0.5), { icon: icon, title: f.name + ' (' + (f.kindLabel || f.kind) + ')', alt: f.name, keyboard: true, riseOnHover: true, zIndexOffset: p.isSel ? 1000 : 0 });
        m.on('click', pick);
        m.on('keypress', function (e) { if (e.originalEvent.key === 'Enter' || e.originalEvent.key === ' ') pick(); });
        // label: by priority and zoom, only where it fits
        var minZ = k[4] <= 2 ? -2 : k[4] === 3 ? -1 : 1;
        if (visible('labels') && (p.isSel || z >= minZ)) {
          var w = Math.min(220, 7 * f.name.length + 16), r = { x: p.px.x - w / 2, y: p.px.y + 8, w: w, h: 20 };
          if (p.isSel || !hits(r)) { boxes.push(r); m.bindTooltip(esc(f.name), { permanent: true, direction: 'bottom', offset: [0, 6], className: 'mp-label' + (p.isSel ? ' sel' : '') }); }
        }
        m.addTo(featureGroup); markers[f.id] = m;
      });
    }
    function find(id) { var all = allItems(); for (var i = 0; i < all.length; i++) if (all[i].id === id) return all[i]; return null; }
    function select(id, pan) {
      selId = id; drawFeatures(); renderSel(); openCard('sel');
      var f = find(id);
      if (pan && f && f.x != null && !fly(f.x, f.y, f.z, f.kind === 'control' ? 22 : f.kind === 'tower' || f.saved ? 70 : 140)) map.setView(P(f.x + 0.5, f.z + 0.5), Math.max(map.getZoom(), f.kind === 'control' ? 4 : f.kind === 'tower' || f.saved ? 2 : 1));
    }
    function chip(text, col) { return '<span class="mp-chip" style="color:' + col + '">' + esc(text) + '</span>'; }
    function renderSel() {
      var el = $('mp-sel'), f = selId ? find(selId) : null;
      if (!f) { el.innerHTML = '<p class="muted" style="margin:0">Click a tower, gate, building or place on the map.</p>'; return; }
      var col = f.saved ? KIND.saved[0] : colorOf(f);
      var stc = /plan|building now/i.test(f.status) ? '#ffd166' : /protect/i.test(f.status) ? '#ff6b6b' : '#46d17f';
      var where = f.x != null ? f.x + ', ' + (f.y == null ? '?' : f.y) + ', ' + f.z : '—';
      var h = '<div class="mp-chips">' + chip(f.kindLabel || f.kind, col) + (f.status ? chip(f.status, stc) : '') + (f.secret ? chip('Secret', SECRET) : '') + '</div>' +
        '<h4>' + esc(f.name) + '</h4>' + (f.detail ? '<p class="d">' + esc(f.detail) + '</p>' : '') +
        '<div class="mp-facts"><div class="mp-fact"><div class="k">Where</div><div class="v">' + esc(where) + '</div></div>' +
        '<div class="mp-fact"><div class="k">Updated</div><div class="v t">' + (f.updated_at ? esc(ago(f.updated_at)) : '—') + '</div></div></div><div class="mp-acts">';
      if (f.kind === 'control') h = h.replace('<div class="mp-acts">', controlFacts(f) + '<div class="mp-acts">');
      if (f.y != null) h += '<button type="button" class="btn-primary" data-act="tp">Teleport here</button>';
      if (f.x != null && f.y != null && !f.saved) h += '<button type="button" class="btn-ghost" data-act="save">Save as place</button>';
      if (f.drill) h += '<a class="btn-area" href="/map/' + B.srv + '/' + encodeURIComponent(B.mv) + '/area/' + encodeURIComponent(f.id) + '">Open floor plans and power</a>';
      h += '</div>';
      if (f.y == null && f.x != null) h += '<p class="mp-note">No height stored for this one, so there\'s no teleport.</p>';
      el.innerHTML = h;
    }
    $('mp-sel').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-act]'); if (!b) return;
      var f = find(selId); if (!f) return;
      b.disabled = true;
      var done = function (j) { b.disabled = false; if (j.err) toast(j.err, true); else toast(j.msg || 'Done.'); };
      if (b.getAttribute('data-act') === 'tp') {
        postForm('/worlds/' + encodeURIComponent(B.worldId) + '/run', { cmd: 'tp_loc', world: B.mv, x: f.x, y: f.y, z: f.z, label: f.name.slice(0, 40) }).then(done);
      } else {
        postForm('/worlds/' + encodeURIComponent(B.worldId) + '/saveloc', { name: f.name.slice(0, 40), x: f.x, y: f.y, z: f.z }).then(function (j) { done(j); if (!j.err) load(false); });
      }
    });
    function statePill(f) {
      var st = f.state || {};
      if (st.on == null && f.control && f.control.type === 'auto') return '<span class="mp-pill" title="Works by itself">AUTO</span>';
      if (st.on == null) return '<span class="mp-pill" title="Its chunk is not loaded and it is not in the last save">?</span>';
      var word = st.label ? st.label : (st.on ? 'ON' : 'OFF');
      return '<span class="mp-pill' + (st.on ? ' on' : '') + '" title="' + (st.source === 'live' ? 'Live from the server' : 'From the last save') + '">' + esc(word) + (st.source === 'save' ? ' · saved' : '') + '</span>';
    }
    function controlFacts(f) {
      var c = f.control || {}, h = '<dl class="mp-ctl">';
      if (c.reach) h += '<dt>Reach</dt><dd>' + esc(c.reach) + '</dd>';
      if (c.on) h += '<dt>ON</dt><dd>' + esc(c.on) + '</dd>';
      if (c.off) h += '<dt>OFF</dt><dd>' + esc(c.off) + '</dd>';
      if (c.drives) h += '<dt>Drives</dt><dd>' + esc(c.drives) + '</dd>';
      h += '<dt>Now</dt><dd>' + statePill(f) + (c.verified === false ? ' <span class="mp-chip" style="color:#ffd166">Unverified</span>' : '') + '</dd></dl>';
      return h;
    }
    function renderControls() {
      var el = $('mp-controls'); if (!el) return;
      var cs = data.features.filter(function (f) { return f.kind === 'control'; });
      if (!cs.length) { el.innerHTML = '<p class="muted" style="margin:0">No controls mapped in this world yet.</p>'; return; }
      var groups = {}, order = [];
      cs.forEach(function (f) { var g = (f.control && f.control.group) || 'Other'; if (!groups[g]) { groups[g] = []; order.push(g); } groups[g].push(f); });
      var rank = function (g) { return /gate|postern|harbour/i.test(g) ? 0 : /tower/i.test(g) ? 1 : 2; };
      order.sort(function (a, b) { return rank(a) - rank(b) || a.localeCompare(b); });
      order.forEach(function (g) { groups[g].sort(function (a, b) { return ((b.control || {}).verified !== false) - ((a.control || {}).verified !== false) || ((a.control || {}).type === 'lever' ? 0 : 1) - ((b.control || {}).type === 'lever' ? 0 : 1) || a.name.localeCompare(b.name); }); });
      el.innerHTML = order.map(function (g) {
        return '<details class="mp-cg"><summary><span>' + esc(g) + '</span><span class="mp-hint">' + groups[g].length + '</span></summary>' + groups[g].map(function (f) {
          var c = f.control || {};
          return '<div class="mp-ci"><div class="mp-ci-h"><b>' + esc(f.name) + '</b>' + statePill(f) + '</div>' +
            '<div class="mp-hint">' + f.x + ' ' + f.y + ' ' + f.z + (c.verified === false ? ' · unverified' : '') + '</div>' +
            (c.reach ? '<div class="mp-ci-t"><b>Reach</b> ' + esc(c.reach) + '</div>' : '') +
            (c.on ? '<div class="mp-ci-t"><b>ON</b> ' + esc(c.on) + '</div>' : '') +
            (c.off ? '<div class="mp-ci-t"><b>OFF</b> ' + esc(c.off) + '</div>' : '') +
            (c.drives ? '<div class="mp-ci-t"><b>Drives</b> ' + esc(c.drives) + '</div>' : '') +
            '<button type="button" class="mp-show" data-f="' + esc(f.id) + '">Show on map</button></div>';
        }).join('') + '</details>';
      }).join('');
    }
    $('mp-controls').addEventListener('click', function (e) {
      var b = e.target.closest('.mp-show'); if (!b) return;
      var id = b.getAttribute('data-f');
      select(id, true);
    });
    function renderUpdates() {
      var el = $('mp-updates');
      if (!data.updates.length) { el.innerHTML = '<p class="muted" style="margin:0">Nothing yet. When Claude builds something, it adds it here.</p>'; return; }
      el.innerHTML = data.updates.map(function (u) {
        return '<button type="button" class="mp-upd" data-f="' + esc(u.feature || '') + '"><span class="t"><b>' + esc(u.title) + '</b><span>' + esc(ago(u.at)) + '</span></span><span class="w">' + esc(u.what) + '</span></button>';
      }).join('');
    }
    $('mp-updates').addEventListener('click', function (e) {
      var b = e.target.closest('.mp-upd'); if (!b) return;
      var id = b.getAttribute('data-f');
      if (id && find(id)) select(id, true);
      else toast('That one has been removed from the map.');
    });
    // ── search: features, controls, areas and saved places by name and kind; "x z" or "x y z" jumps ──
    var GROUPS = [['control', 'Controls'], ['gate', 'Gates'], ['area', 'Areas and buildings'], ['building', 'Areas and buildings'], ['tower', 'Towers'], ['passage', 'Passages'], ['road', 'Roads'], ['rail', 'Rail lines'], ['saved', 'Your places'], ['place', 'Places'], ['wall', 'Walls'], ['planned', 'Planned'], ['keepclear', 'Keep clear']];
    function groupOf(f) { for (var i = 0; i < GROUPS.length; i++) if (GROUPS[i][0] === f.kind) return GROUPS[i][1]; return 'Other'; }
    function words(s) { return String(s || '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean); }
    function near(a, b) {   // one typo allowed in words of 4+ letters
      if (a === b) return true;
      if (a.length < 4 || Math.abs(a.length - b.length) > 1) return false;
      var i = 0, j = 0, e = 0;
      while (i < a.length && j < b.length) { if (a[i] === b[j]) { i++; j++; continue; } if (++e > 1) return false; if (a.length > b.length) i++; else if (b.length > a.length) j++; else { i++; j++; } }
      return e + (a.length - i) + (b.length - j) <= 1;
    }
    function scoreOf(f, q, qw) {
      var c = f.control || {}, nameW = words(f.name), extraW = words([f.kindLabel, f.kind, c.group, c.type, f.status, f.drill ? 'floor plans area' : '', f.saved ? 'saved place' : ''].join(' '));
      var total = 0;
      for (var i = 0; i < qw.length; i++) {
        var t = qw[i], best = 0;
        nameW.forEach(function (w) { if (w.indexOf(t) === 0) best = Math.max(best, 3); else if (w.indexOf(t) >= 0) best = Math.max(best, 2); else if (near(t, w)) best = Math.max(best, 1.5); });
        if (!best) extraW.forEach(function (w) { if (w.indexOf(t) === 0 || near(t, w)) best = Math.max(best, 1); });
        if (!best) return 0;
        total += best;
      }
      if (f.name.toLowerCase().indexOf(q) === 0) total += 3;
      return total;
    }
    var sIn = $('mp-search'), sOut = $('mp-results'), sActive = -1, sList = [];
    function closeSearch() { sOut.hidden = true; sActive = -1; sIn.setAttribute('aria-expanded', 'false'); }
    function runSearch() {
      var q = sIn.value.trim().toLowerCase();
      if (!q || !data) { closeSearch(); return; }
      sList = [];
      var m = q.match(/^(-?\d+)[\s,]+(?:(-?\d+)[\s,]+)?(-?\d+)$/);
      if (m) sList.push({ coords: true, x: +m[1], y: m[2] != null ? +m[2] : null, z: +m[3], name: 'Go to ' + m[1] + (m[2] != null ? ' ' + m[2] : '') + ' ' + m[3], group: 'Coordinates' });
      var qw = words(q);
      allItems().map(function (f) { return { f: f, s: f.x != null ? scoreOf(f, q, qw) : 0 }; }).filter(function (r) { return r.s > 0; })
        .sort(function (a, b) { return b.s - a.s || a.f.name.localeCompare(b.f.name); }).slice(0, 40)
        .forEach(function (r) { sList.push({ f: r.f, name: r.f.name, group: groupOf(r.f) }); });
      if (!sList.length) { sOut.innerHTML = '<div class="mp-r-none">Nothing matches "' + esc(sIn.value.trim()) + '".</div>'; sOut.hidden = false; return; }
      var order = []; sList.forEach(function (r) { if (order.indexOf(r.group) < 0) order.push(r.group); });
      var flat = [];
      sOut.innerHTML = order.map(function (g) {
        return '<div class="mp-r-g">' + esc(g) + '</div>' + sList.filter(function (r) { return r.group === g; }).map(function (r) {
          flat.push(r); var i = flat.length - 1, f = r.f, c = f && f.control;
          var sub = r.coords ? '' : (c && c.group ? esc(c.group) + ' · ' : '') + f.x + ' ' + (f.y == null ? '' : f.y + ' ') + f.z;
          return '<button type="button" class="mp-r" role="option" data-i="' + i + '" id="mp-r-' + i + '"><span class="mp-r-n">' + esc(r.name) + '</span>' + (sub ? '<span class="mp-r-s">' + sub + '</span>' : '') + '</button>';
        }).join('');
      }).join('');
      sList = flat; sActive = 0; markActive(); sOut.hidden = false; sIn.setAttribute('aria-expanded', 'true');
    }
    function markActive() { [].forEach.call(sOut.querySelectorAll('.mp-r'), function (b) { var on = +b.getAttribute('data-i') === sActive; b.classList.toggle('on', on); if (on) { b.scrollIntoView({ block: 'nearest' }); sIn.setAttribute('aria-activedescendant', b.id); } }); }
    function choose(i) {
      var r = sList[i]; if (!r) return;
      closeSearch(); sIn.blur();
      if (r.coords) {
        if (!fly(r.x, r.y, r.z, 60)) map.setView(P(r.x + 0.5, r.z + 0.5), Math.max(map.getZoom(), 2));
        $('mp-coords').textContent = 'x ' + r.x + '  ·  z ' + r.z;
        return;
      }
      select(r.f.id, true);
    }
    sIn.addEventListener('input', runSearch);
    sIn.addEventListener('focus', function () { if (sIn.value.trim()) runSearch(); });
    sIn.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown') { e.preventDefault(); if (sActive < sList.length - 1) { sActive++; markActive(); } }
      else if (e.key === 'ArrowUp') { e.preventDefault(); if (sActive > 0) { sActive--; markActive(); } }
      else if (e.key === 'Enter') { e.preventDefault(); choose(sActive < 0 ? 0 : sActive); }
      else if (e.key === 'Escape') { closeSearch(); sIn.blur(); }
    });
    sOut.addEventListener('mousedown', function (e) { var b = e.target.closest('.mp-r'); if (b) { e.preventDefault(); choose(+b.getAttribute('data-i')); } });
    document.addEventListener('click', function (e) { if (!e.target.closest('.mp-search')) closeSearch(); });
    document.addEventListener('keydown', function (e) {
      var t = e.target || {}, n = (t.tagName || '').toUpperCase();
      if (e.key === '/' && n !== 'INPUT' && n !== 'TEXTAREA' && n !== 'SELECT' && !t.isContentEditable) { e.preventDefault(); e.stopPropagation(); sIn.focus(); sIn.select(); }
    }, true);
    // ── people: who's here (live), who was last seen here, and everyone else ──
    var folk = [], peeps = L.layerGroup().addTo(map), want = new URLSearchParams(location.search).get('p');
    function person(n) { for (var i = 0; n && i < folk.length; i++) if (folk[i].name.toLowerCase() === n.toLowerCase() && isHere(folk[i])) return folk[i]; return null; }
    function isHere(p) { return p.srv === B.srv && p.world === B.mv; }
    function here() { return folk.filter(isHere); }
    // Markers move rather than get redrawn, so a refresh can't take away the one you're pointing at.
    var pins = {};
    function drawPeople() {
      var keep = {};
      if (show.people === 'on') here().slice().reverse().forEach(function (p) {
        if (p.x == null) return;
        var on = p.online, join = on && p.name !== meName, sig = [on, join, p.name === want, on ? '' : since(p.seen)].join('|'), at = P(p.x + 0.5, p.z + 0.5), pin = pins[p.name];
        keep[p.name] = 1;
        if (pin && pin.sig === sig) { pin.m.setLatLng(at); return; }
        if (pin) peeps.removeLayer(pin.m);
        var m = L.marker(at, {
          icon: L.divIcon({ className: 'mk-p' + (on ? ' on' : '') + (p.name === want ? ' want' : ''), iconSize: [40, 40], iconAnchor: [20, 20], html: '<span style="--c:' + colorFor(p.name) + '"></span>' + (join ? '<button type="button" class="mk-join">Join</button>' : '') }),
          title: join ? '' : p.name + (on ? ', here now' : ', last seen ' + since(p.seen)), alt: p.name, keyboard: true, riseOnHover: true, zIndexOffset: on ? 3000 : 2000
        });
        m.on('click', function () { goTo(p.name); });
        if (on || p.name === want) m.bindTooltip(esc(p.name) + (on ? '' : ' <i>' + since(p.seen) + '</i>'), { permanent: true, direction: 'top', offset: [0, -11], className: 'mp-label mp-who' });
        m.addTo(peeps); pins[p.name] = { m: m, sig: sig };
        var el = m.getElement(), b = el.querySelector('.mk-join'); el.setAttribute('aria-label', p.name + (on ? ', here now' : ', last seen ' + since(p.seen)));
        if (b) joinBtn(b, p.name);
      });
      Object.keys(pins).forEach(function (n) { if (!keep[n]) { peeps.removeLayer(pins[n].m); delete pins[n]; } });
    }
    function join(b, name) { var p = person(name); if (p) hopTo(b, '/worlds/goto-player', { target: p.name }, p.srv || B.srv, p.worldName, who(folk, meName)); }
    function joinBtn(b, name) {
      ['pointerdown', 'mousedown', 'touchstart', 'dblclick', 'keydown'].forEach(function (t) { b.addEventListener(t, function (e) { e.stopPropagation(); }); });   // not a drag, zoom or marker click
      b.addEventListener('click', function (e) { e.stopPropagation(); e.preventDefault(); join(b, name); });
    }
    /** The same button on BlueMap's own player markers, in 3D. */
    function join3d(d) {
      [].forEach.call(d.querySelectorAll('.bm-marker-player'), function (el) {
        var n = el.querySelector('.bm-player-name'), name = n && n.textContent.trim(); if (!name || name === meName || el.querySelector('.mk-join') || !person(name)) return;
        var b = d.createElement('button'); b.type = 'button'; b.className = 'mk-join'; b.textContent = 'Join'; el.appendChild(b); joinBtn(b, name);
      });
    }
    function goTo(name) {
      var p = person(name); if (!p) return;
      want = p.name; drawPeople(); renderPeople();
      if (p.x == null) return;
      if (!fly(p.x, p.y, p.z, 90)) map.setView(P(p.x + 0.5, p.z + 0.5), Math.max(map.getZoom(), 1));
    }
    function renderPeople() {
      var el = $('mp-people'), h = '';
      function group(t, list, row) { if (list.length) h += '<div class="mp-pg">' + t + '</div>' + list.map(row).join(''); }
      function local(p) {
        var sel = p.name === want;
        return '<div class="mp-pr' + (sel ? ' sel' : '') + '"><button type="button" data-p="' + esc(p.name) + '" aria-pressed="' + sel + '">' + avatar(p) + '<span class="t"><b>' + esc(p.name) + '</b><span>' + (p.x == null ? 'Position not known yet' : p.x + ', ' + p.y + ', ' + p.z) + '</span></span><span class="w">' + (p.online ? '' : since(p.seen)) + '</span></button>' +
          (sel && p.name !== meName ? '<button type="button" class="btn-ghost mp-ptp" data-tp="' + esc(p.name) + '">' + (p.online ? 'Join' : 'Go to this spot') + '</button>' : '') + '</div>';
      }
      function away(p) { return '<a class="mp-pa" href="' + mapUrl(p.srv, p.world, p.name) + '">' + avatar(p) + '<span class="t"><b>' + esc(p.name) + '</b><span>' + esc(p.worldName) + '</span></span></a>'; }
      group('Here now', here().filter(function (p) { return p.online; }), local);
      if (!h) h = '<p class="muted" style="margin:0 0 .3rem">Nobody is in this world right now.</p>';
      group('In other worlds', folk.filter(function (p) { return p.online && !isHere(p) && p.world; }), away);
      group('Last seen here', here().filter(function (p) { return !p.online; }), local);
      if (el.innerHTML !== h) { var f = document.activeElement, k = f && el.contains(f) ? f.getAttribute('data-p') : null; el.innerHTML = h; if (k) [].forEach.call(el.querySelectorAll('[data-p]'), function (b) { if (b.getAttribute('data-p') === k) b.focus(); }); }
    }
    $('mp-people').addEventListener('click', function (e) {
      var t = e.target.closest('[data-tp]'), b = e.target.closest('[data-p]');
      if (t) join(t, t.getAttribute('data-tp'));
      else if (b) goTo(b.getAttribute('data-p'));
    });
    var meName = null;
    var folkAt = Date.now();
    function loadPeople() {
      return getJ('/map/api/people').then(function (j) { if (j.error) return; meName = j.me; folkAt = Date.now(); folk = j.people; meet(folk); drawPeople(); renderPeople(); if (data) renderLayers(); }).catch(function () { if (lapse(folk, folkAt)) { drawPeople(); renderPeople(); if (data) renderLayers(); } });
    }
    $('mp-back').addEventListener('click', function () { try { sessionStorage.setItem('mc-back', B.srv + '/' + B.mv); } catch (e) { /* private mode */ } });
    loadPeople().then(function () { load(true); });
    setInterval(function () { if (!document.hidden) loadPeople(); }, 5000);
    setInterval(function () { if (!document.hidden) load(false); }, 60000);
  }

  // ═══════════════════════════════════════════════════════════════ area view
  function areaView() {
    var CAT = { w: 'power', r: 'power', t: 'power', B: 'power', O: 'power', L: 'lights', d: 'lights', Z: 'lights', V: 'controls', U: 'controls', D: 'doors', K: 'doors', P: 'traps', S: 'traps', X: 'traps', R: 'rails' };
    var LAYERS = [['power', 'Power lines', '#ff3b2f'], ['lights', 'Lights and sensors', '#ffe28a'], ['controls', 'Levers and buttons', '#46d17f'], ['doors', 'Doors and pistons', '#cfd6df'],
      ['traps', 'Traps and triggers', '#ff5c93'], ['rails', 'Rails', '#e7c35a'], ['rooms', 'Room names', '#e6e9ee'], ['grid', 'Block grid', '#8b95a3']];
    var NAMES = { w: 'wire', r: 'repeater', t: 'torch', L: 'lamp', D: 'door', K: 'piston' };
    // conduct power onward from these when tracing; everything else is an end point
    var CONDUCT = { w: 1, r: 1, t: 1, O: 1, V: 1 };
    var show = { power: true, lights: true, controls: true, doors: true, traps: true, rails: true, rooms: true, grid: false };
    var data = null, floorY = null, selKey = null, net = null, overlay = null, gridLayer = null, busy = false;
    var renderer = L.canvas({ padding: 0.3 });
    var compGroup = L.layerGroup(), leverGroup = L.layerGroup(), roomGroup = L.layerGroup();
    var map = baseMap({ minZoom: -1, maxZoom: 6, zoomSnap: 0.5 }, function () { if (data) fitBox(false); });
    compGroup.addTo(map); roomGroup.addTo(map); leverGroup.addTo(map);
    coordsReadout(map, $('mp-coords'), function (x, z) { return 'x ' + x + '  ·  y ' + (floorY == null ? '?' : floorY) + '  ·  z ' + z; });

    function key(r) { return r[0] + ',' + r[1] + ',' + r[2]; }
    function floors() { return data ? data.floors.map(function (f) { return f.y; }) : []; }
    function bucket(y) { var fs = floors(), b = fs[0]; for (var i = 0; i < fs.length; i++) if (fs[i] <= y) b = fs[i]; return b; }
    function onFloor(r) { return bucket(r[1]) === floorY; }
    function leverName(r) { return (data.area.levers && data.area.levers[key(r)]) || 'Lever'; }

    function load(fresh) {
      return getJ(B.api + (fresh ? '?fresh=1' : '')).then(function (j) {
        if (j.error) { $('mp-status').textContent = j.error; $('mp-status').className = 'mp-status err'; return; }
        var first = !data;
        data = j;
        if (!data.floors.length) {
          $('mp-status').innerHTML = '<span class="spinner"></span> Cutting floor plans…';
          $('mp-lever').innerHTML = '<p class="muted" style="margin:0">The floor plans for this area are being made from the save. This takes a minute the first time.</p>';
          setTimeout(function () { load(false); }, 6000);
          return;
        }
        if (first || floors().indexOf(floorY) < 0) {
          var want = Number((location.hash.match(/y=(-?\d+)/) || [])[1]);
          floorY = floors().indexOf(want) >= 0 ? want : pickStartFloor();
        }
        if (first) fitBox(true);
        if (selKey && !data.comps.some(function (r) { return key(r) === selKey; })) selKey = null;
        status(); tabs(); layoutCols(); draw();
      });
    }
    function fitBox(instant) {
      var b = data.box;
      map.fitBounds([P(b.from[0], b.from[2]), P(b.to[0] + 1, b.to[2] + 1)], { animate: !instant, paddingTopLeft: [12, PHONE ? 170 : 130], paddingBottomRight: [sidePad(map), 12] });
    }
    function pickStartFloor() {
      // the floor with the most levers, else the busiest one
      var fs = floors(), best = fs[0], bestN = -1;
      fs.forEach(function (y) { var n = 0; data.comps.forEach(function (r) { if (bucket(r[1]) === y) n += r[3] === 'V' ? 50 : 1; }); if (n > bestN) { bestN = n; best = y; } });
      return best;
    }
    function status() {
      var el = $('mp-status');
      el.className = 'mp-status';
      el.textContent = data.live ? 'Live from the server · ' + data.comps.length + ' parts' : 'From the last save · ' + ago(data.generated_at);
      $('mp-live').textContent = (data.live ? 'Live power' : 'Last save') + ' · plans ' + ago(data.generated_at);

    }
    function tabs() {
      $('mp-floors').innerHTML = data.floors.map(function (f) {
        var s = f.y === floorY;
        return '<button type="button" class="mp-floor" role="tab" data-y="' + f.y + '" aria-selected="' + (s ? 'true' : 'false') + '"><span class="y">y ' + f.y + '</span><span>' + esc(f.name) + '</span></button>';
      }).join('');
    }
    $('mp-floors').addEventListener('click', function (e) {
      var b = e.target.closest('.mp-floor'); if (!b) return;
      floorY = Number(b.getAttribute('data-y'));
      history.replaceState(null, '', '#y=' + floorY);
      tabs(); draw();
    });
    function trace() {
      net = null;
      if (!selKey) return;
      var idx = {};
      data.comps.forEach(function (r, i) { idx[key(r)] = i; });
      var start = data.comps[idx[selKey]];
      if (!start) return;
      var seen = {}; seen[selKey] = 1; var q = [start];
      while (q.length) {
        var cur = q.shift();
        if (!CONDUCT[cur[3]]) continue;
        for (var dx = -2; dx <= 2; dx++) for (var dy = -2; dy <= 2; dy++) for (var dz = -2; dz <= 2; dz++) {
          var d = Math.abs(dx) + Math.abs(dy) + Math.abs(dz);
          if (d === 0 || d > 2) continue;
          var k = (cur[0] + dx) + ',' + (cur[1] + dy) + ',' + (cur[2] + dz);
          if (seen[k] || idx[k] === undefined) continue;
          var nb = data.comps[idx[k]];
          if (nb[3] === 'R' || nb[3] === 'V') continue;   // rails and other levers aren't part of this circuit
          seen[k] = 1; q.push(nb);
        }
      }
      net = seen;
    }
    function style(r, inNet) {
      var c = r[3], v = r[4], fill = '#888', s = 0.62, stroke = false, sc = '#000';
      if (c === 'w') { fill = v > 0 ? 'rgb(255,' + Math.round(40 + v * 9) + ',40)' : '#6e1a14'; s = 0.5; }
      else if (c === 'r') { fill = v ? '#ff8a3d' : '#7a4a2a'; s = 0.7; }
      else if (c === 't') { fill = v ? '#ff3b2f' : '#5b1612'; s = 0.42; }
      else if (c === 'B') { fill = '#d0241a'; s = 0.9; }
      else if (c === 'O') { fill = v ? '#ff8a3d' : '#8a8f99'; s = 0.7; }
      else if (c === 'L') { fill = v ? '#ffe28a' : '#4a3a20'; s = 0.86; stroke = true; sc = v ? '#fff4c4' : '#000'; }
      else if (c === 'd') { fill = v ? '#e9d79a' : '#8a7a58'; s = 0.86; }
      else if (c === 'Z') { fill = v ? '#ffb070' : '#d9894a'; s = 0.4; }
      else if (c === 'D') { fill = v ? '#ffffff' : '#a9b2bd'; s = 0.86; stroke = true; }
      else if (c === 'K') { fill = v ? '#9be37d' : '#6f8f55'; s = 0.86; stroke = true; }
      else if (c === 'P' || c === 'X') { fill = v ? '#ff9cc0' : '#ff5c93'; s = 0.7; stroke = true; }
      else if (c === 'S') { fill = v ? '#7fe8f5' : '#2fb5c9'; s = 0.7; stroke = true; }
      else if (c === 'R') { fill = v ? '#ffd76a' : '#9a8a70'; s = 0.36; }
      else if (c === 'U') { fill = v ? '#e6e6e6' : '#9a9a9a'; s = 0.4; }
      var op = selKey && !inNet && c !== 'R' ? 0.28 : 1;
      if (selKey && inNet) { stroke = true; sc = '#ffffff'; }
      return { fill: fill, s: s, stroke: stroke, sc: sc, op: op };
    }
    function draw() {
      if (!data) return;
      var f = data.floors.filter(function (x) { return x.y === floorY; })[0];
      var b = data.box, bounds = [P(b.from[0], b.from[2]), P(b.to[0] + 1, b.to[2] + 1)];
      if (!overlay) overlay = L.imageOverlay(f.img, bounds, { className: 'mp-planimg', alt: 'Floor plan at y ' + f.y }).addTo(map);
      else if (overlay._url !== f.img) overlay.setUrl(f.img);
      overlay.bringToBack();
      if (show.grid && !gridLayer) gridLayer = new Grid({ tileSize: 256, minZoom: -1, maxZoom: 6 }).addTo(map);
      if (!show.grid && gridLayer) { map.removeLayer(gridLayer); gridLayer = null; }
      trace();
      compGroup.clearLayers(); leverGroup.clearLayers(); roomGroup.clearLayers();
      data.comps.forEach(function (r) {
        if (!onFloor(r)) return;
        var cat = CAT[r[3]] || 'power';
        if (!show[cat]) return;
        var inNet = !!(net && net[key(r)]);
        if (r[3] === 'V') {
          var k = key(r), isSel = selKey === k;
          var m = L.marker(P(r[0] + 0.5, r[2] + 0.5), {
            icon: L.divIcon({ className: 'lv' + (r[4] ? ' on' : '') + (isSel ? ' sel' : ''), iconSize: [44, 44], iconAnchor: [22, 22], html: '<span class="dot"></span>' }),
            title: leverName(r) + ', ' + (r[4] ? 'on' : 'off'), alt: leverName(r), keyboard: true, zIndexOffset: isSel ? 1000 : 500
          });
          m.on('click', function () { pick(k); });
          m.on('keypress', function (e) { if (e.originalEvent.key === 'Enter' || e.originalEvent.key === ' ') pick(k); });
          m.addTo(leverGroup);
          return;
        }
        var st = style(r, inNet), pad = (1 - st.s) / 2;
        L.rectangle([P(r[0] + pad, r[2] + pad), P(r[0] + 1 - pad, r[2] + 1 - pad)], {
          renderer: renderer, interactive: false, stroke: st.stroke, color: st.sc, weight: 1, fillColor: st.fill, fillOpacity: st.op, opacity: st.op
        }).addTo(compGroup);
      });
      if (show.rooms) (data.area.rooms || []).forEach(function (rm) {
        if (rm.y != null && bucket(rm.y) !== floorY) return;
        L.marker(P(rm.x + 0.5, rm.z + 0.5), { icon: L.divIcon({ className: 'mp-roomicon', html: '<span class="mp-room">' + esc(rm.name) + '</span>' }), interactive: false, keyboard: false }).addTo(roomGroup);
      });
      layers(); switchboard(); leverPanel();
    }
    function layers() {
      var counts = {};
      data.comps.forEach(function (r) { if (onFloor(r)) { var c = CAT[r[3]] || 'power'; counts[c] = (counts[c] || 0) + 1; } });
      counts.rooms = (data.area.rooms || []).filter(function (rm) { return rm.y == null || bucket(rm.y) === floorY; }).length;
      $('mp-layers').innerHTML = LAYERS.map(function (L0) { return layerBtn(L0, show[L0[0]], counts[L0[0]]); }).join('');
    }
    $('mp-layers').addEventListener('click', function (e) {
      var b = e.target.closest('.mp-layer'); if (!b) return;
      var k = b.getAttribute('data-layer'); show[k] = !show[k]; draw();
    });
    function levers(all) { return data.comps.filter(function (r) { return r[3] === 'V' && (all || onFloor(r)); }); }
    function switchboard() {
      var ls = levers(false), total = levers(true).length;
      var h = ls.map(function (r) {
        var k = key(r);
        return '<button type="button" class="mp-srow' + (selKey === k ? ' sel' : '') + '" data-k="' + k + '"><span class="sq' + (r[4] ? ' on' : '') + '"></span><span class="nm">' + esc(leverName(r)) +
          '</span><span class="xyz">' + r[0] + ', ' + r[1] + ', ' + r[2] + '</span><span class="mp-pill' + (r[4] ? ' on' : '') + '">' + (r[4] ? 'ON' : 'OFF') + '</span></button>';
      }).join('');
      if (!ls.length) h = '<p class="muted" style="margin:0">No levers on this floor' + (total ? ' (' + total + ' on other floors).' : '.') + '</p>';
      $('mp-switch').innerHTML = h;
    }
    $('mp-switch').addEventListener('click', function (e) {
      var b = e.target.closest('.mp-srow'); if (!b) return;
      var k = b.getAttribute('data-k'); pick(k);
      var p = k.split(',').map(Number); map.panTo(P(p[0] + 0.5, p[2] + 0.5));
    });
    function pick(k) { selKey = selKey === k ? null : k; if (selKey) openCard('lever'); draw(); }
    function leverPanel() {
      var el = $('mp-lever');
      var r = selKey ? data.comps.filter(function (c) { return key(c) === selKey; })[0] : null;
      if (!r) {
        el.innerHTML = '<p class="muted" style="margin:0">' + (levers(true).length ? 'Pick a lever on the plan or in the switchboard to trace what it powers.' : 'No levers in this area.') + '</p>';
        return;
      }
      var cnt = { w: 0, L: 0, K: 0, D: 0, r: 0, t: 0, other: 0 };
      if (net) data.comps.forEach(function (c) { if (net[key(c)] && key(c) !== selKey) { if (cnt[c[3]] !== undefined) cnt[c[3]]++; else cnt.other++; } });
      var fl = data.floors.filter(function (f) { return f.y === bucket(r[1]); })[0];
      var h = '<div class="mp-chips"><span class="mp-pill' + (r[4] ? ' on' : '') + '">' + (r[4] ? 'ON' : 'OFF') + '</span><span class="mp-hint">' + r[0] + ', ' + r[1] + ', ' + r[2] + '</span></div>' +
        '<h4 style="margin:.5rem 0 .25rem">' + esc(leverName(r)) + '</h4>' +
        '<p style="color:#b9c1cc;margin:0 0 .7rem">' + (fl ? esc(fl.name) + '. ' : '') + 'Traced from the blocks it touches: the highlighted wire, lamps, doors and pistons are what this lever drives.</p>' +
        '<div class="mp-stats"><div><b>' + cnt.w + '</b><span>wire</span></div><div><b>' + cnt.L + '</b><span>lamps</span></div><div><b>' + (cnt.K + cnt.D) + '</b><span>pistons, doors</span></div></div>';
      if (data.canFlip) h += '<button type="button" class="btn-primary mp-flip" id="mp-flip"' + (busy ? ' disabled' : '') + '>' + (busy ? 'Flipping…' : r[4] ? 'Flip off in the game' : 'Flip on in the game') + '</button>' +
        '<p class="mp-note">Flips the real lever. The map reads the result back from the server.</p>';
      else h += '<p class="mp-note">Only the world\'s owner and admins can flip levers from here.</p>';
      el.innerHTML = h;
      var fb = $('mp-flip');
      if (fb) fb.addEventListener('click', function () { flip(r); });
    }
    function flip(r) {
      if (busy) return;
      busy = true; leverPanel();
      postJ(B.api + '/lever', { x: r[0], y: r[1], z: r[2] }).then(function (j) {
        busy = false;
        if (j.error) { toast(j.error, true); leverPanel(); return; }
        data.comps = j.comps; data.live = j.live;
        toast('Lever ' + (j.powered ? 'on' : 'off') + '.');
        status(); draw();
        setTimeout(function () { load(true); }, 1500);   // pistons and repeaters settle over a few ticks
      });
    }
    load(false);
    setInterval(function () { if (!document.hidden && !busy) load(false); }, 8000);
  }

  // No answer from the panel for 20s: nobody can be called online any more, only last seen.
  function lapse(list, at) {
    if (Date.now() - at < 20000 || !list.some(function (p) { return p.online; })) return false;
    list.forEach(function (p) { p.online = false; });
    return true;
  }

  // ═══════════════════════════════════════════════════════════════ Home: worlds as planets
  // A real 3D space: every world is the same size, on rings around the Lobby, and one
  // camera orbits them (drag, wheel, pinch, search, fit). WebGL draws it; plain links
  // follow the planets, so names, keyboard and screen readers work as usual.
  function universe(U) {
    var folkAt = Date.now();
    var $ = function (id) { return document.getElementById(id); };
    var uni = $('uni'), sky = $('sky'), cv = $('space'), still = matchMedia('(prefers-reduced-motion:reduce)').matches;
    var orbs = [].slice.call(document.querySelectorAll('.orb')), W = 1, H = 1, dpr = 1, dirty = true;
    var TAU = 6.2831853, cam = { x: 0, y: 0, z: 0, yaw: 0.5, pitch: 0.6, d: 30 }, far = 60, fitted = true, move = null, folk = U.people, box = { l: 0, t: 0, r: 1, b: 1 }, F = 1;
    var S = U.planets.map(function (p, i) {
      return { p: p, a: orbs[i], n: orbs[i].querySelector('.orb-n'), sub: orbs[i].querySelector('.orb-s'), x: 0, y: 0, z: 0, h: hash(p.srv + p.mv), rot: 0, spin: 0.05 + (hash(p.mv) % 40) / 1000, tex: null };
    });

    // ── places: the Lobby in the middle, everyone else on rings around it. Same places every visit. ──
    var rings = [];
    (function () {
      var hub = S.filter(function (s) { return !s.p.owner; })[0], rest = S.filter(function (s) { return s !== hub; }).sort(function (a, b) { return a.h - b.h; });
      for (var k = 0, i = 0; i < rest.length; k++) {
        var m = Math.min(rest.length - i, 5 + 4 * k), R = 3.7 + 2.9 * k; rings.push(R);
        for (var q = 0; q < m; q++, i++) { var s = rest[i], a = TAU * q / m + k * 0.65; s.x = Math.cos(a) * R; s.z = Math.sin(a) * R; s.y = (s.h % 100 / 100 - 0.5) * 1.5; }
      }
    })();

    // ── camera ── x,y,z is the point it circles; d how far away; yaw/pitch where from.
    function basis(c) {
      var sy = Math.sin(c.yaw), cy = Math.cos(c.yaw), sp = Math.sin(c.pitch), cp = Math.cos(c.pitch);
      return { r: [cy, 0, -sy], u: [-sy * sp, cp, -cy * sp], b: [sy * cp, sp, cy * cp] };
    }
    function dot(a, x, y, z) { return a[0] * x + a[1] * y + a[2] * z; }
    /** Where a planet lands on screen: centre, radius in pixels, depth. */
    function seen(c, B, s) {
      var x = s.x - c.x, y = s.y - c.y, z = s.z - c.z, w = c.d - dot(B.b, x, y, z);
      return w < 1.05 ? null : { s: s, w: w, x: (box.l + box.r) / 2 + F * dot(B.r, x, y, z) / w, y: (box.t + box.b) / 2 - F * dot(B.u, x, y, z) / w, r: F / Math.sqrt(w * w - 1) };
    }
    function measure() {
      W = sky.clientWidth; H = sky.clientHeight; dpr = Math.min(2, window.devicePixelRatio || 1);
      cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
      var o = sky.getBoundingClientRect(), pad = W < 620 ? 6 : 16, low = Math.min.apply(null, ['.uni-tools', '.uni-find'].map(function (q) { var e = document.querySelector(q).getBoundingClientRect(); return e.top - o.top > H / 2 ? e.top : o.bottom; }));
      box = { l: pad, r: W - pad, t: document.querySelector('.uni-play').getBoundingClientRect().bottom - o.top + 6, b: low - o.top - 6 };
      if (box.b < box.t + 80) box.b = box.t + 80;
      F = Math.max(H, W * 0.7) * 1.5;
      S.forEach(function (s) { s.lw = s.n.offsetWidth / 2; s.up = s.n.offsetHeight + 9; });
      if (fitted) { cam = best(); move = null; } else far = Math.max(far, best().d);
      dirty = true;
    }
    /** Which names fit without sitting on each other, nearest planet first. Returns how many had to go. */
    function names(list, set) {
      var taken = [], lost = 0;
      list.sort(function (a, b) { return a.w - b.w; }).forEach(function (v, i) {
        var s = v.s, y = v.y - v.r, ok = true, b = [v.x - s.lw, y - s.up + 2, v.x + s.lw, y - 7], q = s.a.classList.contains('live') || s.a.classList.contains('focus') ? [v.x - 30, v.y + v.r + 4, v.x + 30, v.y + v.r + 24] : null;
        function free(b) {
          for (var k = 0; k < taken.length; k++) { var t = taken[k]; if (b[0] < t[2] && t[0] < b[2] && b[1] < t[3] && t[1] < b[3]) return false; }
          for (var m = 0; m < i; m++) { var o = list[m], dx = Math.max(b[0] - o.x, 0, o.x - b[2]), dy = Math.max(b[1] - o.y, 0, o.y - b[3]); if (dx * dx + dy * dy < o.r * o.r) return false; }
          return true;
        }
        ok = free(b); if (ok) taken.push(b); else lost++;
        var ok2 = !q || free(q); if (q && ok2) taken.push(q); if (!ok2) lost += 0.6;
        if (set) { s.n.classList.toggle('off', !ok); s.sub.classList.toggle('off', !ok2); }
      });
      return lost;
    }
    /** Fit: the nearest camera that has every world and its name on screen, from the angle that hides the least. */
    function best() {
      var top = null;
      for (var pi = 0; pi < 6; pi++) for (var yi = 0; yi < 40; yi++) {
        var c = { x: 0, y: 0, z: 0, yaw: cam.yaw + (yi - 20) * TAU / 40, pitch: 0.3 + pi * 0.17, d: 30 }, B = basis(c), v;
        for (var turn = 0; turn < 3; turn++) {
          var lo = 3, hi = 160;
          for (var k = 0; k < 13; k++) {
            c.d = (lo + hi) / 2;
            var L = 1e9, R = -1e9, T = 1e9, D = -1e9, bad = false;
            v = S.map(function (s) { var q = seen(c, B, s); if (!q) { bad = true; return null; } var hw = Math.max(q.r, s.lw); L = Math.min(L, q.x - hw); R = Math.max(R, q.x + hw); T = Math.min(T, q.y - q.r - s.up); D = Math.max(D, q.y + q.r + 26); return q; });
            // Size first, then centre: the leftover shift is taken out below.
            if (bad || R - L > box.r - box.l || D - T > box.b - box.t) lo = c.d; else hi = c.d;
          }
          var mx = ((L + R) - (box.l + box.r)) / 2 * c.d / F, my = -((T + D) - (box.t + box.b)) / 2 * c.d / F;
          c.d = hi;
          if (turn < 2) ['x', 'y', 'z'].forEach(function (a, i) { c[a] += B.r[i] * mx + B.u[i] * my; });
        }
        v = S.map(function (s) { return seen(c, B, s); }); if (v.some(function (q) { return !q; })) continue;
        var cover = 0;
        for (var i = 0; i < v.length; i++) for (var j = 0; j < i; j++) cover += Math.max(0, 1 - Math.hypot(v[i].x - v[j].x, v[i].y - v[j].y) / (v[i].r + v[j].r));
        var score = c.d / 12 + names(v, false) * 1.2 + cover * 2.5 + Math.abs(yi - 20) * 0.012;
        if (!top || score < top.score) { top = c; top.score = score; }
      }
      top = top || { x: 0, y: 0, z: 0, yaw: cam.yaw, pitch: 0.6, d: 60 };
      far = top.d;
      return { x: top.x, y: top.y, z: top.z, yaw: top.yaw, pitch: top.pitch, d: top.d };
    }
    /** A close-up of one world, from the nearest angle with no other planet in the way. */
    function near(s, px) {
      var c = { x: s.x, y: s.y, z: s.z, yaw: cam.yaw, pitch: Math.max(0.12, Math.min(cam.pitch, 0.45)), d: Math.sqrt(1 + F * F / (px * px)) }, low = 1e9, pick = cam.yaw;
      for (var i = -18; i <= 18; i++) {
        c.yaw = cam.yaw + i * TAU / 36; var B = basis(c), me = seen(c, B, s), cost = Math.abs(i) * 0.03;
        S.forEach(function (o) {
          if (o === s) return;
          var x = o.x - c.x, y = o.y - c.y, z = o.z - c.z, w = c.d - dot(B.b, x, y, z), q = seen(c, B, o);
          if (Math.hypot(dot(B.r, x, y, z), dot(B.u, x, y, z), w) < 2.2) cost += 5;   // the camera would be inside or right against it
          else if (q && q.w < c.d) cost += Math.max(0, 1.25 - Math.hypot(q.x - me.x, q.y - me.y) / (q.r + me.r)) * 6;
        });
        if (cost < low) { low = cost; pick = c.yaw; }
      }
      c.yaw = pick; return c;
    }
    /** The turn that puts a planet's explored side towards the camera. */
    function facing(s, yaw) { var b = -yaw / TAU; return b + Math.round(s.rot - b); }
    /** Move the links onto their planets. */
    function place() {
      var B = basis(cam), v = [];
      S.forEach(function (s) {
        var q = seen(cam, B, s), on = q && q.x + q.r > 0 && q.x - q.r < W && q.y + q.r > 0 && q.y - q.r < H;
        s.at = q; s.a.classList.toggle('away', !on);
        if (!on) return;
        v.push(q); var d = Math.round(2 * q.r);
        s.a.style.width = s.a.style.height = d + 'px'; s.a.style.transform = 'translate(' + (q.x - q.r).toFixed(1) + 'px,' + (q.y - q.r).toFixed(1) + 'px)'; s.a.style.zIndex = 1000 - Math.round(q.w * 5);
      });
      names(v, true); hopFor();
      return v;
    }

    // ── people ──
    function perRow(p) {
      var inner = avatar(p) + '<span class="per-t"><span class="per-a"><b>' + esc(p.name) + '</b>' + (p.name === U.me ? '<i>you</i>' : '') + '<em' + (p.online ? ' class="on">Online' : '>' + since(p.seen)) + '</em></span>' +
        '<span class="per-b"><span>' + (p.world ? esc(p.worldName) : 'Hasn\'t played yet') + '</span>' + (p.x != null ? '<i>' + p.x + ', ' + p.y + ', ' + p.z + '</i>' : '') + '</span></span>';
      var go = p.world && p.name !== U.me ? '<button type="button" class="hopbtn per-j" data-join="' + esc(p.name) + '" title="' + esc(p.online ? 'Join ' + p.name + ' in ' + p.worldName : 'Go to where ' + p.name + ' was last') + '">' + (p.online ? 'Join' : 'Go') + '</button>' : '';
      return p.world ? '<div class="per-r' + (go ? ' can' : '') + '"><a class="per" href="' + mapUrl(p.srv, p.world, p.name) + '" data-w="' + p.srv + '/' + esc(p.world) + '" title="' + esc((p.online ? 'See ' + p.name + ' in ' : 'Last seen in ') + p.worldName) + '">' + inner + '</a>' + go + '</div>' : '<div class="per">' + inner + '</div>';
    }
    function people() {
      var on = folk.filter(function (p) { return p.online; }), off = folk.filter(function (p) { return !p.online; });
      $('crew-n').textContent = on.length ? on.length + ' online' : 'Nobody online';
      var h = (on.length ? '<div class="crew-g">Online now</div>' + on.map(perRow).join('') : '') + (off.length ? '<div class="crew-g">Last seen</div>' + off.map(perRow).join('') : '');
      if ($('crew-l').innerHTML !== h && !$('crew-l').contains(document.activeElement)) $('crew-l').innerHTML = h;
      S.forEach(function (s) {
        var inn = on.filter(function (p) { return p.srv === s.p.srv && p.world === s.p.mv; }).map(function (p) { return p.name; });
        s.a.classList.toggle('live', !!inn.length);
        s.sub.textContent = inn.length > (W < 1000 ? 1 : 2) ? inn.length + ' playing' : inn.length ? inn.join(', ') : s.p.owner ? 'by ' + s.p.owner : 'Everyone starts here';
      });
    }
    setInterval(function () {
      if (document.hidden) return;
      fetch('/map/api/people', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (!j) throw 0; folkAt = Date.now(); folk = j.people; meet(folk); people(); }).catch(function () { if (lapse(folk, folkAt)) people(); });
    }, 8000);
    $('crew-l').addEventListener('mouseover', function (e) { var r = e.target.closest('[data-w]'); S.forEach(function (s) { s.a.classList.toggle('lit', !!r && r.getAttribute('data-w') === s.p.srv + '/' + s.p.mv); }); });
    $('crew-l').addEventListener('mouseleave', function () { S.forEach(function (s) { s.a.classList.remove('lit'); }); });
    var narrow = matchMedia('(max-width:900px)');
    function crew(open) { $('crew').classList.toggle('shut', !open); $('crew-h').setAttribute('aria-expanded', open ? 'true' : 'false'); }
    crew(!narrow.matches); narrow.addEventListener('change', function () { crew(!narrow.matches); });
    $('crew-h').addEventListener('click', function () { if (narrow.matches) crew($('crew').classList.contains('shut')); });

    // ── drawers ──
    var btns = [].slice.call(document.querySelectorAll('[data-draw]'));
    function draw(id) { btns.forEach(function (b) { var on = b.getAttribute('data-draw') === id; b.setAttribute('aria-expanded', on ? 'true' : 'false'); $(b.getAttribute('data-draw')).hidden = !on; }); }
    btns.forEach(function (b) { b.addEventListener('click', function () { draw(b.getAttribute('aria-expanded') === 'true' ? null : b.getAttribute('data-draw')); }); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') draw(null); });
    sky.addEventListener('click', function (e) { if (!e.target.closest('.uni-draw,[data-draw]')) draw(null); });

    // ── WebGL ──
    var gl = cv.getContext('webgl2', { alpha: false, antialias: false }), P1, P2, P3, quad, stars, ring, nStars = 0;
    function prog(v, f) {
      var p = gl.createProgram();
      [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]].forEach(function (d) { var s = gl.createShader(d[0]); gl.shaderSource(s, '#version 300 es\nprecision highp float;' + d[1]); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); gl.attachShader(p, s); });
      gl.bindAttribLocation(p, 0, 'a'); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      var u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); for (var i = 0; i < n; i++) { var nm = gl.getActiveUniform(p, i).name; u[nm] = gl.getUniformLocation(p, nm); }
      return { p: p, u: u };
    }
    function start() {
      P1 = prog('in vec2 a;uniform vec2 res,c;uniform float r;out vec2 v;void main(){v=a*1.35;vec2 q=(c+v*vec2(r,-r))/res*2.-1.;gl_Position=vec4(q.x,-q.y,0,1);}',
        'in vec2 v;out vec4 o;uniform sampler2D t;uniform float r,rot,aa,raw,tilt;' +
        'void main(){float e=length(v);vec3 L=normalize(vec3(-.5,.55,.67));' +
        'float side=clamp(dot(v/max(e,.001),L.xy)*.8+.45,0.,1.);vec3 air=mix(vec3(.36,.62,1.),vec3(.5,.52,.56),raw);' +
        'float edge=clamp((1.-e)/aa+.5,0.,1.);float halo=exp(-max(e-1.,0.)*13.)*.5*side*smoothstep(1.35,1.15,e);' +
        'if(edge<=0.){o=vec4(air,halo);return;}' +
        'float z=sqrt(max(0.,1.-e*e));vec3 n=vec3(v,z);float ct=cos(tilt),st=sin(tilt);vec3 m=vec3(n.x,n.y*ct+n.z*st,n.z*ct-n.y*st);' +
        'vec2 uv=vec2(atan(m.x,m.z)/6.2831853+.25+rot,.5-asin(clamp(m.y,-1.,1.))/3.14159265);' +
        // even squares when close, smooth when far: blend only across the last screen pixel of each block
        'vec2 sz=vec2(textureSize(t,0));float tp=sz.y/3.14159265*aa;float lod=max(0.,log2(tp)-.35+clamp(-log2(max(z,.05))*.5,0.,1.6));' +
        'vec2 p=uv*sz,i=floor(p+.5);if(tp<1.)p=i+clamp((p-i)/max(tp,.02),-.5,.5);vec3 c=textureLod(t,p/sz,lod).rgb;' +
        'float sea=smoothstep(.12,.3,c.b-max(c.r,c.g))*(1.-raw*.3);c=mix(c,mix(vec3(.05,.17,.42),vec3(.1,.36,.66),smoothstep(.65,.9,c.b)),sea*.8);c=mix(c,c*c*1.35+.015,.35);' +
        'float d=dot(n,L),l=smoothstep(-.28,.75,d);' +
        'float sp=pow(max(dot(reflect(-L,n),vec3(0,0,1)),0.),38.)*sea;' +
        'c=c*mix(vec3(.045,.06,.12),vec3(1.16,1.12,1.05),l)+vec3(1.,.95,.82)*sp*.4;' +
        'float fr=pow(1.-z,3.2);c=mix(c,air*(.12+.95*l),fr*.7);o=vec4(mix(air,c,edge),mix(halo,1.,edge));}');
      P2 = prog('in vec4 a;uniform vec2 res,ctr;uniform float f,t,dpr;uniform mat3 V;out float b;void main(){vec3 q=V*a.xyz;float m=abs(a.w);gl_Position=vec4((ctr/res*2.-1.)*vec2(1,-1)*-q.z+q.xy*f*2./res,0,-q.z);gl_PointSize=max(1.,floor((.8+m*m*2.4)*dpr+.5));b=(.22+.78*m)*(.82+.18*sin(t*(.4+m)+a.x*90.));}',
        'in float b;out vec4 o;void main(){o=vec4(mix(vec3(.62,.72,1.),vec3(1.,.96,.88),b)*b,1.);}');
      P3 = prog('in vec2 a;uniform vec2 res,ctr;uniform float f,R,d;uniform vec3 T;uniform mat3 V;out float k;void main(){vec3 q=V*(vec3(a.x*R,0.,a.y*R)-T);float w=d-q.z;k=clamp(1.5-w/d*.95,.12,1.);gl_Position=vec4((ctr/res*2.-1.)*vec2(1,-1)*w+q.xy*f*2./res,0,w);}',
        'in float k;out vec4 o;void main(){o=vec4(.55,.68,.9,.42*k);}');
      quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      var a = [], sd = 7, rnd = function () { sd = Math.imul(sd ^ (sd >>> 15), 2246822507) + 0x6d2b79f5 | 0; return ((sd ^ (sd >>> 13)) >>> 0) / 4294967296; };
      // Stars all the way round, thicker along a tilted band like the Milky Way.
      nStars = 2600;
      for (var i = 0; i < nStars; i++) {
        var u = rnd() * TAU, h = i % 5 < 2 ? (rnd() + rnd() + rnd() - 1.5) * 0.28 : rnd() * 2 - 1, q = Math.sqrt(1 - h * h), m = rnd(), x = Math.cos(u) * q, z = Math.sin(u) * q;
        a.push(x * 0.8 - h * 0.6, h * 0.8 + x * 0.6, z, m * m);
      }
      ring = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, ring); var rg = []; for (var g = 0; g < 192; g++) rg.push(Math.cos(g / 192 * TAU), Math.sin(g / 192 * TAU)); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(rg), gl.STATIC_DRAW);
      stars = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, stars); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(a), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE);
      S.forEach(function (s) { s.tex = gl.createTexture(); put(s, null); paint(s); });
    }
    function img(src) { return new Promise(function (ok) { var i = new Image(); i.onload = function () { ok(i); }; i.onerror = function () { ok(null); }; i.src = src; }); }
    // Surface: ground from the seed, then the world's real map tiles over the parts people have explored.
    // The far side is a mirror image, so the two halves meet without a seam.
    function paint(s) {
      var p = s.p, c = document.createElement('canvas'), g = c.getContext('2d'), N = 512; c.width = 2 * N; c.height = N; g.imageSmoothingEnabled = false;
      Promise.all([img(p.ground)].concat(p.tiles.map(function (t) { return img(t[0]); }))).then(function (im) {
        if (im[0]) g.drawImage(im[0], 0, 0, N, N);
        g.imageSmoothingEnabled = true;
        p.tiles.forEach(function (t, i) { if (im[i + 1]) g.drawImage(im[i + 1], (t[1] - p.x0) / p.side * N, (t[2] - p.z0) / p.side * N, t[3] / p.side * N, t[3] / p.side * N); });
        g.clearRect(N, 0, N, N); g.save(); g.translate(2 * N, 0); g.scale(-1, 1); g.drawImage(c, 0, 0, N, N, 0, 0, N, N); g.restore();
        put(s, c);
      });
    }
    function put(s, c) {
      gl.bindTexture(gl.TEXTURE_2D, s.tex);
      if (c) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c); else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([38, 46, 60, 255]));
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE); dirty = true;
    }
    var last = 0, clock = 0;
    function frame(now) {
      requestAnimationFrame(frame);
      var dt = Math.min(0.1, (now - last) / 1000), busy = move || grab || Math.abs(vel.x) + Math.abs(vel.y) > 0.02;
      if (document.hidden || (!busy && !dirty && (dt < 0.03 || still || !gl))) return;
      last = now; clock += dt;
      if (move) step(now);
      else if (!grab && busy) { cam.yaw += vel.x * dt; tip(vel.y * dt); var k = Math.exp(-dt * 4.5); vel.x *= k; vel.y *= k; dirty = true; } else if (!grab) vel.x = vel.y = 0;
      if (dirty || busy) { list = place(); dirty = false; }
      if (gl) paintSpace(dt);
    }
    var list = [], vel = { x: 0, y: 0 }, grab = null;
    function tip(d) { cam.pitch = Math.max(-1.35, Math.min(1.35, cam.pitch + d)); }
    function paintSpace(dt) {
      var B = basis(cam), V = new Float32Array([B.r[0], B.u[0], B.b[0], B.r[1], B.u[1], B.b[1], B.r[2], B.u[2], B.b[2]]), cx = (box.l + box.r) / 2, cy = (box.t + box.b) / 2;
      gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0.016, 0.022, 0.036, 1); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(P2.p); gl.bindBuffer(gl.ARRAY_BUFFER, stars); gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 0, 0);
      gl.uniform2f(P2.u.res, W, H); gl.uniform2f(P2.u.ctr, cx, cy); gl.uniform1f(P2.u.f, F * 0.6); gl.uniform1f(P2.u.t, still ? 0 : clock); gl.uniform1f(P2.u.dpr, dpr); gl.uniformMatrix3fv(P2.u.V, false, V);
      gl.drawArrays(gl.POINTS, 0, nStars);
      gl.useProgram(P3.p); gl.bindBuffer(gl.ARRAY_BUFFER, ring); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.uniform2f(P3.u.res, W, H); gl.uniform2f(P3.u.ctr, cx, cy); gl.uniform1f(P3.u.f, F); gl.uniform1f(P3.u.d, cam.d); gl.uniform3f(P3.u.T, cam.x, cam.y, cam.z); gl.uniformMatrix3fv(P3.u.V, false, V);
      rings.forEach(function (R) { gl.uniform1f(P3.u.R, R); gl.drawArrays(gl.LINE_LOOP, 0, 192); });
      gl.useProgram(P1.p); gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); gl.uniform2f(P1.u.res, W, H);
      if (!still) S.forEach(function (s) { if (!(move && move.s === s) && !s.hold) s.rot += s.spin * dt / TAU; });
      // Far to near, so closer planets cover the ones behind. The poles lean less than the camera does, to keep the map side in view.
      gl.uniform1f(P1.u.tilt, cam.pitch * 0.3);
      for (var i = list.length - 1; i >= 0; i--) {
        var v = list[i], s = v.s;
        gl.bindTexture(gl.TEXTURE_2D, s.tex);
        gl.uniform2f(P1.u.c, v.x, v.y); gl.uniform1f(P1.u.r, v.r); gl.uniform1f(P1.u.aa, 1 / (v.r * dpr)); gl.uniform1f(P1.u.rot, ((s.rot + cam.yaw / TAU) % 1 + 1) % 1); gl.uniform1f(P1.u.raw, s.p.regions ? 0 : 1);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
    }
    // ── moving the camera: to a world, back out to everything, or all the way in to a map ──
    function glide(to, ms, s, done) {
      vel.x = vel.y = 0; var from = Object.assign({}, cam);
      to.yaw = from.yaw + Math.atan2(Math.sin(to.yaw - from.yaw), Math.cos(to.yaw - from.yaw));
      move = { a: from, b: to, s: s, r0: s ? s.rot : 0, r1: s ? facing(s, to.yaw) : 0, t0: performance.now(), ms: still ? 0 : ms, done: done };
      dirty = true;
    }
    function step(now) {
      var m = move, t = m.ms ? Math.max(0, Math.min(1, (now - m.t0) / m.ms)) : 1, e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      cam.d = m.a.d * Math.pow(m.b.d / m.a.d, e);
      // Pan in step with the zoom, so a planet heads straight for the middle of the screen.
      var k = Math.abs(m.b.d / m.a.d - 1) < 0.15 ? e : (cam.d - m.a.d) / (m.b.d - m.a.d);
      ['x', 'y', 'z'].forEach(function (q) { cam[q] = m.a[q] + (m.b[q] - m.a[q]) * k; });
      cam.yaw = m.a.yaw + (m.b.yaw - m.a.yaw) * e; cam.pitch = m.a.pitch + (m.b.pitch - m.a.pitch) * e;
      if (m.s) m.s.rot = m.r0 + (m.r1 - m.r0) * e;
      dirty = true;
      if (t >= 1) { move = null; if (m.done) m.done(); }
    }
    function mark(s) { S.forEach(function (q) { q.a.classList.toggle('focus', q === s); }); hopFor(); }
    function fit() { mark(null); fitted = true; glide(best(), 900); }
    function goTo(s) { fitted = false; mark(s); glide(near(s, Math.min(W, box.b - box.t) * 0.27), 1100, s); }
    function fly(s, inward, done) {
      var close = near(s, Math.hypot(W, H) * 0.7); uni.classList.add('fly');
      if (inward) glide(close, 950, s, function () { s.hold = true; done(); });
      else { var all = best(); cam = close; s.rot = facing(s, close.yaw); glide(all, 1000, s, done); }
    }
    function land() { uni.classList.remove('fly'); S.forEach(function (s) { s.hold = false; }); mark(null); fitted = true; cam = best(); dirty = true; }

    // ── hands: drag to look around, wheel or pinch to zoom, right-drag or two fingers to slide ──
    var fingers = new Map(), dragged = false, pinch = null;
    function free() { fitted = false; move = null; mark(null); dirty = true; }
    function slide(dx, dy) {
      var B = basis(cam), k = cam.d / F, lim = (rings[rings.length - 1] || 0) + 1.5;
      ['x', 'y', 'z'].forEach(function (q, i) { cam[q] = Math.max(-lim, Math.min(lim, cam[q] - B.r[i] * dx * k + B.u[i] * dy * k)); });
    }
    function zoom(f, px, py) {
      free(); var d = Math.max(2.6, Math.min(far * 1.6, cam.d * f)), g = 1 - d / cam.d;
      // Keep what's under the pointer under the pointer.
      slide(-(px - (box.l + box.r) / 2) * g, -(py - (box.t + box.b) / 2) * g); cam.d = d;
    }
    function spot(e) { var o = sky.getBoundingClientRect(); return { x: e.clientX - o.left, y: e.clientY - o.top }; }
    var ui = '.uni-play,.uni-tools,.uni-draw,.uni-find,.uni-view,.uni-hop';
    sky.addEventListener('pointerdown', function (e) {
      if (e.target.closest(ui) || uni.classList.contains('fly') || e.button === 1) return;
      if (!fingers.size) dragged = false;
      fingers.set(e.pointerId, spot(e)); vel.x = vel.y = 0;
      if (fingers.size === 1) grab = { x: e.clientX, y: e.clientY, t: performance.now(), pan: e.button === 2 || e.shiftKey, on: false };
      pinch = null;
    });
    sky.addEventListener('pointermove', function (e) {
      var was = fingers.get(e.pointerId); if (!was) return;
      var p = spot(e);
      if (fingers.size === 1) {
        if (!grab) return;
        if (!grab.on) { if (Math.hypot(e.clientX - grab.x, e.clientY - grab.y) < 5) return; grab.on = dragged = true; free(); sky.setPointerCapture(e.pointerId); sky.classList.add('grab'); }
        var dx = p.x - was.x, dy = p.y - was.y, now = performance.now(), dt = Math.max(0.008, (now - grab.t) / 1000); grab.t = now;
        if (grab.pan) slide(dx, dy);
        else { var yaw = -dx * 0.006, pit = dy * 0.005; cam.yaw += yaw; tip(pit); vel.x = vel.x * 0.6 + yaw / dt * 0.4; vel.y = vel.y * 0.6 + pit / dt * 0.4; }
        fingers.set(e.pointerId, p); dirty = true; return;
      }
      fingers.set(e.pointerId, p); dragged = true;
      var q = Array.from(fingers.values()), mid = { x: (q[0].x + q[1].x) / 2, y: (q[0].y + q[1].y) / 2, d: Math.max(20, Math.hypot(q[0].x - q[1].x, q[0].y - q[1].y)) };
      if (pinch) { zoom(pinch.d / mid.d, mid.x, mid.y); slide(mid.x - pinch.x, mid.y - pinch.y); }
      pinch = mid;
    });
    function lift(e) {
      if (!fingers.delete(e.pointerId)) return;
      pinch = null;
      if (fingers.size) { grab = { x: 0, y: 0, t: performance.now(), pan: false, on: true }; vel.x = vel.y = 0; return; }
      if (still || !grab || grab.pan || performance.now() - grab.t > 60) vel.x = vel.y = 0;   // held still before letting go: no spin
      vel.x = Math.max(-4, Math.min(4, vel.x)); vel.y = Math.max(-3, Math.min(3, vel.y));
      grab = null; sky.classList.remove('grab'); setTimeout(function () { dragged = false; }, 0);
    }
    window.addEventListener('pointerup', lift); window.addEventListener('pointercancel', lift);
    sky.addEventListener('click', function (e) { if (dragged) { e.preventDefault(); e.stopPropagation(); } }, true);
    sky.addEventListener('dragstart', function (e) { e.preventDefault(); });
    sky.addEventListener('contextmenu', function (e) { if (dragged || !e.target.closest('a,input')) e.preventDefault(); });
    sky.addEventListener('wheel', function (e) {
      if (e.target.closest('.uni-draw,.uni-find') || uni.classList.contains('fly')) return;
      e.preventDefault(); var p = spot(e), d = e.deltaY * (e.deltaMode === 1 ? 18 : 1); vel.x = vel.y = 0;
      zoom(Math.exp(Math.max(-60, Math.min(60, d)) * (e.ctrlKey ? 0.01 : 0.003)), p.x, p.y);
    }, { passive: false });
    function nudge(f) { var c = Object.assign({}, cam); c.d = Math.max(2.6, Math.min(far * 1.6, c.d * f)); fitted = false; glide(c, 260); }
    $('v-in').addEventListener('click', function () { nudge(0.7); }); $('v-out').addEventListener('click', function () { nudge(1.43); }); $('v-fit').addEventListener('click', fit);
    sky.addEventListener('keydown', function (e) {
      if (e.target.closest('input') || e.metaKey || e.ctrlKey || e.altKey) return;
      var k = { ArrowLeft: [-0.16, 0], ArrowRight: [0.16, 0], ArrowUp: [0, 0.12], ArrowDown: [0, -0.12] }[e.key]; if (!k || e.target.closest('.uni-draw')) return;
      e.preventDefault(); free(); cam.yaw += k[0]; tip(k[1]);
    });

    // ── hopping in: straight there if you're in the game, else the trip is queued and the game opens ──
    var hop = $('hop'), over = null, on = null;
    function mine() { return who(folk, U.me); }
    function travel(b, url, form, srv, where) { hopTo(b, url, form, srv, where, mine()); }
    function hopFor() {
      var s = over || S.filter(function (q) { return q.a.classList.contains('focus') || q.a === document.activeElement && q.a.matches(':focus-visible'); })[0] || null, me = mine();
      if (s && me && me.online && me.srv === s.p.srv && me.world === s.p.mv) s = null;   // already there
      if (s !== on) { on = s; if (s) { s.a.after(hop); hop.title = 'Go to ' + s.p.name + '\'s spawn point'; } }
      var q = s && s.at && !s.a.classList.contains('away') ? s.at : null; hop.hidden = !q;
      if (q) hop.style.transform = 'translate(' + q.x.toFixed(1) + 'px,' + q.y.toFixed(1) + 'px) translate(-50%,-50%)';
    }
    orbs.forEach(function (a, i) {
      a.addEventListener('mouseenter', function () { set(S[i]); });
      a.addEventListener('mouseleave', function (e) { if (e.relatedTarget !== hop) set(null); });
      a.addEventListener('focus', hopFor); a.addEventListener('blur', function () { setTimeout(function () { if (document.activeElement !== hop) hopFor(); }, 0); });
    });
    function set(s) { if (over && over !== s) { over.a.classList.remove('hov'); if (!uni.classList.contains('fly')) over.hold = false; } over = s; if (s) { s.a.classList.add('hov'); s.hold = true; } hopFor(); }
    hop.addEventListener('mouseleave', function (e) { if (!over || e.relatedTarget !== over.a) set(null); });
    hop.addEventListener('click', function () { if (on) travel(hop, '/worlds/hop-to', { mv: on.p.mv }, on.p.srv, on.p.name); });
    $('crew-l').addEventListener('click', function (e) {
      var b = e.target.closest('[data-join]'), p = b && folk.filter(function (q) { return q.name === b.getAttribute('data-join'); })[0];
      if (p) travel(b, '/worlds/goto-player', { target: p.name }, p.srv, p.worldName);
    });

    // ── search: type a world (or its owner), Enter flies to it ──
    var fq = $('f-q'), fl = $('f-l'), hits = [], cur = 0;
    function find() {
      var q = fq.value.trim().toLowerCase();
      hits = S.filter(function (s) { return !q || s.p.name.toLowerCase().indexOf(q) >= 0 || (s.p.owner || '').toLowerCase().indexOf(q) >= 0; })
        .sort(function (a, b) { var A = a.p.name.toLowerCase(), C = b.p.name.toLowerCase(); return (q ? (C.indexOf(q) === 0) - (A.indexOf(q) === 0) : 0) || A.localeCompare(C); });
      cur = Math.min(cur, Math.max(0, hits.length - 1));
      fl.innerHTML = hits.map(function (s, i) { return '<li role="option" id="f-' + i + '" data-h="' + i + '" aria-selected="' + (i === cur) + '"><b>' + esc(s.p.name) + '</b><span>' + esc(s.sub.textContent) + '</span></li>'; }).join('') || '<li class="none">No world by that name.</li>';
      fl.hidden = false; fq.setAttribute('aria-expanded', 'true');
      if (hits.length) { fq.setAttribute('aria-activedescendant', 'f-' + cur); var li = $('f-' + cur); if (li.offsetTop < fl.scrollTop) fl.scrollTop = li.offsetTop; else if (li.offsetTop + li.offsetHeight > fl.scrollTop + fl.clientHeight) fl.scrollTop = li.offsetTop + li.offsetHeight - fl.clientHeight; } else fq.removeAttribute('aria-activedescendant');
      S.forEach(function (s) { s.a.classList.toggle('dim', !!q && hits.indexOf(s) < 0); });
    }
    function shut() { fl.hidden = true; fq.setAttribute('aria-expanded', 'false'); fq.removeAttribute('aria-activedescendant'); S.forEach(function (s) { s.a.classList.remove('dim'); }); }
    function pick(s) { if (!s) return; fq.value = ''; shut(); goTo(s); s.a.focus({ preventScroll: true }); }
    fq.addEventListener('focus', function () { cur = 0; find(); }); fq.addEventListener('input', function () { cur = 0; find(); }); fq.addEventListener('blur', shut);
    fq.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); cur = Math.max(0, Math.min(hits.length - 1, cur + (e.key === 'ArrowDown' ? 1 : -1))); find(); }
      else if (e.key === 'Enter') { e.preventDefault(); pick(hits[cur]); }
      else if (e.key === 'Escape') { fq.value = ''; fq.blur(); }
    });
    fl.addEventListener('mousedown', function (e) { e.preventDefault(); });
    fl.addEventListener('click', function (e) { var li = e.target.closest('[data-h]'); if (li) pick(hits[+li.getAttribute('data-h')]); });
    // Tabbing to a world that's off screen brings it into view.
    orbs.forEach(function (a, i) { a.addEventListener('focus', function () { if (!move && a.classList.contains('away') && a.matches(':focus-visible')) goTo(S[i]); }); });

    function byKey(k) { return S.filter(function (s) { return s.p.srv + '/' + s.p.mv === k; })[0]; }
    function open(s, url, e) {
      if (!s || !gl || still || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button) return;
      e.preventDefault(); if (uni.classList.contains('fly')) return;
      fly(s, true, function () { location.href = url; });
    }
    orbs.forEach(function (a, i) { a.addEventListener('click', function (e) { open(S[i], a.href, e); }); });
    $('crew-l').addEventListener('click', function (e) { var r = e.target.closest('a[data-w]'); if (r) open(byKey(r.getAttribute('data-w')), r.href, e); });
    function arrive() {
      var k = null; try { k = sessionStorage.getItem('mc-back'); sessionStorage.removeItem('mc-back'); } catch (e) { /* private mode */ }
      var s = k && byKey(k);
      if (s && gl && !still) fly(s, false, land); else land();
    }
    // The browser's own Back button restores this page mid-flight: fly out from where we went in.
    window.addEventListener('pageshow', function (e) { if (e.persisted) { var s = S.filter(function (q) { return q.hold; })[0]; if (s) try { sessionStorage.setItem('mc-back', s.p.srv + '/' + s.p.mv); } catch (x) { /* private mode */ } arrive(); } });

    meet(folk); people(); measure(); S.forEach(function (s) { s.rot = facing(s, cam.yaw); });
    try { if (!gl) throw new Error('no WebGL'); start(); arrive(); requestAnimationFrame(frame); }
    catch (err) { gl = null; console.warn('planets: flat view,', err.message); uni.classList.add('nogl'); S.forEach(function (s) { s.a.style.backgroundImage = 'url("' + s.p.ground + '")'; }); requestAnimationFrame(frame); }
    new ResizeObserver(function () { if (sky.clientWidth !== W || sky.clientHeight !== H) measure(); }).observe(sky);
  }
})();
