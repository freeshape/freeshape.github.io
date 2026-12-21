/* Draws what FreeShape's code painted with QPainter (recorded by web/py/qtweb/gui.py) on an HTML canvas.
   Qt's painter and the canvas work almost the same way, so this is mostly a translation of names.
   Pictures (pixmaps, icons) are drawn by id from PICS, which the worker fills as they are first used. */
"use strict";

const PICS = new Map();          // picture id -> {w, h, dpr, ops?, data?, fill?, sw?, sh?}
const IMAGES = new Map();        // data: URL -> HTMLImageElement (decoding)
const WAITING = new Set();       // redraw functions waiting for images to load
const MEASURE = document.createElement("canvas").getContext("2d");

function fsMeasureText(text, font) { MEASURE.font = font; return MEASURE.measureText(text).width; }

function fontPx(font) { const m = /([\d.]+)px/.exec(font); return m ? parseFloat(m[1]) : 13; }

function makeFill(ctx, f) {
  if (f == null) return null;
  if (typeof f === "string") return f;
  let g;
  if (f[0] === "lg") { g = ctx.createLinearGradient(f[1], f[2], f[3], f[4]); for (const [t, c] of f[5]) g.addColorStop(Math.max(0, Math.min(1, t)), c); }
  else if (f[0] === "rg") { g = ctx.createRadialGradient(f[1], f[2], 0, f[1], f[2], Math.max(0.01, f[3])); for (const [t, c] of f[4]) g.addColorStop(Math.max(0, Math.min(1, t)), c); }
  else if (f[0] === "cg") {
    if (ctx.createConicGradient) { g = ctx.createConicGradient(-f[3] * Math.PI / 180, f[1], f[2]); for (const [t, c] of f[4]) g.addColorStop(Math.max(0, Math.min(1, t)), c); }
    else return f[4].length ? f[4][0][1] : "#000";
  } else return "#000";
  return g;
}

function tracePath(ctx, cmds) {
  for (const c of cmds) {
    switch (c[0]) {
      case "M": ctx.moveTo(c[1], c[2]); break;
      case "L": ctx.lineTo(c[1], c[2]); break;
      case "Q": ctx.quadraticCurveTo(c[1], c[2], c[3], c[4]); break;
      case "C": ctx.bezierCurveTo(c[1], c[2], c[3], c[4], c[5], c[6]); break;
      case "Z": ctx.closePath(); break;
      case "E": ctx.moveTo(c[1] + c[3], c[2]); ctx.ellipse(c[1], c[2], Math.abs(c[3]), Math.abs(c[4]), 0, 0, 2 * Math.PI); break;
      case "RR": {
        const [, x, y, w, h, rx] = c;
        ctx.moveTo(x + rx, y);
        if (ctx.roundRect) ctx.roundRect(x, y, w, h, Math.max(0, Math.min(rx, w / 2, h / 2))); else ctx.rect(x, y, w, h);
        break;
      }
      case "A": {
        const a0 = -c[5] * Math.PI / 180, a1 = -(c[5] + c[6]) * Math.PI / 180;
        ctx.ellipse(c[1], c[2], Math.abs(c[3]), Math.abs(c[4]), 0, a0, a1, c[6] > 0);
        break;
      }
      case "T": {          // text in a path: drawn as filled text where the path is filled
        ctx.__pendingText = ctx.__pendingText || [];
        ctx.__pendingText.push(c);
        break;
      }
      case "TF": {
        const [, a, b, cc, d, e, f, sub] = c;
        const p = new Path2D();
        const tmp = { moveTo: (x, y) => p.moveTo(x, y), lineTo: (x, y) => p.lineTo(x, y), quadraticCurveTo: (...v) => p.quadraticCurveTo(...v),
          bezierCurveTo: (...v) => p.bezierCurveTo(...v), closePath: () => p.closePath(), ellipse: (...v) => p.ellipse(...v),
          roundRect: (...v) => p.roundRect ? p.roundRect(...v) : p.rect(v[0], v[1], v[2], v[3]), rect: (...v) => p.rect(...v) };
        tracePath(tmp, sub);
        const m = new DOMMatrix([a, b, cc, d, e, f]);
        const p2 = new Path2D(); p2.addPath(p, m);
        ctx.__extraPaths = ctx.__extraPaths || [];
        ctx.__extraPaths.push(p2);
        break;
      }
    }
  }
}

