// Streaming voice: the mic is sent to the server as 16 kHz PCM while the caller talks, and the
// reply comes back one sentence at a time. The server hears interruptions and sends "stop";
// playback is cut at once. Needs a long-lived server (WebSocket), not a serverless host.

window.StreamVoice = (() => {
  const RATE = 16000;
  let ws, ctx, src, proc, mute, stream, queue = [], player = null, generation = 0, spoken = 0, quiet = null, micLevel = 0;

  async function start(callId, h) {
    spoken = 0; quiet = null;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/calls/${callId}/stream`);
    ws.binaryType = "arraybuffer";
    await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error("stream unavailable")); });
    ws.send(JSON.stringify({ type: "auth", state: h.state }));   // the encrypted call state: proves this client owns the call
    ws.onclose = (ev) => h.onClose && h.onClose(ev.code);
    ws.onmessage = (m) => {
      const ev = JSON.parse(m.data);
      if (ev.type === "audio") enqueue(ev, h);
      else if (ev.type === "stop") { cut(); h.onBargeIn && h.onBargeIn(); }
      else h.onEvent && h.onEvent(ev);
    };
    // no automatic volume: it turns a television up whenever the caller is quiet, and the server tells them apart by loudness
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: false, channelCount: 1 } });
    ctx = new AudioContext();
    await ctx.audioWorklet.addModule("/static/pcm-worklet.js");   // capture and downsample off the main thread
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

  function enqueue(ev, h) {
    if (!ev.audio_b64 && !ev.text) return;
    if (!ev.audio_b64) { queue.push({ gen: generation, text: ev.text }); if (!player) next(h); return; }
    queue.push({ gen: generation, mark: ev.mark, src: `data:audio/${ev.codec === "mp3" ? "mpeg" : ev.codec};base64,${ev.audio_b64}` });
    if (!player) next(h);
  }

  function next(h) {
    const item = queue.shift();
    if (!item) {
      player = null; ack("all");
      if (quiet) { const f = quiet; quiet = null; f(); return; }
      h.onIdle && h.onIdle(); return;
    }
    if (item.gen !== generation) return next(h);
    spoken++;
    if (item.text) {                   // no server audio for this sentence: the browser voice says it, in its place
      const turn = generation;
      player = { pause: () => window.speechSynthesis && speechSynthesis.cancel() };
      if (h.onText) h.onText(item.text, () => { if (turn === generation) next(h); }); else next(h);
      return;
    }
    player = new Audio(item.src);
    const done = () => { ack(item.mark); next(h); };   // tell the server this sentence has played
    player.onended = done;
    player.play().catch(done);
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
    try {
      if (ws) ws.onclose = null;
      if (ws && ws.readyState === 1 && !keepCall) ws.send(JSON.stringify({ type: "hangup" }));
      ws && ws.close();
    } catch (_) {}
    try { proc && (proc.port.onmessage = null); proc && proc.disconnect(); mute && mute.disconnect(); src && src.disconnect(); ctx && ctx.close(); } catch (_) {}
    stream && stream.getTracks().forEach((t) => t.stop());
    cut();
  }

  return { start, stop, keypad, say, isOpen, whenQuiet, heard: () => spoken > 0, isPlaying: () => !!player, mute: setMute,
    level: () => ({ mic: micLevel, voice: player ? null : 0 }) };         // null: speaking, loudness not measured
})();
