// "Rebuilt in 3D" scene: a small, generic vocabulary of objects placed and moved from window.FF.visual, rendered with
// three.js as a pure function of time. Units are whatever the spec uses; say "not to scale" in `note` when it isn't.
//
//   objects: [{id, kind, pos, rot, scale, color, opacity, at, until, spin, follow: {path, keys: [[t, u], ...]}, ...}]
//     kind planet   radius, color, color2, seed, caps, atmosphere: {color, thickness, opacity}
//     kind probe    panels (1 or 2), color, heat: {at, dur}     a small spacecraft
//     kind plane    color                                       a small airliner, nose along +z
//     kind box | cylinder | sphere     size [x,y,z] | radius, height | radius
//     kind ring     radius, axis (x|y|z), width, dashed, draw: {at, dur}
//     kind path     points [[x,y,z], ...], width, dashed, draw: {at, dur}
//     kind grid     size, divisions
//     kind stars    count, radius, seed
//     kind label    an invisible anchor for tags
//   camera:   [{at, pos: [x,y,z], look: [x,y,z], fov}] or [{at, target: id, offset: [x,y,z], look_offset, fov}]
//   tags:     [{anchor: id | [x,y,z], text, sub, at, until, hot, dx, dy}]
//   readouts: [{label, steps: [{at, value}], decimals, prefix, suffix, at, until, hot}] (or keys: [[t, v], ...])
//   heading:  {text, at, until};  note: "Altitudes not to scale";  sun: [x,y,z];  bloom: 0..1.5
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const { W, H, DUR, theme, el, appear, prog, smooth, easeInOut, lerp, pwl, smoothKeys, rng, onFrame } = window.FF;
const V = window.FF.visual || {};
const deg = Math.PI / 180;

const canvas = document.getElementById("gl");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true, powerPreference: "high-performance" });
renderer.setPixelRatio(1);
renderer.setSize(W, H, false);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = V.exposure ?? 1.0;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const scene = new THREE.Scene();
scene.background = new THREE.Color(V.background || theme.bg);
const pmrem = new THREE.PMREMGenerator(renderer);
scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.25;
scene.add(new THREE.HemisphereLight(0xbfd4ff, 0x20242c, 0.55));
const sun = new THREE.DirectionalLight(0xfff3e0, 2.4);
sun.position.set(...(V.sun || [40, 25, 30]));
scene.add(sun);

const cam = new THREE.PerspectiveCamera(35, W / H, 0.05, 5000);
const composer = new EffectComposer(renderer);
composer.addPass(new RenderPass(scene, cam));
const bloomAmount = V.bloom ?? 0.45;
if (bloomAmount > 0) composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), bloomAmount, 0.5, 0.82));
composer.addPass(new OutputPass());

const col = (c, d) => new THREE.Color(c || d);
const v3 = (p, d = [0, 0, 0]) => new THREE.Vector3(...(p || d));