/* replay(ctx, ops): draws the ops. onImage(): called when a picture's image finishes loading (to draw again). */
function replay(ctx, ops, onImage) {
  let pen = { c: "#000", w: 1, style: 1, cap: "square", join: "bevel", dash: null };
  let brush = null;
  let font = "400 13px sans-serif";
  const stack = [];
  let clipSaved = 0;                 // a save() made for the current clip (Qt's clips replace, canvas ones add up)
  let baseAlpha = 1;
  const applyPen = () => {
    if (!pen) return false;
    ctx.strokeStyle = makeFill(ctx, pen.c);
    const t = ctx.getTransform();
    const scale = Math.max(0.0001, Math.hypot(t.a, t.b));
    const w = pen.w > 0 ? pen.w : 1 / scale * (window.devicePixelRatio || 1);
    ctx.lineWidth = w;
    ctx.lineCap = pen.cap || "square";
    ctx.lineJoin = pen.join || "bevel";
    const u = Math.max(w, 1 / scale);
    if (pen.style === 2) ctx.setLineDash([4 * u, 2 * u]);
    else if (pen.style === 3) ctx.setLineDash([1 * u, 2 * u]);
    else if (pen.style === 4) ctx.setLineDash([4 * u, 2 * u, 1 * u, 2 * u]);
    else if (pen.style === 5) ctx.setLineDash([4 * u, 2 * u, 1 * u, 2 * u, 1 * u, 2 * u]);
    else if (pen.style === 6 && pen.dash) ctx.setLineDash(pen.dash.map((d) => d * u));
    else ctx.setLineDash([]);
    return true;
  };
  const finish = (fill, rule, path) => {
    if (fill && brush != null) { ctx.fillStyle = makeFill(ctx, brush); path ? ctx.fill(path, rule || "nonzero") : ctx.fill(rule || "nonzero"); }
    if (pen && applyPen()) { path ? ctx.stroke(path) : ctx.stroke(); }
  };
  const setClip = (fn) => {
    if (clipSaved) {
      const t = ctx.getTransform(); const a = ctx.globalAlpha; const comp = ctx.globalCompositeOperation;
      ctx.restore(); clipSaved = 0;
      ctx.setTransform(t); ctx.globalAlpha = a; ctx.globalCompositeOperation = comp;
    }
    if (!fn) return;
    ctx.save(); clipSaved = 1;
    ctx.beginPath(); fn(); ctx.clip();
  };
  for (const op of ops) {
    switch (op[0]) {
      case "save": stack.push([pen, brush, font, clipSaved, baseAlpha]); ctx.save(); clipSaved = 0; break;
      case "restore":
        if (clipSaved) { ctx.restore(); clipSaved = 0; }
        if (stack.length) { [pen, brush, font, clipSaved, baseAlpha] = stack.pop(); ctx.restore(); }
        break;
      case "tr": ctx.translate(op[1], op[2]); break;
      case "rot": ctx.rotate(op[1] * Math.PI / 180); break;
      case "sc": ctx.scale(op[1], op[2]); break;
      case "tf": {
        if (op[1]) ctx.transform(op[2], op[3], op[4], op[5], op[6], op[7]);
        else { const b = ctx.__base || new DOMMatrix(); ctx.setTransform(b.multiply(new DOMMatrix([op[2], op[3], op[4], op[5], op[6], op[7]]))); }
        break;
      }
      case "reset": ctx.setTransform(ctx.__base || new DOMMatrix()); break;
      case "alpha": baseAlpha = op[1]; ctx.globalAlpha = (ctx.__outerAlpha || 1) * op[1]; break;
      case "comp": ctx.globalCompositeOperation = op[1]; break;
      case "clip": setClip(() => ctx.rect(op[1], op[2], op[3], op[4])); break;
      case "clippath": setClip(() => tracePath(ctx, op[1])); break;
      case "noclip": setClip(null); break;
      case "font": font = op[1]; break;
      case "pen": pen = op.length > 1 ? { c: op[1], w: op[2], style: op[3], cap: op[4], join: op[5], dash: op[6] } : null; break;
      case "brush": brush = op.length > 1 ? op[1] : null; break;
      case "line": if (pen) { ctx.beginPath(); ctx.moveTo(op[1], op[2]); ctx.lineTo(op[3], op[4]); applyPen(); ctx.stroke(); } break;
      case "rect": ctx.beginPath(); ctx.rect(op[1], op[2], op[3], op[4]); finish(true); break;
      case "rrect": {
        ctx.beginPath();
        const rx = Math.max(0, Math.min(op[5], op[3] / 2, op[4] / 2)), ry = Math.max(0, Math.min(op[6] ?? op[5], op[3] / 2, op[4] / 2));
        if (ctx.roundRect) ctx.roundRect(op[1], op[2], op[3], op[4], rx === ry ? rx : [{ x: rx, y: ry }]); else ctx.rect(op[1], op[2], op[3], op[4]);
        finish(true);
        break;
      }
      case "fill": ctx.fillStyle = makeFill(ctx, op[5]); ctx.fillRect(op[1], op[2], op[3], op[4]); break;
      case "erase": ctx.clearRect(op[1], op[2], op[3], op[4]); break;
      case "ell": ctx.beginPath(); ctx.ellipse(op[1], op[2], Math.abs(op[3]), Math.abs(op[4]), 0, 0, 2 * Math.PI); finish(true); break;
      case "arc": case "pie": case "chord": {
        const a0 = -op[5] * Math.PI / 180, a1 = -(op[5] + op[6]) * Math.PI / 180;
        ctx.beginPath();
        if (op[0] === "pie") ctx.moveTo(op[1], op[2]);
        ctx.ellipse(op[1], op[2], Math.abs(op[3]), Math.abs(op[4]), 0, a0, a1, op[6] > 0);
        if (op[0] !== "arc") ctx.closePath();
        finish(op[0] !== "arc");
        break;
      }
      case "poly": {
        const p = op[2];
        if (p.length < 4) break;
        ctx.beginPath(); ctx.moveTo(p[0], p[1]);
        for (let i = 2; i < p.length; i += 2) ctx.lineTo(p[i], p[i + 1]);
        if (op[1]) ctx.closePath();
        finish(!!op[1], op[3] ? "nonzero" : "evenodd");
        break;
      }
      case "points": {
        if (!pen) break;
        const p = op[1];
        const w = pen.w > 0 ? pen.w : 1;
        ctx.fillStyle = makeFill(ctx, pen.c);
        ctx.beginPath();
        for (let i = 0; i < p.length; i += 2) {
          if (pen.cap === "round") { ctx.moveTo(p[i] + w / 2, p[i + 1]); ctx.arc(p[i], p[i + 1], w / 2, 0, 2 * Math.PI); }
          else ctx.rect(p[i] - w / 2, p[i + 1] - w / 2, w, w);
        }
        ctx.fill();
        break;
      }
      case "path": case "fillpath": case "strokepath": drawPath(ctx, op, () => [pen, brush, font], applyPen, finish); break;
      case "text": drawText(ctx, op, pen, font); break;
      case "pix": drawPicture(ctx, op[5], op[1], op[2], op[3], op[4], onImage); break;
    }
  }
  if (clipSaved) ctx.restore();
  while (stack.length) { stack.pop(); ctx.restore(); }
}

