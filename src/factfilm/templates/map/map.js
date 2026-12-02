// Animated world map. window.FF.visual:
//   camera:    [{at, center: [lon, lat], zoom}]       zoom 1 = the whole world fits the frame width
//   highlight: [{country: "USA", at, color, strength}] ISO 3166 alpha-3 codes; strength 0..1 (default 0.45)
//   markers:   [{point: [lon, lat], label, sub, at, until, side: right|left}]
//   routes:    [{from: [lon, lat], to: [lon, lat], at, dur, label, color, bend, dashed}]
//   labels:    [{country: "USA", text, at}]           a country's name over its label point
//   title:     {text, at}
(function () {
  "use strict";
  const { W, H, el, appear, prog, smooth, easeInOut, lerp, onFrame, smoothKeys } = FF;
  const V = FF.visual || {};
  const WORLD = window.WORLD;
  const K = WORLD.k, NS = "http://www.w3.org/2000/svg";
  const xy = (lon, lat) => [(lon + 180) * K, (90 - lat) * K];
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue("--" + name).trim();

  const land = document.getElementById("land"), cam = document.getElementById("cam"), lines = document.getElementById("lines");
  const grat = document.getElementById("grat"), pins = document.getElementById("pins");
  const byId = {};
  for (const c of WORLD.countries) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", c.d);
    p.setAttribute("class", "land");
    land.appendChild(p);
    byId[c.id] = { path: p, c };
  }
  for (let lon = -180; lon <= 180; lon += 30) {
    const l = document.createElementNS(NS, "path");
    l.setAttribute("d", `M${xy(lon, 90).join(" ")}L${xy(lon, -90).join(" ")}`);
    l.setAttribute("class", "grat");
    grat.appendChild(l);
  }
  for (let lat = -60; lat <= 60; lat += 30) {
    const l = document.createElementNS(NS, "path");
    l.setAttribute("d", `M${xy(-180, lat).join(" ")}L${xy(180, lat).join(" ")}`);
    l.setAttribute("class", "grat");
    grat.appendChild(l);
  }

  // camera: center + zoom eased from key to key (zoom in log space, so zooming feels even)
  const keys = (V.camera && V.camera.length ? V.camera : [{ at: 0, center: [10, 20], zoom: 1 }])
    .map((k) => ({ at: k.at || 0, cx: k.center[0], cy: k.center[1], lz: Math.log(k.zoom || 1) }));
  let view = { s: 1, tx: 0, ty: 0 };
  function setCamera(t) {
    const k = smoothKeys(keys, t, (a, b, u) => ({ cx: lerp(a.cx, b.cx, u), cy: lerp(a.cy, b.cy, u), lz: lerp(a.lz, b.lz, u) }));
    const drift = 1 + 0.015 * (t / Math.max(1, FF.DUR));        // a slow push-in, so a held view never stands still
    const s = (W / 1920) * Math.exp(k.lz) * drift;
    const [mx, my] = xy(k.cx, k.cy);
    view = { s, tx: W / 2 - mx * s, ty: H / 2 - my * s };
    cam.setAttribute("transform", `translate(${view.tx.toFixed(2)} ${view.ty.toFixed(2)}) scale(${view.s.toFixed(5)})`);
  }
  const screen = (lon, lat) => { const [x, y] = xy(lon, lat); return [view.tx + x * view.s, view.ty + y * view.s]; };
  const screenMap = (x, y) => [view.tx + x * view.s, view.ty + y * view.s];

  // highlights
  const hi = (V.highlight || []).map((h) => ({ ...h, item: byId[h.country] })).filter((h) => h.item);
  const accent = css("accent");
  const landFill = mixRGB(css("bg"), css("ink"), 0.16);

  // markers
  const marks = (V.markers || []).map((m) => {
    const pin = el("div", "pin", pins);
    const ring = el("div", "ring", pin);
    el("div", "dot", pin);
    let lab = null;
    if (m.label) {
      lab = el("div", "lab " + (m.side === "left" ? "l" : "r"), pin);
      el("div", "t", lab, m.label);
      if (m.sub) el("div", "s", lab, m.sub);
    }
    return { m, pin, ring, lab };
  });

  // routes: an arc from `from` to `to`, drawn over `dur` seconds, with a head dot and an optional label
  const routes = (V.routes || []).map((r) => {
    const path = document.createElementNS(NS, "path");
    path.setAttribute("class", "route" + (r.dashed ? " dash" : ""));
    path.setAttribute("stroke", r.color || accent);
    lines.appendChild(path);
    const head = document.createElementNS(NS, "circle");
    head.setAttribute("r", (0.9 * H / 108).toFixed(2));
    head.setAttribute("fill", "#fff");
    lines.appendChild(head);
    const lab = r.label ? el("div", "rlab", pins, r.label) : null;
    const [x0, y0] = xy(r.from[0], r.from[1]), [x1, y1] = xy(r.to[0], r.to[1]);
    const dx = x1 - x0, dy = y1 - y0, len = Math.hypot(dx, dy) || 1, bend = r.bend != null ? r.bend : 0.22;
    const cxm = (x0 + x1) / 2 + (dy / len) * len * bend * (dx >= 0 ? 1 : -1);
    const cym = (y0 + y1) / 2 - Math.abs(dx / len) * len * bend;
    const pts = [];
    for (let i = 0; i <= 64; i++) {
      const u = i / 64, a = (1 - u) * (1 - u), b = 2 * u * (1 - u), c = u * u;
      pts.push([a * x0 + b * cxm + c * x1, a * y0 + b * cym + c * y1]);
    }
    return { r, path, head, lab, pts };
  });

  const names = (V.labels || []).map((l) => ({ l, item: byId[l.country], e: el("div", "cname", pins, l.text || (byId[l.country] || {}).c?.n || l.country) }))
    .filter((n) => n.item && n.item.c.lx != null);
  const title = document.getElementById("title");
  if (V.title) title.textContent = V.title.text || V.title;

  onFrame((t) => {
    setCamera(t);
    for (const h of hi) {
      const u = smooth(prog(t, h.at || 0, 0.6)) * (h.until != null ? 1 - smooth(prog(t, h.until, 0.4)) : 1);
      h.item.path.style.fill = u > 0 ? mixRGB(landFill, h.color || accent, u * (h.strength ?? 0.45)) : "";
    }
    for (const { m, pin, ring, lab } of marks) {
      const [x, y] = screen(m.point[0], m.point[1]);
      pin.style.left = x.toFixed(1) + "px";
      pin.style.top = y.toFixed(1) + "px";
      const u = appear(pin, t, m.at || 0, { dy: 0, scale: 0.4, until: m.until != null ? m.until : null });
      const age = t - (m.at || 0), ph = age < 0 ? 0 : (age % 1.6) / 1.6;
      ring.style.transform = `scale(${(1 + 2.6 * ph).toFixed(3)})`;
      ring.style.opacity = (u * (1 - ph)).toFixed(3);
      if (lab) lab.style.opacity = smooth(prog(t, (m.at || 0) + 0.25, 0.4)).toFixed(3);
    }
    for (const { r, path, head, lab, pts } of routes) {
      const u = easeInOut(prog(t, r.at || 0, r.dur || 1.6));
      const n = Math.max(1, Math.round(u * (pts.length - 1)));
      const sp = pts.slice(0, n + 1).map(([x, y]) => screenMap(x, y));
      path.setAttribute("d", u > 0 ? "M" + sp.map((p) => p[0].toFixed(1) + " " + p[1].toFixed(1)).join("L") : "");
      const hp = sp[sp.length - 1];
      head.setAttribute("cx", hp[0].toFixed(1));
      head.setAttribute("cy", hp[1].toFixed(1));
      head.style.opacity = u > 0 && u < 1 ? "1" : "0";
      if (lab) {
        const mid = screenMap(...pts[32]);
        lab.style.left = mid[0].toFixed(1) + "px";
        lab.style.top = (mid[1] - 3.2 * H / 108).toFixed(1) + "px";
        lab.style.opacity = smooth(prog(t, (r.at || 0) + (r.dur || 1.6) * 0.6, 0.4)).toFixed(3);
      }
    }
    for (const { l, item, e } of names) {
      const [x, y] = screenMap(item.c.lx, item.c.ly);
      e.style.left = x.toFixed(1) + "px";
      e.style.top = y.toFixed(1) + "px";
      e.style.opacity = (smooth(prog(t, l.at || 0, 0.5)) * (l.until != null ? 1 - smooth(prog(t, l.until, 0.4)) : 1)).toFixed(3);
    }
    if (V.title) appear(title, t, V.title.at || 0.2, { until: V.title.until });
  });

  function mixRGB(c1, c2, u) {
    const p = (c) => c.startsWith("rgb") ? c.match(/\d+/g).map(Number) : [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
    const a = p(c1), b = p(c2);
    return "rgb(" + a.map((v, i) => Math.round(v + (b[i] - v) * u)).join(",") + ")";
  }
})();