// ── procedural textures (seeded, so every render is identical) ───────────────────────────────────────────────────
function planetTexture(o) {
  const c = document.createElement("canvas");
  c.width = 1024; c.height = 512;
  const g = c.getContext("2d");
  const r = rng(o.seed || 7);
  const a = col(o.color, "#B5552E"), b = col(o.color2, "#7A3418");
  g.fillStyle = "#" + a.getHexString();
  g.fillRect(0, 0, 1024, 512);
  for (let i = 0; i < 260; i++) {                      // soft blotches of the second colour
    const x = r() * 1024, y = 60 + r() * 392, rad = 10 + r() * 70;
    const grd = g.createRadialGradient(x, y, 0, x, y, rad);
    const m = a.clone().lerp(b, 0.4 + r() * 0.6);
    grd.addColorStop(0, `rgba(${m.r * 255 | 0},${m.g * 255 | 0},${m.b * 255 | 0},${0.35 + r() * 0.4})`);
    grd.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = grd;
    g.fillRect(x - rad, y - rad, rad * 2, rad * 2);
  }
  for (let i = 0; i < 90; i++) {                       // craters: a dark rim and a light floor
    const x = r() * 1024, y = 40 + r() * 432, rad = 2 + r() * 9;
    g.strokeStyle = "rgba(0,0,0,0.22)"; g.lineWidth = 1.5;
    g.beginPath(); g.arc(x, y, rad, 0, Math.PI * 2); g.stroke();
    g.fillStyle = "rgba(255,255,255,0.05)"; g.fill();
  }
  if (o.caps) {
    g.fillStyle = "rgba(240,240,245,0.85)";
    g.fillRect(0, 0, 1024, 22); g.fillRect(0, 490, 1024, 22);
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
function glowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, "rgba(255,255,255,1)");
  grd.addColorStop(0.25, "rgba(255,190,120,0.75)");
  grd.addColorStop(1, "rgba(255,90,20,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

// ── tubes that can be drawn progressively (paths, rings) ─────────────────────────────────────────────────────────
function tube(curve, o, closed) {
  const width = o.width ?? 0.06, segs = o.segments ?? 240, radial = 8;
  const mat = new THREE.MeshBasicMaterial({ color: col(o.color, theme.second), transparent: true, opacity: o.opacity ?? 1,
    toneMapped: false });
  const grp = new THREE.Group();
  const pieces = [];
  if (o.dashed) {
    const n = o.dashes ?? 70;
    for (let i = 0; i < n; i += 2) {
      const u0 = i / n, u1 = (i + 1) / n;
      const pts = [];
      for (let k = 0; k <= 6; k++) pts.push(curve.getPointAt(lerp(u0, u1, k / 6)));
      const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 6, width, radial, false), mat);
      grp.add(m);
      pieces.push({ m, u: u0 });
    }
  } else {
    const geo = new THREE.TubeGeometry(curve, segs, width, radial, closed);
    const m = new THREE.Mesh(geo, mat);
    grp.add(m);
    pieces.push({ m, geo, segs, radial });
  }
  grp.userData.drawTo = (u) => {
    for (const p of pieces) {
      if (p.geo) p.geo.setDrawRange(0, Math.ceil(u * p.segs) * p.radial * 6);
      else p.m.visible = p.u < u;
    }
  };
  grp.userData.mat = mat;
  return grp;
}

