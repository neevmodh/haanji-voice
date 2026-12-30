// Past calls: find one, watch it happen again, and check with your own browser that nobody changed its record.
(() => {
  const $ = (id) => document.getElementById(id), root = document.documentElement, R = window.CallRecord, esc = R.esc;
  const stage = document.querySelector("#play .stage").stage, H = () => ({ "X-HaanJi-Me": R.me() || "" });
  const FIELD = { savings: "#D9CDE6", business: "#FFBE2E", deposits: "#E8683A", debit_card: "#D9CDE6", credit_card: "#42265E",
    home_loan: "#FFBE2E", loans: "#D9CDE6", investments: "#42265E", insurance: "#FFBE2E", safety: "#E8683A" };
  const TIER = ["Not checked", "Verified by the last four digits", "Verified, and a one-time code"];
  const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let calls = [], open = null, at = 0, timer = 0, staff = false, everyone = false;

  // ---------------------------------------------------------------- the list
  function item(c) {
    const [end, tone] = R.END[c.outcome] || [c.outcome, "neutral"];
    return `<li><button type="button" data-id="${c.call_id}"${open && open.call_id === c.call_id ? ' aria-current="true"' : ""}><img src="/assets/obj/${R.shape(c)}.webp" width="74" height="74" alt="">
      <b>${esc(R.title(c))}</b><small>${R.when(c.started_at)} · ${R.length(c.seconds)} · ${esc(R.LANG[c.language] || c.language || "–")}${c.channel === "phone" ? " · phone line" : ""}</small>
      <span><i class="chip ${tone}">${end}</i>${c.actions.map((a) => `<i class="chip gold">${esc(a.ref)}</i>`).join("")}${c.refused ? `<i class="chip bad">${c.refused} refused</i>` : ""}</span></button></li>`;
  }

  async function load(more = false) {
    const p = new URLSearchParams();
    if (everyone) p.set("everyone", "true");
    if ($("find").value.trim()) p.set("q", $("find").value.trim());
    if ($("ended").value) p.set("outcome", $("ended").value);
    if (more && calls.length) p.set("before", calls[calls.length - 1].started_at);
    const res = await fetch("/api/history?" + p, { headers: H() }).catch(() => null);
    if (!res?.ok) { $("count").textContent = res?.status === 429 ? "Too many requests. Wait a minute." : "The calls could not be loaded. Try again."; return; }
    const d = await res.json();
    staff = d.staff;
    $("scope").hidden = !staff; $("signin").hidden = staff;
    calls = more ? [...calls, ...d.calls] : d.calls;
    $("list").innerHTML = calls.map(item).join("");
    const asked = $("find").value.trim() || $("ended").value;
    $("count").textContent = calls.length ? `${d.total} ${d.total === 1 ? "call" : "calls"} in the ${d.store === "postgres" ? "PostgreSQL" : "SQLite"} database${d.encrypted_at_rest ? ", encrypted" : ""}` : asked ? "No call matches." : "";
    $("older").hidden = !d.more;
    $("forget").hidden = everyone || !(calls.length || d.typed_calls);
    if (!calls.length && !asked && !open) $("none").hidden = false;
    if (calls.length) $("none").hidden = true;
  }

  // ---------------------------------------------------------------- one call
  async function show(id, focus) {
    stop();
    const res = await fetch(`/api/history/${encodeURIComponent(id)}`, { headers: H() }).catch(() => null);
    if (!res?.ok) { open = null; $("play").hidden = true; $("none").hidden = false; $("noneText").textContent = res?.status === 404 ? "This call was not made in this browser, so it stays closed." : "The call could not be opened. Try again."; return; }
    const d = await res.json(), c = calls.find((x) => x.call_id === id) || null;
    open = { ...d, row: c };
    $("none").hidden = true; $("play").hidden = false;
    document.querySelectorAll("#list button").forEach((b) => (b.dataset.id === id ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current")));
    if (location.hash.slice(1) !== id) history.replaceState(null, "", "#" + id);
    const rows = d.steps.filter((s) => s.type === "caller" || s.type === "agent"), r = d.receipt, waits = d.steps.filter((s) => s.wait_ms).map((s) => s.wait_ms).sort((a, b) => a - b);
    $("title").textContent = c ? R.title(c) : "Call";
    $("facts").innerHTML = Object.entries({
      When: `${R.when(d.started_at)}${c ? `, ${R.length(c.seconds)}` : ""}`,
      Language: c ? R.LANG[c.language] || c.language || "–" : "–",
      Caller: c ? TIER[c.tier] || TIER[0] : "–",
      Done: r.actions.map((a) => `${a.action}, reference ${a.ref_id}`).join("; ") || "Nothing was changed",
      ...(r.transferred_to ? { "Handed to": `${r.transferred_to.toLowerCase()} team` } : {}),
      ...(waits.length ? { "Voice started": `after ${(waits[Math.floor(waits.length / 2)] / 1000).toFixed(1)} s, in the middle case` } : {}),
    }).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("");
    $("cost").innerHTML = R.cost(d.cost);
    gist(d);
    $("lines").innerHTML = d.steps.map(R.line).join("") || "<li>No words were recorded.</li>";
    $("tape").replaceChildren(); R.blocks($("tape"), d.steps, pick); $("peek").hidden = true;
    $("scrub").max = d.steps.length - 1;
    $("seals").textContent = `${d.records} records. ${d.intact ? "The server says every seal holds." : "THE SERVER FOUND A BROKEN SEAL."}`;
    $("seals").className = d.intact ? "" : "bad";
    $("prove").disabled = false;
    move(d.steps.length - 1, false);
    if (!rows.length) $("lines").innerHTML = "<li>No words were recorded.</li>";
    if (focus) $("play").scrollIntoView({ behavior: calm() ? "auto" : "smooth", block: "start" });
  }

  // the short summary: written once, the first time a finished call is opened, and kept with the call
  async function gist(d) {
    const box = $("sum"), id = d.call_id;
    if (d.summary) { box.innerHTML = R.summary(d.summary); return; }
    if (!d.can_summarise) { box.innerHTML = `<p class="muted">No summary for this call.</p>`; return; }
    box.innerHTML = `<div class="gist-wait"><i></i><i></i><i></i></div><p class="small muted">OpenAI is reading the call…</p>`;
    const res = await fetch(`/api/history/${encodeURIComponent(id)}/summary`, { method: "POST", headers: H() }).catch(() => null);
    const got = res?.ok ? (await res.json()).summary : null;
    if (open?.call_id !== id) return;
    box.innerHTML = got ? R.summary(got) : `<p class="muted">No summary could be written. The conversation below is complete.</p>`;
  }

  // the object, the room and the page follow the record that is being looked at
  function move(i, follow = true) {
    at = Math.max(0, Math.min(open.steps.length - 1, i));
    const past = open.steps.slice(0, at + 1), s = past[at], desk = past.filter((x) => x.type === "note" && FIELD[x.shape]).pop()?.shape;
    const said = past.filter((x) => x.type === "agent").pop(), field = FIELD[desk] || "#D9CDE6";
    root.style.setProperty("--field", field); root.dataset.ink = field === "#42265E" ? "light" : "dark";
    const shape = s.type === "sms" ? "bubble" : s.type === "check" ? { stop: "safety", wait: "lock", ok: "lock", done: "key" }[s.tone] : s.shape || (said?.move === "VERIFY" ? "lock" : said?.move === "CONFIRM" || said?.move === "ACT" ? "key" : desk || "key");
    stage.field(field); stage.morph(shape);
    stage.mode(s.type === "caller" ? "listen" : s.tone === "done" || (s.type === "agent" && s.move === "ACT") ? "done" : s.type === "agent" ? (s.move === "CONFIRM" ? "gate" : "speak") : s.tone === "wait" ? "gate" : "idle");
    $("scrub").value = at; $("scrub").setAttribute("aria-valuetext", `${R.clock(s.at)}, ${s.text}`);
    $("time").textContent = R.clock(s.at);
    $("now").textContent = s.text;
    [...$("tape").children].forEach((b, n) => { b.classList.toggle("here", n === at); b.classList.toggle("later", n > at); });
    document.querySelectorAll("#lines li").forEach((li) => { const q = Number(li.dataset.seq); li.classList.toggle("later", q > s.seq); li.classList.toggle("here", follow && q === s.seq); });
    if (follow) {
      const li = [...document.querySelectorAll("#lines li.here")].pop(), box = $("lines");
      if (li) box.scrollTo({ top: li.offsetTop - box.offsetTop - box.clientHeight * 0.55, behavior: calm() ? "auto" : "smooth" });
    }
  }
  const voices = (s) => (s.voice || []).map((c) => `/api/history/${encodeURIComponent(open.call_id)}/voice/${c}`);
  // one block, or one line of the conversation: its words, and its voice
  function pick(i) {
    if (i < 0) return;
    stop(); move(i);
    const s = open.steps[i];
    R.peek($("peek"), s, () => R.play(voices(s), H(), Number($("speed").value)), "No voice was saved for this line: it was typed, or the call is from before voices were saved.");
  }
  $("lines").onclick = (e) => { const li = e.target.closest("li[data-seq]"); if (li && !getSelection().toString()) pick(open.steps.findIndex((s) => s.seq === Number(li.dataset.seq))); };
  function stop() { clearTimeout(timer); timer = 0; R.hush(); $("run").textContent = "Play it again"; $("run").setAttribute("aria-pressed", "false"); if (open) stage.mode("idle"); }
  async function next() {
    if (at >= open.steps.length - 1) { stop(); return; }
    move(at + 1);
    const s = open.steps[at], id = open.call_id, here = at;
    if (s.voice?.length) {                    // the real voices, one after the other
      const mark = (timer = setTimeout(() => {}, 0));
      const played = await R.play(voices(s), H(), Number($("speed").value));
      if (timer !== mark || open.call_id !== id || at !== here) return;       // stopped, or moved elsewhere meanwhile
      if (played) { timer = setTimeout(next, 250); return; }
    }
    const read = s.type === "agent" || s.type === "caller" ? 700 + Math.min(2600, s.text.length * 26) : s.type === "system" ? 160 : 1000;
    timer = setTimeout(next, read / Number($("speed").value));
  }
  $("run").onclick = () => {
    if (timer) { stop(); return; }
    if (at >= open.steps.length - 1) move(0);
    $("peek").hidden = true;
    $("run").textContent = "Pause"; $("run").setAttribute("aria-pressed", "true");
    timer = setTimeout(next, 500);
  };
  $("scrub").oninput = () => { stop(); move(Number($("scrub").value)); };

  // ---------------------------------------------------------------- the proof: this browser works out every seal again
  async function sealed() {
    const res = await fetch(`/api/history/${encodeURIComponent(open.call_id)}/sealed`, { headers: H() }).catch(() => null);
    if (res?.ok) return res.json();
    $("seals").textContent = res?.status === 409 ? "This server has no key, so its rows are not encrypted and are not handed out." : "The rows could not be loaded. Try again.";
    return null;
  }
  $("prove").onclick = async () => {
    stop();
    $("prove").disabled = true;
    const id = open.call_id, d = await sealed();
    if (!d || open.call_id !== id) return;
    let good = 0;
    const tape = [...$("tape").children], block = new Map(open.steps.map((s, n) => [s.seq, tape[n]]));      // the summary has a record, but no block
    for (const r of d.rows) {
      const text = [r.prev_hash, r.ts, d.call_id, r.event, r.payload].join("\u001f");
      const hash = [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)))].map((b) => b.toString(16).padStart(2, "0")).join("");
      if (open.call_id !== id) return;
      const ok = hash === r.hash;
      good += ok;
      block.get(r.seq)?.classList.remove("later"); block.get(r.seq)?.classList.add(ok ? "proved" : "broken");
      $("seals").textContent = `Record ${r.seq}: ${hash.slice(0, 24)}… ${ok ? "matches" : "DOES NOT MATCH"}`;
      if (!calm()) await new Promise((r2) => setTimeout(r2, Math.min(70, 2200 / d.rows.length)));
    }
    $("seals").textContent = good === d.rows.length ? `${good} of ${good} seals match. Your browser worked them out, not our server.` : `${d.rows.length - good} of ${d.rows.length} records were changed after they were written.`;
    $("seals").className = good === d.rows.length ? "good" : "bad";
    $("prove").disabled = false;
  };

  function save(name, type, text) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  $("saveText").onclick = () => save(`${open.call_id}.txt`, "text/plain", [`HaanJi call ${open.call_id}`, `Started ${open.started_at}`, "Simulated bank data", "",
    ...open.steps.filter((s) => s.type !== "system").map((s) => `${R.clock(s.at)}  ${{ caller: "Caller", agent: "HaanJi", sms: "SMS" }[s.type] || "  Check"}: ${s.text}`)].join("\n") + "\n");
  $("saveSealed").onclick = async () => { const d = await sealed(); if (d) save(`${open.call_id}-sealed.json`, "application/json", JSON.stringify(d, null, 1)); };

  // ---------------------------------------------------------------- controls
  let wait = 0;
  $("find").oninput = () => { clearTimeout(wait); wait = setTimeout(load, 250); };
  $("ended").onchange = () => load();
  $("older").onclick = () => load(true);
  $("list").onclick = (e) => { const b = e.target.closest("button"); if (b) show(b.dataset.id, innerWidth <= 1000); };
  $("scope").onclick = async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    everyone = b.dataset.scope === "all";
    $("scope").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === b));
    await load(); if (calls.length) show(calls[0].call_id);
  };
  $("forget").onclick = () => $("sure").showModal();
  $("sure").addEventListener("close", async () => {
    if ($("sure").returnValue !== "yes") return;
    await fetch("/api/history/forget", { method: "POST", headers: H() }).catch(() => {});
    stop(); open = null; $("play").hidden = true; history.replaceState(null, "", location.pathname);
    $("find").value = $("ended").value = "";
    await load();
  });
  addEventListener("hashchange", () => { const id = location.hash.slice(1); if (id && open?.call_id !== id) show(id, true); });

  load().then(() => {
    const id = location.hash.slice(1) || calls[0]?.call_id;
    if (id) show(id, false);
  });
})();
