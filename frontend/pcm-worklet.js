// Microphone capture on the audio thread (replaces the deprecated, main-thread ScriptProcessor).
//   mode "pcm16": average-downsample to `targetRate` (16 kHz) and post Int16 PCM, 40 ms per message
//                 (stream-voice.js sends it straight to the server)
//   mode "float": post the raw Float32 samples, 2048 per message (server-voice.js runs its own
//                 voice-activity detector on them)
// `sampleRate` is a global of the AudioWorklet scope: the context's rate (often 48000).
class PcmCapture extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const o = (options && options.processorOptions) || {};
    this.float = o.mode === "float";
    this.ratio = sampleRate / (o.targetRate || 16000);
    this.size = this.float ? 2048 : 640;
    this.buf = new Float32Array(this.size);
    this.len = 0;
    this.sum = 0; this.n = 0; this.phase = 0;
  }

  push(x) {
    this.buf[this.len++] = x;
    if (this.len < this.size) return;
    this.len = 0;
    if (this.float) {
      const copy = this.buf.slice();
      this.port.postMessage(copy.buffer, [copy.buffer]);
    } else {
      const pcm = new Int16Array(this.size);
      for (let i = 0; i < this.size; i++) {
        const s = Math.max(-1, Math.min(1, this.buf[i]));
        pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      this.port.postMessage(pcm.buffer, [pcm.buffer]);
    }
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      if (this.float) { this.push(ch[i]); continue; }
      this.sum += ch[i]; this.n++; this.phase += 1;           // box filter: average what falls in one output sample
      if (this.phase >= this.ratio) {
        this.push(this.sum / this.n);
        this.sum = 0; this.n = 0; this.phase -= this.ratio;
      }
    }
    return true;
  }
}
registerProcessor("pcm-capture", PcmCapture);