function drawPath(ctx, op, state, applyPen, finish) {
  const cmds = op[1];
  const cuts = cmds.filter((c) => c[0] === "X");
  const main = cmds.filter((c) => c[0] !== "X");
  const rule = op[0] === "fillpath" ? (op[3] ? "nonzero" : "evenodd") : (op[2] ? "nonzero" : "evenodd");
  const build = () => {
    ctx.__pendingText = null; ctx.__extraPaths = null;
    const p = new Path2D();
    const target = { moveTo: (x, y) => p.moveTo(x, y), lineTo: (x, y) => p.lineTo(x, y), quadraticCurveTo: (...v) => p.quadraticCurveTo(...v),
      bezierCurveTo: (...v) => p.bezierCurveTo(...v), closePath: () => p.closePath(), ellipse: (...v) => p.ellipse(...v),
      roundRect: (...v) => (p.roundRect ? p.roundRect(...v) : p.rect(v[0], v[1], v[2], v[3])), rect: (...v) => p.rect(...v) };
    tracePath(Object.assign(target, { set __pendingText(v) { ctx.__pendingText = v; }, get __pendingText() { return ctx.__pendingText; },
      set __extraPaths(v) { ctx.__extraPaths = v; }, get __extraPaths() { return ctx.__extraPaths; } }), main);
    if (ctx.__extraPaths) for (const e of ctx.__extraPaths) p.addPath(e);
    return p;
  };
  const p = build();
  const texts = ctx.__pendingText;
  ctx.save();
  if (cuts.length) {
    const clip = new Path2D();
    clip.rect(-1e6, -1e6, 2e6, 2e6);
    for (const cut of cuts) {
      const tmp = new Path2D();
      tracePath({ moveTo: (x, y) => tmp.moveTo(x, y), lineTo: (x, y) => tmp.lineTo(x, y), quadraticCurveTo: (...v) => tmp.quadraticCurveTo(...v),
        bezierCurveTo: (...v) => tmp.bezierCurveTo(...v), closePath: () => tmp.closePath(), ellipse: (...v) => tmp.ellipse(...v),
        roundRect: (...v) => (tmp.roundRect ? tmp.roundRect(...v) : tmp.rect(v[0], v[1], v[2], v[3])), rect: (...v) => tmp.rect(...v) }, cut[1]);
      clip.addPath(tmp);
    }
    ctx.clip(clip, "evenodd");
  }
  if (op[0] === "fillpath") { ctx.fillStyle = makeFill(ctx, op[2]); ctx.fill(p, rule); }
  else if (op[0] === "strokepath") {
    const pn = op[2];
    if (pn.length > 1) { ctx.strokeStyle = makeFill(ctx, pn[1]); ctx.lineWidth = pn[2] || 1; ctx.lineCap = pn[4] || "square"; ctx.lineJoin = pn[5] || "bevel"; ctx.stroke(p); }
  } else finish(true, rule, p);
  if (texts) {
    const [pen, brush] = state();
    for (const t of texts) {
      ctx.font = t[3];
      if (brush != null) { ctx.fillStyle = makeFill(ctx, brush); ctx.fillText(t[4], t[1], t[2]); }
      if (pen && pen.c) { ctx.strokeStyle = makeFill(ctx, pen.c); ctx.lineWidth = pen.w || 1; ctx.strokeText(t[4], t[1], t[2]); }
    }
  }
  ctx.restore();
}

