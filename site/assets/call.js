// Scripted HaanJi call: the same journey the engine runs (bench J3, block a lost card).
const SCRIPTS = {
  hinglish: [
    "Haan ji, boliye. Main HaanJi, aapki bank ki voice assistant.",
    "Mera debit card kho gaya hai, jaldi block karo.",
    "Zaroor. Pehle card ke last 4 digit bataiye.",
    "4521.",
    "Temporary block karoon ya permanent?",
    "Pehla wala.",
    "Card ending 4521 temporary block karoon? Haan ya nahi?",
    "Haan.",
    "Ho gaya. Card ending 4521 ab block hai. Reference: BLK-20481.",
  ],
  hi: [
    "हाँ जी, बोलिए। मैं HaanJi, आपके बैंक की वॉइस असिस्टेंट।",
    "मेरा डेबिट कार्ड खो गया है, जल्दी ब्लॉक कीजिए।",
    "ज़रूर। पहले कार्ड के आख़िरी 4 अंक बताइए।",
    "4521.",
    "अस्थायी ब्लॉक करूँ या स्थायी?",
    "पहला वाला।",
    "कार्ड 4521 अस्थायी रूप से ब्लॉक करूँ? हाँ या नहीं?",
    "हाँ।",
    "हो गया। कार्ड 4521 अब ब्लॉक है। रेफ़रेंस: BLK-20481.",
  ],
  gu: [
    "હા જી, બોલો. હું HaanJi, તમારી બેંકની વૉઇસ સહાયક.",
    "મારું ડેબિટ કાર્ડ ખોવાઈ ગયું છે, બ્લોક કરો.",
    "ચોક્કસ. પહેલાં કાર્ડના છેલ્લા 4 અંક કહો.",
    "4521.",
    "હંગામી બ્લોક કરું કે કાયમી?",
    "પહેલું.",
    "કાર્ડ 4521 હંગામી બ્લોક કરું? હા કે ના?",
    "હા.",
    "થઈ ગયું. કાર્ડ 4521 હવે બ્લોક છે. રેફરન્સ: BLK-20481.",
  ],
};
const MOVES = ["GREET", "LISTEN", "VERIFY", "VERIFY", "CLARIFY", "CLARIFY", "CONFIRM", "CONFIRM", "ACT"];
const WHY = {
  GREET: "No menu. The caller just talks.",
  LISTEN: "Intent: block a card. Needs tier 1 before any card is touched.",
  VERIFY: "Knowledge factor asked. Nothing personal is read yet.",
  CLARIFY: "Two valid options, so HaanJi asks instead of guessing.",
  CONFIRM: "Action read back. The gate needs an explicit yes.",
  ACT: "Gate approved. Simulated core banking returned a reference ID.",
};
const LAST = MOVES.length - 1;
let step = 0, lang = "hinglish";
const $ = (id) => document.getElementById(id);

function set(id, text, on) { const el = $(id); el.textContent = text; el.classList.toggle("on", on); }

function render(onlyNew) {
  const box = $("turns"), lines = SCRIPTS[lang];
  if (!onlyNew) box.textContent = "";
  for (let i = onlyNew ? step : 0; i <= step; i++) {
    const bot = i % 2 === 0, div = document.createElement("div"), who = document.createElement("small"), t = document.createElement("span");
    div.className = "bubble " + (bot ? "bot" : "me");
    who.textContent = bot ? "HaanJi · " + MOVES[i] : "Caller";
    t.textContent = lines[i];
    t.lang = lang === "hinglish" ? "en" : lang;
    div.append(who, t);
    box.append(div);
  }
  $("move").textContent = MOVES[step];
  $("why").textContent = WHY[MOVES[step]];
  set("c-id", step >= 4 ? "Tier 1 · passed" : "Tier 0 · anonymous", step >= 4);
  set("c-scope", step >= 4 ? "card list, masked" : "none", step >= 4);
  set("c-consent", step >= 7 ? "Explicit yes · token issued" : "Not yet", step >= 7);
  set("c-act", step >= 8 ? "Blocked · BLK-20481" : "No action", step >= 8);
  $("next").textContent = step >= LAST ? "Call complete" : "Next turn";
  $("next").disabled = step >= LAST;
}

$("next").addEventListener("click", () => { if (step < LAST) { step++; render(true); } });
$("restart").addEventListener("click", () => { step = 0; render(false); });
document.querySelectorAll(".pill").forEach((b) => b.addEventListener("click", () => {
  lang = b.dataset.lang;
  document.querySelectorAll(".pill").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  render(false);
}));
render(false);
