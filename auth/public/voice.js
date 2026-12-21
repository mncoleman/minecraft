// Voice overlay for the 26 browser client (see auth/src/voice.ts).
// A small panel in the bottom-left corner: "Join voice" asks for the microphone,
// then every other player in voice is heard. Default: everyone at full volume.
// "Nearby" mode: volume follows in-game distance (same world only). Audio goes
// peer to peer over WebRTC.
(function () {
  "use strict";
  if (window.__mcVoice) return;
  window.__mcVoice = true;

  var NEAR = 6, FAR = 40;            // nearby mode: full volume within NEAR blocks, silent past FAR
  // "all" (default): everyone in voice at full volume, any distance or world.
  // "near": proximity chat. Each listener picks for themselves; remembered per browser.
  var mode = "all";
  try { if (localStorage.getItem("mcVoiceMode") === "near") mode = "near"; } catch (x) {}
  var ws = null, me = null, ice = [], mic = null, muted = false, joined = false;
  var actx = null;
  var conns = {};                    // peer id -> { pc, name, gain, audio, makingOffer }
  var roster = [];                   // [{id, name, muted}]
  var pos = {};                      // lower-case name -> {world, x, y, z}

  // ── UI ────────────────────────────────────────────────────────────────────
  var css = document.createElement("style");
  css.textContent =
    "#mcv{position:fixed;right:10px;bottom:10px;z-index:2147483000;font:12px/1.3 system-ui,-apple-system,sans-serif;color:#eee;" +
    "background:rgba(0,0,0,.55);border:1px solid rgba(255,255,255,.15);border-radius:8px;padding:6px 8px;user-select:none;max-width:220px}" +
    "#mcv button{font:inherit;color:#fff;background:#2f6f4f;border:0;border-radius:5px;padding:4px 8px;cursor:pointer;margin-right:4px}" +
    "#mcv button.off{background:#6b2f2f}#mcv button.ghost{background:rgba(255,255,255,.12)}" +
    "#mcv .who{margin-top:4px;opacity:.9}#mcv .who div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}" +
    "#mcv .dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;background:#666}" +
    "#mcv .dot.near{background:#5c5}#mcv .dot.far{background:#cc5}#mcv .hint{opacity:.7;font-size:11px}";
  document.head.appendChild(css);
  var box = document.createElement("div");
  box.id = "mcv";
  box.innerHTML = '<button id="mcv-join">Join voice</button><span class="hint">voice chat</span>';
  function mount() { if (!box.isConnected) document.body.appendChild(box); }
  if (document.body) mount(); else document.addEventListener("DOMContentLoaded", mount);
  // Clicks on the panel must not reach the game (it grabs the pointer on click).
  ["mousedown", "mouseup", "click", "pointerdown"].forEach(function (ev) {
    box.addEventListener(ev, function (e) { e.stopPropagation(); });
  });

  function render() {
    if (!joined) {
      box.innerHTML = '<button id="mcv-join">Join voice</button><span class="hint">voice chat</span>';
      box.querySelector("#mcv-join").onclick = join;
      return;
    }
    var others = roster.filter(function (r) { return !me || r.id !== me.id; });
    var mine = me && pos[me.name.toLowerCase()];
    var rows = others.map(function (r) {
      var p = pos[r.name.toLowerCase()], d = dist(mine, p);
      var cls = mode === "all" ? "near" : d == null ? "" : d <= NEAR * 2 ? "near" : d < FAR ? "far" : "";
      var where = d == null ? (p ? "other world" : "not in game") : Math.round(d) + " blocks";
      return '<div><span class="dot ' + cls + '"></span>' + esc(r.name) + (r.muted ? " (muted)" : "") + ' <span class="hint">' + where + "</span></div>";
    }).join("");
    box.innerHTML =
      '<button id="mcv-mute" class="' + (muted ? "off" : "") + '">' + (muted ? "Unmute" : "Mute") + "</button>" +
      '<button id="mcv-mode" class="ghost" title="Switch between hearing everyone and only nearby players">' + (mode === "all" ? "Everyone" : "Nearby") + "</button>" +
      '<button id="mcv-leave" class="ghost">Leave</button>' +
      '<div class="hint">' + (mode === "all" ? "Hearing everyone in voice" : "Hearing players within " + FAR + " blocks") + "</div>" +
      '<div class="who">' + (rows || '<span class="hint">Nobody else in voice yet</span>') + "</div>";
    box.querySelector("#mcv-mute").onclick = toggleMute;
    box.querySelector("#mcv-leave").onclick = leave;
    box.querySelector("#mcv-mode").onclick = toggleMode;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  // ── distance → volume ─────────────────────────────────────────────────────
  function dist(a, b) {
    if (!a || !b || a.world !== b.world || a.x == null || b.x == null) return null;
    var dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z;
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }
  function volumeFor(name) {
    if (mode === "all") return 1;
    var d = dist(me && pos[me.name.toLowerCase()], pos[String(name).toLowerCase()]);
    if (d == null || d >= FAR) return 0;
    if (d <= NEAR) return 1;
    var t = 1 - (d - NEAR) / (FAR - NEAR);
    return t * t;
  }
  function applyVolumes() {
    Object.keys(conns).forEach(function (id) {
      var c = conns[id];
      if (c.gain && actx) c.gain.gain.setTargetAtTime(volumeFor(c.name), actx.currentTime, 0.15);
    });
  }

  // ── signalling ────────────────────────────────────────────────────────────
  function send(o) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(o)); }

  function join() {
    if (joined) return;
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      .then(function (stream) {
        mic = stream;
        actx = actx || new (window.AudioContext || window.webkitAudioContext)();
        actx.resume();
        joined = true;
        connect();
        render();
      })
      .catch(function (err) {
        var n = err && err.name, why;
        if (n === "NotAllowedError" && document.featurePolicy && !document.featurePolicy.allowsFeature("microphone"))
          why = "This site's settings block the microphone (server permissions policy).";
        else if (n === "NotAllowedError" && /system/i.test(String(err.message)))
          why = "macOS is blocking Chrome's microphone: System Settings → Privacy & Security → Microphone.";
        else if (n === "NotAllowedError") why = "Microphone blocked. Allow it in the address bar, then try again.";
        else if (n === "NotFoundError") why = "No microphone found.";
        else if (n === "NotReadableError") why = "The microphone is in use by another app.";
        else why = "Couldn't start the microphone (" + (n || err) + ").";
        box.innerHTML = '<button id="mcv-join">Join voice</button><span class="hint">' + esc(why) + "</span>";
        box.querySelector("#mcv-join").onclick = join;
      });
  }

  function connect() {
    ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/voice/ws");
    ws.onmessage = function (e) {
      var m; try { m = JSON.parse(e.data); } catch (x) { return; }
      if (m.t === "hello") { me = { id: m.id, name: m.name }; ice = m.ice || []; }
      else if (m.t === "peers") { roster = m.list || []; syncPeers(); render(); }
      else if (m.t === "signal") { onSignal(m.from, m.data); }
      else if (m.t === "pos") {
        pos = {};
        (m.players || []).forEach(function (p) { pos[String(p.name).toLowerCase()] = p; });
        applyVolumes();
        render();
      } else if (m.t === "replaced") { joined = false; teardown(); render(); }
    };
    ws.onclose = function () {
      Object.keys(conns).forEach(drop);
      if (joined) setTimeout(function () { if (joined) connect(); }, 3000); // reconnect
    };
  }

  function syncPeers() {
    var ids = {};
    roster.forEach(function (r) {
      if (!me || r.id === me.id) return;
      ids[r.id] = 1;
      if (!conns[r.id]) open(r.id, r.name, me.id < r.id); // the lower id makes the offer
      else conns[r.id].name = r.name;
    });
    Object.keys(conns).forEach(function (id) { if (!ids[id]) drop(id); });
  }

  function open(id, name, offerer) {
    var pc = new RTCPeerConnection({ iceServers: ice });
    var c = conns[id] = { pc: pc, name: name, gain: null, audio: null };
    mic.getAudioTracks().forEach(function (t) { pc.addTrack(t, mic); });
    pc.onicecandidate = function (e) { if (e.candidate) send({ t: "signal", to: id, data: { ice: e.candidate } }); };
    pc.ontrack = function (e) {
      if (c.gain) return;
      var stream = e.streams[0] || new MediaStream([e.track]);
      // Chrome only feeds a remote WebRTC stream into Web Audio while a media
      // element is also playing it: keep a muted one attached.
      c.audio = new Audio(); c.audio.muted = true; c.audio.srcObject = stream; c.audio.play().catch(function () {});
      var src = actx.createMediaStreamSource(stream);
      c.gain = actx.createGain();
      c.gain.gain.value = volumeFor(c.name);
      src.connect(c.gain); c.gain.connect(actx.destination);
    };
    pc.onconnectionstatechange = function () {
      if (pc.connectionState === "failed") { drop(id); setTimeout(syncPeers, 2000); }
    };
    if (offerer) {
      pc.createOffer().then(function (o) { return pc.setLocalDescription(o); })
        .then(function () { send({ t: "signal", to: id, data: { sdp: pc.localDescription } }); });
    }
  }

  function onSignal(from, data) {
    var c = conns[from];
    if (!c) { var r = roster.find(function (x) { return x.id === from; }); if (!r) return; open(from, r.name, false); c = conns[from]; }
    var pc = c.pc;
    if (data.sdp) {
      pc.setRemoteDescription(data.sdp).then(function () {
        if (data.sdp.type === "offer") {
          return pc.createAnswer().then(function (a) { return pc.setLocalDescription(a); })
            .then(function () { send({ t: "signal", to: from, data: { sdp: pc.localDescription } }); });
        }
      }).catch(function () {});
    } else if (data.ice) {
      pc.addIceCandidate(data.ice).catch(function () {});
    }
  }

  function drop(id) {
    var c = conns[id]; if (!c) return;
    try { c.pc.close(); } catch (x) {}
    if (c.gain) try { c.gain.disconnect(); } catch (x) {}
    if (c.audio) c.audio.srcObject = null;
    delete conns[id];
  }

  function toggleMute() {
    muted = !muted;
    if (mic) mic.getAudioTracks().forEach(function (t) { t.enabled = !muted; });
    send({ t: "mute", muted: muted });
    render();
  }

  function toggleMode() {
    mode = mode === "all" ? "near" : "all";
    try { localStorage.setItem("mcVoiceMode", mode); } catch (x) {}
    applyVolumes();
    render();
  }

  function teardown() {
    Object.keys(conns).forEach(drop);
    if (ws) { var w = ws; ws = null; try { w.close(); } catch (x) {} }
    if (mic) mic.getTracks().forEach(function (t) { t.stop(); });
    mic = null; roster = []; me = null; muted = false;
  }
  function leave() { joined = false; teardown(); render(); }

  render();
})();
