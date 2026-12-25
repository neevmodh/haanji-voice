// Server voice mode: Sarvam AI speech-to-text and text-to-speech (Indian voices).
// The mic stream uses the browser's echo cancellation and noise suppression. A small
// energy-based voice activity detector finds where each caller turn starts and ends,
// encodes it as 16 kHz WAV and sends it to the server. If the caller starts talking while
// HaanJi is speaking, playback stops immediately (barge-in).

window.ServerVoice = (() => {
  const TARGET_RATE = 16000;
  const END_SILENCE_MS = 750;    // pause that ends a turn
  const MIN_SPEECH_MS = 350;     // ignore clicks, coughs and short noises
  const BARGE_IN_MS = 450;       // sustained, loud speech needed to interrupt playback
  const ECHO_TAIL_MS = 450;      // after HaanJi stops, the room still carries its voice for a moment
  let ctx, src, proc, mute, stream, floor = 0.01, on = false;
  let frames = [], speaking = false, speechMs = 0, silenceMs = 0, player = null, busy = false, onsetAt = 0;
  let overlap = false;           // the current turn started while HaanJi was playing
  let quietUntil = 0;            // mic input before this time is HaanJi's own echo, not the caller
  let playTap = null, playLevel = 0;   // how loud HaanJi is playing right now (its echo scales with it)
  const tapBuf = new Float32Array(1024);
  let handlers = {}, micLevel = 0;

  async function start(h) {
    handlers = h;
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    ctx = new AudioContext();
    await ctx.audioWorklet.addModule("/static/pcm-worklet.js");   // capture off the main thread
    src = ctx.createMediaStreamSource(stream);
    proc = new AudioWorkletNode(ctx, "pcm-capture", { processorOptions: { mode: "float" } });
    mute = ctx.createGain(); mute.gain.value = 0;                // the node writes silence; this keeps the graph pulled
    src.connect(proc); proc.connect(mute); mute.connect(ctx.destination);
    on = true;
    proc.port.onmessage = (ev) => on && onFrame(new Float32Array(ev.data));
  }

  function stop() {
    on = false;
    try { proc && (proc.port.onmessage = null); proc && proc.disconnect(); mute && mute.disconnect(); src && src.disconnect(); ctx && ctx.close(); } catch (_) {}
    stream && stream.getTracks().forEach((t) => t.stop());
    stopPlayback();
  }

  function onFrame(buf) {
    const ms = (buf.length / ctx.sampleRate) * 1000;
    let sum = 0;
    for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
    const rms = Math.sqrt(sum / buf.length);
    micLevel = rms;
    const now = performance.now();
    if (!player && now < quietUntil) { frames = []; speechMs = 0; silenceMs = 0; speaking = false; return; }
    if (!speaking && !player) floor = floor * 0.95 + rms * 0.05;  // adapt to room noise, never to HaanJi's echo
    // While HaanJi talks, the speaker leaks into the mic even with echo cancellation: only clearly
    // louder, sustained speech counts, so the echo is neither a turn nor an interruption.
    if (player && playTap) {
      playTap.getFloatTimeDomainData(tapBuf);
      let p = 0;
      for (let i = 0; i < tapBuf.length; i++) p += tapBuf[i] * tapBuf[i];
      playLevel = Math.max(Math.sqrt(p / tapBuf.length), playLevel * 0.97);   // fast attack, slow release
    }
    // the caller must be clearly louder than HaanJi's own voice leaking back
    const voiced = player ? rms > Math.max(0.08, floor * 10, playLevel * 0.6) : rms > Math.max(0.015, floor * 3);

    if (voiced) {
      if (speechMs === 0) onsetAt = performance.now();
      speechMs += ms; silenceMs = 0;
      if (player && speechMs >= BARGE_IN_MS) {
        stopPlayback();
        // time from the caller's first sound to silence from HaanJi
        handlers.onBargeIn && handlers.onBargeIn(performance.now() - onsetAt);
      }
      if (!speaking && speechMs >= 60) {
        speaking = true;
        overlap = !!player;                 // began while HaanJi was talking: may hold its echo
        handlers.onSpeechStart && handlers.onSpeechStart();
      }
    } else if (speaking) {
      silenceMs += ms;
    } else {
      speechMs = 0;
      frames = frames.slice(-4);                                   // keep a short pre-roll
    }
    if (speaking || frames.length < 4) frames.push(new Float32Array(buf));

    if (speaking && silenceMs >= END_SILENCE_MS) {
      const turn = frames; frames = []; speaking = false; silenceMs = 0;
      const total = speechMs; speechMs = 0;
      if (total >= MIN_SPEECH_MS && !busy) send(turn, overlap);
    }
  }

  async function send(chunks, overlapped) {
    busy = true;
    try {
      const wav = encodeWav(chunks, ctx.sampleRate);
      await handlers.onTurn(wav, { overlap: overlapped });
    } finally {
      busy = false;
    }
  }

  let generation = 0;  // bumps on every stop, so queued audio from an interrupted reply never plays

  function play(b64, codec, onEnd, nextPromise, opts = {}) {
    // A reply that arrives while a short filler ("ek second…") is playing waits for it to finish,
    // instead of cutting it off mid-word.
    if (player && player.isFiller && !opts.filler) {
      const filler = player, gen0 = generation;
      filler.onended = () => { if (gen0 === generation) { player = null; play(b64, codec, onEnd, nextPromise, opts); } };
      return;
    }
    stopPlayback();
    const gen = generation;
    const start = (data, fmt, after) => {
      if (gen !== generation) return;
      player = new Audio(`data:audio/${fmt === "mp3" ? "mpeg" : fmt};base64,${data}`);
      player.isFiller = !!opts.filler;
      playTap = null;
      if (ctx && ctx.state === "running") {
        try {                                       // play through our audio graph so its level can be measured
          const node = ctx.createMediaElementSource(player), tap = ctx.createAnalyser();
          tap.fftSize = 1024; node.connect(tap); tap.connect(ctx.destination); playTap = tap;
        } catch (_) {}
      }
      player.onended = () => { player = null; playTap = null; playLevel = 0; quietUntil = performance.now() + ECHO_TAIL_MS; after(); };
      player.play().catch(() => { player = null; after(); });
    };
    const finish = () => { if (gen === generation) onEnd && onEnd(); };
    start(b64, codec, async () => {
      // first sentence done: play the rest of the reply if it's ready (it was fetched meanwhile)
      const next = nextPromise ? await nextPromise.catch(() => null) : null;
      if (next && gen === generation) start(next.audio_b64, next.audio_codec, finish);
      else finish();
    });
  }

  function stopPlayback() { generation++; if (player) { player.pause(); player = null; } }

  function encodeWav(chunks, rate) {
    const len = chunks.reduce((n, c) => n + c.length, 0);
    const merged = new Float32Array(len);
    let o = 0;
    for (const c of chunks) { merged.set(c, o); o += c.length; }
    const ratio = rate / TARGET_RATE;
    const out = new Int16Array(Math.floor(merged.length / ratio));
    for (let i = 0; i < out.length; i++) {
      const s = Math.max(-1, Math.min(1, merged[Math.floor(i * ratio)]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    const buf = new ArrayBuffer(44 + out.length * 2);
    const v = new DataView(buf);
    const w = (p, s) => [...s].forEach((ch, i) => v.setUint8(p + i, ch.charCodeAt(0)));
    w(0, "RIFF"); v.setUint32(4, 36 + out.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, TARGET_RATE, true); v.setUint32(28, TARGET_RATE * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, out.length * 2, true);
    new Int16Array(buf, 44).set(out);
    return new Blob([buf], { type: "audio/wav" });
  }

  // muted: the microphone sends silence; the call and HaanJi's voice go on
  const mute_ = (off) => { if (stream) stream.getAudioTracks().forEach((t) => { t.enabled = !off; }); };
  // how loud each side is right now, 0 to 1, for the picture on the page
  function level() {
    if (!player || !playTap) return { mic: Math.min(1, micLevel * 7), voice: 0 };
    playTap.getFloatTimeDomainData(tapBuf);
    return { mic: Math.min(1, micLevel * 7), voice: Math.min(1, Math.sqrt(tapBuf.reduce((n, x) => n + x * x, 0) / tapBuf.length) * 5) };
  }

  return { start, stop, play, stopPlayback, level, mute: mute_, isPlaying: () => !!player };
})();
