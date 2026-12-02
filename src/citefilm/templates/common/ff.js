// Shared runtime for every scene page. Each frame is a pure function of the seek time t (seconds into the scene):
// HyperFrames seeks the clock registered in window.__timelines["main"]; the clock calls every function registered with
// FF.onFrame(fn) and then draws the captions. No animation library, no network.
(function () {
  "use strict";
  const FF = window.FF || (window.FF = {});
  const W = FF.width || 1920, H = FF.height || 1080, DUR = FF.duration || 5;
  const theme = Object.assign({ bg: "#0B1020", ink: "#F4F1EA", accent: "#FF6A3D", second: "#4FD1FF" }, FF.theme || {});
  const root = document.documentElement;
  root.style.fontSize = (10 * H / 1080) + "px";          // 1rem = 10 px at 1080p; everything scales with the height
  for (const [k, v] of Object.entries(theme)) root.style.setProperty("--" + k, v);

  // ── math helpers ──
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const lerp = (a, b, u) => a + (b - a) * u;
  const smooth = (u) => { u = clamp(u); return u * u * (3 - 2 * u); };
  const easeOut = (u) => 1 - Math.pow(1 - clamp(u), 3);
  const easeInOut = (u) => { u = clamp(u); return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; };
  const prog = (t, at, dur) => clamp((t - (at || 0)) / Math.max(1e-6, dur));
  function pwl(keys, t) {                                 // [[t, v], ...] piecewise linear, held outside the keys
    if (!keys || !keys.length) return 0;
    if (t <= keys[0][0]) return keys[0][1];
    for (let i = 1; i < keys.length; i++) {
      if (t <= keys[i][0]) {
        const a = keys[i - 1], b = keys[i];
        return a[1] + (b[1] - a[1]) * (t - a[0]) / Math.max(1e-9, b[0] - a[0]);
      }
    }
    return keys[keys.length - 1][1];
  }
  // keys [{at, ...}]: the value moves from each key to the next over the time between them (eased); mix(a, b, u)
  function smoothKeys(keys, t, mix) {
    if (!keys || !keys.length) return null;
    if (keys.length === 1 || t <= (keys[0].at || 0)) return keys[0];
    for (let i = 1; i < keys.length; i++) {
      const a = keys[i - 1], b = keys[i], ta = a.at || 0, tb = b.at || 0;
      if (t < tb) return mix(a, b, easeInOut((t - ta) / Math.max(1e-6, tb - ta)));
    }
    return keys[keys.length - 1];
  }
  // element fades and rises in at `at` (seconds into the scene), optionally out at `until`
  function appear(el, t, at, opts) {
    const o = Object.assign({ dur: 0.45, dy: 2.4, until: null, out: 0.35, scale: 0 }, opts || {});
    let u = easeOut(prog(t, at, o.dur));
    if (o.until != null) u *= 1 - smooth(prog(t, o.until, o.out));
    el.style.opacity = u.toFixed(4);
    const s = o.scale ? (1 - o.scale * (1 - u)) : 1;
    el.style.transform = `translateY(${((1 - u) * o.dy).toFixed(3)}rem) scale(${s.toFixed(4)})`;
    return u;
  }
  // a seeded random generator (mulberry32), so procedural details are the same in every render
  function rng(seed) {
    let a = (seed >>> 0) || 1;
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let r = Math.imul(a ^ (a >>> 15), 1 | a);
      r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
      return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
    };
  }
  function el(tag, cls, parent, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  // "*word*" marks words to colour with the accent
  function rich(parent, text, cls) {
    const parts = String(text).split(/(\*[^*]+\*)/g);
    for (const p of parts) {
      if (!p) continue;
      if (p.startsWith("*") && p.endsWith("*")) el("em", cls || "", parent, p.slice(1, -1));
      else parent.appendChild(document.createTextNode(p));
    }
    return parent;
  }

  // ── layers: stage (the template draws here), chapter chip, captions, fade ──
  const stage = document.getElementById("stage");
  const over = el("div", "ff-over", document.getElementById("root"));
  const chap = FF.chapter ? el("div", "ff-chapter", over) : null;
  if (chap) { el("span", "n", chap, String(FF.chapter.n).padStart(2, "0")); el("span", "t", chap, FF.chapter.title); }
  const capStyle = (FF.captions_style || "pill");
  const capBox = el("div", `ff-captions ${capStyle} ${FF.captions_position || "bottom"}`, over);
  const lines = (FF.captions || []).map((ln) => {
    const row = el("div", "ff-line", capBox);
    const n = ln.words.length;
    const words = ln.words.map((w, i) => {
      const s = el("span", "w" + (i === 0 ? " first" : "") + (i === n - 1 ? " last" : ""), row, w.text);
      return { s, show: w.show };
    });
    return { row, show: ln.show, hide: ln.hide, words };
  });
  const fade = el("div", "ff-fade", over);

  function drawCaptions(t) {
    if (capStyle === "off") return;
    for (const ln of lines) {
      const on = t >= ln.show && t < ln.hide;
      ln.row.style.display = on ? "" : "none";
      if (!on) continue;
      let last = -1;
      ln.words.forEach((w, i) => { const v = t >= w.show; w.s.style.opacity = v ? "1" : "0"; if (v) last = i; });
      ln.words.forEach((w, i) => w.s.classList.toggle("now", i === last));
    }
  }
  function drawChrome(t) {
    if (chap) appear(chap, t, 0.15, { until: 3.2, dy: -1.6 });
    // scenes open from the background colour (cut = no fade) and the last scene fades out at the very end
    const fin = FF.transition === "cut" ? 0 : 1 - smooth(prog(t, 0, 0.3));
    const fout = FF.fade_out ? smooth(prog(t, DUR - 0.6, 0.6)) : 0;
    fade.style.opacity = Math.max(fin, fout).toFixed(4);
  }

  const fns = [];
  let cur = -1;
  function draw(t) {
    t = clamp(Number(t) || 0, 0, DUR);
    cur = t;
    for (const fn of fns) fn(t);
    drawCaptions(t);
    drawChrome(t);
  }
  // the seekable clock HyperFrames drives (it calls totalTime(t) or time(t) for each frame)
  const clock = {
    time(t) { if (t === undefined) return Math.max(0, cur); draw(t); return clock; },
    totalTime(t) { return clock.time(t); },
    seek(t) { return clock.time(t); },
    progress(p) { if (p === undefined) return Math.max(0, cur) / DUR; return clock.time(p * DUR); },
    duration() { return DUR; }, totalDuration() { return DUR; },
    pause() { return clock; }, play() { return clock; }, paused() { return true; }, isActive() { return false; },
    kill() { return clock; }, eventCallback() { return clock; }, getChildren() { return []; }, timeScale() { return 1; },
  };
  function register() {
    window.__timelines = window.__timelines || {};
    window.__timelines["main"] = clock;
    draw(0);
  }
  window.addEventListener("hf-seek", (e) => draw(Number(e.detail && e.detail.time) || 0));
  Object.assign(FF, { W, H, DUR, theme, clamp, lerp, smooth, easeOut, easeInOut, prog, pwl, smoothKeys, appear, rng,
    el, rich, stage, over, draw, onFrame: (fn) => fns.push(fn), ready: register });
  if (!FF.defer) register();                // 3D pages set FF.defer and call FF.ready() once their scene is built
})();
