// Fact cards. window.FF.visual = {style: title|number|quote|list|compare|fact, ...} or the closing sources card
// (FF.visual.type = "sources", FF.sources = [{title, publisher, date, url}]). Every `at` is seconds into the scene.
(function () {
  "use strict";
  const { el, rich, appear, prog, easeOut, smooth, lerp, onFrame } = FF;
  const V = FF.visual || {};
  const card = document.getElementById("card");
  const bg = document.getElementById("bg");
  const parts = [];                     // [element, at, opts] drawn with appear()
  const add = (e, at, opts) => { parts.push([e, at, opts || {}]); return e; };
  const at = (v, d) => (typeof v === "number" ? v : d);

  // One span per word, so titles can rise word by word. `*a few words*` keeps every word between the stars
  // coloured, not only the first.
  function words(parent, text, cls) {
    const out = [];
    let inside = false;
    String(text).split(/\s+/).filter(Boolean).forEach((w, i) => {
      if (i) parent.appendChild(document.createTextNode(" "));
      const s = el("span", "w", parent);
      const stars = (w.match(/\*/g) || []).length;
      const plain = w.replace(/\*/g, "");
      if (inside || stars) el("em", "", s, plain);
      else s.textContent = plain;
      if (stars % 2) inside = !inside;
      out.push(s);
    });
    return out;
  }

  const style = V.type === "sources" ? "sources" : (V.style || "title");
  let tick = () => {};

  if (V.kicker && style !== "sources") add(el("div", "kicker", card, V.kicker), at(V.kicker_at, 0.1));

  if (style === "title") {
    const t = el("div", "title", card);
    const ws = words(t, V.text);
    t.style.opacity = 1;
    const t0 = at(V.at, 0.25);
    tick = (tt) => ws.forEach((w, i) => appear(w, tt, t0 + i * 0.09, { dy: 4, dur: 0.5 }));
    if (V.sub) add(el("div", "sub", card, V.sub), at(V.sub_at, t0 + 0.4 + ws.length * 0.09));
  } else if (style === "number") {
    const n = add(el("div", "number", card), at(V.at, 0.2), { scale: 0.08 });
    const pre = V.prefix ? el("span", "unit", n, V.prefix) : null;
    const num = el("span", "", n);
    if (V.suffix) el("span", "unit", n, V.suffix);
    void pre;
    const value = Number(V.value), from = Number(V.from != null ? V.from : 0);
    const dec = V.decimals != null ? V.decimals : ((String(V.value).split(".")[1] || "").length);
    // the card shows up at `at`; the number counts from `from` to `value` starting at `count_at` (default: at)
    const t0 = at(V.at, 0.2), tc = at(V.count_at, t0), dur = V.count != null ? Number(V.count) : 1.2;
    const fmt = (x) => x.toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });
    tick = (tt) => { num.textContent = fmt(lerp(from, value, easeOut(prog(tt, tc, dur)))); };
    add(el("div", "label", card, V.label), at(V.label_at, t0 + 0.35));
    if (V.note) add(rich(el("div", "note", card), V.note), at(V.note_at, tc + dur + 0.2));
  } else if (style === "quote") {
    const box = add(el("div", "quote", card), at(V.at, 0.15), { dy: 3 });
    const q = el("div", "q", box);
    const ws = words(q, "“" + V.text + "”");
    el("div", "src", box, V.source);
    const t0 = at(V.at, 0.15) + 0.3, per = V.read != null ? Number(V.read) : 0.16;
    tick = (tt) => ws.forEach((w, i) => { w.style.opacity = (0.18 + 0.82 * smooth(prog(tt, t0 + i * per, 0.3))).toFixed(3); });
  } else if (style === "list") {
    const box = add(el("div", "list", card), 0.05);
    if (V.title) el("div", "lt", box, V.title);
    (V.items || []).forEach((it, i) => {
      const item = typeof it === "string" ? { text: it } : it;
      const row = el("div", "it", box);
      el("div", "k", row, String(i + 1));
      rich(el("div", "", row), item.text);
      add(row, at(item.at, 0.5 + i * 0.9), { dy: 0, scale: 0 });
    });
    parts.forEach((p) => { if (p[0].classList.contains("it")) p[2].slide = true; });
  } else if (style === "compare") {
    const box = el("div", "compare", card);
    box.style.opacity = 1;
    const side = (s, cls, t) => {
      const d = add(el("div", "side " + cls, box), t, { dy: 4 });
      rich(el("div", "v", d), s.value);
      el("div", "l", d, s.label);
      if (s.sub) el("div", "s", d, s.sub);
      return d;
    };
    const t0 = at(V.at, 0.2);
    side(V.left, "l", at(V.left.at, t0));
    const sign = V.sign || "=";            // "≠" is drawn as "=" with a slash: display fonts often lack the glyph
    add(el("div", "sign" + (sign === "\u2260" ? " ne" : ""), box, sign === "\u2260" ? "=" : sign), at(V.sign_at, t0 + 0.5), { scale: 0.3 });
    side(V.right, "r", at(V.right.at, t0 + 0.9));
    if (V.note) add(rich(el("div", "note", card), V.note), at(V.note_at, t0 + 1.6));
  } else if (style === "fact") {
    const box = add(el("div", "fact", card), 0.05);
    const t = el("div", "ft", box);
    const ws = words(t, V.text);
    const t0 = at(V.at, 0.2);
    tick = (tt) => ws.forEach((w, i) => appear(w, tt, t0 + i * 0.07, { dy: 3, dur: 0.45 }));
    if (V.sub) add(el("div", "sub", card, V.sub), at(V.sub_at, t0 + 0.5 + ws.length * 0.07));
  } else if (style === "sources") {
    const box = add(el("div", "sources", card), 0.05);
    el("div", "lt", box, V.title || "Sources");
    (FF.sources || []).forEach((s, i) => {
      const row = el("div", "s", box);
      el("div", "t", row, s.title);
      let host = "";
      try { host = new URL(s.url).hostname.replace(/^www\./, ""); } catch (e) { host = s.url; }
      el("div", "m", row, [s.publisher, s.date, host].filter(Boolean).join(" · "));
      add(row, 0.4 + i * 0.35, { dy: 1.6 });
    });
  }

  onFrame((t) => {
    for (const [e, a, o] of parts) {
      if (o.slide) {
        const u = easeOut(prog(t, a, 0.45));
        e.style.opacity = u.toFixed(4);
        e.style.transform = `translateX(${((1 - u) * -4).toFixed(3)}rem)`;
      } else appear(e, t, a, o);
    }
    tick(t);
    // the background drifts slowly so no frame stands still
    const d = t / Math.max(1, FF.DUR);
    bg.style.transform = `translate(${(-1.2 * d).toFixed(3)}%, ${(0.8 * d).toFixed(3)}%) scale(${(1 + 0.03 * d).toFixed(4)})`;
    card.style.transform = `scale(${(1 + 0.018 * d).toFixed(4)})`;
  });
})();
