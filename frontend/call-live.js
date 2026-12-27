// Around the live call: questions to tap, the clock, mute, the real voice level, the growing record and earlier calls.
// The call itself is app.js. If this file is missing, the call still works by voice and by typing.
window.CallLive = (() => {
  const $ = (id) => document.getElementById(id), root = $("room"), R = window.CallRecord, esc = R.esc;
  const VERBS = { slower: "Slower", simpler: "Simpler words", person: "A person" };
  let words = null, started = 0, tick = 0, muted = false, meter = 0;

  // ---------------------------------------------------------------- one tap says it
  const lang = () => { const l = $("recLang").value.slice(0, 2); return l === "en" ? "hinglish" : l; };
  const spoken = () => (words && (words[state.lang] || words[lang()] || words.hinglish)) || null;      // the language the call is in now
  const live = () => state.call && !state.ended;

  async function say(text) {
    if (!live()) await startCall();
    send(text);
  }
  const chip = (text, more = "") => `<button type="button" data-say="${esc(text)}"${more}>${esc(text)}</button>`;

  function suggest() {
    const w = live() ? spoken() : words && (words[lang()] || words.hinglish);
    if (!w) return;
    const box = $("asks"), wait = live() && state.last ? state.last.awaiting : null;
    if (wait !== "otp") $("sms").classList.add("hidden");              // a used code is only clutter
    let label = live() ? "Ask next" : "Or tap a question. The call starts and says it for you.", html;
    const missing = wait === "clarify" ? state.last.missing : null;
    if (missing === "mode") {
      label = "Tap an answer, or say it"; html = w.modes.map((t) => chip(t)).join("");
    } else if (wait === "auth" || missing === "account" || missing === "card") {
      const digits = [...document.querySelectorAll("#testRefsList li")].map((li) => [li.querySelector("span").textContent, li.querySelector("b").textContent]);
      label = missing ? "Which one? Tap it, or say its last four digits." : "Testing: this caller’s digits. One of them, or try a wrong one.";
      html = digits.map(([name, d]) => `<button type="button" data-say="${d}">${esc(name)} <b>${d}</b></button>`).join("") + (missing ? "" : `<button type="button" data-say="1234">Wrong: <b>1234</b></button>`);
    } else if (wait === "confirm") {
      label = "Only a clear yes counts. Try the third one.";
      html = [w.yes, w.no, w.twist].map((t) => chip(t)).join("");
    } else if (wait === "sms_offer") {
      label = "Tap an answer, or say it"; html = [w.yes, w.no].map((t) => chip(t)).join("");
    } else if (wait === "otp") {
      label = "The code goes on the keypad, not by voice."; html = "";
    } else {
      html = (live() && state.last?.can_text && !state.last.texted ? chip(w.sms, ' class="send"') : "") + w.ask.map((a) => `<button type="button" class="ask${a.trick ? " trick" : ""}" data-say="${esc(a.text)}"><img src="/assets/obj/${a.shape}.webp" width="44" height="44" alt="">${esc(a.text)}</button>`).join("");
    }
    $("asksLabel").textContent = label;
    box.innerHTML = html;
    box.lang = lang() === "hinglish" ? "hi-Latn" : lang();
  }
  // the answers to tap take room from the conversation: keep its last line in view when they grow
  const log = $("transcript");
  new ResizeObserver(() => { if (live()) log.scrollTo({ top: log.scrollHeight, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); }).observe(log);
  $("asks").onclick = (e) => { const b = e.target.closest("button"); if (b) say(b.dataset.say); };
  document.querySelectorAll("[data-help]").forEach((b) => { b.textContent = VERBS[b.dataset.help]; b.onclick = () => { const w = spoken(); if (live() && w) send(w.help[b.dataset.help]); }; });

  // ---------------------------------------------------------------- mute, larger text
  $("mute").onclick = () => {
    muted = !muted;
    ServerVoice.mute(muted); StreamVoice.mute(muted);
    if ($("engine").value === "browser") { if (muted) stopListening(); else startListening(); }
    $("mute").setAttribute("aria-pressed", muted); $("mute").textContent = muted ? "Unmute" : "Mute";
  };
  // customer view shows only the call; judge view, the default, also shows every decision. ?view=customer opens it directly
  function view(customer) {
    root.closest(".live").classList.toggle("customer", customer);
    $("viewBtn").textContent = customer ? "Judge view" : "Customer view";
    $("viewBtn").setAttribute("aria-pressed", customer);
    try { localStorage.setItem("haanji-view", customer ? "customer" : "judge"); } catch (_) {}
  }
  let kept = null; try { kept = localStorage.getItem("haanji-view"); } catch (_) {}
  view((new URLSearchParams(location.search).get("view") || kept) === "customer");
  $("viewBtn").onclick = () => view(!root.closest(".live").classList.contains("customer"));
  $("larger").onclick = () => {
    const on = !root.classList.contains("larger");
    root.classList.toggle("larger", on);
    $("larger").setAttribute("aria-pressed", on);
  };

  // ---------------------------------------------------------------- the real voices: the caller below the line, HaanJi above
  const wave = $("wave"), pen = wave.getContext("2d"), past = [];
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  function draw() {
    meter = requestAnimationFrame(draw);
    const on = $("engine").value, l = on === "stream" ? StreamVoice.level() : on === "sarvam" ? ServerVoice.level() : { mic: 0, voice: state.speaking ? null : 0 };
    const beat = (Math.sin(performance.now() / 90) + 1) * 0.2 + 0.25;               // speaking, but its loudness cannot be measured
    const voice = l.voice === null ? beat : l.voice, stage = document.querySelector("#scene .stage").stage;
    if (stage) stage.level(voice > 0.02 ? voice : l.mic > 0.05 ? l.mic : null);
    const w = wave.clientWidth, h = wave.clientHeight, d = Math.min(2, devicePixelRatio || 1);
    if (wave.width !== w * d) { wave.width = w * d; wave.height = h * d; }
    past.push([voice, muted ? 0 : l.mic]);
    const n = Math.floor(w / 6);
    while (past.length > n) past.shift();
    pen.setTransform(d, 0, 0, d, 0, 0);
    pen.clearRect(0, 0, w, h);
    const bar = (x, y, tall, colour) => { pen.fillStyle = colour; pen.beginPath(); pen.roundRect(x, y, 4, tall, 2); pen.fill(); };
    past.forEach(([v, m], i) => {
      const x = w - (past.length - i) * 6, mid = h / 2;
      const up = 2 + v * (mid - 3), down = 2 + m * (mid - 3);
      bar(x, mid - 1 - up, up, "#E8683A"); bar(x, mid + 1, down, "#42265E");
    });
  }

  // ---------------------------------------------------------------- the change that waits for a yes, safety alerts, measured speed
  const WORD = { waiting: "Waiting for a clear yes", done: "Done by the bank", stopped: "Nothing was changed" };
  let fade = 0;
  function reply(r) {
    const a = r.action, box = $("action");
    clearTimeout(fade);
    if (a) {
      box.dataset.state = a.state; box.hidden = false;
      box.innerHTML = `<p class="action-top"><b>${esc(a.title)}</b><span>${WORD[a.state]}</span></p>` + (a.rows.length ? `<dl>${a.rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>` : "");
      if (a.state !== "waiting") fade = setTimeout(() => { box.hidden = true; }, 12000);
    } else box.hidden = true;
    $("alert").hidden = !r.alert;
    if (r.alert) $("alertText").textContent = r.alert;
    if (r.timings_ms?.tts) speed({ think_ms: r.timings_ms.engine, voice_ms: r.timings_ms.tts, listen_ms: r.timings_ms.stt });
  }
  const sec = (ms) => `${(ms / 1000).toFixed(2)} s`;
  function speed(t) {
    const total = t.since_last_word_ms ?? t.first_audio_ms;
    $("speed").hidden = false;
    $("speedTotal").textContent = total == null ? "This reply" : sec(total);
    $("speedWhat").textContent = t.since_last_word_ms != null ? "from the caller’s last word to HaanJi’s voice" : total == null ? "" : "from the request to HaanJi’s voice";
    $("speedParts").innerHTML = [["Hearing", t.listen_ms], ["Thinking and checks", t.think_ms], ["Voice", t.voice_ms]].filter(([, v]) => v != null).map(([k, v]) => `<div><dt>${k}</dt><dd>${sec(v)}</dd></div>`).join("");
  }
  function subtitles(on) {
    document.body.classList.toggle("english", on);
    $("englishBtn").setAttribute("aria-pressed", on);
    try { localStorage.setItem("haanji-english", on ? "1" : ""); } catch (_) {}
  }
  let wants = null; try { wants = localStorage.getItem("haanji-english"); } catch (_) {}
  subtitles(wants === "1");
  $("englishBtn").onclick = () => {
    subtitles(!document.body.classList.contains("english"));
    const last = [...$("transcript").querySelectorAll("li.agent")].pop();
    if (last && state.last) english(last, state.last.text);
  };

  // ---------------------------------------------------------------- the call starts and ends
  function look() {
    const on = $("callBtn").classList.contains("end"), was = root.dataset.call;
    root.dataset.call = on ? "live" : was === "live" ? "over" : was;
    if (on && was !== "live") {
      started = Date.now(); muted = false; past.length = 0;
      $("speed").hidden = true;
      $("mute").setAttribute("aria-pressed", false); $("mute").textContent = "Mute";
      tick = setInterval(() => { $("clock").textContent = R.clock((Date.now() - started) / 1000); }, 500);
      if (!calm.matches) draw();
    }
    if (!on && was === "live") {
      clearInterval(tick); cancelAnimationFrame(meter);
      if ($("action").dataset.state === "waiting") $("action").hidden = true;
      const s = document.querySelector("#scene .stage").stage; if (s) s.level(null);
      setTimeout(recent, 900);
    }
    suggest();
  }
  new MutationObserver(look).observe($("callBtn"), { attributes: true, attributeFilter: ["class"] });
  new MutationObserver(suggest).observe($("transcript"), { childList: true });
  $("recLang").addEventListener("change", suggest);
  $("another").onclick = () => { root.dataset.call = "idle"; $("receiptCard").classList.add("hidden"); $("transcript").replaceChildren(); suggest(); $("people").querySelector("input:checked")?.focus(); };

  // ---------------------------------------------------------------- the record grows; earlier calls
  let steps = [], theCall = null;
  async function pick(i) {
    await refreshLedger();                    // the newest voices are saved a moment after they are spoken
    const s = steps[i];
    if (!s) return;
    [...$("blocks").children].forEach((b, n) => b.classList.toggle("picked", n === i));
    const urls = (s.voice || []).map((c) => `/api/calls/${theCall}/voice/${c}`);
    R.peek($("peek"), s, state.ended ? () => R.play(urls) : null, s.voice?.length ? "You can play the voice when the call is over." : undefined);
  }
  function record(rec) {
    steps = rec.steps; theCall = state.call;
    if (!steps.length) { R.hush(); $("peek").hidden = true; }
    R.blocks($("blocks"), steps, pick);
  }
  async function recent() {
    const key = R.me();
    if (!key) return;
    const res = await fetch("/api/history", { headers: { "X-HaanJi-Me": key } }).catch(() => null);
    if (!res?.ok) return;
    const { calls, total } = await res.json();
    $("recentCard").hidden = !calls.length;
    $("recentAll").textContent = total > 4 ? `See all ${total}` : "See them all";
    $("recent").innerHTML = calls.slice(0, 4).map((c) => `<li><a href="/calls#${c.call_id}"><img src="/assets/obj/${R.shape(c)}.webp" width="84" height="84" alt=""><b>${esc(R.title(c))}</b><small>${R.when(c.started_at)} · ${R.length(c.seconds)}</small></a></li>`).join("");
  }

  fetch("/static/prompts.json").then((r) => r.json()).then((w) => { words = w; suggest(); }).catch(() => {});
  recent();
  return { record, reply, speed, wantsEnglish: () => document.body.classList.contains("english") };
})();
