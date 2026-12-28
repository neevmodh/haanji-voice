// Knowledge: what callers asked and HaanJi could not answer, on the left; the card for one question and its proof, on the right.
(() => {
  const $ = (id) => document.getElementById(id), R = window.CallRecord, esc = R.esc;
  const LANG = { en: "English", hinglish: "Hinglish", hi: "Hindi", mr: "Marathi", gu: "Gujarati" }, HTML = { en: "en", hinglish: "hi-Latn", hi: "hi", mr: "mr", gu: "gu" };
  const TABS = [["open", "To do"], ["draft", "To approve"], ["live", "In use"], ["shut", "Closed"]];
  const group = (s) => (["open", "draft", "live"].includes(s) ? s : "shut");
  const SHORT = { exists: "a card has it", not_in_files: "not in AU's files", conflict: "files disagree", price: "rate sheet only", refused: "failed our check" };
  const WHY = { exists: "A card already answers this", not_in_files: "AU's files do not answer this", conflict: "AU's files disagree with each other",
    price: "This is a rate or a fee", refused: "The draft failed our check" };
  const NEXT = { exists: "Nothing to add. HaanJi can use the card below.", not_in_files: "HaanJi goes on saying “I don't know”. The bank can add the answer to its files.",
    conflict: "The bank must say which one is right.", price: "Rates and fees come only from the rate sheet and are entered by hand.", refused: "Write it again, or leave it unanswered." };
  let data = null, tab = null, chosen = null, busy = "";

  const problem = (t) => { $("msg").textContent = t ? t[0].toUpperCase() + t.slice(1) + "." : ""; $("msg").hidden = !t; };
  async function call(url, body) {
    const r = await fetch(url, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
    if (r?.status === 401) { location.replace("/staff?next=/knowledge"); return null; }
    const d = r ? await r.json().catch(() => ({})) : {};
    problem(r?.ok ? "" : typeof d.detail === "string" ? d.detail : r ? "this did not work, try again" : "no connection, try again");
    return r?.ok ? d : null;
  }
  const item = () => data.items.find((i) => i.key === chosen);
  const mine = () => data.items.filter((i) => group(i.status) === tab);

  function draw() {
    const n = Object.fromEntries(TABS.map(([k]) => [k, data.items.filter((i) => group(i.status) === k).length]));
    if (!tab) tab = n.draft ? "draft" : n.open ? "open" : n.live ? "live" : "open";
    if (!mine().some((i) => i.key === chosen) && !busy) chosen = mine()[0]?.key || null;
    const cell = (v, l, small = "") => `<div><b>${v}</b><span>${l}</span>${small ? `<small>${small}</small>` : ""}</div>`;
    $("top").innerHTML = cell(data.cards, "cards in use") + cell(data.learned, "added on this page") + cell(n.draft, "waiting for approval") + cell(n.open, "questions to do") + cell(data.unsorted, "new since the last look");
    $("sort").disabled = !!busy || !data.unsorted || !data.can_draft;
    $("sort").textContent = busy === "sort" ? "OpenAI is sorting them…" : data.unsorted ? `Collect ${data.unsorted} new ${data.unsorted === 1 ? "question" : "questions"}` : "No new questions";
    $("add").querySelector("button").disabled = !!busy || !data.can_draft;
    $("tabs").innerHTML = TABS.map(([k, t]) => `<button type="button" data-tab="${k}" aria-pressed="${k === tab}">${t} ${n[k]}</button>`).join("");
    const none = { open: "No open question.", draft: "Nothing to approve.", live: "No card from a caller's question yet.", shut: "Nothing here." }[tab];
    $("list").innerHTML = mine().map((i) => `<li><button type="button" data-key="${esc(i.key)}"${i.key === chosen ? ' aria-current="true"' : ""}><b>${esc(i.question)}</b>
      <small>${i.times ? `asked ${i.times === 1 ? "once" : `${i.times} times`}` : "written by staff"}${SHORT[i.status] ? ` · ${SHORT[i.status]}` : ""}</small></button></li>`).join("") || `<li class="none">${none}</li>`;
    show();
  }

  function show() {
    const i = item(), box = $("case"), off = busy ? " disabled" : "";
    if (busy === "draft") { box.innerHTML = `<h2>${esc(i?.question || $("q").value)}</h2><section class="note"><h3>OpenAI is reading AU's files…</h3><div class="gist-wait"><i></i><i></i><i></i></div></section>`; return; }
    if (!i) { box.innerHTML = `<p class="pick-one">${data.can_draft ? "Choose a question on the left." : "This server has no documents or no model, so it cannot write cards."}</p>`; return; }
    const act = (a, t, c = "btn") => `<button class="${c}" type="button" data-act="${a}"${off}>${t}</button>`;
    const buttons = i.status === "draft" ? act("approve", "Approve") + act("discard", "Throw away", "btn secondary") : i.status === "live" ? act("discard", "Take out of use", "btn secondary")
      : i.status === "exists" ? "" : act("draft", i.status === "open" ? "Write a card" : "Try again");
    const asked = i.times ? `Asked ${i.times === 1 ? "once" : `${i.times} times`}, in ${(i.langs || []).map((l) => LANG[l] || l).join(", ")}. Last on ${R.when(i.last)}` : "Written by staff";
    let body = (i.asked || []).length && i.status === "open" ? `<section><h3>In the callers' words</h3><ul class="quotes">${i.asked.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></section>` : "";
    if (i.card) {
      const others = Object.keys(LANG).filter((l) => l !== "en");
      body = `<div class="proof"><section class="note"><h3>HaanJi will say</h3><p class="said">${esc(i.card.say.en)}</p></section>
        <section class="note source"><h3>AU's file says</h3>${i.card.quote.split(" / ").map((q) => `<blockquote>${esc(q)}</blockquote>`).join("")}<p class="small">${esc(i.card.doc)}, word for word</p></section></div>
        ${i.card.around.length ? `<details><summary>Read the lines around it${i.card.around.length > 1 ? ` (${i.card.around.length} places)` : ""}</summary>${i.card.around.map((t) => `<p class="around">${esc(t)}</p>`).join("")}</details>` : ""}
        <dl class="facts">${others.map((l) => `<dt>${LANG[l]}</dt><dd lang="${HTML[l]}">${esc(i.card.say[l])}</dd>`).join("")}</dl>
        ${i.status === "live" ? `<p class="links"><a href="/call?ask=${encodeURIComponent(i.question)}">Ask HaanJi this now</a></p>` : `<p class="small muted">Not in use yet. HaanJi says it only after you approve.${i.inr ? ` This draft cost ${R.rupees(i.inr)}.` : ""}</p>`}`;
    } else if (i.status !== "open") {
      body = `<section class="note"><h3>${WHY[i.status] || "No card"}</h3><p>${esc(i.status === "refused" ? `Reason: ${i.refused}.` : i.why)}</p><p>${NEXT[i.status] || ""}</p></section>${i.existing ? `<section><h3>The card</h3><p>${esc(i.existing.say)}</p></section>` : ""}`;
    }
    box.innerHTML = `<div class="case-head"><div><h2>${esc(i.question)}</h2><p>${esc(asked)}</p></div><div class="go">${i.status === "live" ? '<span class="chip ok">In use</span>' : ""}${buttons}</div></div>${body}`;
  }

  async function run(kind, url, body, then) {
    busy = kind; draw();
    const d = await call(url, body);
    busy = "";
    if (d) { data = d; then?.(); }
    draw();
  }
  const settle = (question) => { const i = data.items.find((x) => x.question === question); if (i) { chosen = i.key; tab = group(i.status); } };
  const write = (question) => run("draft", "/api/knowledge/draft", { question }, () => settle(question));

  $("sort").onclick = () => run("sort", "/api/knowledge/sort", {}, () => { tab = null; });
  $("add").onsubmit = (e) => { e.preventDefault(); const q = $("q").value.trim().replace(/\s+/g, " "); if (q && !busy) { chosen = null; write(q).then(() => { if ($("msg").hidden) $("q").value = ""; }); } };
  $("tabs").onclick = (e) => { const b = e.target.closest("button"); if (b && !busy) { tab = b.dataset.tab; draw(); } };
  $("list").onclick = (e) => {
    const b = e.target.closest("button");
    if (!b || busy) return;
    chosen = b.dataset.key; draw();
    if (innerWidth <= 900) $("case").scrollIntoView({ block: "start" });
  };
  $("case").onclick = (e) => {
    const a = e.target.closest("[data-act]")?.dataset.act, i = item();
    if (!a || busy || !i) return;
    if (a === "draft") { write(i.question); return; }
    run(a, `/api/knowledge/${i.key}/${a}`, {}, () => { if (a === "approve") { tab = "live"; document.querySelector(".lead-stage").stage?.mode("speak"); } else tab = group(item()?.status || "open"); });
  };
  call("/api/knowledge").then((d) => { if (d) { data = d; draw(); } });
})();
