// Agent desk: the queue on the left, one call on the right with its summary, its cost and what is left to do.
// Staff are known by their sign-in cookie. The queue refreshes every four seconds without losing the open call.
(() => {
  const $ = (id) => document.getElementById(id), R = window.CallRecord, esc = R.esc, H = { "Content-Type": "application/json" };
  const TEAM = { CARDS: "Cards", LOANS: "Loans", FRAUD: "Fraud and safety", GRIEVANCE: "Customer care", ACCOUNTS: "Accounts", DEPOSITS: "Deposits" };
  const TABS = [["queued", "Waiting"], ["accepted", "Taken"], ["resolved", "Resolved"], ["leads", "Leads"]];
  const team = (d) => TEAM[d] || String(d || "Customer care").toLowerCase().replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
  const mmss = (s) => (s >= 86400 ? `${Math.floor(s / 86400)}d ${Math.floor((s % 86400) / 3600)}h` : s >= 3600 ? `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`);
  const words = (t) => String(t || "").replace(/_/g, " ");
  const known = new Set(), asked = new Set();
  let items = [], leads = [], data = null, tab = null, chosen = location.hash.slice(1) || null, drawn = "", first = true;

  const problem = (t) => { $("msg").textContent = t || ""; $("msg").hidden = !t; };
  try { $("me").value = localStorage.getItem("desk-name") || ""; } catch { /* private window */ }
  $("me").onchange = () => { try { localStorage.setItem("desk-name", $("me").value.trim()); } catch { /* private window */ } };

  // the closing note is asked for on the page, so the queue keeps refreshing behind it
  const askNote = () => new Promise((done) => {
    const box = $("noteBox");
    $("note").value = ""; box.returnValue = "";
    box.onclose = () => done(box.returnValue === "ok" ? $("note").value.trim() : null);
    box.showModal();
  });
  async function act(id, action) {
    const note = action === "resolve" ? await askNote() : "";
    if (note === null) return;
    const r = await fetch(`/api/desk/${id}/${action}`, { method: "POST", headers: H, body: JSON.stringify({ agent: $("me").value.trim() || "agent-1", note }) }).catch(() => null);
    problem(r?.ok ? "" : r ? (await r.json()).detail : "No connection. Try again.");
    if (r?.ok) tab = action === "accept" ? "accepted" : "resolved";
    load();
  }

  function row(i) {
    const time = i.status === "queued" ? `<span class="t${i.late ? " late" : ""}">${i.late ? "late, " : ""}${mmss(i.waiting_s)}</span>` : `<span class="t">${i.status === "accepted" ? esc(i.agent) : R.when(i.queued_at)}</span>`;
    return `<li class="${known.has(i.call_id) || first ? "" : "new"}"><button type="button" data-id="${esc(i.call_id)}"${i.call_id === chosen ? ' aria-current="true"' : ""}><span class="line"><b>${esc(team(i.department))}</b>${time}</span>
      <small>${esc(i.ai_summary?.why || i.about || words(i.reason))}</small><small>${esc(i.language)} · ${i.verified ? "verified" : "not verified"}${i.priority >= 40 ? " · urgent" : ""}${i.callback && i.status !== "resolved" ? " · <b>call back needed</b>" : ""}</small></button></li>`;
  }
  const lead = (l) => `<li class="lead"><b>${esc(words(l.product))}</b><br>${esc(l.customer_ref)} · ${esc(l.language)}<br>Call back: ${esc(l.preferred_time)}<br><small>${esc(l.ref_id)}</small></li>`;

  function list() {
    const n = { queued: 0, accepted: 0, resolved: 0, leads: leads.length };
    items.forEach((i) => n[i.status]++);
    if (!tab) tab = items.find((i) => i.call_id === chosen)?.status || TABS.find(([k]) => k !== "leads" && n[k])?.[0] || "queued";
    $("tabs").innerHTML = TABS.map(([k, t]) => `<button type="button" data-tab="${k}" aria-pressed="${k === tab}">${t} ${n[k]}</button>`).join("");
    const mine = items.filter((i) => i.status === tab), top = $("list").scrollTop;
    if (tab === "resolved") mine.sort((a, b) => (a.queued_at < b.queued_at ? 1 : -1));
    if (tab !== "leads" && !mine.some((i) => i.call_id === chosen)) chosen = mine[0]?.call_id || null;
    const none = { queued: "Nobody is waiting.", accepted: "No call is with an agent.", resolved: "Nothing resolved yet.", leads: "No leads yet." }[tab];
    $("list").innerHTML = (tab === "leads" ? leads.map(lead) : mine.map(row)).join("") || `<li class="none">${none}</li>`;
    $("list").scrollTop = top;
    items.forEach((i) => known.add(i.call_id));
    first = false;
  }

  function show() {
    const i = items.find((x) => x.call_id === chosen), box = $("case");
    if (!i) { box.innerHTML = `<p class="pick-one">${tab === "leads" ? "Leads are callers who said yes to a call back." : 'No call here. <a href="/call">Call HaanJi</a> and ask for a person, and the call appears within seconds.'}</p>`; drawn = ""; return; }
    const writing = asked.has(i.call_id + i.status) && !i.ai_summary && i.asking;
    const now = JSON.stringify([i.call_id, i.status, i.callback, i.ai_summary, writing, i.history, i.cost]);
    const clock = i.status === "queued" ? `${i.late ? "Late. " : ""}Waiting ${mmss(i.waiting_s)}, target ${mmss(i.target_s)}` : `${i.agent || "An agent"} picked up in ${mmss(i.answered_s)}${i.handled_s == null ? "" : `, handled in ${mmss(i.handled_s)}`}`;
    if (now === drawn) { $("clock").textContent = clock; return; }              // only the clock moved: an open list stays open
    drawn = now;
    const btn = i.status === "queued" ? `<button class="btn" type="button" data-act="accept">Accept the call</button>` : i.status === "accepted" ? `<button class="btn" type="button" data-act="resolve">Resolve</button>` : `<span class="chip ok">Resolved</span>`;
    const done = (i.actions_done || []).map((a) => (typeof a === "string" ? words(a) : `${words(a.action)}${a.ref_id ? `, reference ${a.ref_id}` : ""}`)).join("; ") || "Nothing was changed";
    const facts = { Caller: `${i.customer_first_name || "Name not known"}, ${i.verified ? (i.auth_tier > 1 ? "verified with a one-time code" : "verified by the last four digits") : "not verified yet"}`, Language: i.language,
      "Why a person": words(i.reason), "Changed in the bank": done, ...(i.specialist ? { Specialist: i.specialist } : {}) };
    box.innerHTML = `<div class="case-head"><div><h2>${esc(team(i.department))}</h2><p id="clock">${esc(clock)}</p>
        <div class="chips">${i.callback && i.status !== "resolved" ? '<span class="chip bad">Call back needed</span>' : ""}${i.priority >= 40 ? '<span class="chip bad">Urgent</span>' : ""}<span class="chip ${i.verified ? "ok" : "neutral"}">${i.verified ? "Verified" : "Not verified"}</span><span class="chip brand">${esc(i.language)}</span></div></div>${btn}</div>
      <div class="case-main"><section class="note"><h3>Summary</h3>${i.ai_summary ? R.summary(i.ai_summary) : writing ? '<div class="gist-wait"><i></i><i></i><i></i></div><p class="small muted">OpenAI is reading the call…</p>' : `<p>${esc(i.summary)}</p>`}</section>
        <section><h3>AI cost of this call</h3>${R.cost(i.cost)}</section></div>
      <dl class="facts">${Object.entries(facts).map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      ${(i.caller_said || []).length ? `<section><h3>The caller's last words</h3><ul class="quotes">${i.caller_said.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></section>` : ""}
      ${(i.history || []).length ? `<section><h3>On the desk</h3>${i.history.map((h) => `<p>${esc({ accept: "Accepted", resolve: "Resolved" }[h.action] || h.action)} by ${esc(h.agent)}${h.note ? `: ${esc(h.note)}` : ""}</p>`).join("")}</section>` : ""}
      ${(i.timeline || []).length ? `<details><summary>Every step of the call (${i.timeline.length})</summary><ol>${i.timeline.map((t) => `<li>${esc(t)}</li>`).join("")}</ol></details>` : ""}
      ${data.supervisor ? `<p class="links"><a href="/calls#${esc(i.call_id)}">Hear and read the whole call</a><a href="/engineer#${esc(i.call_id)}">Open in the engineer view</a></p>` : ""}`;
  }

  // the summary is written the first time an agent opens the call, once, and kept with it
  async function summarise() {
    const i = items.find((x) => x.call_id === chosen), key = i && i.call_id + i.status;
    if (!i || i.ai_summary || !data.can_summarise || asked.has(key)) return;
    asked.add(key); i.asking = true; show();
    const r = await fetch(`/api/desk/${i.call_id}/summary`, { method: "POST", headers: H }).catch(() => null);
    const got = r?.ok ? (await r.json()).summary : null;
    items.filter((x) => x.call_id === i.call_id).forEach((x) => { x.asking = false; x.ai_summary = x.ai_summary || got; });
    i.asking = false;
    list(); show();
  }

  function figures() {
    const s = data.stats, c = data.cost, all = c.all;
    const cell = (v, l, small = "", hot = false) => `<div${hot ? ' class="hot"' : ""}><b>${v}</b><span>${l}</span>${small ? `<small>${small}</small>` : ""}</div>`;
    $("top").innerHTML = cell(s.queued, "waiting now", s.queued ? `longest ${mmss(s.longest_wait_s)}` : "", s.late_now > 0) + cell(s.accepted, "with an agent") + cell(s.resolved, "resolved")
      + cell(s.in_time_pct == null ? "–" : `${s.in_time_pct}%`, "picked up in time", "our target: 5 minutes, 1 if urgent")
      + cell(R.rupees(c.today_inr), "AI cost today", `${c.today.calls || 0} voice ${c.today.calls === 1 ? "call" : "calls"}`)
      + cell(all.calls ? `₹${all.inr_per_minute.toFixed(2)}` : "–", "AI cost a minute", all.calls ? `${all.calls === 1 ? "one call" : `average of ${all.calls} calls`}, target ₹${c.target}` : "no voice call yet");
  }

  async function load() {
    const r = await fetch("/api/desk/queue", { headers: H }).catch(() => null);
    if (r?.status === 401) { location.replace("/staff?next=/desk"); return; }
    if (!r?.ok) { problem("The queue could not be loaded. Trying again."); return; }
    problem("");
    const waiting = new Set(items.filter((i) => i.asking).map((i) => i.call_id));
    data = await r.json(); items = data.items;
    items.forEach((i) => { i.asking = waiting.has(i.call_id); });
    const [l, v] = await Promise.all(["leads", "live"].map((x) => fetch(`/api/desk/${x}`, { headers: H }).then((y) => (y.ok ? y.json() : {})).catch(() => ({}))));
    leads = l.leads || leads;
    const n = (v.live || []).length;
    $("live").textContent = n ? `${n} ${n === 1 ? "caller is" : "callers are"} talking to HaanJi now` : "Nobody is on a call now";
    $("tools").hidden = !data.supervisor;
    figures(); list(); show(); summarise();
    document.querySelector(".lead-stage").stage?.mode(data.stats.queued ? "speak" : "idle");
  }

  $("tabs").onclick = (e) => { const b = e.target.closest("button"); if (b) { tab = b.dataset.tab; list(); show(); summarise(); } };
  $("list").onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    chosen = b.dataset.id; history.replaceState(null, "", "#" + chosen);
    list(); show(); summarise();
    if (innerWidth <= 900) $("case").scrollIntoView({ block: "start" });
  };
  $("case").onclick = (e) => { const b = e.target.closest("[data-act]"); if (b) act(chosen, b.dataset.act); };
  load(); setInterval(load, 4000);
})();
