// The record of a call, drawn the same way on the live call and on the page of past calls.
// One block is one record in the database.
window.CallRecord = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const LANG = { hinglish: "Hinglish", en: "English", hi: "Hindi", mr: "Marathi", gu: "Gujarati", ta: "Tamil", te: "Telugu", bn: "Bengali", pa: "Punjabi", kn: "Kannada", ml: "Malayalam", od: "Odia" };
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

  const kind = (s) => (s.type === "check" ? s.tone : s.type);
  const NAME = { caller: "Caller", agent: "HaanJi", ok: "Check passed", wait: "Check: something is still needed", stop: "Refused", done: "Done by the bank", sms: "SMS sent", note: "Note", system: "Technical record" };

  // adds blocks for records that are not there yet, so a growing call only drops the new ones
  function blocks(el, steps) {
    if (steps.length < el.children.length) el.replaceChildren();
    steps.slice(el.children.length).forEach((s, i) => {
      const b = document.createElement("i");
      b.className = "block " + kind(s);
      b.style.setProperty("--i", i);
      b.title = `${NAME[kind(s)]}: ${s.text}`;
      el.appendChild(b);
    });
  }

  function line(s) {
    if (s.type === "system") return "";
    const at = `<time>${clock(s.at)}</time>`;
    if (s.type === "caller") return `<li class="caller" data-seq="${s.seq}"><p lang="${esc(s.lang)}">${esc(s.text)}</p>${at}</li>` + (s.understood ? `<li class="why" data-seq="${s.seq}"><b>${esc(s.understood)}</b></li>` : "");
    if (s.type === "agent") return `<li class="agent" data-seq="${s.seq}"><p lang="${esc(s.lang)}">${esc(s.text)}</p><span class="meta">${[s.sources.length ? "Source: " + esc(s.sources.join(", ")) : "", s.wait_ms ? `voice after ${(s.wait_ms / 1000).toFixed(1)} s` : ""].filter(Boolean).join(" · ")}</span>${at}</li>`;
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

  return { me, blocks, line, clock, length, when, shape, title, esc, kind, LANG, END, DESK };
})();
