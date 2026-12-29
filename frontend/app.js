// HaanJi browser call screen.
// Speech uses the browser's free Web Speech API (recognition + synthesis) so the demo runs
// with zero API keys. The production voice path (Sarvam STT/TTS via Pipecat) plugs in on the
// server side without changing the call logic.

const $ = (id) => document.getElementById(id);
const state = { call: null, rec: null, listening: false, speaking: false, ended: true, busy: false };
const useSarvam = () => $("engine").value === "sarvam";
const streaming = () => $("engine").value.startsWith("stream");     // the stream speaks its own replies: the page must not speak them too
// One open page is one demo visitor: its calls share one private copy of the demo records. Refreshing starts afresh.
const visitor = crypto.randomUUID ? crypto.randomUUID() : `v-${Date.now()}-${Math.random().toString(36).slice(2)}`;

// The server returns an encrypted snapshot of the call with every reply; sending it back lets
// any server instance continue the call (needed on serverless hosting such as Vercel).
const _fetch = window.fetch.bind(window);
window.fetch = (url, opts = {}) => {
  if (state.token && typeof url === "string" && url.startsWith(`/api/calls/${state.call}/`)) {
    opts = { ...opts, headers: { ...(opts.headers || {}), "X-HaanJi-State": state.token } };
  }
  return _fetch(url, opts);
};

async function loadVoiceStatus() {
  try {
    const s = await (await fetch("/api/voice/status")).json();
    if (s.server_voice) {
      const opt = $("engine").querySelector('option[value="sarvam"]');
      opt.disabled = false;
      opt.textContent = `${s.turn_voice === "elevenlabs" ? "ElevenLabs Zara" : "Sarvam"} · one turn at a time`;      // who really speaks, not who listens
      $("engine").value = "sarvam";
    }
    if (s.streaming) {
      const st = $("engine").querySelector('option[value="stream"]');
      if (st) { st.disabled = false; st.textContent = s.live_voice === "ElevenLabs" ? "ElevenLabs Zara · live" : "Sarvam · live"; $("engine").value = "stream"; }
      const other = $("engine").querySelector('option[value="stream-sarvam"]');
      if (other && s.live_voice === "ElevenLabs" && (s.live_choices || []).includes("sarvam")) other.disabled = other.hidden = false;
    }
  } catch (_) {}
}

// ------------------------------------------------------------------ setup
async function loadCustomers() {
  const list = await (await fetch("/api/demo/customers")).json();
  const sel = $("customer");
  sel.innerHTML = list.map((c) =>
    `<option value="${c.index}" data-hint="${c.debit_card_last4_hint}" data-refs="${(c.refs || []).join(" · ")}">` +
    `${c.first_name} · ${c.mobile_masked} · ${c.accounts} acct${c.accounts > 1 ? "s" : ""}` +
    `${c.has_fd ? " · FD" : ""}${c.has_loan ? " · loan" : ""}${c.has_credit_card ? " · credit card" : ""}</option>`
  ).join("") + `<option value="unknown">Unregistered number</option>`;
  sel.onchange = showHint;
  // the same choice as cards: who is calling, and what they have with the bank
  const has = { savings: () => true, deposits: (c) => c.has_fd, loans: (c) => c.has_loan, credit_card: (c) => c.has_credit_card };
  const card = (value, name, sub, shapes, on) => `<label><input type="radio" name="who" value="${value}"${on ? " checked" : ""}><b>${name}</b><small>${sub}</small>` +
    `<span>${shapes.map((s) => `<img src="/assets/obj/${s}.webp" width="34" height="34" alt="" loading="lazy">`).join("")}</span></label>`;
  $("people").innerHTML = list.map((c, i) => card(c.index, c.first_name, c.mobile_masked, Object.keys(has).filter((k) => has[k](c)), !i)).join("") +
    card("unknown", "Unknown number", "not registered", ["lock"], false);
  $("people").onchange = (e) => { sel.value = e.target.value; showHint(); };
  showHint();
}

