// Streaming voice: the mic is sent to the server as 16 kHz PCM while the caller talks, and the
// reply comes back one sentence at a time. The server hears interruptions and sends "stop";
// playback is cut at once. Needs a long-lived server (WebSocket), not a serverless host.

window.StreamVoice = (() => {
  const RATE = 16000, LEAD_S = 0.12;      // sound kept in hand, so that a piece that comes late leaves no hole
  let ws, ctx, src, proc, mute, stream, queue = [], player = null, out = null, playAt = 0, live = new Set(), generation = 0, spoken = 0, quiet = null, micLevel = 0, tap = null, heardBack = null, calls = 0;

  async function start(callId, h) {
    const mine = ++calls;
    spoken = 0; quiet = null;
    unlock();
    // The microphone first: opening it resets the sound device, and a welcome that was already playing broke up.
    // no automatic volume: it turns a television up whenever the caller is quiet, and the server tells them apart by loudness
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: false, channelCount: 1 } });
    ctx = new AudioContext();
    await ctx.audioWorklet.addModule("/static/pcm-worklet.js");   // capture and downsample off the main thread
    if (mine !== calls) { stream.getTracks().forEach((t) => t.stop()); ctx.close(); throw new Error("hung up"); }      // while the browser was asking for the microphone
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/calls/${callId}/stream`);
    ws.binaryType = "arraybuffer";
    await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error("stream unavailable")); });
    ws.send(JSON.stringify({ type: "auth", state: h.state, pcm: !!out, voice: h.voice }));   // the encrypted call state: proves this client owns the call
    ws.onclose = (ev) => h.onClose && h.onClose(ev.code);
    ws.onmessage = (m) => {
      const ev = JSON.parse(m.data);
      if (ev.type === "audio") enqueue(ev, h);
      else if (ev.type === "stop") { cut(); h.onBargeIn && h.onBargeIn(); }
      else h.onEvent && h.onEvent(ev);
    };
    src = ctx.createMediaStreamSource(stream);
    proc = new AudioWorkletNode(ctx, "pcm-capture", { processorOptions: { mode: "pcm16", targetRate: RATE } });
    mute = ctx.createGain(); mute.gain.value = 0;                // the node writes silence; this keeps the graph pulled
    src.connect(proc); proc.connect(mute); mute.connect(ctx.destination);
    proc.port.onmessage = (ev) => { if (ws.readyState === 1) ws.send(ev.data); micLevel = loud(ev.data); };
  }

  // how loud a block of 16-bit samples is, 0 to 1
  function loud(data) {
    const v = new Int16Array(data.buffer || data);
    let sum = 0;
    for (let i = 0; i < v.length; i += 4) sum += v[i] * v[i];
    return v.length ? Math.min(1, (Math.sqrt(sum / (v.length / 4)) / 32768) * 7) : 0;
  }
  // muted: the microphone sends silence; the call and HaanJi's voice go on
  const setMute = (off) => { if (stream) stream.getAudioTracks().forEach((t) => { t.enabled = !off; }); };

  // The sound output, opened inside the tap on "Call": a browser may refuse sound that starts later.
  function unlock() {
    if (out) return;
    try { out = new AudioContext({ sampleRate: 24000 }); } catch (_) { out = null; return; }
    try { tap = out.createAnalyser(); tap.fftSize = 512; heardBack = new Float32Array(512); tap.connect(out.destination); } catch (_) { tap = null; }   // measures HaanJi's own voice for the wave
    try { out.resume(); } catch (_) {}
  }

  if (document.addEventListener) document.addEventListener("pointerdown", () => { if (out && out.state !== "running") out.resume(); });     // a sound output the browser held back

  const bytes = (b64) => { const raw = atob(b64), v = new Uint8Array(raw.length); for (let i = 0; i < raw.length; i++) v[i] = raw.charCodeAt(i); return v; };

  // Every sentence, whole or in pieces, goes on one timeline, in the order it came.
  function enqueue(ev, h) {
    if (!ev.audio_b64 && !ev.text) return;
    const item = { gen: generation, mark: ev.mark };
    if (!ev.audio_b64) item.text = ev.text;
    else if (ev.codec === "pcm24") item.pcm = ev.audio_b64;
    else {
      item.src = `data:audio/${ev.codec === "mp3" ? "mpeg" : ev.codec};base64,${ev.audio_b64}`;
      if (out && out.decodeAudioData) {
        item.wait = true;
        out.decodeAudioData(bytes(ev.audio_b64).buffer).then((b) => { item.buf = b; }, () => {}).then(() => { item.wait = false; if (item.gen === generation) next(h); });
      }
    }
    queue.push(item);
    next(h);
  }

  function next(h) {
    while (queue.length) {
      const item = queue[0];
      if (item.gen !== generation) { queue.shift(); continue; }
      if (item.wait || (player && !player.pieces)) return;          // still being unpacked, or another player is speaking
      if (item.pcm || item.buf) {
        queue.shift();
        if (!player) {
          spoken++; playAt = 0;
          player = { pieces: true, pause: () => { for (const s of live) { s.onended = null; try { s.stop(); } catch (_) {} } live.clear(); } };
        }
        playPiece(item, h);
        continue;
      }
      if (player) return;                                           // its turn comes when the timeline is empty
      queue.shift(); spoken++;
      const turn = generation, go = () => { if (turn === generation) { ack(item.mark); player = null; next(h); idle(h); } };
      if (item.text) {                 // no server audio for this sentence: the browser voice says it, in its place
        player = { pause: () => window.speechSynthesis && speechSynthesis.cancel() };
        if (h.onText) h.onText(item.text, go); else go();
      } else {
        player = new Audio(item.src);
        player.onended = go;
        player.play().catch(go);
      }
      return;
    }
  }

  function idle(h) {
    if (player || queue.length) return;
    ack("all");
    if (quiet) { const f = quiet; quiet = null; f(); return; }
    h.onIdle && h.onIdle();
  }

  // each piece starts exactly where the one before it ends, so the joins cannot be heard
  function playPiece(item, h) {
    let buf = item.buf;
    if (!buf) {
      const v = new DataView(bytes(item.pcm).buffer), n = v.byteLength >> 1;
      buf = out.createBuffer(1, Math.max(1, n), 24000);
      const data = buf.getChannelData(0);
      for (let i = 0; i < n; i++) data[i] = v.getInt16(2 * i, true) / 32768;
    }
    if (out.state !== "running") out.resume();
    const s = out.createBufferSource();
    s.buffer = buf; s.connect(tap || out.destination);
    playAt = Math.max(playAt, out.currentTime + (live.size ? 0.02 : LEAD_S));
    s.start(playAt); playAt += buf.duration;
    live.add(s);
    s.onended = () => { live.delete(s); ack(item.mark); if (!live.size) { player = null; next(h); idle(h); } };
  }

  function ack(seq) {
    if (seq != null && ws && ws.readyState === 1) ws.send(JSON.stringify({ type: "played", seq }));
  }

  function cut() { generation++; queue = []; if (player) { player.pause(); player = null; } }

  const isOpen = () => !!ws && ws.readyState === 1;
  function keypad(digits) { cut(); if (isOpen()) ws.send(JSON.stringify({ type: "keypad", digits })); }
  function say(text) { cut(); if (isOpen()) ws.send(JSON.stringify({ type: "say", text })); }       // typed words
  // runs once everything queued has been played (at once if nothing is playing)
  function whenQuiet(f) { if (player || queue.length) quiet = f; else f(); }

  // stop(true): the call goes on without the stream, so the server is not told to hang up
  function stop(keepCall = false) {
    calls++;
    try {
      if (ws) ws.onclose = null;
      if (ws && ws.readyState === 1 && !keepCall) ws.send(JSON.stringify({ type: "hangup" }));
      ws && ws.close();
    } catch (_) {}
    try { proc && (proc.port.onmessage = null); proc && proc.disconnect(); mute && mute.disconnect(); src && src.disconnect(); ctx && ctx.close(); } catch (_) {}
    stream && stream.getTracks().forEach((t) => t.stop());
    cut();
    try { out && out.close(); } catch (_) {}
    out = tap = null;
  }

  // how loud HaanJi is at this moment, 0 to 1; null while it speaks through a player that cannot be measured
  function voiceLevel() {
    if (!player) return 0;
    if (!player.pieces || !tap) return null;
    tap.getFloatTimeDomainData(heardBack);
    let sum = 0;
    for (const v of heardBack) sum += v * v;
    return Math.min(1, Math.sqrt(sum / heardBack.length) * 5);
  }

  return { start, stop, unlock, keypad, say, isOpen, whenQuiet, heard: () => spoken > 0, isPlaying: () => !!player, mute: setMute,
    level: () => ({ mic: micLevel, voice: voiceLevel() }) };
})();
