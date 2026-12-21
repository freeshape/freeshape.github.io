/* The worker that runs FreeShape's Python (Pyodide). Its event loop never hands control back to the browser:
   input arrives through shared memory (fsWait), changes go out with postMessage (fsPost), and quick questions
   about the page get an answer at once (fsQuery). */
"use strict";

const PYODIDE_VERSION = "314.0.7";
let indexURL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;

/* OpenCascade and ezdxf: exact files, so their download starts at once (beside Python's) and no package index is
   asked. If one can't be had, they are installed by name as before. */
const PYPI = "https://files.pythonhosted.org/packages/";
const WHEELS = [
  PYPI + "07/06/51b08d2894d03c1033d420455e88fcfe469ca2822e7471cc00feb9eb4855/cadquery_ocp_novtk_ocp_wasm-8.0.1.1.post202612122255-cp314-cp314-pyemscripten_2026_0_wasm32.whl",
  PYPI + "fb/d7/9f420747a1edf562cabff228f8d1f7a16530ad021ea6f84c775ca15dec9b/ezdxf-1.4.5-py3-none-any.whl",
];
const PACKAGES = ["micropip", "numpy", "scipy", "pillow", "fonttools", "pyparsing", "typing-extensions"];   // the last three: ezdxf's

/* Downloads that never change (a version is in their address) are kept in the browser's storage, so a second visit
   downloads nothing: Python, numpy, scipy and OpenCascade (about 60 MB). Copies that weren't used this time (an
   older version) are removed once FreeShape has started. */
const KEEP = "freeshape-downloads";
const keepable = (url) => url.startsWith("https://cdn.jsdelivr.net/pyodide/") || url.startsWith(PYPI);
const used = new Set();
const saving = [];      // copies being written: FreeShape's start waits for them (after it, the worker never pauses)
const netFetch = self.fetch.bind(self);
self.fetch = async (input, init) => {
  const url = typeof input === "string" ? input : (input && input.url) || String(input);
  if (!self.caches || !keepable(url) || (init && init.method && init.method !== "GET")) return netFetch(input, init);
  used.add(url);
  let store = null;
  try {
    store = await caches.open(KEEP);
    const hit = await store.match(url);
    if (hit) return hit;
  } catch (e) { /* no storage (a private window): download */ }
  const r = await netFetch(input, init);
  if (r.ok && store) saving.push(store.put(url, r.clone()).catch(() => {}));
  return r;
};
async function forgetUnused() {
  try {
    const store = await caches.open(KEEP);
    for (const req of await store.keys()) if (!used.has(req.url)) await store.delete(req);
  } catch (e) { /* nothing kept */ }
}
let evState, evData, rqState, rqData;
const dec = new TextDecoder();
const measureCtx = new OffscreenCanvas(1, 1).getContext("2d");

/* How long the start took, step by step: printed in the browser's console once the window shows. */
const T0 = performance.now();
const times = [];
const mark = (what) => times.push(`${((performance.now() - T0) / 1000).toFixed(1)}s ${what}`);
self.fsMark = mark;
self.fsReportTimes = () => { mark("window shown"); console.log("FreeShape start:\n  " + times.join("\n  ")); };
function progress(msg, frac) { postMessage({ t: "progress", msg, frac }); }

self.fsWait = (ms) => {
  if (Atomics.load(evState, 0) === 0) Atomics.wait(evState, 0, 0, Math.max(0, ms | 0));
  if (Atomics.load(evState, 0) !== 1) return null;
  const n = evState[1];
  const txt = dec.decode(evData.slice(0, n));
  Atomics.store(evState, 0, 0);
  postMessage({ t: "ack" });
  return txt;
};

self.fsPost = (json, arrs) => {
  const list = [];
  const transfer = [];
  if (arrs) {
    const items = arrs.toJs({ depth: 1 });
    for (const p of items) {
      const b = p.getBuffer();
      const copy = b.data.slice();
      b.release();
      p.destroy();
      list.push(copy);
      transfer.push(copy.buffer);
    }
    arrs.destroy();
  }
  postMessage({ t: "ops", json, arrays: list }, transfer);
};