function wrapLines(ctx, text, width) {
  const out = [];
  for (const para of String(text).split("\n")) {
    let line = "";
    for (const word of para.split(" ")) {
      const t = line ? line + " " + word : word;
      if (line && ctx.measureText(t).width > width) { out.push(line); line = word; } else line = t;
    }
    out.push(line);
  }
  return out;
}

function drawText(ctx, op, pen, font) {
  if (!pen) return;
  const [, x, y, w, h, flags, text] = op;
  ctx.font = font;
  ctx.fillStyle = makeFill(ctx, pen.c);
  const px = fontPx(font);
  if (flags === -1) { ctx.textAlign = "left"; ctx.textBaseline = "alphabetic"; ctx.fillText(text, x, y); return; }
  if (flags === -2) { ctx.textAlign = "left"; ctx.textBaseline = "top"; ctx.fillText(text, x, y); return; }
  const lines = (flags & 0x1000) ? wrapLines(ctx, text, w) : String(text).split("\n");
  const lh = Math.round(px * 1.3);
  let xa, align;
  if (flags & 0x2) { xa = x + w; align = "right"; }
  else if (flags & 0x4) { xa = x + w / 2; align = "center"; }
  else { xa = x; align = "left"; }
  let top;
  if (flags & 0x40) top = y + h - lines.length * lh;
  else if (flags & 0x80) top = y + h / 2 - lines.length * lh / 2;
  else top = y;
  ctx.textAlign = align;
  ctx.textBaseline = "middle";
  for (let i = 0; i < lines.length; i++) ctx.fillText(lines[i], xa, top + lh * (i + 0.5) + px * 0.04);
}

