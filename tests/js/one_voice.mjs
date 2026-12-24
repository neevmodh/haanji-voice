// Drives the real call page scripts in streaming mode with a stand-in page, socket and audio player.
// A reply must be spoken once, by the stream; the goodbye must play out; typed words must use the stream.
// Run: node tests/js/one_voice.mjs
import fs from "node:fs";
import assert from "node:assert";
const elements = {};
const element = (id) => (elements[id] ??= new Proxy({ id, value: "", dataset: {}, style: {}, children: [], hidden: false,
  classList: { add() {}, remove() {}, toggle() {}, contains: () => true }, selectedOptions: [{ value: "0", dataset: {} }],
  appendChild() {}, setAttribute() {}, removeAttribute() {}, querySelector: () => element("inner-" + id), querySelectorAll: () => [],
  scrollIntoView() {}, addEventListener() {} }, { get: (t, k) => (k in t ? t[k] : undefined), set: (t, k, v) => ((t[k] = v), true) }));
const browserSaid = [], sent = [], played = [], posts = [];
let socket;
class WebSocket { constructor() { socket = this; this.readyState = 1; setTimeout(() => this.onopen(), 0); }
  send(m) { if (typeof m === "string") sent.push(JSON.parse(m)); } close() { this.readyState = 3; } }
const reply = (over) => ({ text: "t", speak: "t", move: "ANSWER", lang: "hinglish", citations: [], gate: [], tier: 0, awaiting: null, state: "s", ...over });
const g = {
  document: { getElementById: element, querySelectorAll: () => [], createElement: () => element("li" + Math.random()) },
  location: { protocol: "http:", host: "x" }, WebSocket, crypto: { randomUUID: () => "11111111-1111" },
  navigator: { mediaDevices: { getUserMedia: async () => ({ getTracks: () => [] }) } },
  AudioContext: class { constructor() { this.audioWorklet = { addModule: async () => {} }; } createMediaStreamSource() { return { connect() {}, disconnect() {} }; }
    createGain() { return { gain: {}, connect() {}, disconnect() {} }; } close() {} },
  AudioWorkletNode: class { constructor() { this.port = {}; } connect() {} disconnect() {} },
  Audio: class { constructor(src) { this.src = src; played.push(this); } play() { return Promise.resolve(); } pause() { this.paused = true; } },
  SpeechSynthesisUtterance: class { constructor(t) { this.text = t; } },
  speechSynthesis: { getVoices: () => [], cancel() {}, speak: (u) => { browserSaid.push(u.text); setTimeout(() => u.onend && u.onend(), 0); } },
  FormData: class { append() {} },
};
g.window = { ...g, fetch: async (url, o) => { posts.push(url);
  const body = url === "/api/calls" ? reply({ call_id: "C1", move: "GREET", speak: "greeting" }) : url.endsWith("/ledger") ? { events: [], chain_ok: true }
    : url.endsWith("/customers") ? [] : url.endsWith("/status") ? {} : url.endsWith("/sms") ? { messages: [] } : {};
  return { ok: !url.endsWith("/receipt"), json: async () => body, text: async () => "" }; } };
g.fetch = (...a) => g.window.fetch(...a);
const src = fs.readFileSync("frontend/stream-voice.js", "utf8") + ";const StreamVoice = window.StreamVoice;\n" + fs.readFileSync("frontend/app.js", "utf8")
  + ";return { startCall, send, state, leaveStream };";
const page = new Function(...Object.keys(g), src)(...Object.values(g));
const tick = (ms = 5) => new Promise((r) => setTimeout(r, ms));
const from = (m) => socket.onmessage({ data: JSON.stringify(m) });

await tick();
element("engine").value = "stream"; element("recLang").value = "hi-IN"; element("customer").value = "0";
await page.startCall(); await tick();
from({ type: "reply", ...reply({ move: "GREET", speak: "greeting" }) });
from({ type: "audio", audio_b64: "AAAA", codec: "mp3", mark: 1 });
assert.deepEqual(browserSaid, [], "the greeting was spoken by the browser as well");
assert.equal(played.length, 1);
played[0].onended();
from({ type: "reply", ...reply({ speak: "an answer" }) });
from({ type: "audio", audio_b64: "BBBB", codec: "mp3", mark: 2 });
assert.deepEqual(browserSaid, [], "a streamed reply was spoken by the browser as well");
await page.send("balance batao");
assert.ok(sent.some((m) => m.type === "say" && m.text === "balance batao"), "typed words did not use the stream");
assert.ok(!posts.some((u) => u.endsWith("/say")) && played[1].paused, "typed words must stop what is being said");
from({ type: "audio", audio_b64: null, text: "no server voice", codec: null });
await tick();
assert.deepEqual(browserSaid, ["no server voice"], "a sentence without server audio must still be heard");
from({ type: "reply", ...reply({ move: "CLOSE", speak: "goodbye", ended: true }) });
from({ type: "audio", audio_b64: "CCCC", codec: "mp3", mark: 3 });
from({ type: "ended" });
socket.onclose({ code: 1000 });
assert.ok(!played[2].paused && !page.state.ended, "the goodbye was cut off");
assert.equal(element("engine").value, "stream", "a normal end is not a dropped stream");
played[2].onended(); await tick();
assert.ok(page.state.ended, "the call must end once the goodbye has played");

// the stream dies before saying anything: the greeting is still spoken, once
element("engine").value = "stream"; browserSaid.length = 0; g.window.ServerVoice = { start: async () => {}, stop() {}, play() {} };
await page.startCall(); await tick();
element("engine").value = "stream"; const before = posts.length;
socket.onclose({ code: 1006 }); await tick(20);
assert.ok(posts.slice(before).some((u) => u.startsWith("/api/tts")), "nobody said the greeting after the stream failed");
console.log("one voice: ok");
process.exit(0);