function showHint() {
  const opt = $("customer").selectedOptions[0];
  $("hint").textContent = opt.value === "unknown"
    ? "Calling from a number the bank doesn’t know. Ask for a balance and see."
    : "Invented people. Your copy is yours alone: a card you block stays blocked until you refresh. Wear headphones to talk hands-free.";
  // testing aid: the last four digits of each account and card of the simulated caller
  const refs = opt.value === "unknown" ? [] : (opt.dataset.refs || "").split(" · ").filter(Boolean);
  $("testRefs").hidden = !refs.length;
  $("testRefsList").innerHTML = refs.map((r) => {
    const [name, digits] = r.split(" ··");
    return `<li><span>${name}</span><b>${digits}</b></li>`;
  }).join("");
}

// ------------------------------------------------------------------ call lifecycle
$("callBtn").onclick = () => (state.ended ? startCall() : endCall());

async function startCall() {
  if (streaming()) StreamVoice.unlock();         // still inside the tap: the browser lets the voice play
  resetPanels();
  state.token = null;
  const v = $("customer").value;
  const body = v === "unknown" ? { caller_mobile: "9000000000" } : { customer_index: Number(v) };
  const code = $("recLang").value.slice(0, 2);
  body.visitor = visitor;
  body.me = window.CallRecord?.me();             // this browser's key: the call can be opened again on /calls
  body.lang = code;                              // the welcome is in the language picked (English unless changed); answers follow the caller
  const r = await post("/api/calls", body);
  state.call = r.call_id;
  state.ended = state.ending = false;
  $("callBtn").textContent = "Hang up";
  $("callBtn").classList.add("end");
  $("ledgerBtn").disabled = false;
  render(r);
  state.greeted = state.call;
  if (streaming()) startStreamVoice(); else if (useSarvam()) startServerVoice(); else startListening();
}

async function startStreamVoice() {
  try {
    await StreamVoice.start(state.call, {
      voice: $("engine").value === "stream-sarvam" ? "sarvam" : undefined,
      state: state.token,
      onBargeIn: () => setMic("listening", "Interrupted, listening…"),
      onIdle: () => setMic("listening", "Listening… just talk (streaming)"),
      onClose: () => leaveStream(),
      onText: (text, done) => browserSay(text, state.lang, done),   // both server voices failed for this sentence
      onEvent: (ev) => {
        if (ev.type === "heard") { english(bubble("caller", ev.text, "", ev.both), ev.text); thinking(); }
        else if (ev.type === "timing") window.CallLive?.speed(ev);
        else if (ev.type === "reply") {
          setMic("speaking", "HaanJi is speaking…");
          if (ev.move === "GREET" && state.greeted === state.call) return;   // the greeting is already on screen
          render(ev);
        }
        else if (ev.type === "ended") { state.ending = true; StreamVoice.whenQuiet(finish); }   // let the last words play out
        else if (ev.type === "switch" || ev.type === "error") leaveStream();
      },
    });
    setMic("listening", "Listening… just talk (streaming)");
  } catch (e) {
    leaveStream();
  }
}

// The stream dropped or lost its ears: the same call goes on turn by turn, then with browser speech or typing.
function leaveStream() {
  if (state.ended || state.ending || !streaming()) return;
  $("engine").value = "sarvam";
  const silent = !StreamVoice.heard();
  StreamVoice.stop(true);
  if (silent && state.last) speak(state.last.speak, state.last.lang);     // the stream never said a word: say it now
  setMic("listening", "Live voice dropped. Same call, just keep talking");
  startServerVoice();
}

