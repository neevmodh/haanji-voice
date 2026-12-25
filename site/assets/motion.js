// Movement shared by every page. Nothing here is needed to read a page: without this file all of it is simply still.
(() => {
  const root = document.documentElement, all = (s, el = document) => [...el.querySelectorAll(s)];
  const calm = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // headlines: each word stands up in turn
  all(".rise").forEach((h) => {
    let i = 0;
    const walk = (node) => [...node.childNodes].forEach((n) => {
      if (n.nodeType === 1) return walk(n);
      if (n.nodeType !== 3 || !n.textContent.trim()) return;
      n.replaceWith(...n.textContent.split(/(\s+)/).filter(Boolean).map((t) => {
        if (!t.trim()) return document.createTextNode(" ");
        const s = document.createElement("span");
        s.className = "w"; s.style.setProperty("--i", i++); s.textContent = t;
        return s;
      }));
    });
    walk(h);
  });

  // blocks appear, and figures count up, when they are scrolled to
  const count = (el) => {
    const m = el.textContent.match(/\d[\d,]*(\.\d+)?/);
    if (!m || calm()) return;
    const end = Number(m[0].replace(/,/g, "")), full = el.textContent, dec = (m[1] || "").length ? m[1].length - 1 : 0, t0 = performance.now();
    const step = (t) => {
      const k = Math.min(1, (t - t0) / 1100), v = end * (1 - Math.pow(1 - k, 4));
      el.textContent = k < 1 ? full.replace(m[0], v.toLocaleString("en-IN", { minimumFractionDigits: dec, maximumFractionDigits: dec })) : full;
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  };
  const io = new IntersectionObserver((es) => es.forEach((e) => {
    if (!e.isIntersecting) return;
    e.target.classList.add("in");
    if (e.target.hasAttribute("data-count")) count(e.target);
    io.unobserve(e.target);
  }), { rootMargin: "0px 0px -8% 0px", threshold: 0.05 });
  all(".reveal, [data-count]").forEach((el) => io.observe(el));

  // the header takes the colour of the section under it; in a scroll story the object and the words follow too
  const paint = (el) => {
    if (!el.dataset.field) return;
    root.style.setProperty("--field", el.dataset.field);
    root.dataset.ink = el.dataset.ink || "dark";
  };
  const fields = all("[data-field]:not(.stage):not(.beat)");
  const story = document.querySelector(".story"), lead = story && story.querySelector(".stage"), rail = story && story.querySelector(".rail");
  let beat = null;
  const enter = (el) => {
    if (el === beat) return;
    beat = el;
    all(".beat", story).forEach((b) => b.classList.toggle("now", b === el));
    paint(el);
    if (lead && lead.stage) { lead.stage.morph(el.dataset.shape); lead.stage.mode(el.dataset.mode || "idle"); lead.stage.field(el.dataset.field); }
    if (rail) all("a", rail).forEach((a) => { if (a.hash === "#" + el.id) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); });
  };
  const look = () => {
    if (story) {
      const box = story.getBoundingClientRect(), mid = innerHeight * (innerWidth <= 820 ? 0.7 : 0.55);
      if (box.top < mid && box.bottom > mid) { const b = all(".beat", story).find((x) => { const r = x.getBoundingClientRect(); return r.top <= mid && r.bottom > mid; }); if (b) { enter(b); return; } }
    }
    const f = fields.filter((x) => x.getBoundingClientRect().top <= 78).pop() || fields[0];
    if (f) { paint(f); beat = beat && null; }
  };
  let due = false;
  const soon = () => { if (!due) { due = true; requestAnimationFrame(() => { due = false; look(); }); } };
  if (fields.length || story) { addEventListener("scroll", soon, { passive: true }); addEventListener("resize", soon); look(); }

  // on a phone the menu is one row that slides: bring the page's own name into view
  const here = document.querySelector(".nav [aria-current]");
  if (here) here.parentElement.scrollLeft = here.offsetLeft - here.parentElement.offsetLeft - 8;

  // cards lean towards the pointer
  if (window.matchMedia("(hover: hover)").matches) all("[data-tilt]").forEach((el) => {
    el.addEventListener("pointermove", (e) => {
      if (calm()) return;
      const r = el.getBoundingClientRect();
      el.style.setProperty("--tx", (((e.clientX - r.left) / r.width) * 2 - 1).toFixed(2));
      el.style.setProperty("--ty", (((e.clientY - r.top) / r.height) * 2 - 1).toFixed(2));
    });
    el.addEventListener("pointerleave", () => { el.style.setProperty("--tx", 0); el.style.setProperty("--ty", 0); });
  });
})();
