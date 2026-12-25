// The live call in 3D. It only watches what app.js writes on the page: it never touches the call, the voice or the microphone.
(() => {
  const $ = (id) => document.getElementById(id), root = document.documentElement;

  // "Ask it" links on the specialists page arrive with a question: put it in the box, the visitor decides to send it
  const ask = new URLSearchParams(location.search).get("ask");
  if (ask) { $("typeInput").value = ask.slice(0, 200); $("typeInput").focus({ preventScroll: true }); $("typeForm").classList.add("ready"); }

  const stage = document.querySelector("#scene .stage").stage;
  const FIELD = { savings: "#D9CDE6", business: "#FFBE2E", deposits: "#E8683A", debit_card: "#D9CDE6", credit_card: "#42265E",
    home_loan: "#FFBE2E", loans: "#D9CDE6", investments: "#42265E", insurance: "#FFBE2E", safety: "#E8683A" };

  function look() {
    const live = $("callBtn").classList.contains("end"), mic = $("micState").classList;
    const move = document.querySelector("#moves .on")?.dataset.move, who = document.querySelector("#team .on")?.dataset.specialist;
    const field = (live && FIELD[who]) || "#FFBE2E";
    root.style.setProperty("--field", field);
    root.dataset.ink = field === "#42265E" ? "light" : "dark";
    if (!stage) return;
    stage.field(field);
    // the key asks and waits; a padlock checks who is calling; a finished action turns the key gold; a transfer shows a person
    stage.morph(!live ? "key" : move === "VERIFY" ? "lock" : move === "TRANSFER" ? "agent" : move === "CONFIRM" || move === "ACT" ? "key" : who || "key");
    stage.mode(live && move === "ACT" ? "done" : mic.contains("speaking") ? "speak" : live && move === "CONFIRM" ? "gate" : mic.contains("listening") ? "listen" : "idle");
  }
  const seen = new MutationObserver(look);
  for (const id of ["micState", "moves", "team", "callBtn"]) seen.observe($(id), { subtree: true, attributes: true, attributeFilter: ["class"] });
  look();
})();
