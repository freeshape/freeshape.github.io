/* Starts FreeShape in the browser: the worker that runs its Python, the shared-memory channel between them,
   and the files FreeShape keeps (in the browser's IndexedDB) and downloads. */
"use strict";

const EV_CAP = 64 * 1024 * 1024;      // input to Python: one batch at a time (files dropped in can be big)
const RQ_CAP = 48 * 1024 * 1024;      // answers to Python's questions (pictures of the view can be big)

const loading = {
  el: document.getElementById("fs-loading"),
  set(msg, frac) {
    this.el.querySelector(".msg").textContent = msg || "";
    if (frac != null) this.el.querySelector(".bar > div").style.width = Math.round(frac * 100) + "%";
  },
  error(text) {
    this.el.style.display = "";
    const e = this.el.querySelector(".err");
    e.textContent = text;
  },
  hide() { this.el.style.display = "none"; },
};

// ---------------------------------------------------------------- files kept in the browser
const FSFiles = (() => {
  let dbp = null;
  const HANDLES = new Map();          // path in FreeShape's folder -> the file on the computer it came from / was saved as
  const DOCS = "/home/pyodide/Documents/";
  function db() {
    if (!dbp) dbp = new Promise((ok, bad) => {
      const r = indexedDB.open("freeshape-files", 2);
      r.onupgradeneeded = () => {
        if (!r.result.objectStoreNames.contains("files")) r.result.createObjectStore("files");
        if (!r.result.objectStoreNames.contains("handles")) r.result.createObjectStore("handles");   // files on the computer
      };
      r.onsuccess = () => ok(r.result);
      r.onerror = () => bad(r.error);
    });
    return dbp;
  }
  async function loadAll() {
    try {
      const d = await db();
      return await new Promise((ok) => {
        const out = [];
        const tx = d.transaction("files", "readonly");
        const cur = tx.objectStore("files").openCursor();
        cur.onsuccess = () => {
          const c = cur.result;
          if (!c) { ok(out); return; }
          out.push({ path: c.key, data: c.value });
          c.continue();
        };
        cur.onerror = () => ok(out);
      });
    } catch (e) { console.warn("no file storage", e); return []; }
  }
  async function loadHandles() {
    try {
      const d = await db();
      await new Promise((ok) => {
        const cur = d.transaction("handles", "readonly").objectStore("handles").openCursor();
        cur.onsuccess = () => { const c = cur.result; if (!c) { ok(); return; } HANDLES.set(c.key, c.value); c.continue(); };
        cur.onerror = () => ok();
      });
    } catch (e) { /* no handles kept */ }
  }
  async function keepHandle(path, h) {
    HANDLES.set(path, h);
    try { const d = await db(); d.transaction("handles", "readwrite").objectStore("handles").put(h, path); } catch (e) { /* not kept */ }
  }

  async function put(path, data) {
    try {
      const d = await db();
      d.transaction("files", "readwrite").objectStore("files").put(data, path);
    } catch (e) { console.warn(e); }
  }
  async function remove(path) {
    try { const d = await db(); d.transaction("files", "readwrite").objectStore("files").delete(path); } catch (e) { console.warn(e); }
    HANDLES.delete(path);
    try { const d = await db(); d.transaction("handles", "readwrite").objectStore("handles").delete(path); } catch (e) { /* none */ }
  }
  // files on the computer that FreeShape opened or saved: saving writes back to them, as on the desktop

  async function writeToComputer(handle, data) {
    try {
      let perm = await handle.queryPermission({ mode: "readwrite" });
      if (perm !== "granted") perm = await handle.requestPermission({ mode: "readwrite" });
      if (perm !== "granted") return false;
      const w = await handle.createWritable();
      await w.write(data);
      await w.close();
      return true;
    } catch (e) { console.warn("could not write the file on the computer", e); return false; }
  }

  function download(path, copy) {
    const blob = new Blob([copy], { type: "application/octet-stream" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = path.split("/").pop();
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  async function received(path, data, wantDownload) {
    const copy = new Uint8Array(data);
    put(path, copy);
    const h = HANDLES.get(path);
    if (h) {
      if (await writeToComputer(h, copy)) return;
      if (wantDownload) download(path, copy);
      return;
    }
    if (wantDownload) download(path, copy);
  }

  function typesFor(exts) {
    return exts && exts.length ? [{ description: "Files", accept: { "application/octet-stream": exts } }] : undefined;
  }

  async function saveDialog(opts) {
    if (!window.showSaveFilePicker) { send({ t: "savepick", key: opts.key, unsupported: true }); return; }
    try {
      const h = await window.showSaveFilePicker({ suggestedName: opts.name, types: typesFor(opts.exts), excludeAcceptAllOption: false });
      keepHandle(DOCS + h.name, h);
      send({ t: "savepick", key: opts.key, name: h.name });
    } catch (e) {
      if (e && e.name === "AbortError") send({ t: "savepick", key: opts.key, name: null });
      else { console.warn(e); send({ t: "savepick", key: opts.key, unsupported: true }); }
    }
  }

  function command(name, path) {
    if (name === "fileDeleted") remove(path);
  }
  function readFiles(list) {
    return Promise.all(Array.from(list).map((f) => new Promise((ok) => {
      const r = new FileReader();
      r.onload = () => ok({ name: f.name, data: String(r.result).split(",", 2)[1] || "" });
      r.onerror = () => ok({ name: f.name, data: "" });
      r.readAsDataURL(f);
    })));
  }
  async function pick(opts) {
    if (window.showOpenFilePicker) {
      try {
        const exts = (opts.accept || "").split(",").filter(Boolean);
        const hs = await window.showOpenFilePicker({ multiple: !!opts.many, types: typesFor(exts), excludeAcceptAllOption: false });
        const files = [];
        for (const h of hs) {
          const f = await h.getFile();
          keepHandle(DOCS + f.name, h);
          files.push(...await readFiles([f]));
        }
        send({ t: "files", key: opts.key, files });
      } catch (e) {
        if (!(e && e.name === "AbortError")) console.warn(e);
        send({ t: "files", key: opts.key, files: [] });
      }
      return;
    }
    const inp = document.createElement("input");
    inp.type = "file";
    if (opts.accept) inp.accept = opts.accept;
    inp.multiple = !!opts.many;
    let done = false;
    const finish = (files) => { if (done) return; done = true; send({ t: "files", key: opts.key, files }); inp.remove(); };
    inp.onchange = async () => finish(await readFiles(inp.files));
    inp.addEventListener("cancel", () => finish([]));
    inp.style.display = "none";
    document.body.appendChild(inp);
    inp.click();
    // browsers that don't say "cancel": notice the window getting focus back with nothing chosen
    window.addEventListener("focus", () => setTimeout(() => { if (!inp.files || !inp.files.length) finish([]); }, 1500), { once: true });
  }
  return { loadAll, loadHandles, received, command, readFiles, pick, saveDialog };
})();
window.FSFiles = FSFiles;
window.FSDump = () => send({ t: "dump" });    // testing aid: prints every visible widget's place

// ---------------------------------------------------------------- the channel
let worker;
let evState, evData, rqState, rqData;
const enc = new TextEncoder();
let queue = [];

function send(ev) {
  if (ev.t === "mouse" && ev.k === "move" && queue.length) {
    const last = queue[queue.length - 1];
    if (last.t === "mouse" && last.k === "move" && last.id === ev.id) { queue[queue.length - 1] = ev; pump(); return; }
  }
  queue.push(ev);
  pump();
}

function pump() {
  if (!evState || !queue.length || Atomics.load(evState, 0) !== 0) return;
  let take = queue.length;
  let bytes;
  for (;;) {
    bytes = enc.encode(JSON.stringify(queue.slice(0, take)));
    if (bytes.length <= EV_CAP || take === 1) break;
    take = Math.max(1, take >> 1);
  }
  if (bytes.length > EV_CAP) { console.error("event too big to send", queue[0].t); queue.shift(); return; }
  evData.set(bytes);
  evState[1] = bytes.length;
  queue = queue.slice(take);
  Atomics.store(evState, 0, 1);
  Atomics.notify(evState, 0);
}

function answer(kind, args) {
  let res = null;
  try { res = UI.query(kind, args); } catch (e) { console.error(e); }
  const bytes = enc.encode(JSON.stringify(res));
  rqData.set(bytes.subarray(0, RQ_CAP));
  rqState[1] = Math.min(bytes.length, RQ_CAP);
  Atomics.store(rqState, 0, 1);
  Atomics.notify(rqState, 0);
}

window.FSLoaded = () => {
  // after the window's first paint; a timer too, as a tab in the background gets no animation frames
  requestAnimationFrame(() => loading.hide());
  setTimeout(() => loading.hide(), 150);
  window.FSLoaded = null;
};

async function start() {
  if (!window.crossOriginIsolated && window.top !== window) {
    // shown inside another page (a preview frame): browsers don't allow the shared memory there
    loading.error("FreeShape can't run inside another page's preview. Open it in its own tab:");
    const a = document.createElement("a");
    a.href = location.href; a.target = "_blank"; a.rel = "noopener";
    a.textContent = "Open FreeShape in a new tab";
    a.style.cssText = "font: 14px 'Segoe UI', Arial, sans-serif; color: #1f6fd1;";
    loading.el.appendChild(a);
    return;
  }
  if (!window.crossOriginIsolated && "serviceWorker" in navigator) {
    // a host that can't send the two headers (GitHub Pages): sw.js gives them; the first visit reloads once for it
    const tried = sessionStorage.getItem("fs-sw-reload");
    try {
      await navigator.serviceWorker.register("sw.js");
      await navigator.serviceWorker.ready;
    } catch (e) { console.warn("service worker:", e); }
    if (!tried) {
      sessionStorage.setItem("fs-sw-reload", "1");
      location.reload();
      return;
    }
  }
  if (!window.crossOriginIsolated) {
    loading.error("This browser can't run FreeShape here: it needs the page isolated (the Cross-Origin-Opener-Policy " +
      "and Cross-Origin-Embedder-Policy headers, or the site's service worker), because FreeShape's Python waits for " +
      "your clicks through shared memory, which browsers only allow then. Try Chrome, Edge or Firefox, not in a private window.");
    return;
  }
  sessionStorage.removeItem("fs-sw-reload");
  // where the host sends the headers itself (Netlify, serve.py) the service worker still keeps a copy for offline use
  if ("serviceWorker" in navigator && location.protocol === "https:") navigator.serviceWorker.register("sw.js").catch(() => {});
  UI.init(send);
  const evBuf = new SharedArrayBuffer(8 + EV_CAP);
  const rqBuf = new SharedArrayBuffer(8 + RQ_CAP);
  evState = new Int32Array(evBuf, 0, 2); evData = new Uint8Array(evBuf, 8);
  rqState = new Int32Array(rqBuf, 0, 2); rqData = new Uint8Array(rqBuf, 8);
  loading.set("Opening your files…", 0.02);
  const files = await FSFiles.loadAll();
  await FSFiles.loadHandles();
  const storage = {};
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k && k.startsWith("qsettings:")) storage[k] = localStorage.getItem(k);
  }
  worker = new Worker("worker.js", { type: "module" });
  worker.onmessage = (m) => {
    const d = m.data;
    switch (d.t) {
      case "ops": {
        let ops;
        try { ops = JSON.parse(d.json); } catch (e) { console.error("bad batch", e); return; }
        UI.apply(ops, d.arrays || []);
        break;
      }
      case "q": answer(d.kind, d.args == null ? null : JSON.parse(d.args)); break;
      case "ack": pump(); break;
      case "progress": loading.set(d.msg, d.frac); break;
      case "ready": loading.hide(); break;
      case "error": loading.error(d.msg); console.error(d.msg); break;
    }
  };
  worker.onerror = (e) => loading.error("The worker stopped: " + (e.message || e));
  worker.postMessage({ t: "init", ev: evBuf, rq: rqBuf, files, storage, screen: [window.innerWidth, window.innerHeight],
    dpr: window.devicePixelRatio || 1, base: new URL(".", location.href).href }, files.map((f) => f.data.buffer).filter((b) => b instanceof ArrayBuffer));
}

start();