const fillerCache = {};
async function playFiller() {
  if (state.ended) return;
  try {
    const f = await (await fetch(`/api/calls/${state.call}/filler`)).json();
    if (!fillerCache[f.lang]) {
      const r = await fetch(`/api/tts?lang=${f.lang}&call=${state.call}&tape=false`, { method: "POST", headers: { "Content-Type": "application/json", "X-HaanJi-State": state.token }, body: JSON.stringify({ text: f.text }) });
      if (!r.ok) return;
      fillerCache[f.lang] = await r.json();
    }
    if (!state.ended && !ServerVoice.isPlaying()) ServerVoice.play(fillerCache[f.lang].audio_b64, fillerCache[f.lang].audio_codec, null, null, { filler: true });
  } catch (_) {}
}

async function startServerVoice() {
  try {
    await ServerVoice.start({
      onSpeechStart: () => setMic("listening", "Hearing you…"),
      onBargeIn: (ms) => {
        setMic("listening", "Interrupted, listening…");
        fetch(`/api/calls/${state.call}/metrics`, { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: "barge_in_stop_ms", value: ms }) }).catch(() => {});
      },
      onTurn: async (wav, meta = {}) => {
        if (state.ended) return;
        setMic("thinking", "Thinking…");
        const fd = new FormData();
        fd.append("audio", wav, "turn.wav");
        if (meta.overlap) fd.append("overlap", "1");   // started over HaanJi: the server checks it for echo
        // If understanding + lookup takes more than a moment, acknowledge instead of dead air.
        const fillerTimer = setTimeout(playFiller, 700);
        const res = await fetch(`/api/calls/${state.call}/speak`, { method: "POST", body: fd }).catch(() => ({ ok: false }));
        clearTimeout(fillerTimer);
        if (!res.ok) { setMic("idle", "Server voice failed, switching to browser speech"); $("engine").value = "browser"; ServerVoice.stop(); startListening(); return; }
        const r = await res.json();
        if (state.ended) return;
        if (r.empty) { setMic("listening", "Listening… just talk"); return; }
        bubble("caller", r.heard, "", r.heard_both);
        render(r);
      },
    });
    setMic("listening", "Listening… just talk (Sarvam voice)");
  } catch (e) {
    setMic("idle", "Microphone blocked, type instead");
  }
}

async function endCall() {
  const id = state.call, live = id && !state.ended;
  finish();                                        // silence first: the caller hung up
  if (live) post(`/api/calls/${id}/hangup`, {}).then(refreshLedger).then(showReceipt).catch(() => {});
}

function finish() {
  state.ended = true;
  stopListening();
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  state.speaking = false;
  if (window.ServerVoice) ServerVoice.stop();
  if (window.StreamVoice) StreamVoice.stop();
  $("callBtn").textContent = "Call HaanJi";
  $("callBtn").classList.remove("end");
  $("keypad").classList.add("hidden");
  setMic("idle", "Call ended");
  refreshLedger();
  showReceipt();
}

// ------------------------------------------------------------------ talking
async function send(text) {
  if (!state.call || state.ended || !text.trim() || state.busy) return;
  if (streaming() && StreamVoice.isOpen()) { StreamVoice.say(text); return; }   // same voice and same "stop" as speech
  state.busy = true;
  const mine = bubble("caller", text);
  thinking();
  try {
    const r = await post(`/api/calls/${state.call}/say`, { text });
    if (r.heard_both) mine.innerHTML = CallRecord.words(text, r.heard_both);
    english(mine, text);
    render(r);
  } finally {
    state.busy = false;
  }
}

$("typeForm").onsubmit = async (e) => {
  e.preventDefault();
  const t = $("typeInput").value;
  if (!t.trim()) return;
  $("typeInput").value = "";
  if (!state.call || state.ended) await startCall();   // typing first starts the call instead of dropping the words
  send(t);
};

