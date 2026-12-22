/* The page side of FreeShape in a browser: shows the widgets the Python side (web/py/qtweb) describes, as HTML
   elements, and sends what the user does back to it.

   Python sends batches of operations: new (a node), set (one property), place (put a node inside another, or at
   the top as a window), del, pic (a picture's drawing), cmd (one-off commands), file (a file to keep / download).
   Every Qt widget and layout is a node; layouts become CSS flexbox and grid. */
"use strict";

const UI = (() => {
  const N = new Map();
  const { PICS, pictureCanvas, paintCanvas, replay } = window.FSPaint;
  let send = () => {};
  let root, popups, appSheetEl;
  let mainWindow = null;
  let zTop = 10;
  const LAYOUTS = new Set(["box", "grid", "stack", "spacer"]);
  const dirtySplits = new Set();
  const dirtyTabs = new Set();
  let geomBatch = new Map();
  let geomTimer = 0;
  let grabNode = null;
  let openMenu = null;
  let mouseButtons = 0;
  let lastMouse = { x: 0, y: 0 };

  function init(sendFn) {
    send = sendFn;
    root = document.getElementById("qt-root");
    popups = document.getElementById("qt-popups");
    appSheetEl = document.createElement("style");
    appSheetEl.id = "qt-app-sheet";
    document.head.appendChild(appSheetEl);
    hookDocument();
  }

  // ================================================================== nodes
  const ro = new ResizeObserver((entries) => {
    for (const e of entries) {
      const n = e.target.__node;
      if (n && !LAYOUTS.has(n.kind)) queueGeom(n);
    }
  });

  /* Run fn at the next frame; a page in the background gets no frames, so a timer stands in. */
  function soon(fn) {
    let done = false;
    const go = () => { if (!done) { done = true; fn(); } };
    requestAnimationFrame(go);
    setTimeout(go, 100);
  }

  function queueGeom(n) {
    geomBatch.set(n.id, n);
    if (!geomTimer) { geomTimer = 1; soon(flushGeom); }
  }

  function flushGeom() {
    geomTimer = 0;
    const items = [];
    const scrolls = new Set();
    for (const n of geomBatch.values()) {
      if (!n.el.isConnected) continue;
      if (!n.el.getClientRects().length) continue;      // hidden: it keeps the size it had, as in Qt
      if (n.kind === "scroll" || n.kind === "itemview") scrolls.add(n);
      const pe = n.el.parentElement;
      if (pe && pe.__node && pe.__node.kind === "scroll") scrolls.add(pe.__node);
      const g = geomOf(n);
      const key = g.join(",");
      if (n.lastGeom === key) continue;
      n.lastGeom = key;
      items.push([n.id, g[0], g[1], g[2], g[3]]);
      if (n.kind === "itemview") sizeItemView(n);
      if (n.kind === "gl") n.glDirty = true;
    }
    geomBatch = new Map();
    if (items.length) send({ t: "geom", items });
    // a scroll area or its contents changed size: Python's scroll bars learn the new range (Qt's rangeChanged)
    for (const sn of scrolls) checkRange(sn);
  }
  function checkRange(sn) {
    const el = sn.body || sn.el;           // (an item view scrolls its body: its inner size is Qt's viewport)
    const key = [el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight, el.clientWidth, el.clientHeight].join();
    if (sn.lastRange !== key) { sn.lastRange = key; sendScroll(sn, el); }
  }

  function widgetParentEl(n) {
    let e = (n.frame || n.el).parentElement;
    while (e && !(e.__node && !LAYOUTS.has(e.__node.kind))) e = e.parentElement;
    return e;
  }

  /* Measure an element that may be hidden (a popup about to show asks its size first): any hidden ancestor is
     shown for the moment, invisibly and away from the edges, so it lays out at its natural size. */
  function measureShown(el, measure) {
    const undo = [];
    for (let e = el; e && e !== document.body; e = e.parentElement) {
      if (e.style.display === "none") {
        undo.push([e, e.style.display, e.style.visibility, e.style.left, e.style.top]);
        e.style.display = ""; e.style.visibility = "hidden";
        if (getComputedStyle(e).position === "fixed" || getComputedStyle(e).position === "absolute") { e.style.left = "0px"; e.style.top = "0px"; }
      }
    }
    try { return measure(); } finally {
      for (const [e, d, v, l, t] of undo) { e.style.display = d; e.style.visibility = v; e.style.left = l; e.style.top = t; }
    }
  }

  function geomOf(n) {
    const r = n.el.getBoundingClientRect();
    if (n.frame) return [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)];
    const pe = widgetParentEl(n);
    let px = 0, py = 0;
    if (pe) {
      const pr = pe.getBoundingClientRect();
      px = pr.left; py = pr.top;
      const pn = pe.__node;
      if (pn && pn.kind === "itemview" && pn.body) { const br = pn.body.getBoundingClientRect(); px = br.left; py = br.top; }
    }
    return [Math.round(r.left - px), Math.round(r.top - py), Math.round(r.width), Math.round(r.height)];
  }

  function create(id, kind) {
    const n = { id, kind, props: {}, hide: {}, wants: new Set(), el: null, box: null, frame: null };
    const el = document.createElement(kind === "check" || kind === "radio" ? "label" : kind === "button" ? "button" : "div");
    el.__node = n;
    el.dataset.w = id;
    n.el = el;
    n.box = el;
    if (LAYOUTS.has(kind)) {
      el.className = kind === "spacer" ? "qspacer" : "qlay q-" + kind;
    } else {
      el.className = "q";
      ro.observe(el);
    }
    const make = BUILD[kind];
    if (make) make(n);
    N.set(id, n);
    return n;
  }

  function isWidget(n) { return n && !LAYOUTS.has(n.kind); }

  // ================================================================== applying a batch
  let pendingFocus = null;
  let lastFocusNode = null;
  let focusAsked = null;       // the widget Python last gave the focus (a closing menu gives it back to it)
  function focusNow(t) {
    if (t.isConnected && document.activeElement !== t && !t.contains(document.activeElement)) {
      try { t.focus({ preventScroll: true }); } catch (e) { /* not focusable */ }
    }
  }
  /* In Qt a scroll area or list can be squeezed (it scrolls), so what holds one can be smaller than its
     contents; the page's boxes can't by default. The boxes around each one may shrink, as Qt's do. */
  let placedAny = false;
  function markSqueezable() {
    // only in the main window, which has the page's size: a dialog is as big as what's in it, and letting its
    // boxes shrink there would fold them up (Qt gives them their layout's minimum)
    const mw = mainWindow && mainWindow.el;
    const want = new Set();
    if (mw) {
      for (const el of mw.querySelectorAll(".qscroll, .qitemview, .qtextedit, .qgl")) {
        if (!el.getClientRects().length) continue;
        for (let e = el.parentElement; e && e !== mw && e !== document.body; e = e.parentElement) {
          if (want.has(e)) break;
          const n = e.__node;
          if (n && (n.frame || n.props.win || n.props.free)) break;
          want.add(e);
        }
      }
    }
    for (const e of document.querySelectorAll(".qsqz")) if (!want.has(e)) e.classList.remove("qsqz");
    for (const e of want) e.classList.add("qsqz");
  }
  /* Qt leaves no spacing around a nested layout with nothing visible in it (all hidden, or only stretch) */
  function hasShown(lay) {
    for (const c of lay.children) {
      if (c.classList.contains("qspacer")) continue;
      if (c.classList.contains("qlay")) { if (hasShown(c)) return true; continue; }
      if (c.__node && c.style.display !== "none") return true;
    }
    return false;
  }
  function markEmptyLayouts() {
    for (const el of document.querySelectorAll(".qlay > .qlay")) el.classList.toggle("qempty", !hasShown(el));
  }
  /* Qt on Windows lays text out with each character's advance rounded to whole pixels, so its texts are a little
     wider than the browser's: plain one-line texts get Qt's width as their least width (measured at batch end,
     with the font the stylesheets gave them). */
  const qtTextDirty = new Set();
  let qtTextAll = false;
  const CHW = new Map();
  const measureCtx = document.createElement("canvas").getContext("2d");
  function qtWidth(text, font) {
    let best = 0;
    for (const line of text.split("\n")) {
      let w = 0;
      for (const ch of line) {
        const k = font + "|" + ch;
        let c = CHW.get(k);
        if (c === undefined) { measureCtx.font = font; c = Math.round(measureCtx.measureText(ch).width); CHW.set(k, c); }
        w += c;
      }
      best = Math.max(best, w);
    }
    return best;
  }
  const TEXT_SEL = ".qbtn > .qtext, .qcheckbox > .qtext, .qlabelbox > .qlabeltext, .qcombo .qsizer > span, .qmenu .qitem > .qtext, .qmenu .qitem > .qshortcut";
  function markText(el) { qtTextDirty.add(el); }
  /* A word-wrapped QLabel's preferred width (QLabelPrivate::sizeForWidth(-1)): its text laid out at 80 average
     characters, or at half that when it then makes under 4 lines, or a quarter when under 2; the width its lines
     then take. Given to the page as the label's own width when sized to content; it still grows and shrinks. */
  let wrapProbe = null;
  function wrapLayout(el, w) {
    wrapProbe.style.width = w + "px";
    const r = document.createRange();
    r.selectNodeContents(wrapProbe);
    const left = wrapProbe.getBoundingClientRect().left;
    let right = 0;
    const tops = new Set();
    for (const q of r.getClientRects()) { if (q.width > 0) { right = Math.max(right, q.right - left); tops.add(Math.round(q.top)); } }
    return { w: right, lines: tops.size };
  }
  function wrapHint(box, el, cs) {
    if (!wrapProbe) { wrapProbe = document.createElement("div"); wrapProbe.style.cssText = "position:absolute;left:-30000px;top:0;visibility:hidden;overflow-wrap:anywhere;"; document.body.appendChild(wrapProbe); }
    wrapProbe.style.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    wrapProbe.style.whiteSpace = box.classList.contains("qrich") ? "normal" : "pre-wrap";
    wrapProbe.innerHTML = el.innerHTML;
    const px = parseFloat(cs.fontSize) || 13;
    const avg = Math.floor(px * (parseInt(cs.fontWeight, 10) >= 600 ? 0.5 : 0.45) + 0.5);
    const w = avg * 80;
    let b = wrapLayout(el, w);
    if (b.lines < 4 && b.w > w / 2) b = wrapLayout(el, w / 2);
    if (b.lines < 2 && b.w > w / 4) b = wrapLayout(el, w / 4);
    wrapProbe.textContent = "";
    return Math.ceil(b.w);
  }
  function fitTexts() {
    const els = qtTextAll ? document.querySelectorAll(TEXT_SEL) : qtTextDirty;
    for (const el of els) {
      if (!el.isConnected) continue;
      const box = el.parentElement;
      if (box && box.classList.contains("qlabelbox")) {
        if (box.classList.contains("qwrap") && el.textContent) {
          const hint = wrapHint(box, el, getComputedStyle(el));
          box.style.contain = "inline-size";
          box.style.containIntrinsicInlineSize = hint + "px";
        } else { box.style.contain = ""; box.style.containIntrinsicInlineSize = ""; }
      }
      const plain = !(box && (box.classList.contains("qrich") || box.classList.contains("qwrap")));
      const text = el.textContent;
      if (!plain || !text) { el.style.minWidth = ""; continue; }
      const cs = getComputedStyle(el);
      const w = qtWidth(text, `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`);
      el.style.minWidth = w ? w + "px" : "";
    }
    qtTextDirty.clear();
    qtTextAll = false;
  }
  const STYLE_PROPS = new Set(["sheet", "name", "font", "cls", "attrs"]);
  function apply(ops, arrays) {
    placedAny = false;
    for (const op of ops) {
      try {
        switch (op[0]) {
          case "new": create(op[1], op[2]); break;
          case "set": {
            const n = N.get(op[1]);
            if (n) {
              setProp(n, op[2], op[3], arrays);
              if (op[2] === "vis") placedAny = true;
              if (STYLE_PROPS.has(op[2])) {             // stylesheets may change the fonts of the texts inside
                for (const t of n.el.querySelectorAll(TEXT_SEL)) markText(t);
                if (n.textEl) markText(n.textEl);
                if (n.content) markText(n.content);
              }
            }
            break;
          }
          case "place": place(op[1], op[2], op[3]); placedAny = true; break;
          case "del": del(op[1]); break;
          case "pic": PICS.set(op[1], op[2]); break;
          case "cmd": command(op[1], op[2]); if (op[1] === "appSheet" || op[1] === "appFont") qtTextAll = true; break;
          case "file": window.FSFiles.received(op[1], arrays[op[2]["@"]], op[3]); break;
        }
      } catch (e) { console.error("op failed", op[0], op.slice(1, 3), e); }
    }
    if (pendingFocus) {
      const n = pendingFocus; pendingFocus = null;
      focusNow(n.focusEl || n.el);
    }
    // focus given in this batch and lost again by what came after it (its window placed, shown): given back
    if (focusAsked) {
      const n = focusAsked; focusAsked = null;
      const t = n.focusEl || n.el;
      if ((document.activeElement === document.body || !document.activeElement) && t.isConnected && t.getClientRects().length) focusNow(t);
    }
    if (placedAny) { markSqueezable(); markEmptyLayouts(); }
    if (qtTextAll || qtTextDirty.size) fitTexts();
    for (const n of dirtySplits) layoutSplit(n);
    dirtySplits.clear();
    for (const n of dirtyTabs) renderTabs(n);
    dirtyTabs.clear();
    flushFonts();
  }

  const FONT_RULES = new Map();
  let fontsDirty = false;
  let fontSheet = null;
  function flushFonts() {
    if (!fontsDirty) return;
    fontsDirty = false;
    if (!fontSheet) { fontSheet = document.createElement("style"); fontSheet.id = "qt-fonts"; document.head.appendChild(fontSheet); }
    fontSheet.textContent = "@layer fonts {\n" + Array.from(FONT_RULES.values()).join("\n") + "\n}";
  }

  function del(id) {
    const n = N.get(id);
    if (!n) return;
    ro.unobserve(n.el);
    if (n.sheetEl) n.sheetEl.remove();
    if (FONT_RULES.delete(id)) fontsDirty = true;
    (n.frame || n.el).remove();
    if (n.backdrop) n.backdrop.remove();
    if (n.player) n.player = null;
    if (mainWindow === n) mainWindow = null;
    N.delete(id);
  }

  function containerFor(parent, child) {
    if (parent.kind === "itemview" && child.props.inview) return parent.overlay;
    if (parent.kind === "group") return parent.body;
    return parent.box;
  }

  function place(id, pid, index) {
    const n = N.get(id);
    if (!n) return;
    if (pid == null) {
      if (n.props.win) placeWindow(n);
      else { (n.frame || n.el).remove(); }
      return;
    }
    const p = N.get(pid);
    if (!p) return;
    if (n.frame) { n.frame.remove(); n.frame = null; if (n.backdrop) { n.backdrop.remove(); n.backdrop = null; } applyVisible(n); }
    n.el.classList.remove("qpopupwin", "qmainwin");
    const box = containerFor(p, n);
    const kids = Array.from(box.children).filter((e) => e.__node);
    const cur = kids.indexOf(n.el);
    if (index == null || index < 0 || index >= kids.length) {
      if (cur !== kids.length - 1 || n.el.parentElement !== box) box.appendChild(n.el);
    } else if (kids[index] !== n.el) {
      box.insertBefore(n.el, kids[index]);
    }
    if (p.kind === "split") dirtySplits.add(p);
    if (p.kind === "tabbar") dirtyTabs.add(p);
    if (p.kind === "stack" || p.props.lay) applyStack(p);
    applyItem(n);
  }

  // ================================================================== windows
  function placeWindow(n) {
    const kind = n.props.win;
    if (!kind) return;
    if (kind === "popup" || kind === "tooltip" || kind === "splash") {
      if (n.kind === "menu") { if (n.el.parentElement !== popups) popups.appendChild(n.el); n.el.classList.add("qmenuhost"); return; }
      if (n.el.parentElement !== popups) popups.appendChild(n.el);
      n.el.classList.add("qpopupwin");
      applyWinGeom(n);
      return;
    }
    if (kind === "window" && !n.props.owner && (!mainWindow || mainWindow === n)) {
      mainWindow = n;
      if (n.el.parentElement !== root) root.appendChild(n.el);
      n.el.classList.add("qmainwin");
      return;
    }
    if (!n.frame) {
      const f = document.createElement("div");
      f.className = "qwin";
      const bar = document.createElement("div");
      bar.className = "qwinbar";
      const title = document.createElement("span");
      title.className = "qwintitle";
      const close = document.createElement("button");
      close.className = "qwinclose";
      close.innerHTML = "&#x2715;";
      close.title = "Close";
      close.onclick = () => send({ t: "close", id: n.id });
      bar.append(title, close);
      const body = document.createElement("div");
      body.className = "qwinbody";
      f.append(bar, body);
      f.__frameOf = n;
      n.frame = f; n.titleEl = title; n.winBody = body;
      dragBy(bar, f, n);
      f.addEventListener("mousedown", () => raise(n), true);
    }
    if (n.el.parentElement !== n.winBody) n.winBody.appendChild(n.el);
    if (n.frame.parentElement !== root) root.appendChild(n.frame);
    n.titleEl.textContent = n.props.title || "";
    n.frame.classList.toggle("frameless", !!n.props.frameless);
    applyWinGeom(n);
    applyVisible(n);
  }

  function dragBy(handle, frame, n) {
    handle.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || e.target.closest(".qwinclose")) return;
      e.preventDefault();
      const r = frame.getBoundingClientRect();
      const ox = e.clientX - r.left, oy = e.clientY - r.top;
      const move = (ev) => {
        frame.style.left = Math.max(-r.width + 60, Math.min(window.innerWidth - 60, ev.clientX - ox)) + "px";
        frame.style.top = Math.max(0, Math.min(window.innerHeight - 30, ev.clientY - oy)) + "px";
      };
      const up = () => { window.removeEventListener("mousemove", move, true); window.removeEventListener("mouseup", up, true); queueGeom(n); };
      window.addEventListener("mousemove", move, true);
      window.addEventListener("mouseup", up, true);
    });
  }

  function raise(n) {
    const f = n.frame || n.el;
    f.style.zIndex = ++zTop;
    if (n.backdrop) n.backdrop.style.zIndex = zTop - 1;
  }

  function applyWinGeom(n) {
    const g = n.props.geom;
    const f = n.frame || n.el;
    if (!g) return;
    if (g[0] != null) f.style.left = g[0] + "px";
    if (g[1] != null) f.style.top = g[1] + "px";
    const target = n.frame ? n.el : n.el;
    target.style.width = g[2] != null ? g[2] + "px" : "";
    target.style.height = g[3] != null ? g[3] + "px" : "";
  }

  function centerWindow(n) {
    const f = n.frame;
    if (!f || n.positioned) return;
    const g = n.props.geom;
    if (g && g[0] != null && g[1] != null) { n.positioned = true; return; }
    const owner = n.props.owner != null ? N.get(n.props.owner) : mainWindow;
    const or = owner ? (owner.frame || owner.el).getBoundingClientRect() : { left: 0, top: 0, width: window.innerWidth, height: window.innerHeight };
    const r = f.getBoundingClientRect();
    f.style.left = Math.max(0, Math.round(or.left + (or.width - r.width) / 2)) + "px";
    f.style.top = Math.max(0, Math.round(or.top + (or.height - r.height) / 3)) + "px";
    n.positioned = true;
  }

  function applyVisible(n) {
    const hidden = n.props.vis === false || n.hide.stack;
    const target = n.frame || n.el;
    target.style.display = hidden ? "none" : "";
    if (n === mainWindow && !hidden && window.FSLoaded) window.FSLoaded();     // the window is up: hide the loading screen
    if (n.frame) {
      if (!hidden) {
        raise(n); soon(() => centerWindow(n));
        // the widget Python gave the focus may be in it: it gets it now the window can be seen
        const fn = lastFocusNode;
        if (fn && n.el.contains(fn.el)) { const t = fn.focusEl || fn.el; if (!t.contains(document.activeElement)) focusNow(t); }
      }
      if (n.props.modal && !hidden) {
        if (!n.backdrop) { n.backdrop = document.createElement("div"); n.backdrop.className = "qbackdrop"; }
        if (n.backdrop.parentElement !== root) root.insertBefore(n.backdrop, n.frame);
        n.backdrop.style.zIndex = zTop - 1;
      } else if (n.backdrop) { n.backdrop.remove(); n.backdrop = null; }
    }
  }

  // ================================================================== layouts
  function applyLay(n) {
    const L = n.props.lay;
    if (!L) return;
    const s = n.el.style;
    const m = L.m || [0, 0, 0, 0];
    s.padding = `${m[1]}px ${m[2]}px ${m[3]}px ${m[0]}px`;
    if (n.kind === "grid") {
      s.display = "grid";
      s.gridTemplateColumns = L.cols || "auto";
      s.gridTemplateRows = L.rows || "auto";
      s.columnGap = (L.hsp ?? L.sp) + "px";
      s.rowGap = (L.vsp ?? L.sp) + "px";
      // the layout's own alignment (setAlignment): the grid keeps its natural size, packed that way; without one, its
      // columns share the free width as Qt's do
      const a = L.align || 0;
      s.justifyContent = a & 0x1 ? "start" : a & 0x2 ? "end" : a & 0x4 ? "center" : "";
      s.alignContent = a & 0x40 ? "end" : a & 0x80 ? "center" : "start";
    } else if (n.kind === "stack") {
      s.display = "flex";
      s.flexDirection = "column";
      applyStack(n);
    } else {
      s.display = "flex";
      s.flexDirection = L.dir || "column";
      s.gap = L.sp + "px";
      s.setProperty("--qgap", L.sp + "px");             // spacers cancel it (ui.css)
      n.el.classList.toggle("qrow", (L.dir || "column").startsWith("row"));
      const a = L.align || 0;
      const vertical = (L.dir || "").startsWith("column");
      s.justifyContent = vertical ? (a & 0x40 ? "flex-end" : a & 0x80 ? "center" : "flex-start") : (a & 0x2 ? "flex-end" : a & 0x4 ? "center" : "flex-start");
    }
    n.el.classList.toggle("qfixedsize", !!L.fixed);
    for (const c of n.el.children) if (c.__node) applyItem(c.__node);
  }

  function applyStack(n) {
    const L = n.props.lay;
    if (!L || n.kind !== "stack") return;
    for (const c of n.el.children) {
      const cn = c.__node;
      if (!cn) continue;
      cn.hide.stack = cn.id !== L.cur;
      applyVisible(cn);
      if (!cn.hide.stack) c.style.flex = "1 1 auto";
    }
  }

  function parentLayout(n) {
    const p = n.el.parentElement;
    return p && p.__node && LAYOUTS.has(p.__node.kind) ? p.__node : null;
  }

  const SAMESHARE = new Set(["button", "check", "radio", "combo"]);
  function applyItem(n) {
    const it = n.props.item;
    const s = n.el.style;
    if (n.props.free || n.frame) return;
    const lay = parentLayout(n);
    if (!it || !lay) {
      if (it && it.scrollcontent) return;
      return;
    }
    if (lay.kind === "grid") {
      s.gridRow = `${it.r + 1} / span ${it.rs > 0 ? it.rs : 1}`;
      s.gridColumn = it.cs < 0 ? `${it.c + 1} / -1` : `${it.c + 1} / span ${it.cs}`;
      const a = it.align || 0;
      s.justifySelf = a & 0x1 ? "start" : a & 0x2 ? "end" : a & 0x4 ? "center" : (it.hgrow || n.kind === "box" || n.kind === "grid" ? "stretch" : "start");
      s.alignSelf = a & 0x20 ? "start" : a & 0x40 ? "end" : a & 0x80 ? "center" : (it.vgrow ? "stretch" : "center");
      if (it.label) s.alignSelf = a & 0x20 ? "start" : "center";
      return;
    }
    if (lay.kind === "stack") { s.flex = "1 1 auto"; return; }
    const dir = (lay.props.lay && lay.props.lay.dir) || "column";
    const horiz = dir.startsWith("row");
    if (it.spacer) {
      const sz = horiz ? it.spacer[0] : it.spacer[1];
      s.flex = `${it.grow} ${it.grow ? 1 : 0} ${sz}px`;
      if (horiz) { s.width = sz + "px"; s.minWidth = it.grow ? "0" : sz + "px"; s.height = ""; }
      else { s.height = sz + "px"; s.minHeight = it.grow ? "0" : sz + "px"; s.width = ""; }
      return;
    }
    let basis = "auto";
    const hint = n.props.hint;
    if (hint && (horiz ? hint[0] : hint[1]) > 0) basis = (horiz ? hint[0] : hint[1]) + "px";
    if (it.b0) basis = "0px";          // stretch factors share the whole length, as in Qt
    // Qt shares spare room so the growing items end up the same size (each at least its own size hint); for
    // controls that can't be smaller than their hint (buttons, check boxes, combo boxes) that is basis 0 here
    else if (it.grow > 0 && SAMESHARE.has(n.kind)) basis = "0px";
    // a stretched label in a row takes what's left (clipped, as in Qt) and doesn't make the window wider
    s.contain = it.b0 && horiz && n.kind === "label" ? "inline-size" : "";
    s.flexGrow = it.grow;
    s.flexShrink = it.shrink;
    s.flexBasis = basis;
    const a = it.align || 0;
    let cross = it.cross === "stretch" ? "stretch" : "center";
    if (horiz) { if (a & 0x20) cross = "flex-start"; else if (a & 0x40) cross = "flex-end"; else if (a & 0x80) cross = "center"; }
    else { if (a & 0x1) cross = "flex-start"; else if (a & 0x2) cross = "flex-end"; else if (a & 0x4) cross = "center"; }
    s.alignSelf = cross;
    if (hint && cross !== "stretch") {
      const cs = horiz ? hint[1] : hint[0];
      if (cs > 0) { if (horiz) s.height = cs + "px"; else s.width = cs + "px"; }
    }

  }

  function applyMinMax(n) {
    const mm = n.props.mm || [0, 0, null, null];
    const s = n.el.style;
    s.minWidth = mm[0] > 0 ? mm[0] + "px" : "";
    s.minHeight = mm[1] > 0 ? mm[1] + "px" : "";
    s.maxWidth = mm[2] != null ? mm[2] + "px" : "";
    s.maxHeight = mm[3] != null ? mm[3] + "px" : "";
    const fixedW = mm[2] != null && mm[0] === mm[2];
    const fixedH = mm[3] != null && mm[1] === mm[3];
    s.width = fixedW ? mm[0] + "px" : (n.props.free && n.props.geom && n.props.geom[2] != null ? n.props.geom[2] + "px" : (n.hintW || ""));
    s.height = fixedH ? mm[1] + "px" : (n.props.free && n.props.geom && n.props.geom[3] != null ? n.props.geom[3] + "px" : (n.hintH || ""));
    n.el.classList.toggle("qfixw", fixedW);
    n.el.classList.toggle("qfixh", fixedH);
    if (fixedW || fixedH) { s.flexShrink = "0"; }
    if (n.frame) {
      n.frame.classList.toggle("qnoresize", fixedW && fixedH);
    }
  }

  // ================================================================== properties
  function setProp(n, key, v, arrays) {
    n.props[key] = v;
    const el = n.el;
    const P = PROPS[key];
    if (P) { P(n, v, arrays); return; }
    const K = (KPROPS[n.kind] || {})[key];
    if (K) K(n, v, arrays);
  }

  const PROPS = {
    cls(n, v) {
      const keep = Array.from(n.el.classList).filter((c) => !c.startsWith("c-") && !c.startsWith("x-"));
      n.el.className = [...keep, ...v.map((c) => "c-" + c), "x-" + v[0]].join(" ");
    },
    name(n, v) { if (v) n.el.dataset.name = v; else delete n.el.dataset.name; },
    wants(n, v) {
      n.wants = new Set(v || []);
      if (n.wants.has("enter") && !n.enterHooked) {
        n.enterHooked = true;
        n.el.addEventListener("mouseenter", (e) => sendMouse(n, "enter", e));
        n.el.addEventListener("mouseleave", (e) => sendMouse(n, "leave", e));
      }
      if (n.wants.has("leave") && !n.leaveHooked && !n.enterHooked) {
        n.leaveHooked = true;
        n.el.addEventListener("mouseleave", (e) => sendMouse(n, "leave", e));
      }
    },
    painted(n, v) {
      if (v && !n.paintCanvas && n.kind !== "itemview" && n.kind !== "gl") {
        n.paintCanvas = document.createElement("canvas");
        n.paintCanvas.className = "qpaint";
        n.el.insertBefore(n.paintCanvas, n.el.firstChild);
      }
    },
    paint(n, ops) {
      if (n.kind === "itemview") { n.lastPaint = ops; drawItemView(n); return; }
      if (!n.paintCanvas) PROPS.painted(n, true);
      n.lastPaint = ops;
      const r = n.el.getBoundingClientRect();
      paintCanvas(n.paintCanvas, ops || [], Math.max(1, r.width), Math.max(1, r.height));
    },
    vis(n) { applyVisible(n); if (n.props.vis && n.kind === "gl") n.glDirty = true; },
    en(n, v) {
      n.el.classList.toggle("disabled", !v);
      for (const c of n.el.querySelectorAll(":scope > input, :scope > textarea, :scope > .qin, :scope > select")) c.disabled = !v;
      if (n.el.tagName === "BUTTON") n.el.disabled = !v;
    },
    tip(n, v) { if (v) n.el.dataset.tip = v; else delete n.el.dataset.tip; },
    cursor(n, v) { n.el.style.cursor = v || ""; if (n.body) n.body.style.cursor = v || ""; },
    track(n) {},
    nomouse(n, v) { n.el.style.pointerEvents = v ? "none" : ""; },
    translucent(n, v) { n.el.classList.toggle("qtranslucent", !!v); },
    free(n, v) { n.el.classList.toggle("qfree", !!v); if (v) { applyFreeGeom(n); } },
    geom(n) { if (n.props.win && (n.frame || n.props.win !== "window")) applyWinGeom(n); else applyFreeGeom(n); },
    item(n) { applyItem(n); },
    lay(n) { applyLay(n); },
    mm(n) { applyMinMax(n); },
    hint(n, v) {
      n.hintW = ""; n.hintH = "";
      applyItem(n);
      if (n.props.free || !parentLayout(n)) {
        if (v && v[0] > 0 && !(n.props.free && n.props.geom && n.props.geom[2] != null)) n.hintW = v[0] + "px";
        if (v && v[1] > 0 && !(n.props.free && n.props.geom && n.props.geom[3] != null)) n.hintH = v[1] + "px";
        applyMinMax(n);
      }
    },
    minhint(n, v) {
      if (!v) return;
      const s = n.el.style;
      const mm = n.props.mm || [0, 0];
      if (v[0] > 0 && !(mm[0] > 0)) s.minWidth = v[0] + "px";
      if (v[1] > 0 && !(mm[1] > 0)) s.minHeight = v[1] + "px";
    },
    pad(n, v) { n.box.style.padding = v ? `${v[1]}px ${v[2]}px ${v[3]}px ${v[0]}px` : ""; },
    own(n, v) { if (v) n.el.setAttribute("data-own", v); else n.el.removeAttribute("data-own"); },
    sheet(n, v) {
      if (!v) { if (n.sheetEl) { n.sheetEl.remove(); n.sheetEl = null; } return; }
      if (!n.sheetEl) { n.sheetEl = document.createElement("style"); document.head.appendChild(n.sheetEl); }
      n.sheetEl.textContent = v;
    },
    font(n, v) {
      // setFont: below the stylesheets (as in Qt, a stylesheet's font wins), above the defaults
      if (v) FONT_RULES.set(n.id, `[data-w="${n.id}"] { ${Object.entries(v).map(([k, val]) => `${k}: ${val}`).join("; ")} }`);
      else FONT_RULES.delete(n.id);
      fontsDirty = true;
    },
    pal(n, v) {
      const s = n.el.style;
      s.removeProperty("--q-pal-win"); s.removeProperty("--q-pal-text");
      if (!v) { s.backgroundColor = ""; s.color = ""; return; }
      if (v.text) s.color = v.text;
      if (v.btext && n.kind === "button") s.color = v.btext;
      if (v.itext && (n.kind === "line" || n.kind === "textedit")) s.color = v.itext;
      if (v.fill && v.win) s.backgroundColor = v.win;
      if (v.base && (n.kind === "line" || n.kind === "textedit" || n.kind === "itemview")) s.backgroundColor = v.base;
    },
    effect(n, v) {
      const s = n.el.style;
      s.boxShadow = v && v.shadow ? v.shadow : "";
      s.filter = v && v.blur ? `blur(${v.blur / 2}px)` : "";
      if (v && v.opacity != null) s.opacity = v.opacity; else if (!n.props.opacity) s.opacity = "";
    },
    opacity(n, v) { (n.frame || n.el).style.opacity = v; },
    attrs(n, v) {
      for (const a of Array.from(n.el.attributes)) if (a.name.startsWith("data-p-")) n.el.removeAttribute(a.name);
      for (const [k, val] of Object.entries(v || {})) n.el.setAttribute("data-p-" + k.toLowerCase().replace(/[^\w-]/g, "_"), val);
    },
    focusable(n, v) { if (v && !n.focusEl) n.el.tabIndex = -1; },
    win(n, v) {
      if (v) { if (n.el.isConnected || n.frame) placeWindow(n); return; }
      // no longer a window (put into a layout or a parent): its frame goes, the element stays where it is placed
      if (n.frame) {
        const f = n.frame; n.frame = null;
        if (n.el.parentElement === n.winBody) f.after(n.el);
        f.remove();
        if (n.backdrop) { n.backdrop.remove(); n.backdrop = null; }
      }
      n.el.classList.remove("qpopupwin", "qmainwin");
      applyVisible(n);
    },
    title(n, v) { if (n.titleEl) n.titleEl.textContent = v || ""; if (n === mainWindow && v) document.title = v.replace(/\[\*\]/g, ""); },
    modal(n) { applyVisible(n); },
    frameless(n, v) { if (n.frame) n.frame.classList.toggle("frameless", !!v); },
    wstate(n, v) { if (n.frame) n.frame.classList.toggle("qmaximized", v === 2); },
    owner() {},
    grip() {},
    msgbox(n, v) { if (n.frame) n.frame.classList.toggle("qmsgbox", !!v); },
    inview() {},
    nobg(n, v) { n.el.classList.toggle("qnobg", !!v); },
    autofill(n, v) { n.el.classList.toggle("qautofill", !!v); },
    rubber(n) { n.el.classList.add("qrubber"); },
    frame(n, v) { n.el.classList.toggle("qhline", v === 4); n.el.classList.toggle("qvline", v === 5); n.el.classList.toggle("qboxframe", v === 1 || v === 2 || v === 3 || v === 6); },
  };

  function applyFreeGeom(n) {
    if (!n.props.free) return;
    const g = n.props.geom;
    const s = n.el.style;
    if (g) {
      s.left = g[0] != null ? g[0] + "px" : "";
      s.top = g[1] != null ? g[1] + "px" : "";
    }
    applyMinMax(n);
  }

  // ================================================================== kinds: building and their properties
  const BUILD = {};
  const KPROPS = {};

  // ---- labels
  BUILD.label = (n) => {
    n.el.classList.add("qlabelbox");
    n.content = document.createElement("span");
    n.content.className = "qlabeltext";
    n.el.appendChild(n.content);
    n.content.addEventListener("click", (e) => {
      const a = e.target.closest("a");
      if (!a) return;
      e.preventDefault();
      const href = a.getAttribute("href") || "";
      if (n.props.links && /^https?:/.test(href)) window.open(href, "_blank", "noopener");
      else send({ t: "link", id: n.id, href });
    });
  };
  KPROPS.label = {
    text(n, v) {
      if (n.pixEl) { n.pixEl.remove(); n.pixEl = null; }
      if (!v) { n.content.textContent = ""; return; }
      if (v[1]) n.content.innerHTML = sanitize(v[0]);
      else n.content.textContent = v[0];
      n.el.classList.toggle("qrich", !!v[1]);
      markText(n.content);
    },
    pix(n, v) {
      if (n.pixEl) { n.pixEl.remove(); n.pixEl = null; }
      if (!v) return;
      const [id, w, h, scaled] = v;
      const r = n.el.getBoundingClientRect();
      n.pixEl = pictureCanvas(id, scaled && r.width ? r.width : w, scaled && r.height ? r.height : h);
      n.pixEl.className = "qpix";
      n.el.insertBefore(n.pixEl, n.content);
    },
    align(n, v) { alignBox(n.el, v); n.content.style.textAlign = v & 2 ? "right" : v & 4 ? "center" : ""; },
    wrap(n, v) { n.el.classList.toggle("qwrap", !!v); markText(n.content); },
    select(n, v) { n.content.style.userSelect = v ? "text" : ""; },
    indent(n, v) { n.content.style.paddingLeft = v > 0 ? v + "px" : ""; },
    margin(n, v) { n.el.style.padding = v ? v + "px" : ""; },
  };

  function alignBox(el, a) {
    el.style.justifyContent = a & 2 ? "flex-end" : a & 4 ? "center" : "flex-start";
    el.style.alignItems = a & 0x20 ? "flex-start" : a & 0x40 ? "flex-end" : "center";
  }

  // ---- buttons
  BUILD.button = (n) => {
    const el = n.el;
    el.type = "button";
    el.classList.add("qbtn");
    n.iconSlot = document.createElement("span"); n.iconSlot.className = "qicon";
    n.textEl = document.createElement("span"); n.textEl.className = "qtext";
    n.ind = document.createElement("span"); n.ind.className = "qmenuind";
    n.menuBtn = document.createElement("span"); n.menuBtn.className = "qmenubtn";
    n.menuBtn.innerHTML = '<span class="qmenuarrow"></span>';
    el.append(n.iconSlot, n.textEl, n.ind, n.menuBtn);
    el.addEventListener("click", (e) => {
      if (n.props.en === false) return;
      if (e.target.closest(".qmenubtn") && n.props.popup === 1) { send({ t: "click", id: n.id, part: "menu" }); return; }
      if (n.repeated) { n.repeated = false; return; }
      send({ t: "click", id: n.id });
    });
    el.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      el.classList.add("qpressed");
      if (n.props.repeat) {
        n.repeatTimer = setTimeout(function again() { n.repeated = true; send({ t: "click", id: n.id }); n.repeatTimer = setTimeout(again, 80); }, 350);
      }
      const up = () => { el.classList.remove("qpressed"); clearTimeout(n.repeatTimer); window.removeEventListener("mouseup", up, true); };
      window.addEventListener("mouseup", up, true);
    });
  };
  KPROPS.button = {
    btext(n, v) { n.textEl.textContent = v || ""; markText(n.textEl); buttonLayout(n); },
    icon(n) { buttonIcon(n); },
    isz(n) { buttonIcon(n); },
    checkable() {},
    checked(n, v) { n.el.classList.toggle("checked", !!v); if (n.props.icon && n.props.icon.on) buttonIcon(n); },
    bkind(n, v) { n.el.classList.add(v === "tool" ? "qtoolbtn" : "qpushbtn"); buttonLayout(n); },
    tbstyle(n) { buttonLayout(n); },
    popup(n, v) { n.el.classList.toggle("qsplitmenu", v === 1); n.el.dataset.pPopupmode = v; },
    hasmenu(n, v) { n.el.classList.toggle("hasmenu", !!v); },
    arrow(n, v) { n.el.classList.toggle("qarrowbtn", !!v); n.iconSlot.dataset.arrow = v || ""; buttonIcon(n); },
    autoraise(n, v) { n.el.classList.toggle("autoraise", !!v); },
    default(n, v) { n.el.classList.toggle("default", !!v); },
    flat(n, v) { n.el.classList.toggle("flat", !!v); },
    down(n, v) { n.el.classList.toggle("qpressed", !!v); n.el.classList.toggle("open", !!v); },
    repeat() {},
  };

  function buttonLayout(n) {
    const st = n.props.tbstyle ?? (n.props.bkind === "tool" ? 0 : 2);
    const hasIcon = !!(n.props.icon && n.props.icon.n) || !!n.props.arrow;
    const hasText = !!n.props.btext;
    n.el.classList.toggle("qunder", st === 3);
    const showText = n.props.bkind !== "tool" ? true : (st !== 0 || !hasIcon);
    const showIcon = n.props.bkind !== "tool" ? hasIcon : (st !== 1 || !hasText) && hasIcon;
    n.textEl.style.display = showText && hasText ? "" : "none";
    n.iconSlot.style.display = showIcon ? "" : "none";
  }

  function buttonIcon(n) {
    const ic = n.props.icon;
    const sz = n.props.isz || [16, 16];
    n.iconSlot.textContent = "";
    if (n.props.arrow) {
      const a = document.createElement("span");
      a.className = "qarrow qarrow" + n.props.arrow;
      n.iconSlot.appendChild(a);
    } else if (ic && ic.n) {
      const id = n.el.classList.contains("checked") && ic.on ? ic.on : ic.n;
      n.iconSlot.appendChild(pictureCanvas(id, sz[0], sz[1]));
      n.iconSlot.classList.toggle("hasdisabled", !!ic.d);
    }
    n.iconSlot.style.width = sz[0] + "px";
    n.iconSlot.style.height = sz[1] + "px";
    buttonLayout(n);
  }

  // ---- check boxes and radio buttons
  function buildCheck(n) {
    n.el.classList.add("qcheckbox");
    n.indEl = document.createElement("span"); n.indEl.className = "qind";
    n.iconSlot = document.createElement("span"); n.iconSlot.className = "qicon";
    n.iconSlot.style.display = "none";
    n.textEl = document.createElement("span"); n.textEl.className = "qtext";
    n.el.append(n.indEl, n.iconSlot, n.textEl);
    n.el.tabIndex = 0;
    n.el.addEventListener("click", (e) => { e.preventDefault(); if (n.props.en !== false) send({ t: "toggle", id: n.id }); });
    n.el.addEventListener("keydown", (e) => { if (e.key === " ") { e.preventDefault(); e.stopPropagation(); if (n.props.en !== false) send({ t: "toggle", id: n.id }); } });
  }
  BUILD.check = (n) => { buildCheck(n); };
  BUILD.radio = (n) => { buildCheck(n); n.el.classList.add("qradio"); };
  const checkProps = {
    btext(n, v) { n.textEl.textContent = v || ""; n.textEl.style.display = v ? "" : "none"; markText(n.textEl); },
    checked(n, v) { n.el.classList.toggle("checked", v === true || v === 2); n.el.classList.toggle("partial", v === 1); },
    icon(n, v) {
      n.iconSlot.textContent = "";
      if (v && v.n) { const sz = n.props.isz || [16, 16]; n.iconSlot.appendChild(pictureCanvas(v.n, sz[0], sz[1])); n.iconSlot.style.display = ""; }
      else n.iconSlot.style.display = "none";
    },
  };
  KPROPS.check = checkProps;
  KPROPS.radio = checkProps;

  // ---- text boxes
  BUILD.line = (n) => {
    n.el.classList.add("qlineedit");
    const inp = document.createElement("input");
    inp.className = "qin";
    inp.spellcheck = false;
    inp.autocomplete = "off";
    n.input = inp; n.focusEl = inp;
    n.lead = document.createElement("span"); n.lead.className = "qeacts lead";
    n.trail = document.createElement("span"); n.trail.className = "qeacts trail";
    n.el.append(n.lead, inp, n.trail);
    hookTextInput(n, inp);
  };

  function hookTextInput(n, inp) {
    inp.addEventListener("input", () => { n.userEdited = true; send({ t: "text", id: n.id, v: inp.value }); });
    inp.addEventListener("keydown", (e) => {
      if (n.cpopEl && completerKey(n, e)) return;
      if (e.key === "Enter" && !e.isComposing) { send({ t: "return", id: n.id, v: inp.value }); }
      if (n.kind === "spin" && (e.key === "ArrowUp" || e.key === "ArrowDown") && !n.props.ro) {
        e.preventDefault(); send({ t: "spin", id: n.id, d: e.key === "ArrowUp" ? 1 : -1 });
      }
    });
    inp.addEventListener("blur", () => { closeCompleter(n, true); send({ t: "blur", id: n.id, changed: !!n.userEdited }); n.userEdited = false; });
  }

  // ---- completion lists under text boxes (QCompleter)
  function showCompleter(n, items) {
    closeCompleter(n, false);
    if (!items || !items.length) return;
    const pop = document.createElement("div");
    pop.className = "qcompleter c-QAbstractItemView c-QListView";
    items.forEach((it, i) => {
      const row = document.createElement("div");
      row.className = "qitem" + (i === 0 ? " selected" : "");
      row.textContent = it.t;
      row.__v = it.v;
      row.addEventListener("mousemove", () => { for (const o of pop.children) o.classList.toggle("selected", o === row); });
      row.addEventListener("mousedown", (e) => { e.preventDefault(); pickCompletion(n, row.__v); });
      pop.appendChild(row);
    });
    n.el.appendChild(pop);
    const r = n.el.getBoundingClientRect();
    pop.style.left = r.left + "px";
    pop.style.minWidth = Math.max(220, r.width) + "px";
    const h = Math.min(pop.scrollHeight, 7 * 24 + 4);
    pop.style.top = (r.bottom + h > window.innerHeight ? r.top - h - 1 : r.bottom + 1) + "px";
    pop.style.maxHeight = h + "px";
    n.cpopEl = pop;
  }
  function closeCompleter(n, tell) {
    if (!n.cpopEl) return;
    n.cpopEl.remove();
    n.cpopEl = null;
    if (tell) send({ t: "cclose", id: n.id });
  }
  function pickCompletion(n, v) { closeCompleter(n, false); send({ t: "complete", id: n.id, v }); }
  function completerKey(n, e) {
    const rows = Array.from(n.cpopEl.children);
    let i = rows.findIndex((r) => r.classList.contains("selected"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      i = Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)));
      rows.forEach((r, k) => r.classList.toggle("selected", k === i));
      if (rows[i]) rows[i].scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" || e.key === "Tab") {
      if (i >= 0) pickCompletion(n, rows[i].__v); else closeCompleter(n, true);
    } else if (e.key === "Escape") {
      closeCompleter(n, true);
    } else return false;
    e.preventDefault();
    e.stopPropagation();
    return true;
  }

  KPROPS.line = {
    cpop(n, v) { if (v) showCompleter(n, v); else closeCompleter(n, false); },
    value(n, v) { if (n.input.value !== v[0]) n.input.value = v[0]; },
    ph(n, v) { n.input.placeholder = v || ""; },
    ro(n, v) { n.input.readOnly = !!v; n.el.classList.toggle("readonly", !!v); },
    echo(n, v) { n.input.type = v === 2 || v === 3 ? "password" : "text"; },
    maxlen(n, v) { if (v && v < 32767) n.input.maxLength = v; else n.input.removeAttribute("maxlength"); },
    align(n, v) { n.input.style.textAlign = v & 2 ? "right" : v & 4 ? "center" : "left"; },
    clearbtn(n, v) {
      if (v && !n.clearEl) {
        n.clearEl = document.createElement("span");
        n.clearEl.className = "qclearbtn";
        n.clearEl.textContent = "✕";
        n.clearEl.onmousedown = (e) => { e.preventDefault(); n.input.value = ""; send({ t: "text", id: n.id, v: "" }); };
        n.trail.appendChild(n.clearEl);
      }
      if (n.clearEl) n.clearEl.style.display = v ? "" : "none";
    },
    noframe(n, v) { n.el.classList.toggle("noframe", !!v); },
    eacts(n, v) {
      n.lead.textContent = ""; n.trail.textContent = "";
      if (n.clearEl) n.trail.appendChild(n.clearEl);
      for (const a of v || []) {
        if (!a.vis || !a.icon) continue;
        const b = pictureCanvas(a.icon.n, 16, 16);
        b.className = "qeact";
        b.title = a.tip || "";
        b.onmousedown = (e) => { e.preventDefault(); send({ t: "eact", id: n.id, i: a.i }); };
        (a.pos === 0 ? n.lead : n.trail).appendChild(b);
      }
    },
    complete(n, v) {
      if (!v || !v.items || !v.items.length) { n.input.removeAttribute("list"); return; }
      if (!n.dl) { n.dl = document.createElement("datalist"); n.dl.id = "dl" + n.id; n.el.appendChild(n.dl); }
      n.dl.textContent = "";
      for (const it of v.items) { const o = document.createElement("option"); o.value = it; n.dl.appendChild(o); }
      n.input.setAttribute("list", n.dl.id);
    },
  };

  BUILD.textedit = (n) => {
    n.el.classList.add("qtextedit");
    const ta = document.createElement("textarea");
    ta.className = "qin";
    ta.spellcheck = false;
    n.input = ta; n.focusEl = ta;
    n.html = document.createElement("div");
    n.html.className = "qhtml";
    n.html.style.display = "none";
    n.el.append(ta, n.html);
    ta.addEventListener("input", () => send({ t: "text", id: n.id, v: ta.value }));
    ta.addEventListener("blur", () => send({ t: "blur", id: n.id }));
    n.html.addEventListener("click", (e) => {
      const a = e.target.closest("a");
      if (!a) return;
      e.preventDefault();
      const href = a.getAttribute("href") || "";
      if (n.props.links && /^https?:/.test(href)) window.open(href, "_blank", "noopener");
      else send({ t: "link", id: n.id, href });
    });
  };
  KPROPS.textedit = {
    tvalue(n, v) {
      const [text, html] = v;
      const showHtml = html || n.props.browser;
      n.input.style.display = showHtml ? "none" : "";
      n.html.style.display = showHtml ? "" : "none";
      if (showHtml) n.html.innerHTML = html ? sanitize(text) : escapeHtml(text).replace(/\n/g, "<br>");
      else if (n.input.value !== text) n.input.value = text;
    },
    ro(n, v) { n.input.readOnly = !!v; },
    ph(n, v) { n.input.placeholder = v || ""; },
    twrap(n, v) { n.input.style.whiteSpace = v === 0 ? "pre" : ""; n.input.wrap = v === 0 ? "off" : "soft"; },
    browser(n) { KPROPS.textedit.tvalue(n, n.props.tvalue || ["", false]); },
  };

  // ---- combo boxes
  BUILD.combo = (n) => {
    n.el.classList.add("qcombo");
    n.cur = document.createElement("span"); n.cur.className = "qcur";
    n.drop = document.createElement("span"); n.drop.className = "qdrop";
    n.drop.innerHTML = '<span class="qdroparrow"></span>';
    n.el.append(n.cur, n.drop);
    n.el.tabIndex = 0;
    n.focusEl = n.el;
    n.el.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || n.props.en === false) return;
      if (n.props.editable && e.target === n.input) return;
      e.preventDefault();
      n.el.focus();
      if (n.popup) closeComboPopup(); else openComboPopup(n);
    });
    n.el.addEventListener("keydown", (e) => {
      if (n.props.editable && e.target === n.input && e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      const items = n.props.items || [];
      const cur = (n.props.cur || [-1])[0];
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        if (n.popup) { moveComboHi(n, e.key === "ArrowDown" ? 1 : -1); return; }
        let i = cur;
        do { i += e.key === "ArrowDown" ? 1 : -1; } while (i >= 0 && i < items.length && (items[i].sep || items[i].en === false || items[i].hidden));
        if (i >= 0 && i < items.length) send({ t: "combo", id: n.id, i });
      } else if ((e.key === "Enter" || e.key === " ") && n.popup) {
        e.preventDefault(); e.stopPropagation();
        const hi = n.popup.querySelector(".qitem.selected");
        if (hi) { send({ t: "combo", id: n.id, i: +hi.dataset.i }); closeComboPopup(); }
      } else if (e.key === "Escape" && n.popup) { e.preventDefault(); e.stopPropagation(); closeComboPopup(); }
      else if (e.key === " " && !n.props.editable) { e.preventDefault(); openComboPopup(n); }
    });
  };
  let comboOpen = null;
  function openComboPopup(n) {
    closeComboPopup();
    const items = n.props.items || [];
    const pop = document.createElement("div");
    pop.className = "qcombopopup c-QAbstractItemView c-QListView";
    const r = n.el.getBoundingClientRect();
    pop.style.minWidth = Math.max(r.width, n.props.popupMinW || 0) + "px";
    const cur = (n.props.cur || [-1])[0];
    items.forEach((it, i) => {
      if (it.hidden) return;
      const row = document.createElement("div");
      if (it.sep) { row.className = "qsep"; pop.appendChild(row); return; }
      row.className = "qitem" + (i === cur ? " selected" : "") + (it.en === false ? " disabled" : "");
      row.dataset.i = i;
      if (it.icon && it.icon.n) { const sz = n.props.isz || [16, 16]; const c = pictureCanvas(it.icon.n, sz[0], sz[1]); c.className = "qicon"; row.appendChild(c); }
      const t = document.createElement("span"); t.textContent = it.t; row.appendChild(t);
      if (it.font) for (const [k, v] of Object.entries(it.font)) row.style.setProperty(k, v);
      if (it.fg) row.style.color = it.fg;
      if (it.tip) row.title = it.tip;
      row.addEventListener("mousemove", () => { for (const o of pop.querySelectorAll(".qitem.selected")) o.classList.remove("selected"); if (it.en !== false) row.classList.add("selected"); });
      row.addEventListener("mouseup", (e) => { if (it.en === false) return; e.stopPropagation(); send({ t: "combo", id: n.id, i }); closeComboPopup(); });
      pop.appendChild(row);
    });
    n.el.appendChild(pop);
    const ph = Math.min(pop.scrollHeight, window.innerHeight * 0.6);
    let top = r.bottom + 1;
    if (top + ph > window.innerHeight - 4) top = Math.max(4, r.top - ph - 1);
    pop.style.left = Math.min(r.left, window.innerWidth - pop.offsetWidth - 4) + "px";
    pop.style.top = top + "px";
    pop.style.maxHeight = ph + "px";
    n.popup = pop;
    n.el.classList.add("open");
    comboOpen = n;
    const sel = pop.querySelector(".qitem.selected");
    if (sel) sel.scrollIntoView({ block: "nearest" });
  }
  function moveComboHi(n, d) {
    const rows = Array.from(n.popup.querySelectorAll(".qitem:not(.disabled)"));
    let i = rows.findIndex((r) => r.classList.contains("selected"));
    i = Math.max(0, Math.min(rows.length - 1, i + d));
    rows.forEach((r, k) => r.classList.toggle("selected", k === i));
    if (rows[i]) rows[i].scrollIntoView({ block: "nearest" });
  }
  function closeComboPopup() {
    if (!comboOpen) return;
    if (comboOpen.popup) comboOpen.popup.remove();
    comboOpen.popup = null;
    comboOpen.el.classList.remove("open");
    comboOpen = null;
  }
  KPROPS.combo = {
    items(n) { comboShow(n); },
    cur(n) { comboShow(n); },
    isz(n) { comboShow(n); },
    editable(n, v) {
      n.el.classList.toggle("editable", !!v);
      if (v && !n.input) {
        n.input = document.createElement("input");
        n.input.className = "qin";
        n.input.spellcheck = false;
        n.el.insertBefore(n.input, n.cur);
        hookTextInput(n, n.input);
        n.focusEl = n.input;
      }
      if (n.input) n.input.style.display = v ? "" : "none";
      n.cur.style.display = v ? "none" : "";
      comboShow(n);
    },
    ph(n, v) { if (n.input) n.input.placeholder = v || ""; comboShow(n); },
    minchars(n, v) { n.el.style.minWidth = v ? `calc(${v}ch + 30px)` : ""; },
    popupMinW() {},
  };
  function comboShow(n) {
    const items = n.props.items || [];
    const [i, text] = n.props.cur || [-1, ""];
    if (n.props.editable && n.input) { if (n.input.value !== text) n.input.value = text; return; }
    n.cur.textContent = "";
    const shown = document.createElement("span");
    shown.className = "qcurin";
    const it = items[i];
    if (it && it.icon && it.icon.n) { const sz = n.props.isz || [16, 16]; const c = pictureCanvas(it.icon.n, sz[0], sz[1]); c.className = "qicon"; shown.appendChild(c); }
    const t = document.createElement("span");
    t.textContent = text || "";
    if (!text && n.props.ph) { t.textContent = n.props.ph; t.className = "qph"; }
    shown.appendChild(t);
    n.cur.appendChild(shown);
    // as Qt: the box is as wide as its longest item, whichever is shown (invisible copies of them all set the width)
    const sizer = document.createElement("span");
    sizer.className = "qsizer";
    const isz = n.props.isz || [16, 16];
    const icons = items.some((x) => x.icon && x.icon.n);
    for (const x of items) {
      if (x.sep) continue;
      const s1 = document.createElement("span");
      s1.textContent = x.t || "";
      if (icons) s1.style.paddingLeft = (isz[0] + 4) + "px";
      sizer.appendChild(s1);
      markText(s1);
    }
    if (n.props.ph) { const s2 = document.createElement("span"); s2.textContent = n.props.ph; sizer.appendChild(s2); markText(s2); }
    n.cur.appendChild(sizer);
  }

  // ---- spin boxes
  BUILD.spin = (n) => {
    n.el.classList.add("qspin");
    const inp = document.createElement("input");
    inp.className = "qin";
    inp.spellcheck = false;
    inp.autocomplete = "off";
    n.input = inp; n.focusEl = inp;
    const btns = document.createElement("span"); btns.className = "qspinbtns";
    const up = document.createElement("span"); up.className = "qup"; up.innerHTML = '<span class="qarrow qarrow1"></span>';
    const dn = document.createElement("span"); dn.className = "qdown"; dn.innerHTML = '<span class="qarrow qarrow2"></span>';
    btns.append(up, dn);
    n.el.append(inp, btns);
    hookTextInput(n, inp);
    for (const [b, d] of [[up, 1], [dn, -1]]) {
      b.addEventListener("mousedown", (e) => {
        e.preventDefault();
        if (n.props.ro || n.props.en === false) return;
        inp.focus();
        send({ t: "spin", id: n.id, d });
        let t = setTimeout(function again() { send({ t: "spin", id: n.id, d }); t = setTimeout(again, 70); }, 400);
        const stop = () => { clearTimeout(t); window.removeEventListener("mouseup", stop, true); };
        window.addEventListener("mouseup", stop, true);
      });
    }
    n.el.addEventListener("wheel", (e) => {
      if (document.activeElement !== inp || n.props.ro) return;
      e.preventDefault();
      send({ t: "spin", id: n.id, d: e.deltaY < 0 ? 1 : -1 });
    }, { passive: false });
  };
  KPROPS.spin = {
    value(n, v) { if (n.input.value !== v[0]) n.input.value = v[0]; },
    ro(n, v) { n.input.readOnly = !!v; n.el.classList.toggle("readonly", !!v); },
    buttons(n, v) { n.el.classList.toggle("nobuttons", v === 2); },
    align(n, v) { n.input.style.textAlign = v & 2 ? "right" : v & 4 ? "center" : "left"; },
  };

  // ---- sliders and progress bars
  BUILD.slider = (n) => {
    n.el.classList.add("qslider");
    const g = document.createElement("div"); g.className = "qgroove";
    n.sub = document.createElement("div"); n.sub.className = "qsubpage";
    n.handle = document.createElement("div"); n.handle.className = "qhandle";
    g.append(n.sub);
    n.el.append(g, n.handle);
    n.groove = g;
    n.el.tabIndex = 0;
    n.el.addEventListener("pointerdown", (e) => {
      if (n.props.en === false || e.button !== 0) return;
      e.preventDefault();
      n.el.setPointerCapture(e.pointerId);
      const valAt = (ev) => {
        const [min, max, , , , orient] = n.props.range || [0, 99, 0, 1, 10, 1];
        const r = n.el.getBoundingClientRect();
        const f = orient === 2 ? 1 - (ev.clientY - r.top) / r.height : (ev.clientX - r.left) / r.width;
        return Math.round(min + Math.max(0, Math.min(1, f)) * (max - min));
      };
      let phase = "press";
      const step = (ev) => { const v = valAt(ev); setSlider(n, v); send({ t: "slider", id: n.id, v, phase }); phase = "move"; };
      step(e);
      const move = (ev) => step(ev);
      const up = (ev) => { phase = "release"; step(ev); n.el.removeEventListener("pointermove", move); n.el.removeEventListener("pointerup", up); };
      n.el.addEventListener("pointermove", move);
      n.el.addEventListener("pointerup", up);
    });
    n.el.addEventListener("keydown", (e) => {
      const r = n.props.range || [0, 99, 0, 1, 10, 1];
      let v = r[2];
      if (e.key === "ArrowRight" || e.key === "ArrowUp") v += r[3];
      else if (e.key === "ArrowLeft" || e.key === "ArrowDown") v -= r[3];
      else if (e.key === "PageUp") v += r[4];
      else if (e.key === "PageDown") v -= r[4];
      else return;
      e.preventDefault(); e.stopPropagation();
      v = Math.max(r[0], Math.min(r[1], v));
      setSlider(n, v);
      send({ t: "slider", id: n.id, v, phase: "release" });
    });
  };
  function setSlider(n, v) {
    const [min, max, , , , orient] = n.props.range || [0, 99, 0, 1, 10, 1];
    const f = max > min ? (v - min) / (max - min) : 0;
    n.el.classList.toggle("vertical", orient === 2);
    n.el.classList.toggle("horizontal", orient !== 2);
    if (orient === 2) { n.handle.style.bottom = `calc(${f * 100}% - 7px)`; n.handle.style.left = ""; n.sub.style.height = f * 100 + "%"; n.sub.style.width = ""; }
    else { n.handle.style.left = `calc(${f * 100}% - 7px)`; n.handle.style.bottom = ""; n.sub.style.width = f * 100 + "%"; n.sub.style.height = ""; }
  }
  KPROPS.slider = {
    range(n, v) { setSlider(n, v[2]); },
    // Qt keeps room for tick marks (5 px a side) even where a stylesheet draws none
    ticks(n, v) { const t = (v && v[0]) || 0; n.el.classList.toggle("qticks1", t === 1 || t === 2); n.el.classList.toggle("qticks2", t === 3); },
  };

  BUILD.progress = (n) => {
    n.el.classList.add("qprogress");
    n.chunk = document.createElement("div"); n.chunk.className = "qchunk";
    n.ptext = document.createElement("span"); n.ptext.className = "qtext";
    n.el.append(n.chunk, n.ptext);
  };
  KPROPS.progress = {
    prog(n, v) {
      const [min, max, val, text] = v;
      const busy = max <= min;
      n.el.classList.toggle("busy", busy);
      n.chunk.style.width = busy ? "" : (val < min ? 0 : Math.max(0, Math.min(1, (val - min) / (max - min))) * 100) + "%";
      n.ptext.textContent = text || "";
    },
  };
  BUILD.scrollbar = (n) => { n.el.classList.add("qscrollbarw"); };

  // ---- scroll areas
  BUILD.scroll = (n) => {
    n.el.classList.add("qscroll");
    let pending = false;
    n.el.addEventListener("scroll", () => {
      if (pending) return;
      pending = true;
      soon(() => { pending = false; sendScroll(n, n.el); });
    });
  };
  function sendScroll(n, el) {
    send({ t: "scroll", id: n.id, x: Math.round(el.scrollLeft), y: Math.round(el.scrollTop), mx: el.scrollWidth - el.clientWidth,
      my: el.scrollHeight - el.clientHeight, pw: el.clientWidth, ph: el.clientHeight });
  }
  const ovf = (p) => (p === 1 ? "hidden" : p === 2 ? "scroll" : "auto");
  KPROPS.scroll = {
    hpol(n, v) { n.el.style.overflowX = ovf(v); },
    vpol(n, v) { n.el.style.overflowY = ovf(v); },
    resizable(n, v) { n.el.classList.toggle("resizable", !!v); },
    align() {},
  };

  // ---- item views (lists, trees, tables): Python paints them
  BUILD.itemview = (n) => {
    n.el.classList.add("qitemview");
    n.hdr = document.createElement("canvas"); n.hdr.className = "qhdrcanvas";
    n.body = document.createElement("div"); n.body.className = "qbody";
    n.canvas = document.createElement("canvas"); n.canvas.className = "qcanvas";
    n.sizer = document.createElement("div"); n.sizer.className = "qsizer";
    n.overlay = document.createElement("div"); n.overlay.className = "qoverlay";
    n.body.append(n.canvas, n.sizer, n.overlay);
    n.el.append(n.hdr, n.body);
    n.el.tabIndex = -1;
    let pending = false;
    n.body.addEventListener("scroll", () => {
      if (pending) return;
      pending = true;
      soon(() => { pending = false; sendScroll(n, n.body); });
    });
  };
  function sizeItemView(n) {
    const c = n.props.content || [0, 0, 0, 0];
    n.body.style.top = c[2] + "px";
    n.body.style.left = c[3] + "px";
    n.sizer.style.width = c[0] + "px";
    n.sizer.style.height = c[1] + "px";
    drawItemView(n);
    if (n.el.getClientRects().length) checkRange(n);
  }
  function drawItemView(n) {
    const w = n.body.clientWidth, h = n.body.clientHeight;
    n.canvas.style.width = w + "px";
    n.canvas.style.height = h + "px";
    paintCanvas(n.canvas, n.lastPaint || [], Math.max(1, w), Math.max(1, h));
    const r = n.el.getBoundingClientRect();
    paintCanvas(n.hdr, n.lastHeader || [], Math.max(1, r.width), Math.max(1, r.height));
    n.hdr.style.width = r.width + "px";
    n.hdr.style.height = r.height + "px";
  }
  KPROPS.itemview = {
    content(n) { sizeItemView(n); },
    hpaint(n, v) { n.lastHeader = v; drawItemView(n); },
    hpol(n, v) { n.body.style.overflowX = ovf(v); },
    vpol(n, v) { n.body.style.overflowY = ovf(v); },
  };

  // ---- tab bars
  BUILD.tabbar = (n) => {
    n.el.classList.add("qtabbar");
    n.tabsEl = document.createElement("div");
    n.tabsEl.className = "qtabs";
    n.el.appendChild(n.tabsEl);
    n.box = n.tabsEl;
  };
  KPROPS.tabbar = {
    tabs(n) { dirtyTabs.add(n); },
    cur(n) { dirtyTabs.add(n); },
    tabopts(n, v) {
      n.el.classList.toggle("documentmode", !!v.doc);
      n.el.classList.toggle("expanding", !!v.expanding);
      dirtyTabs.add(n);
    },
    drawbase(n, v) { n.el.classList.toggle("nobase", !v); },
  };
  function renderTabs(n) {
    const tabs = n.props.tabs || [];
    const cur = n.props.cur;
    const opts = n.props.tabopts || {};
    const btnEls = new Map();
    for (const c of Array.from(n.tabsEl.querySelectorAll(".qtabbtn > *"))) if (c.__node) btnEls.set(c.__node.id, c);
    for (const c of Array.from(n.tabsEl.children)) if (c.__node) btnEls.set(c.__node.id, c);
    n.tabsEl.textContent = "";
    n.tabEls = [];
    const visible = tabs.map((t, i) => [t, i]).filter(([t]) => t.vis !== false);
    visible.forEach(([t, i], k) => {
      const tab = document.createElement("div");
      tab.className = "qtab" + (i === cur ? " selected" : "") + (t.en === false ? " disabled" : "") +
        (k === 0 ? " first" : "") + (k === visible.length - 1 ? " last" : "");
      tab.dataset.i = i;
      if (t.tip) tab.dataset.tip = t.tip;
      const left = t.btns && t.btns["0"];
      if (left != null && btnEls.get(left)) { const s = document.createElement("span"); s.className = "qtabbtn"; s.appendChild(btnEls.get(left)); tab.appendChild(s); }
      if (t.icon && t.icon.n) { const c = pictureCanvas(t.icon.n, 16, 16); c.className = "qicon"; tab.appendChild(c); }
      const tx = document.createElement("span"); tx.className = "qtabtext"; tx.textContent = t.t;
      if (t.color) tx.style.color = t.color;
      tab.appendChild(tx);
      const right = t.btns && t.btns["1"];
      if (right != null && btnEls.get(right)) { const s = document.createElement("span"); s.className = "qtabbtn"; s.appendChild(btnEls.get(right)); tab.appendChild(s); }
      else if (opts.closable) {
        const x = document.createElement("span"); x.className = "qclose"; x.textContent = "✕";
        x.onmousedown = (e) => { e.stopPropagation(); e.preventDefault(); };
        x.onclick = (e) => { e.stopPropagation(); send({ t: "tab", id: n.id, k: "close", i }); };
        tab.appendChild(x);
      }
      tab.addEventListener("mousedown", (e) => {
        if (e.button === 0 && !e.target.closest(".qtabbtn")) send({ t: "tab", id: n.id, k: "click", i });
        if (e.button === 1) { e.preventDefault(); if (opts.closable) send({ t: "tab", id: n.id, k: "close", i }); }
      });
      tab.addEventListener("dblclick", (e) => { if (!e.target.closest(".qtabbtn")) send({ t: "tab", id: n.id, k: "dbl", i }); });
      n.tabsEl.appendChild(tab);
      n.tabEls[i] = tab;
    });
    for (const [id, el] of btnEls) if (!el.isConnected) { el.style.display = "none"; n.tabsEl.appendChild(el); }
  }

  // ---- splitters
  BUILD.split = (n) => { n.el.classList.add("qsplit"); };
  KPROPS.split = {
    split(n) { dirtySplits.add(n); },
    sizes(n) { n.sizesSerial = (n.props.sizes || [])[1]; dirtySplits.add(n); },
  };
  function layoutSplit(n) {
    const S = n.props.split || { orient: 1, hw: 5, stretch: [], kids: [] };
    const horiz = S.orient === 1;
    n.el.classList.toggle("horizontal", horiz);
    n.el.classList.toggle("vertical", !horiz);
    n.el.style.flexDirection = horiz ? "row" : "column";
    for (const h of Array.from(n.el.querySelectorAll(":scope > .qhandle"))) h.remove();
    const kids = (S.kids || []).map((id) => N.get(id)).filter((k) => k && k.el.parentElement === n.el);
    const sizes = n.props.sizes ? n.props.sizes[0] : null;
    const anyStretch = (S.stretch || []).some((s) => s > 0);
    kids.forEach((k, i) => {
      const s = k.el.style;
      const st = (S.stretch || [])[i] || 0;
      if (sizes && sizes[i] != null) {
        const grow = anyStretch ? st : sizes[i];
        s.flex = `${grow} ${anyStretch ? (st ? 1 : 0) : 1} ${sizes[i]}px`;
      } else {
        s.flex = anyStretch ? `${st} ${st ? 1 : 0} auto` : "1 1 0px";
      }
      if (horiz) { s.minWidth = s.minWidth || "0"; } else { s.minHeight = s.minHeight || "0"; }
      if (i < kids.length - 1) {
        const h = document.createElement("div");
        h.className = "qhandle " + (horiz ? "horizontal" : "vertical");
        h.style[horiz ? "width" : "height"] = S.hw + "px";
        k.el.after(h);
        hookSplitHandle(n, h, k, kids[i + 1], horiz, i + 1);
      }
    });
  }
  function hookSplitHandle(n, h, a, b, horiz, idx) {
    h.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      const ra = a.el.getBoundingClientRect(), rb = b.el.getBoundingClientRect();
      const start = horiz ? e.clientX : e.clientY;
      const sa = horiz ? ra.width : ra.height, sb = horiz ? rb.width : rb.height;
      const kids = (n.props.split.kids || []).map((id) => N.get(id)).filter((k) => k && k.el.parentElement === n.el);
      const fixed = kids.map((k) => { const r = k.el.getBoundingClientRect(); return horiz ? r.width : r.height; });
      kids.forEach((k, i) => { k.el.style.flex = `${fixed[i]} 1 ${fixed[i]}px`; });
      const move = (ev) => {
        const d = (horiz ? ev.clientX : ev.clientY) - start;
        const na = Math.max(0, sa + d), nb = Math.max(0, sb - d);
        a.el.style.flex = `${na} 1 ${na}px`;
        b.el.style.flex = `${nb} 1 ${nb}px`;
      };
      const up = (ev) => {
        window.removeEventListener("mousemove", move, true);
        window.removeEventListener("mouseup", up, true);
        const sizes = kids.map((k) => { const r = k.el.getBoundingClientRect(); return Math.round(horiz ? r.width : r.height); });
        n.props.sizes = [sizes, n.sizesSerial];
        send({ t: "split", id: n.id, sizes, pos: Math.round((horiz ? ev.clientX : ev.clientY) - (horiz ? n.el.getBoundingClientRect().left : n.el.getBoundingClientRect().top)), i: idx });
      };
      window.addEventListener("mousemove", move, true);
      window.addEventListener("mouseup", up, true);
    });
  }

  // ---- group boxes
  BUILD.group = (n) => {
    n.el.classList.add("qgroupbox");
    n.titleEl = document.createElement("div"); n.titleEl.className = "qtitle";
    n.check = document.createElement("span"); n.check.className = "qind"; n.check.style.display = "none";
    n.ttext = document.createElement("span");
    n.titleEl.append(n.check, n.ttext);
    n.body = document.createElement("div"); n.body.className = "qgroupbody";
    n.el.append(n.titleEl, n.body);
    n.box = n.body;
    n.titleEl.addEventListener("click", () => { if ((n.props.gcheck || [false])[0]) send({ t: "group", id: n.id, v: !(n.props.gcheck[1]) }); });
  };
  KPROPS.group = {
    gtitle(n, v) { n.ttext.textContent = v || ""; n.titleEl.style.display = v || (n.props.gcheck || [])[0] ? "" : "none"; },
    gcheck(n, v) { n.check.style.display = v[0] ? "" : "none"; n.el.classList.toggle("checked", !!v[1]); n.titleEl.style.display = n.props.gtitle || v[0] ? "" : "none"; },
    flat(n, v) { n.el.classList.toggle("flat", !!v); },
  };

  // ---- status bar, menu bar
  BUILD.status = (n) => { n.el.classList.add("qstatus"); };
  BUILD.menubar = (n) => { n.el.classList.add("qmenubar"); };
  KPROPS.menubar = {
    menus(n, v) {
      for (const c of Array.from(n.el.querySelectorAll(":scope > .qmbitem"))) c.remove();
      (v || []).forEach((t, i) => {
        const b = document.createElement("span");
        b.className = "qmbitem qitem";
        b.textContent = t;
        b.onmousedown = (e) => { e.preventDefault(); send({ t: "menubar", id: n.id, i }); };
        n.el.appendChild(b);
      });
    },
  };

  // ---- colour picker (QColorDialog)
  BUILD.colorpick = (n) => {
    n.el.classList.add("qcolorpick");
    const grid = document.createElement("div"); grid.className = "qswatches";
    const base = ["#000000", "#404040", "#808080", "#c0c0c0", "#ffffff", "#ff0000", "#ff8000", "#ffff00", "#80ff00", "#00ff00",
      "#00ff80", "#00ffff", "#0080ff", "#0000ff", "#8000ff", "#ff00ff", "#ff0080", "#800000", "#804000", "#808000", "#408000",
      "#008000", "#008040", "#008080", "#004080", "#000080", "#400080", "#800080", "#800040", "#1f6fd1", "#e8891c", "#2e9e44"];
    for (const c of base) {
      const s = document.createElement("span"); s.className = "qswatch"; s.style.background = c; s.title = c;
      s.onclick = () => setColor(n, c, true);
      grid.appendChild(s);
    }
    const row = document.createElement("div"); row.className = "qcolorrow";
    n.picker = document.createElement("input"); n.picker.type = "color";
    n.hex = document.createElement("input"); n.hex.className = "qin qhex"; n.hex.spellcheck = false;
    n.preview = document.createElement("span"); n.preview.className = "qcolorpreview";
    row.append(n.preview, n.picker, n.hex);
    n.el.append(grid, row);
    n.picker.oninput = () => setColor(n, n.picker.value, true);
    n.hex.onchange = () => { if (/^#?[0-9a-f]{6}$/i.test(n.hex.value.trim())) setColor(n, "#" + n.hex.value.trim().replace("#", ""), true); };
  };
  function setColor(n, c, user) {
    n.picker.value = c; n.hex.value = c; n.preview.style.background = c;
    if (user) send({ t: "color", id: n.id, v: c });
  }
  KPROPS.colorpick = { color(n, v) { setColor(n, v, false); } };

  // ---- the 3D view
  BUILD.gl = (n) => {
    n.el.classList.add("qgl");
    n.glCanvas = document.createElement("canvas"); n.glCanvas.className = "qglcanvas";
    n.ovCanvas = document.createElement("canvas"); n.ovCanvas.className = "qglover";
    n.el.append(n.glCanvas, n.ovCanvas);
    n.el.tabIndex = -1;
  };
  function drawCamNow(n) {
    n.camDrawn = true;
    soon(() => { n.camDrawn = false; if (n.camFrame) drawCamNow(n); });
    drawCamFrame(n);
  }
  function drawCamFrame(n) {
    if (!n.camFrame || !n.player || !n.lastFrame) return;       // a whole frame has come since
    const { f, arrays } = n.camFrame;
    n.camFrame = null;
    if (!n.scene) {
      const ops = n.player.prepare(n.lastFrame.ops, n.lastFrame.arrays);
      const at = [0, 1, 2, 3].map((m) => ops.findIndex((o) => o[0] === "mark" && o[1] === m));
      n.scene = { before: ops.slice(0, at[0]), scene: ops.slice(at[1] + 1, at[2]), after: ops.slice(at[3] + 1) };
    }
    const S = n.scene, live = f.live.map((op) => op.map((v) => (v && v["@"] !== undefined ? arrays[v["@"]] : v)));
    n.lastFrame = { ops: [].concat(S.before, [["mark", 0]], f.cam, [["mark", 1]], S.scene, [["mark", 2]], live, [["mark", 3]], S.after), arrays: [] };
    n.player.again = true;
    try { n.player.play(n.lastFrame.ops, []); } finally { n.player.again = n.player.keeping = false; }
    const r = n.el.getBoundingClientRect();
    paintCanvas(n.ovCanvas, f.overlay || [], Math.max(1, r.width), Math.max(1, r.height));
  }
  KPROPS.gl = {
    glframe(n, f, arrays) {
      if (!n.player) {
        try { n.player = new GLPlayer(n.glCanvas); } catch (e) { console.error(e); return; }
      }
      const r = n.el.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      const W = Math.max(1, Math.round(r.width * dpr)), H = Math.max(1, Math.round(r.height * dpr));
      if (n.glCanvas.width !== W) n.glCanvas.width = W;
      if (n.glCanvas.height !== H) n.glCanvas.height = H;
      const arr = (ref) => arrays[ref["@"]];
      n.player.deleteBuffers(f.dels || []);
      n.player.uploadBuffers(f.bufs || [], arrays);
      n.player.dropKept();
      n.player.play(f.ops || [], arrays);
      n.lastFrame = { ops: f.ops || [], arrays };
      n.scene = n.camFrame = null;
      paintCanvas(n.ovCanvas, f.overlay || [], Math.max(1, r.width), Math.max(1, r.height));
    },
    // only the camera has moved (py/qtweb/fastview.py): the last whole frame's scene again, seen from there.
    // Drawn at once, but only once for each time the screen refreshes: then the newest camera waits for the next one,
    // so a slow graphics card never falls behind
    glcam(n, f, arrays) {
      if (!n.player || !n.lastFrame) return;
      n.camFrame = { f, arrays };
      if (!n.camDrawn) drawCamNow(n);
    },
    // a picture of the view (thumbnails, Save image): drawn at the size asked, read back, and the view put back
    // as it was before the screen refreshes, so nothing flickers
    glgrab(n, g, arrays) {
      if (!n.player) { try { n.player = new GLPlayer(n.glCanvas); } catch (e) { console.error(e); return; } }
      const c = n.glCanvas, gl = n.player.gl;
      const keepW = c.width, keepH = c.height;
      const W = Math.max(1, g.w | 0), H = Math.max(1, g.h | 0);
      let url = null;
      try {
        if (c.width !== W) c.width = W;
        if (c.height !== H) c.height = H;
        const f = g.frame || {};
        n.player.deleteBuffers(f.dels || []);
        n.player.uploadBuffers(f.bufs || [], arrays);
        n.player.play(f.ops || [], arrays);
        const px = new Uint8Array(W * H * 4);
        gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, px);
        const cv = document.createElement("canvas");
        cv.width = W; cv.height = H;
        const ctx = cv.getContext("2d");
        const img = ctx.createImageData(W, H);
        const row = W * 4;
        for (let y = 0; y < H; y++) img.data.set(px.subarray((H - 1 - y) * row, (H - y) * row), y * row);   // GL is bottom-up
        ctx.putImageData(img, 0, 0);
        url = cv.toDataURL("image/png");
      } catch (e) { console.error("picture of the view failed", e); }
      if (c.width !== keepW) c.width = keepW;
      if (c.height !== keepH) c.height = keepH;
      if (n.lastFrame) { try { n.player.play(n.lastFrame.ops, n.lastFrame.arrays); } catch (e) { /* next frame fixes it */ } }
      n.grabs = n.grabs || {};
      n.grabs[g.serial] = url;
    },
  };

  // ================================================================== menus
  function showMenu(spec) {
    closeMenu(true);
    const n = N.get(spec.id);
    if (!n) return;
    const host = n.el;
    host.textContent = "";
    host.classList.add("qmenuhost");
    if (host.parentElement !== popups) popups.appendChild(host);
    host.style.display = "";
    const catcher = document.createElement("div");
    catcher.className = "qmenucatcher";
    catcher.addEventListener("mousedown", (e) => { e.preventDefault(); e.stopPropagation(); closeMenu(); });
    catcher.addEventListener("contextmenu", (e) => { e.preventDefault(); closeMenu(); });
    popups.insertBefore(catcher, host);
    const state = { n, host, catcher, levels: [] };
    openMenu = state;
    const first = buildMenuLevel(state, spec.items, 0);
    host.appendChild(first);
    fitTexts(); menuTabColumn(first);
    placeMenu(first, spec.x, spec.y, null);
    first.focus();
  }

  /* QMenu keeps one column for the shortcuts, as wide as the widest, on every row (a row with a shortcut also
     keeps 9 px before it) */
  function menuTabColumn(m) {
    const scs = [...m.querySelectorAll(".qitem > .qshortcut")];
    if (!scs.length) return;
    const cs = getComputedStyle(scs[0]);
    const font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const w = Math.max(0, ...scs.map((e) => (e.textContent ? qtWidth(e.textContent, font) : 0)));
    for (const e of scs) { e.style.width = w + "px"; e.style.flex = "none"; }
  }

  function buildMenuLevel(state, items, depth) {
    const m = document.createElement("div");
    m.className = "qmenu " + Array.from(state.n.el.classList).filter((c) => c.startsWith("c-") || c.startsWith("x-")).join(" ");
    m.tabIndex = -1;
    m.__items = [];
    state.levels[depth] = m;
    for (const it of items) {
      if (it.sep) { const s = document.createElement("div"); s.className = "qsep"; m.appendChild(s); continue; }
      if (it.sec) { const s = document.createElement("div"); s.className = "qsection"; s.textContent = it.sec; m.appendChild(s); continue; }
      const row = document.createElement("div");
      row.className = "qitem" + (it.en ? "" : " disabled") + (it.check != null ? " checkable" : "") + (it.check ? " checked" : "");
      if (it.widget != null) {
        const w = N.get(it.widget);
        if (w) { row.classList.add("qwidgetitem"); row.appendChild(w.el); w.el.style.display = ""; }
        m.appendChild(row);
        continue;
      }
      // as Qt lays a menu row out: one column for the check mark or icon (only when the menu has some), the text,
      // the shortcuts' column, and the submenu arrow in the right padding
      const lead = document.createElement("span"); lead.className = "qlead";
      const ind = document.createElement("span"); ind.className = "qind" + (it.radio ? " radio" : "");
      const ic = document.createElement("span"); ic.className = "qicon";
      if (it.icon && it.icon.n) { const sz = it.isz || 16; ic.appendChild(pictureCanvas(it.icon.n, sz, sz)); ic.style.width = ic.style.height = sz + "px"; ind.style.display = "none"; }
      lead.append(ind, ic);
      const tx = document.createElement("span"); tx.className = "qtext"; tx.textContent = it.t;
      const sc = document.createElement("span"); sc.className = "qshortcut"; sc.textContent = it.sc || "";
      const ar = document.createElement("span"); ar.className = "qsubarrow"; ar.textContent = it.sub ? "›" : "";
      row.append(lead, tx, sc, ar);
      markText(tx);
      if (it.bold) row.style.fontWeight = "600";
      if (it.font) for (const [k, v] of Object.entries(it.font)) row.style.setProperty(k, v);
      if (it.tip) row.dataset.tip = it.tip;
      row.__spec = it;
      row.addEventListener("mouseenter", () => hiMenu(state, m, row, depth, true));
      row.addEventListener("mouseup", (e) => { if (e.button === 2 && !it.en) return; activateRow(state, row, depth); });
      m.__items.push(row);
      m.appendChild(row);
    }
    const specs = items.filter((x) => !x.sep && !x.sec && x.widget == null);
    m.classList.toggle("qm-icons", specs.some((x) => x.icon && x.icon.n));
    m.classList.toggle("qm-checks", specs.some((x) => x.check != null));
    m.classList.toggle("qm-shortcuts", specs.some((x) => x.sc));
    m.addEventListener("keydown", (e) => menuKey(state, m, depth, e));
    return m;
  }

  function hiMenu(state, m, row, depth, openSub) {
    for (const r of m.__items) r.classList.toggle("selected", r === row);
    clearTimeout(state.subTimer);
    if (!openSub) return;
    state.subTimer = setTimeout(() => {
      for (let d = state.levels.length - 1; d > depth; d--) { if (state.levels[d]) state.levels[d].remove(); state.levels.length = d; }
      const it = row.__spec;
      if (it && it.sub && it.en) {
        const sub = buildMenuLevel(state, it.sub, depth + 1);
        state.host.appendChild(sub);
        fitTexts(); menuTabColumn(sub);
        const r = row.getBoundingClientRect();
        placeMenu(sub, r.right - 2, r.top - 4, r);
      }
    }, it_delay(row));
  }
  const it_delay = (row) => (row.__spec && row.__spec.sub ? 150 : 0);

  function activateRow(state, row, depth) {
    const it = row.__spec;
    if (!it || !it.en) return;
    if (it.sub) { hiMenu(state, state.levels[depth], row, depth, true); return; }
    send({ t: "menu", id: state.n.id, a: it.id });
    closeMenu(true);
  }

  function menuKey(state, m, depth, e) {
    const rows = m.__items.filter((r) => !r.classList.contains("disabled") || true);
    let i = rows.findIndex((r) => r.classList.contains("selected"));
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const d = e.key === "ArrowDown" ? 1 : -1;
      for (let k = 0; k < rows.length; k++) { i = (i + d + rows.length) % rows.length; if (!rows[i].classList.contains("disabled")) break; }
      hiMenu(state, m, rows[i], depth, false);
    } else if (e.key === "ArrowRight" && i >= 0 && rows[i].__spec && rows[i].__spec.sub) {
      e.preventDefault();
      hiMenu(state, m, rows[i], depth, true);
      setTimeout(() => { const sub = state.levels[depth + 1]; if (sub) { sub.focus(); if (sub.__items[0]) hiMenu(state, sub, sub.__items[0], depth + 1, false); } }, 180);
    } else if (e.key === "ArrowLeft" && depth > 0) {
      e.preventDefault(); m.remove(); state.levels.length = depth; state.levels[depth - 1].focus();
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault(); if (i >= 0) activateRow(state, rows[i], depth);
    } else if (e.key === "Escape") {
      e.preventDefault(); e.stopPropagation();
      if (depth > 0) { m.remove(); state.levels.length = depth; state.levels[depth - 1].focus(); } else closeMenu();
    }
    e.stopPropagation();
  }

  function placeMenu(m, x, y, avoid) {
    m.style.left = "0px"; m.style.top = "0px";
    const r = m.getBoundingClientRect();
    let left = x, top = y;
    if (left + r.width > window.innerWidth - 2) left = avoid ? avoid.left - r.width + 2 : window.innerWidth - r.width - 2;
    if (top + r.height > window.innerHeight - 2) top = Math.max(2, window.innerHeight - r.height - 2);
    m.style.left = Math.max(2, left) + "px";
    m.style.top = Math.max(2, top) + "px";
  }

  function closeMenu(silent) {
    const s = openMenu;
    if (!s) return;
    openMenu = null;
    clearTimeout(s.subTimer);
    // widgets shown inside the menu go back where they were kept
    for (const w of s.host.querySelectorAll(".qwidgetitem > .q")) { w.style.display = "none"; popups.appendChild(w); }
    const hadFocus = s.host.contains(document.activeElement);
    s.host.textContent = "";
    s.catcher.remove();
    // focus that was in the menu goes back to Python's focus widget (a dialog the menu opened, or where it was)
    if (hadFocus && lastFocusNode && (lastFocusNode.focusEl || lastFocusNode.el).isConnected && !lastFocusNode.el.closest(".qmenuhost")) {
      focusNow(lastFocusNode.focusEl || lastFocusNode.el);
    }
    if (!silent) send({ t: "menu", id: s.n.id, a: null });
  }

  // ================================================================== commands
  let tipEl = null;
  function command(name, a) {
    switch (name) {
      case "appSheet": appSheetEl.textContent = a; break;
      case "dumped": window.FSDumped = a; break;          // testing aid, see window.FSDump
      case "appPalette": {
        const s = document.documentElement.style;
        for (const [k, v] of Object.entries(a)) s.setProperty("--q-" + k, v);
        break;
      }
      case "appFont": for (const [k, v] of Object.entries(a)) root.style.setProperty(k, v); break;
      case "raise": { const n = N.get(a); if (n) { if (n.frame || n.props.win) raise(n); else { n.el.style.zIndex = ++zTop; } } break; }
      case "lower": { const n = N.get(a); if (n) n.el.style.zIndex = 0; break; }
      case "adjustSize": { const n = N.get(a); if (n) { n.el.style.width = ""; n.el.style.height = ""; } break; }
      case "focus": {
        // at once, as before; one not on the page yet (placed later in this batch) gets it at the end of the batch
        const n = N.get(a);
        if (!n) break;
        lastFocusNode = n; focusAsked = n;
        const t = n.focusEl || n.el;
        if (t.isConnected && t.getClientRects().length) { pendingFocus = null; focusNow(t); } else pendingFocus = n;
        break;
      }
      case "select": {
        const n = N.get(a[0]);
        if (n && n.input && n.input.setSelectionRange) {
          const len = n.input.value.length;
          try { n.input.focus({ preventScroll: true }); n.input.setSelectionRange(a[1], a[2] < 0 ? len : a[2]); } catch (e) { /* hidden */ }
        }
        break;
      }
      case "scrollSet": {
        const n = N.get(a[0]);
        if (!n) break;
        const el = n.body || n.el;
        if (a[1] === "x") el.scrollLeft = a[2]; else el.scrollTop = a[2];
        break;
      }
      case "scrollTo": { const n = N.get(a[0]); if (n) { const el = n.el; el.scrollLeft = Math.max(0, a[1] - el.clientWidth / 2); el.scrollTop = Math.max(0, a[2] - el.clientHeight / 2); } break; }
      case "scrollIntoView": { const n = N.get(a[0]); if (n) n.el.scrollIntoView({ block: "nearest", inline: "nearest" }); break; }
      case "scrollEnd": { const n = N.get(a); if (n) { const el = n.input && n.input.style.display !== "none" ? n.input : (n.html || n.el); el.scrollTop = el.scrollHeight; } break; }
      case "menu": showMenu(a); break;
      case "menuClose": if (openMenu && openMenu.n.id === a) closeMenu(true); break;
      case "comboPopup": if (a == null) closeComboPopup(); else { const n = N.get(a); if (n) openComboPopup(n); } break;
      case "tooltip":
        if (!a || !a[2]) { if (tipEl) tipEl.remove(); tipEl = null; break; }
        showTip(a[2], a[0], a[1]);
        break;
      case "overrideCursor": document.body.style.cursor = a || ""; root.classList.toggle("qoverridecursor", !!a); root.style.setProperty("--q-override-cursor", a || "auto"); break;
      case "clipboard": try { navigator.clipboard.writeText(a); } catch (e) { /* no permission */ } break;
      case "openUrl": if (/^https?:|^mailto:/.test(a)) window.open(a, "_blank", "noopener"); break;
      case "pickFiles": window.FSFiles.pick(a); break;
      case "saveDialog": window.FSFiles.saveDialog(a); break;
      case "fileStored": case "fileDeleted": window.FSFiles.command(name, a); break;
      case "storage": try { localStorage.setItem(a[0], a[1]); } catch (e) { /* full */ } break;
    }
  }

  // ================================================================== tooltips
  let tipTimer = 0, tipTarget = null;
  function showTip(text, x, y) {
    if (!tipEl) { tipEl = document.createElement("div"); tipEl.className = "qtooltip c-QToolTip"; popups.appendChild(tipEl); }
    tipEl.textContent = "";
    if (/<[a-z]/i.test(text)) tipEl.innerHTML = sanitize(text); else tipEl.textContent = text;
    tipEl.style.left = "0px"; tipEl.style.top = "0px";
    const r = tipEl.getBoundingClientRect();
    tipEl.style.left = Math.min(x + 12, window.innerWidth - r.width - 4) + "px";
    tipEl.style.top = (y + 20 + r.height > window.innerHeight ? y - r.height - 8 : y + 20) + "px";
  }
  function hideTip() { clearTimeout(tipTimer); if (tipEl) { tipEl.remove(); tipEl = null; } tipTarget = null; }

  // ================================================================== input from the user
  function nodeOf(el) {
    while (el && !(el.__node && isWidget(el.__node))) el = el.parentElement;
    return el ? el.__node : null;
  }

  const NATIVE = new Set(["button", "check", "radio", "line", "combo", "spin", "slider", "textedit", "tabbar", "colorpick", "menubar"]);

  function localPos(n, e) {
    const ref = n.kind === "itemview" ? n.body : n.kind === "gl" ? n.glCanvas : n.el;
    const r = ref.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  }

  function mods(e) { return { shift: e.shiftKey, ctrl: e.ctrlKey, alt: e.altKey, meta: e.metaKey }; }

  function sendMouse(n, k, e, extra) {
    const [x, y] = localPos(n, e);
    send(Object.assign({ t: "mouse", id: n.id, k, x, y, gx: e.clientX, gy: e.clientY, b: e.button, bs: e.buttons }, mods(e), extra || {}));
  }

  /* Can the page itself scroll this widget the way the wheel turned? */
  function scrollsBy(n, e) {
    const b = n.kind === "itemview" ? n.body : n.kind === "scroll" || n.kind === "textedit" ? n.el : null;
    if (!b) return false;
    const across = e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY), st = getComputedStyle(b);
    return across ? b.scrollWidth > b.clientWidth && st.overflowX !== "hidden"
      : b.scrollHeight > b.clientHeight && st.overflowY !== "hidden";
  }

  function wantsFrom(el, k, ev) {
    let e = el;
    while (e) {
      const n = e.__node;
      if (n && isWidget(n)) {
        if (n.props.nomouse) { e = e.parentElement; continue; }
        const w = n.wants;
        // a widget that only handles the release still gets the press first (as in Qt), so the release follows
        if (k === "press" && (w.has("press") || w.has("release") || w.has("dbl") || w.has("event"))) return n;
        if (k === "release" && (w.has("release") || w.has("press") || w.has("event"))) return n;
        if (k === "dbl" && (w.has("dbl") || w.has("press") || w.has("event"))) return n;
        if (k === "move" && (w.has("move") || w.has("event")) && n.props.track) return n;
        if (k === "wheel") {
          if (w.has("wheel")) return n;
          if (scrollsBy(n, ev)) return null;                          // the browser scrolls it
          if (w.has("event") && n.kind !== "itemview") return n;      // (a list asks for every event, but has no use for this one)
        }
        if (k === "ctx" && (w.has("ctx") || w.has("event") || n.props.ctxpol === 3 || n.props.ctxpol === 2)) return n;
        if (NATIVE.has(n.kind) && k !== "move" && k !== "ctx") return null;
        if (n.frame || n === mainWindow || n.props.win) return null;
      }
      e = e.parentElement;
    }
    return null;
  }

  function hookDocument() {
    document.addEventListener("mousedown", (e) => {
      mouseButtons = e.buttons;
      hideTip();
      if (openMenu && !e.target.closest(".qmenuhost")) { closeMenu(); }
      if (comboOpen && !comboOpen.el.contains(e.target)) closeComboPopup();
      const n = wantsFrom(e.target, "press");
      if (!n) { grabNode = null; return; }
      if (n.kind === "itemview" && !n.body.contains(e.target) && !n.overlay.contains(e.target)) { grabNode = null; return; }
      grabNode = n;
      if (n.kind === "gl" || n.kind === "itemview" || n.props.painted) e.preventDefault();
      const f = n.focusEl || n.el;
      if (n.el.tabIndex >= -1 && document.activeElement !== f && !n.focusEl) { try { n.el.focus({ preventScroll: true }); } catch (err) { /* */ } }
      sendMouse(n, "press", e);
    }, true);
    window.addEventListener("mouseup", (e) => {
      mouseButtons = e.buttons;
      if (grabNode) { const n = grabNode; grabNode = null; sendMouse(n, "release", e); }
    }, true);
    let moveQueued = null;
    document.addEventListener("mousemove", (e) => {
      lastMouse = { x: e.clientX, y: e.clientY };
      const n = grabNode || wantsFrom(e.target, "move");
      if (!n) return;
      if (grabNode && grabNode !== n) return;
      sendMouse(n, "move", e);
    }, true);
    document.addEventListener("dblclick", (e) => {
      const n = wantsFrom(e.target, "dbl");
      if (n) sendMouse(n, "dbl", e);
    }, true);
    document.addEventListener("wheel", (e) => {
      if (openMenu) return;
      const n = wantsFrom(e.target, "wheel", e);
      if (!n) return;
      e.preventDefault();
      const touchpad = e.deltaMode === 0 && Math.abs(e.deltaY) < 50 && !Number.isInteger(e.deltaY * 1);
      if (e.ctrlKey && touchpad) { const [x, y] = localPos(n, e); send(Object.assign({ t: "mouse", id: n.id, k: "pinch", x, y, gx: e.clientX, gy: e.clientY, v: -e.deltaY / 100 }, mods(e))); return; }
      sendMouse(n, "wheel", e, { dx: e.deltaX, dy: e.deltaY, mode: e.deltaMode, touchpad });
    }, { capture: true, passive: false });
    document.addEventListener("contextmenu", (e) => {
      const inText = e.target.closest("input, textarea");
      const n = wantsFrom(e.target, "ctx");
      if (n) { e.preventDefault(); sendMouse(n, "ctx", e); return; }
      if (!inText) e.preventDefault();
    }, true);
    // tooltips
    document.addEventListener("mouseover", (e) => {
      const t = e.target.closest("[data-tip]");
      if (t === tipTarget) return;
      hideTip();
      if (!t || !t.dataset.tip || mouseButtons) return;
      tipTarget = t;
      tipTimer = setTimeout(() => { if (tipTarget === t && t.dataset.tip) showTip(t.dataset.tip, lastMouse.x, lastMouse.y); }, 700);
    });
    document.addEventListener("mouseout", (e) => { if (tipTarget && !tipTarget.contains(e.relatedTarget)) hideTip(); });
    // focus
    document.addEventListener("focusin", (e) => {
      const n = nodeOf(e.target);
      if (n) send({ t: "focus", id: n.id });
    });
    // keys
    document.addEventListener("keydown", (e) => {
      if (openMenu) {
        const lvl = openMenu.levels[openMenu.levels.length - 1];
        if (lvl && !lvl.contains(document.activeElement)) { lvl.focus(); lvl.dispatchEvent(new KeyboardEvent("keydown", e)); }
        e.preventDefault();
        return;
      }
      const ae = document.activeElement;
      const inText = !!(ae && (ae.tagName === "INPUT" || ae.tagName === "TEXTAREA") && !ae.readOnly && ae.type !== "color");
      const n = nodeOf(ae) || mainWindow;
      if (!n) return;
      const k = e.key;
      if (n.cpopEl && ["ArrowDown", "ArrowUp", "Enter", "Tab", "Escape"].includes(k)) return;   // the completion list has it
      const ctrl = e.ctrlKey || e.metaKey;
      const textKeys = ["a", "c", "v", "x", "z", "y"];
      if ((ctrl || e.altKey) && !(inText && ctrl && textKeys.includes(k.toLowerCase()))) e.preventDefault();
      else if (/^F([1-9]|1[01])$/.test(k)) e.preventDefault();
      else if (k === "Tab" && n.wants.has("key")) e.preventDefault();
      else if (!inText && [" ", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End", "Backspace"].includes(k) &&
               !(n.kind === "check" || n.kind === "radio" || n.kind === "slider" || n.kind === "combo")) e.preventDefault();
      else if (k === "Enter" && ae && ae.tagName === "BUTTON") e.preventDefault();
      else if (k === "Escape") e.preventDefault();
      if ((n.kind === "check" || n.kind === "radio") && k === " ") return;
      if (n.kind === "combo" && (k === "ArrowDown" || k === "ArrowUp" || (n.popup && (k === "Enter" || k === "Escape")))) return;
      send(Object.assign({ t: "key", k: "down", id: n.id, key: k, code: e.code, text: k.length === 1 ? k : "", rep: e.repeat, inText,
        numpad: e.location === 3 }, mods(e)));
    }, true);
    document.addEventListener("keyup", (e) => {
      const n = nodeOf(document.activeElement) || mainWindow;
      if (n && n.wants.has("keyup")) send(Object.assign({ t: "key", k: "up", id: n.id, key: e.key, code: e.code, text: "" }, mods(e)));
    }, true);
    // files dropped on the window
    document.addEventListener("dragover", (e) => { if (e.dataTransfer && Array.from(e.dataTransfer.types).includes("Files")) e.preventDefault(); });
    document.addEventListener("drop", async (e) => {
      if (!e.dataTransfer || !e.dataTransfer.files.length) return;
      e.preventDefault();
      const n = nodeOf(e.target) || mainWindow;
      const files = await window.FSFiles.readFiles(e.dataTransfer.files);
      const [x, y] = n ? localPos(n, e) : [0, 0];
      send({ t: "drop", id: n ? n.id : null, x, y, files });
    });
    window.addEventListener("resize", () => {
      send({ t: "screen", w: window.innerWidth, h: window.innerHeight, dpr: window.devicePixelRatio || 1 });
    });
  }

  // ================================================================== questions from Python (answered at once)
  function query(kind, a) {
    switch (kind) {
      case "geom": {
        const n = N.get(a);
        if (!n || !n.el.isConnected) return null;
        const g = geomOf(n);
        const ref = n.kind === "itemview" ? n.el : n.el;
        const r = ref.getBoundingClientRect();
        return [g[0], g[1], g[2], g[3], Math.round(r.left), Math.round(r.top)];
      }
      case "hint": {
        const n = N.get(a);
        if (!n) return null;
        // Qt's sizeHint is the natural size, not the size the layout has now (it may be stretched): the height is
        // measured with the layout let go of its stretch, at its current width
        return measureShown(n.el, () => {
          const st = n.el.style;
          const saved = [st.flex, st.alignSelf, st.height, st.minHeight, st.maxHeight];
          const w = Math.round(n.el.scrollWidth);
          if (LAYOUTS.has(n.kind)) {
            const pe = n.el.parentElement;
            const rowParent = pe && getComputedStyle(pe).flexDirection.startsWith("row");
            if (rowParent) st.alignSelf = "flex-start"; else st.flex = "none";      // only the height let go
            st.height = "auto"; st.minHeight = "0"; st.maxHeight = "none";
          }
          const h = Math.round(Math.max(n.el.scrollHeight, n.el.getBoundingClientRect().height));
          [st.flex, st.alignSelf, st.height, st.minHeight, st.maxHeight] = saved;
          return [w, h];
        });
      }
      case "widgetAt": {
        const el = document.elementFromPoint(a[0], a[1]);
        const n = nodeOf(el);
        return n ? n.id : null;
      }
      case "underMouse": {
        const n = N.get(a);
        if (!n) return false;
        const r = n.el.getBoundingClientRect();
        return lastMouse.x >= r.left && lastMouse.x < r.right && lastMouse.y >= r.top && lastMouse.y < r.bottom;
      }
      case "selection": {
        const n = N.get(a);
        if (!n || !n.input) return null;
        return [n.input.selectionStart || 0, n.input.selectionEnd || 0];
      }
      case "scroll": {
        const n = N.get(a);
        if (!n) return null;
        const el = n.body || n.el;
        return [Math.round(el.scrollLeft), Math.round(el.scrollTop), el.scrollWidth - el.clientWidth, el.scrollHeight - el.clientHeight];
      }
      case "splitSizes": {
        const n = N.get(a);
        if (!n || !n.props.split) return null;
        const horiz = n.props.split.orient === 1;
        return (n.props.split.kids || []).map((id) => { const k = N.get(id); if (!k) return 0; const r = k.el.getBoundingClientRect(); return Math.round(horiz ? r.width : r.height); });
      }
      case "tabAt": {
        const n = N.get(a[0]);
        if (!n || !n.tabEls) return -1;
        const br = n.el.getBoundingClientRect();
        for (const [i, t] of Object.entries(n.tabEls)) {
          if (!t) continue;
          const r = t.getBoundingClientRect();
          if (a[1] + br.left >= r.left && a[1] + br.left < r.right && a[2] + br.top >= r.top && a[2] + br.top < r.bottom) return +i;
        }
        return -1;
      }
      case "tabRect": {
        const n = N.get(a[0]);
        const t = n && n.tabEls && n.tabEls[a[1]];
        if (!t) return null;
        const br = n.el.getBoundingClientRect(), r = t.getBoundingClientRect();
        return [Math.round(r.left - br.left), Math.round(r.top - br.top), Math.round(r.width), Math.round(r.height)];
      }
      case "glgrabResult": {
        const n = N.get(a[0]);
        if (!n || !n.grabs) return null;
        const url = n.grabs[a[1]];
        delete n.grabs[a[1]];
        return url || null;
      }
      case "rasterize": {                 // a picture drawn with QPainter (a drawing's sheet …) as a PNG
        const cv = document.createElement("canvas");
        cv.width = Math.max(1, a.w | 0); cv.height = Math.max(1, a.h | 0);
        const ctx = cv.getContext("2d");
        ctx.__base = ctx.getTransform();
        window.FSPaint.drawPicture(ctx, a.pic, 0, 0, cv.width, cv.height, null);
        return cv.toDataURL("image/png");
      }
      case "menubarItem": {
        const n = N.get(a[0]);
        const it = n && n.el.querySelectorAll(".qmbitem")[a[1]];
        if (!it) return null;
        const r = it.getBoundingClientRect();
        return [Math.round(r.left), Math.round(r.bottom)];
      }
    }
    return null;
  }

  // ================================================================== rich text (Qt's subset of HTML)
  const ALLOWED = new Set(["B", "I", "U", "S", "BR", "A", "SPAN", "P", "FONT", "TABLE", "THEAD", "TBODY", "TR", "TD", "TH",
    "SMALL", "BIG", "SUP", "SUB", "IMG", "H1", "H2", "H3", "H4", "CODE", "PRE", "TT", "UL", "OL", "LI", "HR", "DIV", "EM",
    "STRONG", "BLOCKQUOTE", "CENTER", "KBD", "DL", "DT", "DD", "NOBR"]);
  function sanitize(html) {
    const doc = new DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
    const walk = (el) => {
      for (const c of Array.from(el.children)) {
        if (!ALLOWED.has(c.tagName)) { c.replaceWith(...Array.from(c.childNodes)); continue; }
        for (const a of Array.from(c.attributes)) {
          const name = a.name.toLowerCase();
          if (name.startsWith("on")) c.removeAttribute(a.name);
          else if ((name === "href" || name === "src") && /^\s*javascript:/i.test(a.value)) c.removeAttribute(a.name);
        }
        if (c.tagName === "IMG") {
          const src = c.getAttribute("src") || "";
          if (!/^data:image\//.test(src)) c.remove();
        }
        walk(c);
      }
    };
    walk(doc.body.firstChild);
    return doc.body.firstChild.innerHTML;
  }
  function escapeHtml(s) { return String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }

  // keep painted canvases sharp when their element changes size
  setInterval(() => {
    for (const n of N.values()) {
      if (n.kind === "itemview" && n.el.isConnected) {
        const w = n.body.clientWidth, h = n.body.clientHeight;
        if (n.canvas.style.width !== w + "px" || n.canvas.style.height !== h + "px") drawItemView(n);
      }
    }
  }, 500);

  return { init, apply, query, N, mouse: () => lastMouse };
})();
window.UI = UI;