// ── objects ──────────────────────────────────────────────────────────────────────────────────────────────────────
const byId = {};
const things = [];
function build(o) {
  let obj;
  const color = col(o.color, "#D9DDE3");
  const std = (c, extra) => new THREE.MeshStandardMaterial(Object.assign({ color: c, roughness: 0.55, metalness: 0.2 }, extra || {}));
  switch (o.kind) {
    case "planet": {
      const R = o.radius ?? 10;
      obj = new THREE.Group();
      const body = new THREE.Mesh(new THREE.SphereGeometry(R, 128, 64), new THREE.MeshStandardMaterial({ map: planetTexture(o), roughness: 0.95, metalness: 0 }));
      obj.add(body);
      obj.userData.spinPart = body;
      if (o.atmosphere) {                      // a limb glow: bright at the edge, clear in the middle
        const at = o.atmosphere;
        const shell = new THREE.Mesh(new THREE.SphereGeometry(R + (at.thickness ?? R * 0.06), 96, 48), new THREE.ShaderMaterial({
          uniforms: { color: { value: col(at.color, "#FFB38A") }, strength: { value: at.opacity ?? 0.8 } },
          vertexShader: "varying vec3 vN; varying vec3 vV; void main() { vN = normalize(normalMatrix * normal);" +
            " vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }",
          fragmentShader: "uniform vec3 color; uniform float strength; varying vec3 vN; varying vec3 vV; void main() {" +
            " float f = pow(1.0 - abs(dot(vN, vV)), 2.5); gl_FragColor = vec4(color * f * strength * 1.6, f * strength); }",
          transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.FrontSide }));
        obj.add(shell);
      }
      break;
    }
    case "probe": {
      obj = new THREE.Group();
      const bus = new THREE.Mesh(new THREE.BoxGeometry(1, 1.3, 1), std(col(o.color, "#C9A24A"), { metalness: 0.7, roughness: 0.35 }));
      obj.add(bus);
      const pmat = std(col(o.panel_color, "#1F3E8C"), { metalness: 0.4, roughness: 0.3 });
      const panel = (side) => {
        const p = new THREE.Mesh(new THREE.BoxGeometry(3.2, 0.04, 1.1), pmat);
        p.position.set(side * 2.2, 0.1, 0);
        obj.add(p);
        const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.6), std(0x999999));
        arm.rotation.z = Math.PI / 2; arm.position.set(side * 0.7, 0.1, 0);
        obj.add(arm);
      };
      panel(1);
      if ((o.panels ?? 2) >= 2) panel(-1);
      const dish = new THREE.Mesh(new THREE.ConeGeometry(0.55, 0.3, 32, 1, true), std(0xf2f2f2, { side: THREE.DoubleSide }));
      dish.position.set(0, 0.85, 0); dish.rotation.x = Math.PI;
      obj.add(dish);
      if (o.heat) {
        const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTexture(), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0 }));
        glow.scale.set(6, 6, 1);
        obj.add(glow);
        obj.userData.heat = { glow, bus, conf: o.heat };
      }
      break;
    }
    case "plane": {
      // Built nose-first along +x, then turned so the nose points along +z: `follow` turns objects with lookAt,
      // which aims +z along the path, so the airliner flies nose first.
      obj = new THREE.Group();
      const body = new THREE.Group();
      body.rotation.y = -Math.PI / 2;
      obj.add(body);
      const m = std(color);
      const fus = new THREE.Mesh(new THREE.CapsuleGeometry(0.35, 4, 8, 16), m);
      fus.rotation.z = Math.PI / 2;
      body.add(fus);
      const wing = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.06, 5), m);
      body.add(wing);
      const tail = new THREE.Mesh(new THREE.BoxGeometry(0.6, 1.0, 0.06), m);
      tail.position.set(-2.1, 0.5, 0);
      body.add(tail);
      const stab = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.05, 1.8), m);
      stab.position.set(-2.1, 0.1, 0);
      body.add(stab);
      break;
    }
    case "box": obj = new THREE.Mesh(new THREE.BoxGeometry(...(o.size || [1, 1, 1])), std(color, { transparent: o.opacity != null, opacity: o.opacity ?? 1 })); break;
    case "cylinder": obj = new THREE.Mesh(new THREE.CylinderGeometry(o.radius ?? 0.5, o.radius ?? 0.5, o.height ?? 1, 48), std(color, { transparent: o.opacity != null, opacity: o.opacity ?? 1 })); break;
    case "sphere": obj = new THREE.Mesh(new THREE.SphereGeometry(o.radius ?? 0.5, 48, 24), std(color, { transparent: o.opacity != null, opacity: o.opacity ?? 1 })); break;
    case "ring": {
      const R = o.radius ?? 5, pts = [];
      for (let i = 0; i <= 256; i++) {
        const a = (i / 256) * Math.PI * 2, c = Math.cos(a) * R, s = Math.sin(a) * R;
        pts.push(o.axis === "z" ? new THREE.Vector3(c, s, 0) : o.axis === "x" ? new THREE.Vector3(0, c, s) : new THREE.Vector3(c, 0, s));
      }
      obj = tube(new THREE.CatmullRomCurve3(pts, true), o, true);
      break;
    }
    case "path": {
      const curve = new THREE.CatmullRomCurve3(o.points.map((p) => v3(p)), false, "centripetal");
      obj = tube(curve, o, false);
      obj.userData.curve = curve;
      break;
    }
    case "grid": {
      obj = new THREE.GridHelper(o.size ?? 40, o.divisions ?? 40, col(o.color, theme.second), col(o.color, theme.second));
      obj.material.transparent = true; obj.material.opacity = o.opacity ?? 0.25;
      break;
    }
    case "stars": {
      const r = rng(o.seed || 3), n = o.count ?? 1500, R = o.radius ?? 900, pos = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) {
        const u = r() * 2 - 1, th = r() * Math.PI * 2, s = Math.sqrt(1 - u * u);
        pos.set([R * s * Math.cos(th), R * u, R * s * Math.sin(th)], i * 3);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      obj = new THREE.Points(geo, new THREE.PointsMaterial({ color: 0xffffff, size: o.size ?? 1.6, sizeAttenuation: false, transparent: true, opacity: o.opacity ?? 0.7 }));
      break;
    }
    case "label": default: obj = new THREE.Object3D();
  }
  obj.position.copy(v3(o.pos));
  if (o.rot) obj.rotation.set(o.rot[0] * deg, o.rot[1] * deg, o.rot[2] * deg);
  if (o.scale != null) obj.scale.setScalar(o.scale);
  obj.userData.o = o;
  scene.add(obj);
  if (o.id) byId[o.id] = obj;
  things.push(obj);
  return obj;
}
(V.objects || []).forEach(build);