function render(r) {
  if (state.ended && !r.ended) return;   // a reply that arrives after hang-up stays silent
  if (r.state) state.token = r.state;
  state.slow = !!r.slow;
  state.calm = !!r.calm;
  state.lang = r.lang;
  state.last = r;
  const t = r.timings_ms ? `heard in ${r.timings_ms.stt} ms, decided in ${r.timings_ms.engine} ms, voice in ${r.timings_ms.tts ?? "–"} ms` : "";
  why(r);
  const said = bubble("agent", r.text, [r.citations.length ? "Source: " + r.citations.map((c) => (c === "SIMULATED_CBS" ? "simulated bank record" : c)).join(", ") : "", t].filter(Boolean).join(" · "), r.both);
  english(said, r.text);
  window.CallLive?.reply(r);
  if (r.texted) bubble("texted", r.texted).setAttribute("aria-label", "SMS to the registered number, simulated: " + r.texted);
  document.querySelectorAll("#moves li").forEach((li) => {
    if (li.dataset.move === r.move) li.classList.add("seen");   // moves already used in this call stay marked
    li.classList.toggle("on", li.dataset.move === r.move);
  });
  document.querySelectorAll("#tiers li").forEach((li) => li.classList.toggle("on", Number(li.dataset.tier) <= r.tier));
  document.querySelectorAll("#team li").forEach((li) => {
    const on = li.dataset.specialist === r.specialist_id;
    li.classList.toggle("on", on);
    if (on) { li.classList.add("seen"); li.setAttribute("aria-current", "true"); } else li.removeAttribute("aria-current");
  });
  if (r.specialist) $("specialist").textContent = `Specialist: ${r.specialist}`;
  r.gate.forEach(addGate);
  $("keypad").classList.toggle("hidden", r.awaiting !== "otp" && r.awaiting !== "csat");   // code, or the 1-5 rating
  if (r.awaiting === "otp") pollSms();
  if (r.handoff) showHandoff(r.handoff);
  refreshLedger();
  if (streaming()) return;            // spoken by the stream itself; the browser voice on top would say it twice
  const done = () => { if (r.ended) finish(); else if (!state.ended) setMic("listening", "Listening… just talk"); };
  if (r.audio_b64) {
    setMic("speaking", "HaanJi is speaking… interrupt any time");
    const rest = r.speak_rest ? fetch(`/api/tts?lang=${r.lang}${r.slow ? "&slow=true" : ""}${r.calm ? "&calm=true" : ""}&call=${state.call}`, { method: "POST", headers: { "Content-Type": "application/json", "X-HaanJi-State": state.token },
      body: JSON.stringify({ text: r.speak_rest }) }).then((x) => (x.ok ? x.json() : null)) : null;
    ServerVoice.play(r.audio_b64, r.audio_codec, done, rest);
  }
  else speak(r.speak, r.lang, done);
}

// ------------------------------------------------------------------ keypad (DTMF) + simulated SMS
const keys = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "⌫", "0", "✓"];
$("keypad").querySelector(".keys").innerHTML = keys.map((k) =>
  `<button type="button" class="${k === "✓" ? "send" : ""}" aria-label="${k === "⌫" ? "delete" : k === "✓" ? "send code" : k}">${k}</button>`).join("");
$("keypad").querySelector(".keys").onclick = async (e) => {
  const k = e.target.textContent;
  if (!e.target.matches("button")) return;
  const inp = $("kpInput");
  if (k === "⌫") inp.value = inp.value.slice(0, -1);
  else if (k === "✓") {
    const digits = inp.value;
    inp.value = "";
    if (!digits) return;
    bubble("caller", "•".repeat(digits.length) + "  (keypad)");
    if (streaming() && StreamVoice.isOpen()) { StreamVoice.keypad(digits); return; }
    render(await post(`/api/calls/${state.call}/keypad`, { digits }));
  } else if (inp.value.length < 8) inp.value += k;
};

async function pollSms() {
  const { messages } = await (await fetch(`/api/calls/${state.call}/sms`)).json();
  if (messages.length) {
    $("smsText").textContent = messages[messages.length - 1];
    $("sms").classList.remove("hidden");
  }
}

