// Voice overlay for the 26 browser client (see auth/src/voice.ts).
// A small panel in the bottom-right corner: "Join voice" asks for the microphone,
// then every other player in voice is heard. Default: everyone at full volume.
// "Nearby" mode: volume follows in-game distance (same world only). Audio goes
// peer to peer over WebRTC, or through a relay where a network blocks that.
(function () {
  "use strict";
  if (window.__mcVoice) return;
  window.__mcVoice = true;

  var NEAR = 6, FAR = 40;            // nearby mode: full volume within NEAR blocks, silent past FAR
  function load(k, d) { try { var v = localStorage.getItem(k); return v == null ? d : v; } catch (x) { return d; } }
  function save(k, v) { try { if (v == null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (x) {} }

  // "all" (default): everyone in voice at full volume, any distance or world.
  // "near": proximity chat. Each listener picks for themselves; remembered per browser.
  var mode = load("mcVoiceMode") === "near" ? "near" : "all";
  var ptt = load("mcVoiceTalk") === "ptt";          // push to talk, or an open mic
  var keys = { mute: load("mcVoiceKeyMute", "KeyM"), talk: load("mcVoiceKeyTalk", "KeyV") };
  var vols = {}; try { vols = JSON.parse(load("mcVoiceVols", "{}")); } catch (x) {}
  if (!vols || typeof vols !== "object") vols = {};
  var tab = (window.crypto && crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now());

  var ws = null, wsOk = false, wsTries = 0, wsTimer = null, heard = 0;
  var me = null, ice = [], mic = null, muted = false, held = false, joined = false, joining = false, note = "";
  var actx = null;
  var conns = {};                    // peer id -> connection (see open())
  var roster = [];                   // [{id, name, muted}]
  var pos = Object.create(null);                      // lower-case name -> {world, x, y, z}

  // ── UI ────────────────────────────────────────────────────────────────────
  var css = document.createElement("style");
  css.textContent =
    "#mcv{position:fixed;right:10px;bottom:10px;z-index:2147483000;font:12px/1.3 system-ui,-apple-system,sans-serif;color:#eee;" +
    "background:rgba(0,0,0,.6);border:1px solid rgba(255,255,255,.15);border-radius:8px;padding:8px;user-select:none;-webkit-user-select:none;width:232px;box-sizing:border-box}" +
    "#mcv.idle{width:auto;max-width:232px}" +
    "#mcv button{font:inherit;color:#fff;background:#2f6f4f;border:0;border-radius:5px;padding:5px 8px;cursor:pointer;touch-action:manipulation}" +
    "#mcv button.off{background:#8a3434}#mcv button.ghost{background:rgba(255,255,255,.14)}#mcv button.live{background:#3f9d68}" +
    "#mcv button:focus-visible,#mcv input:focus-visible,#mcv select:focus-visible,#mcv summary:focus-visible{outline:2px solid #9fd;outline-offset:1px}" +
    "#mcv .bar{display:flex;gap:4px}#mcv .bar button:first-child{flex:1}" +
    "#mcv button{white-space:nowrap}#mcv-note{margin-top:4px}#mcv .who{margin-top:6px;padding-left:3px;max-height:40vh;overflow-y:auto}" +
    "#mcv .p{display:grid;grid-template-columns:12px minmax(0,1fr) 72px;align-items:center;column-gap:4px;padding:2px 0}" +
    "#mcv .p b{font-weight:500;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
    "#mcv .p input{width:72px;margin:0;height:18px;accent-color:#5c5}" +
    "#mcv .dot{width:7px;height:7px;border-radius:50%;background:#666}" +
    "#mcv .dot.near{background:#5c5}#mcv .dot.far{background:#cc5}#mcv .dot.bad{background:#e66}" +
    "#mcv .dot.talk{box-shadow:0 0 0 2px #7f7}#mcv .hint{opacity:.75;font-size:11px}#mcv.idle .hint{margin-left:6px}" +
    "#mcv .warn{color:#fc6;opacity:1}#mcv [hidden]{display:none!important}" +
    "#mcv-lvl{height:5px;background:rgba(255,255,255,.15);border-radius:3px;overflow:hidden;margin:6px 0 0}" +
    "#mcv-lvl i{display:block;height:100%;width:0;background:#5c5;transition:width .08s}" +
    "#mcv details{margin-top:6px}#mcv summary{cursor:pointer;opacity:.75;font-size:11px}" +
    "#mcv details label{display:flex;justify-content:space-between;align-items:center;gap:6px;margin-top:5px}" +
    "#mcv select{font:inherit;min-width:0;width:140px;color:#eee;background:#222;border:1px solid rgba(255,255,255,.2);border-radius:4px;padding:2px}";
  document.head.appendChild(css);
  var box = document.createElement("div");
  box.id = "mcv"; box.className = "idle";
  // Built once. Updates change text in place: replacing a button between press and release loses the click.
  box.innerHTML =
    '<div id="mcv-out"><button id="mcv-join">Join voice</button><span class="hint" id="mcv-why">voice chat</span></div>' +
    '<div id="mcv-in" hidden>' +
      '<div class="bar"><button id="mcv-mute"></button><button id="mcv-mode" class="ghost" title="Switch between hearing everyone and only nearby players"></button><button id="mcv-leave" class="ghost">Leave</button></div>' +
      '<div id="mcv-lvl"><i></i></div>' +
      '<div class="hint" id="mcv-note" role="status"></div>' +
      '<div class="who" id="mcv-who"></div><div class="hint" id="mcv-none">Nobody else in voice yet</div>' +
      '<details><summary>Settings</summary>' +
        '<label>Microphone <select id="mcv-dev"></select></label>' +
        '<label>Talking <select id="mcv-ptt"><option value="open">Open mic</option><option value="ptt">Push to talk</option></select></label>' +
        '<label>Mute key <button class="ghost" id="mcv-k-mute"></button></label>' +
        '<label>Talk key <button class="ghost" id="mcv-k-talk"></button></label>' +
        '<div class="hint">Keys work while you are playing, not in chat or menus.</div>' +
      '</details></div>';
  function $(id) { return box.querySelector("#mcv-" + id); }
  function put(el, k, v) { if (el[k] !== v) el[k] = v; }
  function mount() {
    var f = document.fullscreenElement;
    var home = f && f.tagName !== "CANVAS" && f.tagName !== "IFRAME" ? f : document.body; // stay visible in fullscreen
    if (box.parentNode !== home) home.appendChild(box);
  }
  if (document.body) mount(); else document.addEventListener("DOMContentLoaded", mount);
  document.addEventListener("fullscreenchange", mount);
  // Clicks, touches and typing on the panel must not reach the game (it grabs the pointer on click).
  ["mousedown", "mouseup", "click", "pointerdown", "pointerup", "touchstart", "touchend", "touchmove", "wheel", "keydown", "keyup"].forEach(function (ev) {
    box.addEventListener(ev, function (e) { e.stopPropagation(); }, { passive: true });
  });

  // Give the keyboard back to the game after a mouse or touch use of the panel.
  // (Tabbing through it still works: those clicks have detail 0.)
  function release() { var a = document.activeElement; if (a && box.contains(a)) a.blur(); }
  box.addEventListener("click", function (e) { if (e.detail && !/^(SELECT|OPTION)$/.test(e.target.tagName)) release(); });
  box.addEventListener("change", release);
  window.addEventListener("pointerdown", function (e) { if (!box.contains(e.target)) release(); }, true);

  function keyName(code) { return String(code).replace(/^(Key|Digit)/, "").replace(/([a-z])([A-Z])/g, "$1 $2"); }
  function talking() { return ptt ? held : !muted; }
  function gate() { if (mic) mic.getAudioTracks().forEach(function (t) { t.enabled = talking(); }); }

  function render() {
    put($("out"), "hidden", joined); put($("in"), "hidden", !joined); put(box, "className", joined ? "" : "idle");
    if (!joined) {
      put($("join"), "disabled", joining); put($("join"), "textContent", joining ? "Joining…" : "Join voice");
      put($("why"), "textContent", note || (joining ? "" : "voice chat"));
      return;
    }
    var b = $("mute");
    put(b, "textContent", ptt ? (held ? "Talking" : "Hold to talk") : (muted ? "Unmute" : "Mute") + " (" + keyName(keys.mute) + ")");
    put(b, "className", ptt ? (held ? "live" : "") : muted ? "off" : "");
    put($("mode"), "textContent", mode === "all" ? "Everyone" : "Nearby");
    put($("ptt"), "value", ptt ? "ptt" : "open");
    ["mute", "talk"].forEach(function (k) { put($("k-" + k), "textContent", binding === k ? "Press a key…" : keyName(keys[k])); });
    var silent = talking() && !ptt && !loudSince && Date.now() - joinedAt > 6000;
    var warn = !wsOk ? "Reconnecting to voice…" : note || (actx && actx.state !== "running" ? "Click anywhere to hear voice"
      : silent ? "No sound from your mic. Try another in Settings." : "");
    put($("note"), "textContent", warn || (ptt ? "Hold " + keyName(keys.talk) + " to talk. " : "") + (mode === "all" ? "Hearing everyone in voice" : "Hearing players within " + FAR + " blocks"));
    put($("note"), "className", warn ? "hint warn" : "hint");

    var who = $("who"), seen = {}, mine = me && pos[me.name.toLowerCase()], n = 0;
    people().forEach(function (r) {
      seen[r.id] = 1; n++;
      var el = who.querySelector('[data-peer="' + r.id + '"]') || row(who, r), c = conns[r.id];
      var p = pos[r.name.toLowerCase()], d = dist(mine, p), st = state(c);
      var where = d == null ? (p ? "other world" : "not in game") : Math.round(d) + " blocks";
      var dot = el.firstChild;
      put(dot, "className", "dot" + (st ? (st === "bad" ? " bad" : "") : mode === "all" ? " near" : d == null || d >= FAR ? "" : d <= NEAR * 2 ? " near" : " far") + (!st && c.loud ? " talk" : ""));
      put(el.querySelector(".hint"), "textContent", c && c.lost ? "reconnecting…" : st === "bad" ? "can't connect, retrying" : st ? "connecting…" : (r.muted ? "muted, " : "") + where);
    });
    Array.prototype.slice.call(who.children).forEach(function (el) { if (!seen[el.dataset.peer]) el.remove(); });
    put($("none"), "hidden", n > 0);
  }
  // Everyone listed, plus anyone who just dropped off the list but whose audio still runs.
  function people() {
    var l = roster.filter(function (r) { return !me || r.id !== me.id; });
    Object.keys(conns).forEach(function (id) { if (conns[id].lost) l.push({ id: id, name: conns[id].name }); });
    return l;
  }
  function row(who, r) {
    var el = document.createElement("div"); el.className = "p"; el.dataset.peer = r.id;
    el.innerHTML = '<span class="dot"></span><span><b></b><span class="hint"></span></span><input type="range" min="0" max="200" step="5">';
    var nm = r.name, k = nm.toLowerCase(), s = el.querySelector("input");
    el.querySelector("b").textContent = nm;
    s.value = Math.round(vol(nm) * 100); s.title = s.value + "%"; s.setAttribute("aria-label", "Volume of " + nm);
    s.oninput = function () {
      if (Math.abs(s.value - 100) < 8) s.value = 100;
      s.title = s.value + "%";
      if (+s.value === 100) delete vols[k]; else vols[k] = s.value / 100;
      save("mcVoiceVols", JSON.stringify(vols)); applyVolumes();
    };
    who.appendChild(el);
    return el;
  }
  function state(c) { return !c || !c.up ? (c && c.fails > 2 ? "bad" : "wait") : ""; }

  // ── distance → volume ─────────────────────────────────────────────────────
  function dist(a, b) {
    if (!a || !b || a.world !== b.world || a.x == null || b.x == null) return null;
    var dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }
  function vol(name) { var v = vols[String(name).toLowerCase()]; return typeof v === "number" && v >= 0 && v <= 2 ? v : 1; }
  function volumeFor(name) {
    if (mode === "all") return vol(name);
    var d = dist(me && pos[me.name.toLowerCase()], pos[String(name).toLowerCase()]);
    if (d == null || d >= FAR) return 0;
    if (d <= NEAR) return vol(name);
    var t = 1 - (d - NEAR) / (FAR - NEAR);
    return t * t * vol(name);
  }
  function applyVolumes() {
    Object.keys(conns).forEach(function (id) {
      var c = conns[id];
      if (c.gain && actx) c.gain.gain.setTargetAtTime(volumeFor(c.name), actx.currentTime, 0.15);
    });
  }

  // ── joining and the signalling socket ─────────────────────────────────────
  function send(o) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(o)); }

  var joinNo = 0;
  function join(quiet) {
    if (joined || joining) return;
    var no = ++joinNo, saved = load("mcVoiceMic");
    joining = true; note = ""; render();
    if (!navigator.mediaDevices) { joining = false; note = "This browser can't use a microphone here."; render(); return; }
    navigator.mediaDevices.getUserMedia({ audio: micOpts(saved ? { ideal: saved } : null) })
      .then(function (stream) {
        if (no !== joinNo) { stream.getTracks().forEach(function (t) { t.stop(); }); return; }
        actx = actx || new (window.AudioContext || window.webkitAudioContext)();
        actx.onstatechange = render;
        wake();
        joining = false; joined = true; held = false;
        muted = quiet === true || load("mcVoiceMuted") === "1";
        save("mcVoiceOn", Date.now());
        setMic(stream);
        if (quiet === true && !ptt) { note = "You're back in voice, muted."; setTimeout(function () { note = ""; render(); }, 10000); }
        connect();
        render();
      })
      .catch(function (err) {
        if (no !== joinNo) return;
        joining = false; note = micError(err); render();
      });
  }
  function micError(err) {
    var n = err && err.name;
    if (n === "NotAllowedError" && document.featurePolicy && !document.featurePolicy.allowsFeature("microphone"))
      return "This site's settings block the microphone (server permissions policy).";
    if (n === "NotAllowedError" && /system/i.test(String(err.message)))
      return "macOS is blocking Chrome's microphone: System Settings → Privacy & Security → Microphone.";
    if (n === "NotAllowedError") return "Microphone blocked. Allow it in the address bar, then try again.";
    if (n === "NotFoundError") return "No microphone found.";
    if (n === "NotReadableError") return "The microphone is in use by another app.";
    return "Couldn't start the microphone (" + (n || err) + ").";
  }
  // Browsers may hold sound back until the first click or key press on the page.
  function wake() { if (actx && actx.state !== "running" && actx.state !== "closed") actx.resume().catch(function () {}); }
  ["pointerdown", "touchend", "keydown"].forEach(function (ev) { window.addEventListener(ev, function () { if (joined) wake(); }, true); });

  function connect() {
    clearTimeout(wsTimer);
    var w = ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/voice/ws?tab=" + encodeURIComponent(tab) + (muted && !ptt ? "&muted=1" : ""));
    heard = Date.now();
    w.onmessage = function (e) {
      if (w !== ws) return;
      heard = Date.now();
      var m; try { m = JSON.parse(e.data); } catch (x) { return; }
      if (m.t === "hello") {
        me = { id: m.id, name: m.name }; ice = m.ice || []; wsOk = true; wsTries = 0;
        send({ t: "mute", muted: muted && !ptt }); // it may have changed while connecting
        Object.keys(conns).forEach(function (id) { try { conns[id].pc.setConfiguration({ iceServers: ice }); } catch (x) {} });
      }
      else if (m.t === "peers") { roster = m.list || []; syncPeers(); render(); }
      else if (m.t === "left") { drop(m.id); render(); }
      else if (m.t === "signal") { onSignal(m.from, m.data || {}); }
      else if (m.t === "pos") {
        pos = Object.create(null);
        (m.players || []).forEach(function (p) { pos[String(p.name).toLowerCase()] = p; });
        applyVolumes();
        render();
      } else if (m.t === "replaced") { quit(); note = "Voice moved to another tab."; render(); }
    };
    w.onclose = function () { if (w === ws) lostSocket(); };
  }
  // The voices are separate connections: they keep playing while this socket comes back.
  function lostSocket() {
    var w = ws; ws = null; wsOk = false;
    if (w) try { w.close(); } catch (x) {}
    if (!joined) return;
    clearTimeout(wsTimer);
    wsTimer = setTimeout(function () { if (joined && !ws) connect(); }, Math.min(10000, 1000 * Math.pow(2, wsTries++)));
    render();
  }
  window.addEventListener("online", function () { if (joined) { wsTries = 0; lostSocket(); } });

  // ── one connection per other player ───────────────────────────────────────
  // The lower id makes the offers; the other side asks for one ({want}) if it is stuck.
  // gen marks a connection and n an offer, so late messages from an older try are ignored.
  var GRACE = 15000;                 // keep audio this long for someone missing from the list
  function offers(id) { return !!me && me.id < id; }
  function rnd() { return Math.random().toString(36).slice(2, 10); }

  function syncPeers() {
    var ids = {}, names = Object.create(null);
    roster.forEach(function (r) {
      if (!me || r.id === me.id) return;
      ids[r.id] = 1; names[r.name] = r.id;
      if (!conns[r.id]) open(r.id, r.name); else conns[r.id].lost = 0;
    });
    Object.keys(conns).forEach(function (id) {
      if (ids[id]) return;
      if (names[conns[id].name]) drop(id);               // same player, new tab
      else if (!conns[id].lost) conns[id].lost = Date.now();
    });
  }

  function open(id, name, gen) {
    var old = conns[id]; if (old) close(old);
    var pc = new RTCPeerConnection({ iceServers: ice });
    var c = conns[id] = { pc: pc, name: name, gen: gen || (offers(id) ? rnd() : null), n: 0, up: false, lost: 0,
      fails: old ? old.fails : 0, tried: Date.now(), bad: 0, gain: null, audio: null, loud: false };
    mic.getAudioTracks().forEach(function (t) { pc.addTrack(t, mic); });
    pc.onicecandidate = function (e) { if (e.candidate) send({ t: "signal", to: id, data: { gen: c.gen, ice: e.candidate } }); };
    pc.ontrack = function (e) {
      if (c.gain) return;
      var stream = e.streams[0] || new MediaStream([e.track]);
      // Chrome only feeds a remote WebRTC stream into Web Audio while a media
      // element is also playing it: keep a muted one attached.
      c.audio = new Audio(); c.audio.muted = true; c.audio.srcObject = stream; c.audio.play().catch(function () {});
      c.src = actx.createMediaStreamSource(stream);
      c.an = actx.createAnalyser(); c.an.fftSize = 512; c.src.connect(c.an);
      c.gain = actx.createGain();
      c.gain.gain.value = volumeFor(c.name);
      c.src.connect(c.gain); c.gain.connect(actx.destination);
    };
    pc.onconnectionstatechange = function () {
      if (conns[id] !== c) return;
      var s = pc.connectionState;
      c.up = s === "connected";
      if (c.up) { c.fails = 0; c.bad = 0; }
      else if (s === "failed") { c.bad = 1; retry(id); }
      else if (s === "disconnected") c.bad = Date.now();
      render();
    };
    if (offers(id)) offer(id, c, false);
    return c;
  }

  function offer(id, c, restart) {
    var n = ++c.n;
    c.tried = Date.now();
    c.pc.createOffer(restart ? { iceRestart: true } : undefined)
      .then(function (o) { return c.n === n ? c.pc.setLocalDescription(o) : null; })
      .then(function () { if (conns[id] === c && c.n === n) send({ t: "signal", to: id, data: { gen: c.gen, n: n, sdp: c.pc.localDescription } }); })
      .catch(function () {});
  }

  // Not connected: first try new network paths, then start that connection over.
  function retry(id) {
    var c = conns[id];
    if (!c || c.up || !wsOk || c.lost || Date.now() - c.tried < 3000) return;
    c.tried = Date.now(); c.fails++;
    if (!offers(id)) send({ t: "signal", to: id, data: { want: c.gen || "new" } });
    else if (c.fails % 2) offer(id, c, true);
    else open(id, c.name);
  }

  function onSignal(from, data) {
    var c = conns[from], r = roster.find(function (x) { return x.id === from; });
    if (!r) return;
    if (data.want) {
      if (!offers(from) || (c && Date.now() - c.tried < 2000)) return;
      if (!c || c.gen !== data.want) open(from, r.name);
      else offer(from, c, true);
      return;
    }
    if (data.sdp && data.sdp.type === "offer") {
      if (offers(from)) return;
      if (!c || !data.gen || c.gen !== data.gen) {       // a connection we don't have yet
        if (!c || c.gen || c.pc.remoteDescription) c = open(from, r.name, data.gen); else c.gen = data.gen || null;
      }
      c.tried = Date.now();
      var pc = c.pc;
      pc.setRemoteDescription(data.sdp).then(function () { return pc.createAnswer(); })
        .then(function (a) { return pc.setLocalDescription(a); })
        .then(function () { if (conns[from] === c) send({ t: "signal", to: from, data: { gen: c.gen, n: data.n, sdp: pc.localDescription } }); })
        .catch(function () {});
      return;
    }
    if (!c || (data.gen && data.gen !== c.gen)) return;
    if (data.sdp) { if (data.n == null || data.n === c.n) c.pc.setRemoteDescription(data.sdp).catch(function () {}); }
    else if (data.ice) c.pc.addIceCandidate(data.ice).catch(function () {});
  }

  function close(c) {
    c.pc.onconnectionstatechange = c.pc.onicecandidate = c.pc.ontrack = null;
    try { c.pc.close(); } catch (x) {}
    [c.src, c.an, c.gain].forEach(function (a) { if (a) try { a.disconnect(); } catch (x) {} });
    if (c.audio) c.audio.srcObject = null;
  }
  function drop(id) { if (conns[id]) { close(conns[id]); delete conns[id]; } }

  var saved = 0;
  setInterval(function () {
    if (!joined) return;
    var now = Date.now();
    if (now - saved > 5000) { saved = now; save("mcVoiceOn", now); }
    if (ws && now - heard > 25000) lostSocket();         // the server speaks at least every ~8 s
    Object.keys(conns).forEach(function (id) {
      var c = conns[id];
      if (c.lost && (now - c.lost > GRACE) && wsOk) { drop(id); return; }
      if (c.up && c.pc.connectionState === "connected") return;
      if (c.up) { c.up = false; c.bad = 1; }              // it ended without telling us
      // 3 s to recover by itself, 8 s for a new try, then slower while it keeps failing.
      var wait = c.bad > 1 ? (now - c.bad > 3000 ? 3000 : Infinity) : c.gen || c.fails ? Math.min(30000, 8000 * Math.max(1, c.fails - 1)) : 4000;
      if (now - c.tried > wait) { if (c.bad > 1) c.bad = 1; retry(id); }
    });
    render();
  }, 1000);

  // ── microphone: picker, level meter, speaking rings ───────────────────────
  function micOpts(deviceId) {
    var o = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
    if (deviceId) o.deviceId = deviceId;
    return o;
  }
  var micSrc = null, micAn = null, meterTimer = null, loudSince = 0, joinedAt = 0;
  function setMic(s) {
    var t = s.getAudioTracks()[0], old = mic;
    mic = s; gate();
    Object.keys(conns).forEach(function (id) {
      conns[id].pc.getSenders().forEach(function (sn) { if (!sn.track || sn.track.kind === "audio") sn.replaceTrack(t).catch(function () {}); });
    });
    if (old) old.getTracks().forEach(function (x) { x.onended = null; x.stop(); });
    t.onended = function () {                             // unplugged: fall back to the default mic
      if (mic !== s) return;
      note = "Your microphone was disconnected."; render();
      useMic(null);
    };
    if (micSrc) micSrc.disconnect();
    micAn = micAn || actx.createAnalyser(); micAn.fftSize = 512;
    micSrc = actx.createMediaStreamSource(s); micSrc.connect(micAn);
    joinedAt = Date.now(); loudSince = 0;
    if (!meterTimer) meterTimer = setInterval(meter, 100);
    listMics();
  }
  var buf = new Float32Array(512);
  function level(an) {
    an.getFloatTimeDomainData(buf);
    var sum = 0; for (var i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
    return Math.sqrt(sum / buf.length);
  }
  function meter() {
    if (!joined || !micAn) { clearInterval(meterTimer); meterTimer = null; return; }
    var l = talking() ? level(micAn) : 0;
    if (l > 0.01) loudSince = Date.now();
    $("lvl").firstChild.style.width = Math.min(100, l * 500) + "%";
    Object.keys(conns).forEach(function (id) {
      var c = conns[id], el = box.querySelector('[data-peer="' + id + '"] .dot');
      c.loud = !!(c.an && level(c.an) > 0.01);
      if (el) el.classList.toggle("talk", c.up && c.loud);
    });
  }
  function listMics() {
    navigator.mediaDevices.enumerateDevices().then(function (ds) {
      var cur = mic && mic.getAudioTracks()[0] && mic.getAudioTracks()[0].getSettings().deviceId, sel = $("dev");
      sel.textContent = "";
      ds.filter(function (d) { return d.kind === "audioinput"; }).forEach(function (d, i) {
        sel.add(new Option(d.label || "Microphone " + (i + 1), d.deviceId, false, d.deviceId === cur));
      });
    }).catch(function () {});
  }
  if (navigator.mediaDevices && navigator.mediaDevices.addEventListener)
    navigator.mediaDevices.addEventListener("devicechange", function () { if (joined) listMics(); });
  function useMic(deviceId) {
    var no = joinNo;
    navigator.mediaDevices.getUserMedia({ audio: micOpts(deviceId ? { exact: deviceId } : null) }).then(function (s) {
      if (!joined || no !== joinNo) { s.getTracks().forEach(function (t) { t.stop(); }); return; }
      if (deviceId) { save("mcVoiceMic", deviceId); note = ""; }
      else { note = "Your microphone was disconnected. Now using another one."; setTimeout(function () { note = ""; render(); }, 8000); }
      setMic(s); render();
    }).catch(function (e) { if (joined) { note = micError(e); listMics(); render(); } });
  }

  // ── controls ──────────────────────────────────────────────────────────────
  function toggleMute() {
    muted = !muted; save("mcVoiceMuted", muted ? "1" : null);
    gate(); send({ t: "mute", muted: muted }); render();
  }
  var relTimer = null;
  function hold(on) {
    clearTimeout(relTimer);
    if (on && ptt && joined) { if (!held) { held = true; gate(); render(); } }
    else if (held) relTimer = setTimeout(function () { held = false; gate(); render(); }, 200); // don't clip the last word
  }
  $("join").onclick = function () { join(); };
  $("leave").onclick = function () { save("mcVoiceOn", null); send({ t: "leave" }); quit(); render(); };
  $("mute").onclick = function () { if (!ptt) toggleMute(); };
  $("mute").addEventListener("pointerdown", function (e) { if (ptt) { try { this.setPointerCapture(e.pointerId); } catch (x) {} hold(true); } });
  ["pointerup", "pointercancel", "lostpointercapture"].forEach(function (ev) { $("mute").addEventListener(ev, function () { hold(false); }); });
  $("mute").addEventListener("contextmenu", function (e) { e.preventDefault(); });
  $("mode").onclick = function () { mode = mode === "all" ? "near" : "all"; save("mcVoiceMode", mode); applyVolumes(); render(); };
  $("dev").onchange = function () { useMic(this.value); };
  $("ptt").onchange = function () {
    ptt = this.value === "ptt"; save("mcVoiceTalk", ptt ? "ptt" : null);
    clearTimeout(relTimer); held = false; gate(); send({ t: "mute", muted: muted && !ptt }); render();
  };

  // Keys count only while the game holds the mouse: in chat and menus it lets go, so typing "m" never mutes.
  var binding = null;
  ["mute", "talk"].forEach(function (k) { $("k-" + k).onclick = function () { binding = binding === k ? null : k; render(); }; });
  window.addEventListener("keydown", function (e) {
    if (binding) {
      e.preventDefault(); e.stopImmediatePropagation();
      if (e.code && e.code !== "Escape" && keys[binding === "mute" ? "talk" : "mute"] !== e.code) {
        keys[binding] = e.code; save(binding === "mute" ? "mcVoiceKeyMute" : "mcVoiceKeyTalk", e.code);
      }
      binding = null; render(); return;
    }
    if (e.repeat || !document.pointerLockElement) return;
    // C cloaks the Quinjet. The game keeps that key to itself, so it goes by way of the panel.
    if (e.code === "KeyC" && !e.ctrlKey && !e.metaKey && location.pathname.indexOf("/26") === 0) fetch("/voice/key", { method: "POST", credentials: "same-origin" }).catch(function () {});
    if (!joined) return;
    if (ptt) { if (e.code === keys.talk) hold(true); }
    else if (e.code === keys.mute) toggleMute();
  }, true);
  window.addEventListener("keyup", function (e) { if (e.code === keys.talk) hold(false); }, true);
  window.addEventListener("blur", function () { hold(false); });
  document.addEventListener("pointerlockchange", function () { if (!document.pointerLockElement) hold(false); });

  function quit() {
    joined = joining = false; joinNo++; clearTimeout(wsTimer); clearTimeout(relTimer);
    Object.keys(conns).forEach(drop);
    var w = ws; ws = null; wsOk = false; if (w) try { w.close(); } catch (x) {}
    if (mic) mic.getTracks().forEach(function (t) { t.onended = null; t.stop(); });
    if (micSrc) { micSrc.disconnect(); micSrc = null; }
    mic = null; roster = []; pos = Object.create(null); me = null; held = false; note = ""; wsTries = 0;
  }

  render();
  // In voice when the page last closed, and the microphone is already allowed: join again.
  // A reload carries on as before; after 10 minutes away the microphone starts muted.
  var was = +load("mcVoiceOn", 0);
  if (was && navigator.permissions)
    navigator.permissions.query({ name: "microphone" }).then(function (p) { if (p.state === "granted") join(Date.now() - was > 600000); }).catch(function () {});
})();