self.fsQuery = (kind, args) => {
  Atomics.store(rqState, 0, 0);
  postMessage({ t: "q", kind, args });
  Atomics.wait(rqState, 0, 0, 3000);
  if (Atomics.load(rqState, 0) !== 1) return null;
  const n = rqState[1];
  const txt = dec.decode(rqData.slice(0, n));
  Atomics.store(rqState, 0, 0);
  return txt;
};

self.fsMeasure = (text, font) => { measureCtx.font = font; return measureCtx.measureText(text).width; };

onmessage = (m) => { if (m.data.t === "init") boot(m.data).catch((e) => postMessage({ t: "error", msg: String(e && e.stack || e) })); };

async function boot(d) {
  evState = new Int32Array(d.ev, 0, 2); evData = new Uint8Array(d.ev, 8);
  rqState = new Int32Array(d.rq, 0, 2); rqData = new Uint8Array(d.rq, 8);
  // a copy of Pyodide next to the page is used if there is one (no CDN needed)
  try {
    const r = await fetch(d.base + "pyodide/pyodide.mjs", { method: "HEAD" });
    if (r.ok) indexURL = d.base + "pyodide/";
  } catch (e) { /* use the CDN */ }
  progress("Loading Python…", 0.05);
  const wheels = WHEELS.map((u) => fetch(u).then((r) => { if (!r.ok) throw new Error(u + ": " + r.status); return r.arrayBuffer(); }));
  wheels.forEach((w) => w.catch(() => {}));         // a failure is dealt with below
  const { loadPyodide } = await import(indexURL + "pyodide.mjs");     // a module import: allowed across origins (CORS)
  const py = await loadPyodide({ indexURL });
  mark("Python ready");
  progress("Loading numpy and scipy…", 0.2);
  await py.loadPackage(PACKAGES);
  mark("numpy, scipy, Pillow ready");
  progress("Loading the geometry kernel (OpenCascade)…", 0.35);
  let files = null;
  try {
    const bufs = await Promise.all(wheels);
    mark("OpenCascade and ezdxf downloaded");
    py.FS.mkdirTree("/tmp/wheels");
    files = WHEELS.map((u, i) => {
      const f = "/tmp/wheels/" + u.substring(u.lastIndexOf("/") + 1);
      py.FS.writeFile(f, new Uint8Array(bufs[i]));
      return "emfs:" + f;
    });
  } catch (e) {
    console.warn("installing OpenCascade by name:", e);
  }
  py.globals.set("WHEEL_FILES", files ? py.toPy(files) : ["cadquery-ocp-novtk-OCP.wasm", "ezdxf"]);
  await py.runPythonAsync(`
import micropip, os
await micropip.install(list(WHEEL_FILES))
for f in WHEEL_FILES:
    if f.startswith("emfs:"):
        os.remove(f[5:])
del WHEEL_FILES
`);
  mark("OpenCascade and ezdxf installed");
  progress("Loading FreeShape…", 0.7);
  const zip = await (await fetch(d.base + "app.zip", { cache: "no-cache" })).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/app" });
  for (const f of d.files || []) {
    const dir = f.path.substring(0, f.path.lastIndexOf("/"));
    try { py.FS.mkdirTree(dir); py.FS.writeFile(f.path, f.data); } catch (e) { console.warn("could not restore", f.path, e); }
  }
  await Promise.all(saving);
  await forgetUnused();
  mark("FreeShape's files unpacked; downloads kept");
  progress("Starting FreeShape…", 0.85);
  py.globals.set("BOOT", py.toPy({ storage: d.storage || {}, screen: d.screen, dpr: d.dpr }));
  progress("Starting FreeShape (loading the geometry kernel)…", 0.9);
  try {
    py.runPython(`
import sys, os, json, types
sys.path[:0] = ["/home/pyodide/app/web/py", "/home/pyodide/app"]
os.makedirs("/home/pyodide/Documents", exist_ok=True)
os.chdir("/home/pyodide")
from qtweb import boot as _boot
_boot.run(dict(BOOT))
`);
  } catch (e) {
    postMessage({ t: "error", msg: "FreeShape stopped:\n" + String(e) });
  }
}
