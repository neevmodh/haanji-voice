// Engineer view: one call as its machine parts. Every number comes from the call's own records.
(() => {
  const $ = (id) => document.getElementById(id), R = window.CallRecord, esc = R.esc, SLOW = 2000;
  const sec = (ms) => (ms == null ? "–" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`);
  const model = (m) => ({ "gpt-6-luna": "OpenAI gpt-6-luna", "gpt-6-luna+gemma4": "OpenAI, spare Gemma 4", "sarvam-105b": "Sarvam 105B" }[m] || m || "rules, no model");
  let call = null, picked = null, following = false, calls = [], drawn = "";

  const problem = (t) => { $("msg").textContent = t || ""; $("msg").hidden = !t; };
  async function get(url) {
    const r = await fetch(url).catch(() => null);
    if (r?.status === 401) { location.replace("/staff?next=/engineer"); return null; }
    problem(r?.ok ? "" : r?.status === 404 ? "There is no such call." : r?.status === 429 ? "Too many requests. Waiting a minute." : "The call could not be loaded. Trying again.");
    return r?.ok ? r.json() : null;
  }

  // the path of a sentence: the middle time of the call, or the times of the turn that is chosen
  function flow() {
    const t = picked == null ? null : call.turns[picked], of = (ks) => (t ? t.steps : call.turns.flatMap((x) => x.steps)).filter((s) => ks.includes(s.kind));
    const mid = (v) => { const a = v.filter((x) => x != null).sort((x, y) => x - y); return a.length ? a[Math.floor(a.length / 2)] : null; };
    const timed = (k) => mid((t ? [t] : call.turns).filter((x) => x.heard != null).map((x) => x[k]));
    const ai = (name, ks) => { const s = of(ks); return { name, who: [...new Set(s.map((x) => model(x.model)))].join(", ") || "not needed", ms: mid(s.map((x) => x.ms)), used: s.length > 0 }; };
    const checks = (t ? t.checks : call.turns.flatMap((x) => x.checks)), stop = checks.filter((c) => c.tone === "stop").length, voice = call.cost.voice;
    const sources = (t ? t.sources : [...new Set(call.turns.flatMap((x) => x.sources))]);
    const cells = [
      { name: "Listen", who: voice ? "Sarvam speech to text" : "typed", ms: timed("listen_ms"), used: timed("listen_ms") != null },
      ai("Understand", ["understand", "understand_waiting"]),
      { name: "Policy Gate", who: checks.length ? `${checks.length} ${checks.length === 1 ? "decision" : "decisions"}, ${stop} refused` : "fixed rules, no AI", text: checks.length ? (stop ? "refused" : "allowed") : "–", used: checks.length > 0 },
      { ...ai("Facts", ["kb_select"]), ...(sources.length ? { who: t ? sources.join(", ") : `${sources.length} ${sources.length === 1 ? "source" : "sources"}`, used: true } : {}) },
      ai("Check", ["check"]), ai("Word", ["write", "phrase", "chat"]),
      { name: "Speak", who: voice ? R.voices(call.cost) : "typed", ms: timed("voice_ms"), used: timed("voice_ms") != null }];
    $("flow").innerHTML = cells.map((c) => `<li class="${c.used ? "used" : ""}"><b>${c.name}</b><small>${esc(c.who)}</small><span class="ms">${c.text || (c.ms == null ? (c.used ? "ready" : "–") : sec(c.ms))}</span></li>`).join("");
  }

  function lanes(t, scale) {
    const start = Math.min(...t.steps.map((s) => s.from)), before = t.listen_ms || 0, rows = [];
    if (t.listen_ms != null) rows.push(["Listen", "speech to text", 0, t.listen_ms, "l-listen", ""]);
    t.steps.forEach((s) => rows.push([s.name, [model(s.model), s.card ? `card ${s.card}` : "", s.tone === "stop" ? s.outcome.replace(/_/g, " ") : ""].filter(Boolean).join(", "), before + s.from - start, s.ms, "l-ai", s.tone]));
    if (t.voice_ms != null && t.wait_ms != null) rows.push(["Speak", "first sound", Math.max(0, t.wait_ms - t.voice_ms), t.voice_ms, "l-voice", ""]);
    return rows.map(([n, who, a, ms, c, tone]) => `<div class="lane"><span>${n}<small>${esc(who)}</small></span><span class="rail-x ${c}"><i class="${tone === "stop" ? "stop" : ""}" style="left:${Math.min(98, (100 * a) / scale)}%;width:${Math.min(100 - Math.min(98, (100 * a) / scale), (100 * ms) / scale)}%"></i></span><span class="n">${sec(ms)}</span></div>`).join("")
      || `<p class="small muted">${t.heard == null ? "HaanJi spoke first. No AI step." : "Answered by fixed rules. No AI model was asked."}</p>`;
  }

  function draw() {
    const c = call.cost, asked = call.turns.filter((t) => t.heard != null), n = call.turns.reduce((k, t) => k + t.steps.length, 0);
    const cell = (v, l, small = "") => `<div><b>${v}</b><span>${l}</span>${small ? `<small>${small}</small>` : ""}</div>`;
    $("state").textContent = call.live ? "This call is going on now" : `${call.records} sealed records${call.intact ? "" : ", A SEAL IS BROKEN"}`;
    $("top").innerHTML = cell(sec(call.middle_wait_ms), "middle wait for the voice", call.slowest_wait_ms ? `slowest ${sec(call.slowest_wait_ms)}` : "") + cell(asked.length, "caller turns") + cell(n, "AI steps", asked.length ? `${(n / asked.length).toFixed(1)} a turn` : "")
      + cell(call.turns.reduce((k, t) => k + t.checks.length, 0), "rule decisions") + cell(R.rupees(c.inr), "AI cost", c.inr_per_minute == null ? "" : `₹${c.inr_per_minute.toFixed(2)} a minute`);
    flow();
    const scale = Math.max(1500, ...call.turns.map((t) => Math.max(t.wait_ms || 0, t.steps.length ? (t.listen_ms || 0) + Math.max(...t.steps.map((s) => s.to)) - Math.min(...t.steps.map((s) => s.from)) : 0)));
    $("turns").innerHTML = call.turns.map((t, i) => `<li data-i="${i}" class="${i === picked ? "on" : ""}"><div><p class="who">${R.clock(t.at / 1000)}${t.asked ? ` · ${esc(t.asked)}` : ""}</p><p class="ask">${t.heard == null ? "HaanJi speaks first" : esc(t.heard)}</p><p class="ans">${esc(t.reply || "")}</p></div>
      <div class="lanes">${lanes(t, scale)}${t.checks.length ? `<div class="why">${t.checks.map((k) => `<span class="${k.tone}">${esc(k.text)}</span>`).join("")}</div>` : ""}
      ${t.wait_ms != null && t.heard != null ? `<p class="total"><span>The caller waited <b class="${t.wait_ms > SLOW ? "slow" : ""}">${sec(t.wait_ms)}</b></span><span>${R.rupees(t.models_inr + t.voice_inr)}</span></p>` : ""}</div></li>`).join("") || "<li>Nothing was said yet.</li>";
    $("steps").innerHTML = `<thead><tr><th>Step</th><th>Model</th><th class="num">Times</th><th class="num">Middle</th><th class="num">Cost</th></tr></thead><tbody>${call.steps.map((s) => `<tr><th scope="row">${s.name}</th><td>${esc(s.models.map(model).join(", "))}</td><td class="num">${s.calls}</td><td class="num">${sec(s.middle_ms)}</td><td class="num">${R.rupees(s.inr)}</td></tr>`).join("") || '<tr><td colspan="5">No AI model was asked in this call.</td></tr>'}</tbody>`;
    $("cost").innerHTML = R.cost(c);
  }

  async function open(id, fresh = true) {
    const d = await get(`/api/trace/${encodeURIComponent(id)}`);
    if (!d) return;
    if (fresh) picked = null;
    const now = `${id}/${d.records}/${d.live}`;
    if (!fresh && now === drawn) return;
    const grew = !fresh && call?.call_id === id && d.turns.length > call.turns.length;
    drawn = now; call = d;
    if (following && d.turns.length) picked = d.turns.length - 1;
    if (location.hash.slice(1) !== id) history.replaceState(null, "", "#" + id);
    $("pick").value = id;
    draw();
    const stage = document.querySelector(".lead-stage").stage;
    stage?.mode(d.live ? "listen" : "idle");
    if (grew) $("turns").lastElementChild.scrollIntoView({ block: "nearest", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }
  async function list() {
    const d = await get("/api/trace");
    if (!d) return;
    calls = d.calls;
    const id = location.hash.slice(1), other = id && !calls.some((c) => c.call_id === id) ? `<option value="${esc(id)}">${esc(id)}</option>` : "";
    $("pick").innerHTML = other + calls.map((c) => `<option value="${esc(c.call_id)}">${R.when(c.started_at)}, ${R.length(c.seconds)}: ${esc(R.title(c))}${c.mode === "voice" ? "" : " (typed)"}</option>`).join("");
    if (call) $("pick").value = call.call_id;
  }

  $("pick").onchange = () => { follow(false); open($("pick").value); };
  $("turns").onclick = (e) => { const li = e.target.closest("li[data-i]"); if (!li || getSelection().toString()) return; const i = Number(li.dataset.i); picked = picked === i ? null : i; [...$("turns").children].forEach((x, k) => x.classList.toggle("on", k === picked)); flow(); };
  function follow(on) { following = on; $("follow").setAttribute("aria-pressed", String(on)); $("follow").textContent = on ? "Following the newest call" : "Follow the newest call"; }
  $("follow").onclick = async () => { follow(!following); if (following) { await list(); if (calls[0]) open(calls[0].call_id); } };
  $("otel").onclick = async () => {
    if (!call) return;
    const d = await get(`/api/trace/${encodeURIComponent(call.call_id)}/otlp`);
    if (!d) return;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(d, null, 1)], { type: "application/json" })); a.download = `${call.call_id}-otlp.json`; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  addEventListener("hashchange", () => { const id = location.hash.slice(1); if (id && id !== call?.call_id) { follow(false); open(id); } });
  setInterval(async () => {
    if (!following || document.hidden) return;
    await list();
    if (calls[0]) open(calls[0].call_id, calls[0].call_id !== call?.call_id);
  }, 3500);
  list().then(() => { const id = location.hash.slice(1) || calls.find((c) => c.mode === "voice")?.call_id || calls[0]?.call_id; if (id) open(id); else problem("No call is stored yet. Make a call first."); });
})();