// ------------------------------------------------------------------ speech: recognition with barge-in
function startListening() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { state.listening = false; setMic("idle", "Speech not supported here, type instead (Chrome works best)"); return; }
  const rec = new SR();
  rec.lang = $("recLang").value;
  rec.continuous = true;
  rec.interimResults = true;
  let interimEl = null;
  rec.onresult = (ev) => {
    let interim = "";
    for (let i = ev.resultIndex; i < ev.results.length; i++) {
      const res = ev.results[i];
      const text = res[0].transcript.trim();
      if (res.isFinal) {
        if (interimEl) { interimEl.remove(); interimEl = null; }
        if (text) send(text);
      } else interim += text + " ";
    }
    interim = interim.trim();
    // barge-in: the caller starts talking over the agent -> stop speaking immediately
    if (interim.split(/\s+/).length >= 2 && state.speaking) { speechSynthesis.cancel(); state.speaking = false; }
    if (interim) {
      if (!interimEl) interimEl = bubble("caller interim", interim);
      else interimEl.textContent = interim;
    }
  };
  rec.onend = () => { if (!state.ended && state.listening) try { rec.start(); } catch (_) {} };
  rec.onerror = (e) => { if (e.error === "not-allowed") setMic("idle", "Microphone blocked, type instead"); };
  state.rec = rec;
  state.listening = true;
  try { rec.start(); setMic("listening", "Listening… just talk"); } catch (_) {}
}
$("recLang").onchange = () => { if (!state.ended) { stopListening(); startListening(); } };

function stopListening() {
  state.listening = false;
  if (state.rec) try { state.rec.stop(); } catch (_) {}
}

// ------------------------------------------------------------------ speech: synthesis
// Browser voices that are known women's voices; the fallback prefers them so HaanJi sounds like the server voice.
const FEMALE_VOICES = /lekha|veena|kalpana|swara|neerja|heera|priya|zira|samantha|karen|google (हिन्दी|hindi)|female/i;
function pickVoice(lang) {
  const want = lang === "hi" ? "hi-IN" : "en-IN";
  const voices = speechSynthesis.getVoices();
  const same = voices.filter((v) => v.lang === want);
  const near = voices.filter((v) => v.lang.startsWith(want.slice(0, 2)));
  const pool = same.length ? same : near;
  return pool.find((v) => FEMALE_VOICES.test(v.name)) || near.find((v) => FEMALE_VOICES.test(v.name)) || pool[0] || null;
}

async function speak(text, lang, done) {
  if (useSarvam()) {
    try {
      const res = await fetch(`/api/tts?lang=${lang}${state.slow ? "&slow=true" : ""}${state.calm ? "&calm=true" : ""}${state.token ? `&call=${state.call}&tape=false` : ""}`, { method: "POST",
        headers: { "Content-Type": "application/json", ...(state.token ? { "X-HaanJi-State": state.token } : {}) }, body: JSON.stringify({ text }) });      // the call is named so that its cost counts this
      if (res.ok) {
        const a = await res.json();
        if (state.ended) return;
        setMic("speaking", "HaanJi is speaking… interrupt any time");
        ServerVoice.play(a.audio_b64, a.audio_codec, done);
        return;
      }
    } catch (_) {}
  }
  browserSay(text, lang, done);
}

function browserSay(text, lang, done) {
  if (!("speechSynthesis" in window)) { done && done(); return; }
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const v = pickVoice(lang);
  if (v) { u.voice = v; u.lang = v.lang; }
  u.rate = state.slow ? 0.8 : state.calm ? 0.94 : 1.02;
  u.onstart = () => { state.speaking = true; setMic("speaking", "HaanJi is speaking… interrupt any time"); };
  u.onend = u.onerror = () => {
    state.speaking = false;
    if (!state.ended) setMic(state.listening ? "listening" : "idle", state.listening ? "Listening… just talk" : "Type to talk");
    done && done();
  };
  speechSynthesis.speak(u);
}

// ------------------------------------------------------------------ panels
function bubble(cls, text, meta, both) {
  const li = document.createElement("li");
  li.className = cls;
  if (both) li.innerHTML = CallRecord.words(text, both); else li.textContent = text;
  if (meta) { const m = document.createElement("span"); m.className = "meta"; m.textContent = meta; li.appendChild(m); }
  $("transcript").appendChild(li);
  li.scrollIntoView({ block: "end", behavior: "smooth" });
  return li;
}

