// Drives frontend/server-voice.js with a fake mic: HaanJi's echo must not become a turn or an
// interruption; a real caller must. Run: node tests/js/vad_echo.mjs <path-to-server-voice.js>
import fs from "node:fs";
const src = fs.readFileSync(process.argv[2] || "frontend/server-voice.js", "utf8");
let now = 0, port, playing = [];
const g = {
  performance: { now: () => now },
  navigator: { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [] }) } },
  AudioContext: class { constructor() { this.sampleRate = 48000; this.audioWorklet = { addModule: async () => {} }; this.destination = {}; }
    createMediaStreamSource() { return { connect() {}, disconnect() {} }; } createGain() { return { gain: {}, connect() {}, disconnect() {} }; } close() {} },
  AudioWorkletNode: class { constructor() { this.port = {}; port = this.port; } connect() {} disconnect() {} },
  Audio: class { constructor() { playing.push(this); } play() { return Promise.resolve(); } pause() {} },
  window: {},
};
new Function(...Object.keys(g), src)(...Object.values(g));
const SV = g.window.ServerVoice;
const ev = { turns: 0, barge: 0 };
await SV.start({ onTurn: async () => { ev.turns++; }, onBargeIn: () => { ev.barge++; } });
const FRAME = 480;                                  // 10 ms at 48 kHz
// speech comes in syllables: ~180 ms bursts with ~70 ms dips, not a steady tone
function feed(rms, ms, steady = false) {
  for (let t = 0; t < ms; t += 10) {
    now += 10;
    const level = steady || t % 250 < 180 ? rms : rms * 0.15;
    port.onmessage({ data: new Float32Array(FRAME).fill(level) });
  }
}
const endPlayback = () => { const p = playing.at(-1); p.onended && p.onended(); };
const out = {};
feed(0.004, 2000, true);                                  // quiet room
SV.play("AAAA", "mp3"); feed(0.06, 4000);           // HaanJi talks; its echo leaks into the mic
out.echoWhilePlaying = { ...ev };
endPlayback(); feed(0.06, 300); feed(0.004, 1500, true);  // echo tail after it stops
out.echoTail = { ...ev };
feed(0.1, 1200); feed(0.004, 1200, true);                 // the caller speaks
out.callerTurn = { ...ev };
SV.play("AAAA", "mp3"); feed(0.15, 600);            // the caller talks over HaanJi
out.bargeIn = { ...ev };
console.log(JSON.stringify(out));
