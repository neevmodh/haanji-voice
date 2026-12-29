// The record of a call, drawn the same way on the live call and on the page of past calls.
// One block is one record in the database.
window.CallRecord = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const LANG = { hinglish: "Hinglish", en: "English", hi: "Hindi", mr: "Marathi", gu: "Gujarati", ta: "Tamil", te: "Telugu", bn: "Bengali", pa: "Punjabi", kn: "Kannada", ml: "Malayalam", or: "Odia" };
  const END = { resolved: ["Completed", "ok"], transferred: ["Went to a person", "warn"], abandoned: ["Caller hung up", "neutral"], caller_away: ["Line went quiet", "neutral"], left: ["Caller left", "neutral"], open: ["In progress", "brand"] };
  const DESK = { savings: "Savings accounts", business: "Current accounts and business", deposits: "Fixed deposits", debit_card: "Debit cards", credit_card: "Credit cards", home_loan: "Home and property loans", loans: "Vehicle, gold and personal loans", investments: "Mutual funds and 3-in-1", insurance: "Insurance", safety: "Fraud and safety" };

  // A random key that stays in this browser. The server keeps only a one-way code of it, so that these calls open here and nowhere else.
  function me() {
    try {
      let k = localStorage.getItem("haanji.me");
      if (!k) {
        k = [...crypto.getRandomValues(new Uint8Array(24))].map((b) => b.toString(16).padStart(2, "0")).join("");
        localStorage.setItem("haanji.me", k);
      }
      return k;
    } catch (_) { return undefined; }      // storage is switched off: the call works, it just cannot be found again here
  }

  // a Hindi, Gujarati or Marathi line in its own script, and the same words in Roman letters under it. Other lines as they are.
  const words = (text, both, lang) => (both
    ? `<span lang="${esc(both.script)}">${esc(both.native)}</span><span class="roman" lang="${esc(both.script)}-Latn">${esc(both.roman)}</span>`
    : `<span lang="${esc(lang || "en")}">${esc(text)}</span>`);

  const kind = (s) => (s.type === "check" ? s.tone : s.type);
  const NAME = { caller: "Caller", agent: "HaanJi", ok: "Check passed", wait: "Check: something is still needed", stop: "Refused", done: "Done by the bank", sms: "SMS sent", note: "Note", system: "Technical record" };

  // adds blocks for records that are not there yet, so a growing call only drops the new ones.
  // A block is a button: `onPick(index)` hears which record was asked for.
  function blocks(el, steps, onPick) {
    if (onPick) el.onclick = (e) => { const b = e.target.closest(".block"); if (b) onPick([...el.children].indexOf(b)); };
    if (steps.length < el.children.length) el.replaceChildren();
    steps.slice(el.children.length).forEach((s, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "block " + kind(s);
      b.style.setProperty("--i", i);
      b.title = `${NAME[kind(s)]}: ${s.text}`;
      b.setAttribute("aria-label", `${clock(s.at)}, ${b.title}`);
      el.appendChild(b);
    });
  }

  // ---------------------------------------------------------------- the voice of one line, sentence after sentence
  let turn = 0, sound = null;
  function hush() { turn++; if (sound) { sound.pause(); URL.revokeObjectURL(sound.src); sound = null; } }
  // resolves to true when everything was played, false when it was stopped or could not be loaded
  async function play(urls, headers, rate = 1) {
    hush();
    const mine = turn, load = (u) => fetch(u, { headers }).then((r) => (r.ok ? r.blob() : null)).catch(() => null);
    let coming = load(urls[0]);
    for (let i = 0; i < urls.length; i++) {
      const blob = await coming;
      if (mine !== turn || !blob) return false;
      coming = i + 1 < urls.length ? load(urls[i + 1]) : null;
      const a = (sound = new Audio(URL.createObjectURL(blob)));
      a.playbackRate = rate;
      const ok = await new Promise((done) => { a.onended = () => done(true); a.onerror = () => done(false); a.onpause = () => { if (!a.ended) done(false); }; a.play().catch(() => done(false)); });
      URL.revokeObjectURL(a.src);
      if (mine !== turn || !ok) return false;
    }
    sound = null;
    return true;
  }

  // what a block holds: who, when, the words, and a button for the voice. `listen`: starts the voice and resolves when it is over
  function peek(el, s, listen, why = "No voice was saved for this line.") {
    const spoken = s.type === "caller" || s.type === "agent", can = spoken && s.voice?.length && listen;
    el.hidden = false;
    el.innerHTML = `<p class="peek-who"><i class="block ${kind(s)}"></i><b>${NAME[kind(s)]}</b><time>${clock(s.at)}</time></p><p class="peek-text">${words(s.text, s.both, s.lang)}</p>`;
    if (!spoken) return;
    if (!can) { el.insertAdjacentHTML("beforeend", `<p class="small muted">${why}</p>`); return; }
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn sm"; el.appendChild(b);
    const idle = () => { b.textContent = "Play the voice"; b.setAttribute("aria-pressed", "false"); };
    const go = async () => { b.textContent = "Stop"; b.setAttribute("aria-pressed", "true"); await listen(); idle(); };
    b.onclick = () => (b.getAttribute("aria-pressed") === "true" ? hush() : go());
    go();
  }

  function line(s) {
    if (s.type === "system") return "";
    const at = `<time>${clock(s.at)}</time>`;
    if (s.type === "caller") return `<li class="caller" data-seq="${s.seq}"><p>${words(s.text, s.both, s.lang)}</p>${at}</li>` + (s.understood ? `<li class="why" data-seq="${s.seq}"><b>${esc(s.understood)}</b></li>` : "");
    if (s.type === "agent") return `<li class="agent" data-seq="${s.seq}"><p>${words(s.text, s.both, s.lang)}</p><span class="meta">${[s.sources.length ? "Source: " + esc(s.sources.join(", ")) : "", s.wait_ms ? `voice after ${(s.wait_ms / 1000).toFixed(1)} s` : ""].filter(Boolean).join(" · ")}</span>${at}</li>`;
    if (s.type === "sms") return `<li class="texted" data-seq="${s.seq}">${esc(s.text)}</li>`;
    return `<li class="why" data-seq="${s.seq}"><span class="${kind(s)}">${esc(s.text)}</span></li>`;
  }

  const clock = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
  const length = (s) => (s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`);
  function when(iso) {
    const d = new Date(iso), t = d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" }), day = (x) => x.toDateString();
    if (day(d) === day(new Date())) return `Today, ${t}`;
    return `${d.toLocaleDateString("en-IN", { day: "numeric", month: "short" })}, ${t}`;
  }
  // the picture and the title of a call in a list
  const shape = (c) => c.specialists[c.specialists.length - 1] || "key";
  const title = (c) => c.topics.find((t) => t !== "Talk to a person") || c.topics[0] || "Short call";

  // ---------------------------------------------------------------- the staff summary and the cost of a call, on every page the same
  const MOOD = { calm: ["Calm", "ok"], worried: ["Worried", "warn"], upset: ["Upset", "bad"] };
  function summary(d) {
    const [mood, tone] = MOOD[d.mood] || MOOD.calm;
    return `<dl class="gist-say"><dt>Why they called</dt><dd>${esc(d.why)}</dd><dt>What HaanJi did</dt><dd>${esc(d.done)}</dd><dt>Next step</dt><dd class="next">${esc(d.next)}</dd></dl>
      <p class="gist-foot"><span class="chip ${tone}">${mood} caller</span><span>Written by OpenAI. It never sees numbers.</span></p>`;
  }
  const rupees = (x) => (x > 0 && x < 0.005 ? "under ₹0.01" : `₹${x.toFixed(2)}`);
  const VOICE = { elevenlabs: "ElevenLabs", sarvam: "Sarvam" };
  const voices = (c) => (c.voices || []).map((v) => VOICE[v] || v).join(" and ") || (c.speaking > 0 ? "ElevenLabs" : "not used");
  function cost(c) {
    if (!c) return `<p class="muted">Nothing to count.</p>`;
    const parts = [["speaking", "Voice", voices(c)], ["listening", "Listening", c.listening > 0 ? "Sarvam" : "not used"], ["models", "Thinking", "AI models"]].map(([k, n, who]) => ({ k, n, who, v: c[k] }));
    const rate = c.inr_per_minute;
    return `<p class="cost-sum"><b>${rupees(c.inr)}</b>${rate == null ? `<span>${c.voice ? "Too short to give a cost per minute" : c.speaking > 0 ? "Typed call: nothing to listen to" : "Typed call: no voice was bought"}</span>`
      : `<span class="chip ${rate <= c.target ? "ok" : "warn"}">₹${rate.toFixed(2)} a minute</span>`}</p>
      <div class="cost-bar" aria-hidden="true">${parts.filter((p) => p.v > 0).map((p) => `<i class="c-${p.k}" style="flex-grow:${p.v}"></i>`).join("")}</div>
      <dl class="cost-parts">${parts.map((p) => `<dt class="c-${p.k}">${p.n} <small>${p.who}</small></dt><dd>${rupees(p.v)}</dd>`).join("")}</dl>
      <p class="small muted">Estimate at list prices. Phone line and hosting are not in it.</p>`;
  }

  return { summary, cost, voices, rupees, words, me, blocks, play, hush, peek, line, clock, length, when, shape, title, esc, kind, LANG, END, DESK };
})();