// between the caller's words and the reply: what HaanJi understood, and what the bank's rules decided
function why(r) {
  const checks = r.checks || [];
  if (!r.understood && !checks.length) return;
  const li = document.createElement("li");
  li.className = "why";
  li.innerHTML = (r.understood ? `<b>${escapeHtml(r.understood)}</b>` : "") + checks.map((c) => `<span class="${c.tone}">${escapeHtml(c.text)}</span>`).join("");
  $("transcript").appendChild(li);
}

function addGate(g) {
  const li = document.createElement("li");
  const label = { request: "", verify_knowledge: "verify", send_otp: "send code", verify_otp_keypad: "keypad code", confirm: "confirm" }[g.call] ?? g.call;
  li.innerHTML = `<span class="pill ${g.kind}">${g.kind}</span><span>${[label, g.tool].filter(Boolean).join(" · ")}</span>` +
    (g.reason ? `<span class="why">— ${escapeHtml(g.reason)}</span>` : "");
  $("gate").prepend(li);
}

function showHandoff(h) {
  $("handoffCard").classList.remove("hidden");
  const rows = {
    Department: h.department, Specialist: h.specialist || "—", Reason: h.reason, Language: h.language,
    Verified: h.verified ? `yes (tier ${h.auth_tier})` : "no", Customer: h.customer_first_name || "—",
    Intents: h.intents.join(", ") || "—",
    "Actions done": h.actions_done.map((a) => `${a.action} ${a.ref_id}`).join(", ") || "none",
    Frustration: h.frustration, Summary: h.summary, "Caller said": h.caller_said.join(" | "),
  };
  $("handoff").innerHTML = Object.entries(rows).map(([k, v]) => `<dt>${k}</dt><dd>${escapeHtml(String(v))}</dd>`).join("");
}

// ------------------------------------------------------------------ the ten specialists: what each one does
let team = null;
document.querySelectorAll("#team button").forEach((b) => {
  b.onclick = async () => {
    team ??= await (await fetch("/api/specialists")).json();
    const s = team.find((x) => x.id === b.parentElement.dataset.specialist);
    const names = { block_card: "block a card", unblock_card: "unblock a card", set_card_channel: "switch card use on or off",
      create_lead: "note a request for a call, after a clear yes" };
    $("teamHandles").textContent = `${s.name}: ${s.handles}.`;
    $("teamActions").textContent = `Policy Gate lets it: ${s.actions.map((a) => names[a] || a).join(", ") || "answer only, no actions"}. ` +
      `Hands over to: ${s.team.toLowerCase()} team.`;
    $("teamTry").textContent = `Ask: “${s.try}”`;
    $("teamTry").onclick = async () => { if (!state.call || state.ended) await startCall(); send(s.try); };
    $("teamCard").hidden = false;
  };
});

async function showReceipt() {
  const id = state.call;
  if (!id) return;
  const res = await fetch(`/api/calls/${id}/receipt`).catch(() => null);
  if (!res?.ok || id !== state.call || !state.ended) return;   // a new call has started meanwhile
  const r = await res.json();
  const rows = {
    "Call reference": r.reference || "none", Summary: r.summary || "none",
    "Actions done": r.actions.map((a) => `${a.action}${a.last4 ? ` (ending ${a.last4})` : ""}, reference ${a.ref_id}`).join("; ") || "none, nothing was changed",
    Specialists: r.specialists.join(", ") || "none needed", "Answers came from": r.sources.join("; ") || "no product or account answer",
    "Requests refused": r.refused, "Handed over to": r.transferred_to ? `${r.transferred_to.toLowerCase()} team` : "nobody",
    Record: `${r.record.events} events, ${r.record.verified ? "verified" : "NOT verified"}`,
  };
  $("receipt").innerHTML = Object.entries(rows).map(([k, v]) => `<dt>${k}</dt><dd>${escapeHtml(String(v))}</dd>`).join("");
  $("receiptCard").classList.remove("hidden");
  $("recordLink").href = `/calls#${id}`;
  $("receiptCard").scrollIntoView({ block: "nearest", behavior: "smooth" });
}