function setOpacity(obj, u) {
  obj.traverse((n) => {
    const mats = n.material ? (Array.isArray(n.material) ? n.material : [n.material]) : [];
    for (const m of mats) {
      if (m.userData.base == null) m.userData.base = m.opacity;
      m.transparent = true;
      m.opacity = m.userData.base * u;
    }
  });
  obj.visible = u > 0.001;
}

function updateObjects(t) {
  for (const obj of things) {
    const o = obj.userData.o;
    if (o.at != null || o.until != null) {
      const u = smooth(prog(t, o.at ?? 0, o.fade ?? 0.5)) * (o.until != null ? 1 - smooth(prog(t, o.until, o.fade ?? 0.5)) : 1);
      setOpacity(obj, o.at != null && o.at <= 0 && o.until == null ? 1 : u);
    }
    if (o.spin) (obj.userData.spinPart || obj).rotation.y = (o.rot ? o.rot[1] * deg : 0) + o.spin * deg * t;
    if (obj.userData.drawTo) {
      const d = o.draw;
      obj.userData.drawTo(d ? easeInOut(prog(t, d.at ?? 0, d.dur ?? 1.5)) : 1);
    }
    if (o.follow && byId[o.follow.path]) {
      const curve = byId[o.follow.path].userData.curve;
      const base = byId[o.follow.path].position;
      const fk = (o.follow.keys || [[0, 0], [DUR, 1]]).map((k) => (Array.isArray(k) ? k : [k.at ?? 0, k.u ?? 0]));
      const u = Math.max(0, Math.min(1, pwl(fk, t)));
      const p = curve.getPointAt(u).add(base);
      obj.position.copy(p);
      if (o.follow.orient !== false) {
        const ahead = curve.getPointAt(Math.min(1, u + 0.002)).add(base);
        if (ahead.distanceToSquared(p) > 1e-10) obj.lookAt(ahead);
      }
    }
    const h = obj.userData.heat;
    if (h) {
      const k = smooth(prog(t, h.conf.at ?? 0, h.conf.dur ?? 1.5));
      h.glow.material.opacity = 0.9 * k;
      h.glow.scale.setScalar(2 + 6 * k);
      h.bus.material.emissive = new THREE.Color(0xff5a14);
      h.bus.material.emissiveIntensity = 1.6 * k;
    }
  }
}

// ── camera ───────────────────────────────────────────────────────────────────────────────────────────────────────
// camera keys: {at, pos, look, fov} in world units, or {at, target: id, offset: [x,y,z], look_offset} to frame a
// moving object (the camera keeps that offset from it)
const camKeys = (V.camera || [{ at: 0, pos: [0, 4, 30], look: [0, 0, 0] }]).map((k) => ({ ...k, at: k.at || 0, fov: k.fov || 35 }));
const mix3 = (a, b, u) => a.map((x, i) => lerp(x, b[i], u));
const wp = new THREE.Vector3();
function keyNow(k) {
  if (k.target && byId[k.target]) {
    byId[k.target].getWorldPosition(wp);
    const c = [wp.x, wp.y, wp.z];
    return { at: k.at, fov: k.fov, pos: mix3(c, c, 0).map((x, i) => x + (k.offset || [0, 2, 12])[i]),
             look: c.map((x, i) => x + (k.look_offset || [0, 0, 0])[i]) };
  }
  return { at: k.at, fov: k.fov, pos: k.pos || [0, 4, 30], look: k.look || [0, 0, 0] };
}
function cameraAt(t) {
  const keys = camKeys.map(keyNow);
  const k = smoothKeys(keys, t, (a, b, u) => ({ pos: mix3(a.pos, b.pos, u), look: mix3(a.look, b.look, u), fov: lerp(a.fov, b.fov, u) }));
  const drift = 1 - 0.02 * (t / Math.max(1, DUR));           // a slow push-in so a held shot never stands still
  const look = v3(k.look), pos = v3(k.pos).sub(look).multiplyScalar(drift).add(look);
  cam.position.copy(pos);
  cam.fov = k.fov;
  cam.updateProjectionMatrix();
  cam.lookAt(look);
  cam.updateMatrixWorld();
}

