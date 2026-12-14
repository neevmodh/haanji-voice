// Streaming voice: the mic is sent to the server as 16 kHz PCM while the caller talks, and the
// reply comes back one sentence at a time. The server hears interruptions and sends "stop";
// playback is cut at once. Needs a long-lived server (WebSocket), not a serverless host.

window.StreamVoice = (() => {
  const RATE = 16000;
  let ws, ctx, src, proc, stream, queue = [], player = null, generation = 0, stopSentAt = 0, onStopTimed = null;

  async function start(callId, h) {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/api/calls/${callId}/stream`);
    ws.binaryType = "arraybuffer";
    await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error("stream unavailable")); });
    ws.onclose = (ev) => h.onClose && h.onClose(ev.code);
    ws.onmessage = (m) => {
      const ev = JSON.parse(m.data);
      if (ev.type === "audio") enqueue(ev, h);
      else if (ev.type === "stop") { cut(); h.onBargeIn && h.onBargeIn(); }
      else h.onEvent && h.onEvent(ev);
    };
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    ctx = new AudioContext();
    src = ctx.createMediaStreamSource(stream);
    proc = ctx.createScriptProcessor(2048, 1, 1);
    src.connect(proc); proc.connect(ctx.destination);
    proc.onaudioprocess = (ev) => {
      if (ws.readyState === 1) ws.send(toPcm16(ev.inputBuffer.getChannelData(0), ctx.sampleRate));
    };
  }

  function toPcm16(buf, rate) {
    const ratio = rate / RATE, out = new Int16Array(Math.floor(buf.length / ratio));
    for (let i = 0; i < out.length; i++) {
      const s = Math.max(-1, Math.min(1, buf[Math.floor(i * ratio)]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out.buffer;
  }

  function enqueue(ev, h) {
    if (!ev.audio_b64) { h.onEvent && h.onEvent({ type: "text_only", text: ev.text }); return; }
    queue.push({ gen: generation, mark: ev.mark, src: `data:audio/${ev.codec === "mp3" ? "mpeg" : ev.codec};base64,${ev.audio_b64}` });
    if (!player) next(h);
  }

  function next(h) {
    const item = queue.shift();
    if (!item) { player = null; ack("all"); h.onIdle && h.onIdle(); return; }
    if (item.gen !== generation) return next(h);
    player = new Audio(item.src);
    const done = () => { ack(item.mark); next(h); };   // tell the server this sentence has played
    player.onended = done;
    player.play().catch(done);
  }

  function ack(seq) {
    if (seq != null && ws && ws.readyState === 1) ws.send(JSON.stringify({ type: "played", seq }));
  }

  function cut() { generation++; queue = []; if (player) { player.pause(); player = null; } }

  function keypad(digits) { ws && ws.readyState === 1 && ws.send(JSON.stringify({ type: "keypad", digits })); }

  function stop() {
    try { ws && ws.readyState === 1 && ws.send(JSON.stringify({ type: "hangup" })); ws && ws.close(); } catch (_) {}
    try { proc && proc.disconnect(); src && src.disconnect(); ctx && ctx.close(); } catch (_) {}
    stream && stream.getTracks().forEach((t) => t.stop());
    cut();
  }

  return { start, stop, keypad, isPlaying: () => !!player };
})();