async function refreshLedger() {
  if (!state.call) return;
  const id = state.call, res = await fetch(`/api/calls/${id}/record`).catch(() => null);
  if (!res?.ok || id !== state.call) return;
  const rec = await res.json();
  $("ledger").textContent = rec.intact ? `${rec.records} records saved, seals hold` : `${rec.records} records saved, A SEAL IS BROKEN`;
  $("ledger").className = "ledger " + (rec.intact ? "ok" : "bad");
  window.CallLive?.record(rec);
}

$("ledgerBtn").onclick = async () => {
  $("eventsCard").classList.toggle("hidden");
  const { events } = await (await fetch(`/api/calls/${state.call}/ledger`)).json();
  showEvents(events);
};

function showEvents(events) {
  $("events").innerHTML = events.map((e) =>
    `<li>#${e.seq} ${e.event} ${escapeHtml(JSON.stringify(e.payload).slice(0, 180))} · ${e.hash.slice(0, 10)}…</li>`).join("");
}

function resetPanels() {
  ["transcript", "gate", "events", "handoff"].forEach((id) => ($(id).innerHTML = ""));
  ["handoffCard", "sms", "eventsCard", "receiptCard"].forEach((id) => $(id).classList.add("hidden"));
  $("ledger").textContent = "Waiting for the first record";
  $("ledger").className = "ledger";
  window.CallLive?.record({ steps: [] });
  $("specialist").textContent = "HaanJi is answering";
  document.querySelectorAll("#moves li, #team li").forEach((li) => { li.classList.remove("on", "seen"); li.removeAttribute("aria-current"); });
}

const STATE = { listening: "Listening", thinking: "Thinking", speaking: "Speaking", idle: "Ready" };
let waiting = 0;
function setMic(cls, text) {
  clearTimeout(waiting);
  $("micState").className = "mic " + cls; $("micText").textContent = text;
  $("turnState").dataset.state = cls; $("turnState").querySelector("b").textContent = STATE[cls] || STATE.idle;
}
function thinking() {
  setMic("thinking", "Thinking…");
  waiting = setTimeout(() => { if (!state.ended) setMic("listening", "Listening… just talk"); }, 8000);   // no reply to this one: keep listening
}

// an English line under the words, for whoever does not read the caller's language; asked for only while it is switched on
async function english(li, text) {
  if (!window.CallLive?.wantsEnglish() || !state.call || !text || li.querySelector(".in-english")) return;
  const r = await fetch(`/api/calls/${state.call}/english`, { method: "POST", headers: { "Content-Type": "application/json", "X-HaanJi-State": state.token }, body: JSON.stringify({ text }) }).catch(() => null);
  const line = r?.ok ? (await r.json()).english : null;
  if (!line || line.toLowerCase() === text.toLowerCase() || li.querySelector(".in-english")) return;
  const el = document.createElement("span");
  el.className = "in-english"; el.lang = "en"; el.textContent = line;
  li.insertBefore(el, li.querySelector(".meta"));
  const log = $("transcript"); if (li === log.lastElementChild) li.scrollIntoView({ block: "end", behavior: "smooth" });
}
function escapeHtml(s) { return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
async function post(url, body) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

// Closing the page is hanging up: the call gets its end in the database instead of staying open.
window.addEventListener?.("pagehide", () => {
  if (!state.call || state.ended) return;
  fetch(`/api/calls/${state.call}/hangup`, { method: "POST", keepalive: true }).catch(() => {});
  finish();
});

speechSynthesis && speechSynthesis.getVoices();
loadVoiceStatus();
loadCustomers();