function getImage(url, onLoad) {
  let img = IMAGES.get(url);
  if (!img) {
    img = new Image();
    img.__cb = [];
    img.onload = () => { const cbs = img.__cb; img.__cb = []; for (const f of cbs) try { f(); } catch (e) { console.error(e); } };
    img.src = url;
    IMAGES.set(url, img);
  }
  if (!(img.complete && img.naturalWidth) && onLoad) img.__cb.push(onLoad);
  return img;
}

/* A picture by id, drawn into the rectangle (x, y, w, h). */
function drawPicture(ctx, id, x, y, w, h, onImage) {
  const d = PICS.get(id);
  if (!d) return;
  if (d.fill) { ctx.fillStyle = d.fill; ctx.fillRect(x, y, w, h); }
  if (d.data) {
    const img = getImage(d.data, onImage);
    if (img.complete && img.naturalWidth) ctx.drawImage(img, x, y, w, h);
  }
  if (d.ops) {
    const sw = d.sw != null ? d.sw : d.w / (d.dpr || 1), sh = d.sh != null ? d.sh : d.h / (d.dpr || 1);
    ctx.save();
    ctx.beginPath(); ctx.rect(x, y, w, h); ctx.clip();
    ctx.translate(x, y);
    if (sw > 0 && sh > 0) ctx.scale(w / sw, h / sh);
    const base = ctx.getTransform();
    const keep = ctx.__base; ctx.__base = base;
    replay(ctx, d.ops, onImage);
    ctx.__base = keep;
    ctx.restore();
  }
}

/* A canvas showing a picture (an icon): sized w x h CSS pixels, drawn sharp for the screen. */
function pictureCanvas(id, w, h, canvas) {
  const dpr = window.devicePixelRatio || 1;
  const c = canvas || document.createElement("canvas");
  c.width = Math.max(1, Math.round(w * dpr)); c.height = Math.max(1, Math.round(h * dpr));
  c.style.width = w + "px"; c.style.height = h + "px";
  const ctx = c.getContext("2d");
  const draw = () => {
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, c.width, c.height); ctx.scale(dpr, dpr);
    ctx.__base = ctx.getTransform();
    drawPicture(ctx, id, 0, 0, w, h, draw);
  };
  draw();
  return c;
}

/* A canvas element filling its box and showing recorded ops (painted widgets). */
function paintCanvas(canvas, ops, w, h) {
  const dpr = window.devicePixelRatio || 1;
  const W = Math.max(1, Math.round(w * dpr)), H = Math.max(1, Math.round(h * dpr));
  if (canvas.width !== W) canvas.width = W;
  if (canvas.height !== H) canvas.height = H;
  const ctx = canvas.getContext("2d");
  const draw = () => {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.scale(dpr, dpr);
    ctx.__base = ctx.getTransform();
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over";
    replay(ctx, ops, draw);
  };
  draw();
}

window.FSPaint = { PICS, replay, pictureCanvas, paintCanvas, fsMeasureText, drawPicture };
