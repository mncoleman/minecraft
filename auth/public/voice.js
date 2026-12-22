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
    "#mcv .dot.near{background:#5c5}#mcv .dot.far{background:#cc5}#mcv .hint{opacity:.7;font-size:11px}" +
    "#mcv .dot.talk{box-shadow:0 0 0 2px #7f7}#mcv-mic{margin-top:6px;display:none}#mcv-mic.on{display:block}" +
    "#mcv-lvl{height:5px;background:rgba(255,255,255,.15);border-radius:3px;overflow:hidden;margin:3px 0}" +
    "#mcv-lvl i{display:block;height:100%;width:0;background:#5c5;transition:width .08s}" +
    "#mcv-dev{font:inherit;width:100%;color:#eee;background:rgba(0,0,0,.5);border:1px solid rgba(255,255,255,.2);border-radius:4px}" +
    "#mcv .warn{color:#fc6}";
  document.head.appendChild(css);
  var box = document.createElement("div");
  box.id = "mcv";
  var main = document.createElement("div");
  var micBox = document.createElement("div");
  micBox.id = "mcv-mic";
  micBox.innerHTML = '<div class="hint" id="mcv-mic-l">Your mic</div><div id="mcv-lvl"><i></i></div><select id="mcv-dev" title="Microphone"></select>';
  box.appendChild(main); box.appendChild(micBox);
  main.innerHTML = '<button id="mcv-join">Join voice</button><span class="hint">voice chat</span>';
  function mount() { if (!box.isConnected) document.body.appendChild(box); }
  if (document.body) mount(); else document.addEventListener("DOMContentLoaded", mount);
  // Clicks on the panel must not reach the game (it grabs the pointer on click).
  ["mousedown", "mouseup", "click", "pointerdown"].forEach(function (ev) {
    box.addEventListener(ev, function (e) { e.stopPropagation(); });
  });

  function render() {
    if (!joined) {
      main.innerHTML = '<button id="mcv-join">Join voice</button><span class="hint">voice chat</span>';
      main.querySelector("#mcv-join").onclick = join;
      micBox.className = "";
      return;
    }
    var others = roster.filter(function (r) { return !me || r.id !== me.id; });
    var mine = me && pos[me.name.toLowerCase()];
    var rows = others.map(function (r) {
      var p = pos[r.name.toLowerCase()], d = dist(mine, p);
      var cls = mode === "all" ? "near" : d == null ? "" : d <= NEAR * 2 ? "near" : d < FAR ? "far" : "";
      var where = d == null ? (p ? "other world" : "not in game") : Math.round(d) + " blocks";
      return '<div data-peer="' + esc(r.id) + '"><span class="dot ' + cls + '"></span>' + esc(r.name) + (r.muted ? " (muted)" : "") + ' <span class="hint">' + where + "</span></div>";
    }).join("");
    micBox.className = "on";
    main.innerHTML =
      '<button id="mcv-mute" class="' + (muted ? "off" : "") + '">' + (muted ? "Unmute" : "Mute") + "</button>" +
      '<button id="mcv-mode" class="ghost" title="Switch between hearing everyone and only nearby players">' + (mode === "all" ? "Everyone" : "Nearby") + "</button>" +
      '<button id="mcv-leave" class="ghost">Leave</button>' +
      '<div class="hint">' + (mode === "all" ? "Hearing everyone in voice" : "Hearing players within " + FAR + " blocks") + "</div>" +
      '<div class="who">' + (rows || '<span class="hint">Nobody else in voice yet</span>') + "</div>";
    main.querySelector("#mcv-mute").onclick = toggleMute;
    main.querySelector("#mcv-leave").onclick = leave;
    main.querySelector("#mcv-mode").onclick = toggleMode;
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
    var saved = null; try { saved = localStorage.getItem("mcVoiceMic"); } catch (x) {}
    navigator.mediaDevices.getUserMedia({ audio: micOpts(saved ? { ideal: saved } : null) })
      .then(function (stream) {
        mic = stream;
        actx = actx || new (window.AudioContext || window.webkitAudioContext)();
        actx.resume();
        joined = true;
        hookMeter();
        listMics();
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
        main.innerHTML = '<button id="mcv-join">Join voice</button><span class="hint">' + esc(why) + "</span>";
        main.querySelector("#mcv-join").onclick = join;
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
      c.an = actx.createAnalyser(); c.an.fftSize = 512; src.connect(c.an);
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

  // ── microphone: picker, level meter, speaking rings ───────────────────────
  function micOpts(deviceId) {
    var o = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
    if (deviceId) o.deviceId = deviceId;
    return o;
  }
  var micAn = null, meterTimer = null, loudSince = 0, joinedAt = 0;
  function hookMeter() {
    micAn = actx.createAnalyser(); micAn.fftSize = 512;
    actx.createMediaStreamSource(mic).connect(micAn);
    joinedAt = Date.now(); loudSince = 0;
    if (!meterTimer) meterTimer = setInterval(meter, 100);
  }
  var buf = new Float32Array(512);
  function level(an) {
    an.getFloatTimeDomainData(buf);
    var sum = 0; for (var i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
    return Math.sqrt(sum / buf.length);
  }
  function meter() {
    if (!joined || !micAn) { clearInterval(meterTimer); meterTimer = null; return; }
    var l = muted ? 0 : level(micAn);
    if (l > 0.01) loudSince = Date.now();
    var bar = micBox.querySelector("#mcv-lvl i");
    if (bar) bar.style.width = Math.min(100, l * 500) + "%";
    var lab = micBox.querySelector("#mcv-mic-l");
    var silent = !muted && !loudSince && Date.now() - joinedAt > 6000;
    if (lab) { lab.className = silent ? "hint warn" : "hint"; lab.textContent = silent ? "No sound from this mic. Try another one:" : "Your mic"; }
    Object.keys(conns).forEach(function (id) {
      var c = conns[id], el = main.querySelector('[data-peer="' + id + '"] .dot');
      if (c.an && el) el.classList.toggle("talk", level(c.an) > 0.01);
    });
  }
  function listMics() {
    navigator.mediaDevices.enumerateDevices().then(function (ds) {
      var cur = mic && mic.getAudioTracks()[0] && mic.getAudioTracks()[0].getSettings().deviceId;
      var sel = micBox.querySelector("#mcv-dev");
      sel.innerHTML = ds.filter(function (d) { return d.kind === "audioinput"; }).map(function (d, i) {
        return '<option value="' + esc(d.deviceId) + '"' + (d.deviceId === cur ? " selected" : "") + ">" + esc(d.label || "Microphone " + (i + 1)) + "</option>";
      }).join("");
      sel.onchange = function () { useMic(sel.value); };
    });
  }
  if (navigator.mediaDevices && navigator.mediaDevices.addEventListener)
    navigator.mediaDevices.addEventListener("devicechange", function () { if (joined) listMics(); });
  function useMic(deviceId) {
    navigator.mediaDevices.getUserMedia({ audio: micOpts({ exact: deviceId }) }).then(function (s) {
      var t = s.getAudioTracks()[0];
      t.enabled = !muted;
      Object.keys(conns).forEach(function (id) {
        conns[id].pc.getSenders().forEach(function (sn) { if (!sn.track || sn.track.kind === "audio") sn.replaceTrack(t); });
      });
      if (mic) mic.getTracks().forEach(function (x) { x.stop(); });
      mic = s;
      try { localStorage.setItem("mcVoiceMic", deviceId); } catch (x) {}
      hookMeter();
      listMics();
    }).catch(function () { listMics(); });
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