// ── overlays: tags pinned to 3D points, readouts, heading, note ──────────────────────────────────────────────────
const NS = "http://www.w3.org/2000/svg";
const lines = document.getElementById("lines");
const tagLayer = document.getElementById("tags");
const tags = (V.tags || []).map((k) => {
  const g = document.createElementNS(NS, "g");
  if (k.hot) g.setAttribute("class", "hot");
  const halo = document.createElementNS(NS, "line"); halo.setAttribute("class", "halo");
  const line = document.createElementNS(NS, "line");
  const dot = document.createElementNS(NS, "circle"); dot.setAttribute("r", (0.9 * H / 108).toFixed(2));
  g.append(halo, line, dot);
  lines.appendChild(g);
  const box = el("div", "tag" + (k.hot ? " hot" : ""), tagLayer, k.text);
  if (k.sub) el("span", "sub", box, k.sub);
  return { k, g, halo, line, dot, box };
});
const hud = document.getElementById("hud");
const reads = (V.readouts || []).map((r) => {
  const d = el("div", "read" + (r.hot ? " hot" : ""), hud);
  el("div", "l", d, r.label);
  return { r, d, v: el("div", "v", d) };
});
// readout values: keys [[t, v], ...], or steps [{at, value, count}] (each step counts to its value over `count` s)
function readKeys(r) {
  if (!r.steps) return r.keys || [[0, 0]];
  const ks = [];
  let prev = null;
  for (const s of r.steps) {
    const a = s.at ?? 0;
    if (prev === null) ks.push([a, s.value]);
    else ks.push([a, prev], [a + (s.count ?? 0.9), s.value]);
    prev = s.value;
  }
  return ks;
}
const heading = document.getElementById("heading");
if (V.heading) heading.textContent = V.heading.text || V.heading;
document.getElementById("note").textContent = V.note || "";

const tmp = new THREE.Vector3();
function anchorPoint(a) {
  if (Array.isArray(a)) return tmp.set(...a);
  const o = byId[a];
  if (!o) return tmp.set(0, 0, 0);
  o.getWorldPosition(tmp);
  const lift = o.userData.o.tag_lift;
  if (lift) tmp.add(v3(lift));
  return tmp;
}
function overlays(t) {
  const u1080 = H / 1080;
  for (const { k, g, halo, line, dot, box } of tags) {
    const p = anchorPoint(k.anchor).clone().project(cam);
    const ax = (p.x * 0.5 + 0.5) * W, ay = (-p.y * 0.5 + 0.5) * H;
    const ex = ax + (k.dx ?? 140) * u1080, ey = ay + (k.dy ?? -90) * u1080;
    box.style.left = ex.toFixed(1) + "px";
    box.style.top = (ey - box.offsetHeight / 2).toFixed(1) + "px";
    const u = appear(box, t, k.at ?? 0, { dy: 0, until: k.until ?? null }) * (p.z < 1 ? 1 : 0);
    box.style.opacity = u.toFixed(3);
    const grow = smooth(prog(t, k.at ?? 0, 0.5));
    const bx = ax + (ex - ax) * grow, by = ay + (ey - ay) * grow;
    for (const l of [halo, line]) {
      l.setAttribute("x1", ax.toFixed(1)); l.setAttribute("y1", ay.toFixed(1));
      l.setAttribute("x2", bx.toFixed(1)); l.setAttribute("y2", by.toFixed(1));
    }
    dot.setAttribute("cx", ax.toFixed(1)); dot.setAttribute("cy", ay.toFixed(1));
    g.style.opacity = u.toFixed(3);
  }
  for (const { r, d, v } of reads) {
    appear(d, t, r.at ?? 0, { dy: -1, until: r.until ?? null });
    const dec = r.decimals ?? 0;
    const x = pwl(readKeys(r), t);
    v.textContent = (r.prefix || "") + x.toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec }) + (r.suffix || "");
  }
  if (V.heading) appear(heading, t, V.heading.at ?? 0.2, { until: V.heading.until ?? null });
}

onFrame((t) => {
  updateObjects(t);
  cameraAt(t);
  composer.render();
  renderer.getContext().finish();
  overlays(t);
});
window.FF.ready();
