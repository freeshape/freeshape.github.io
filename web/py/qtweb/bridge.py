"""The link between the Qt stand-in (in a Web Worker) and the web page that shows the widgets.

FreeShape's Python runs in a worker and never returns to the browser: like Qt, it runs its own event loop. Input
from the page arrives through shared memory (wait_events blocks until something happens or a timer is due), and
what changed on screen goes to the page as one batch of operations per pass of the loop (flush). That is what lets
dialog.exec() and QMessageBox.question() wait for an answer exactly as they do on the desktop.
"""
from __future__ import annotations

import json
import sys
import time
import traceback

# ------------------------------------------------------------------ the channel (set up by boot; a fake one in tests)
_chan = None          # object with wait(ms) -> list of events, post(msg_json, arrays) and query(kind, args) -> value
_measure_ctx = None
_screen = [1280, 800]
_dpr = [1.0]
_mouse = [0, 0]
_storage = {}


def set_channel(ch, screen=None, dpr=1.0, storage=None):
    global _chan
    _chan = ch
    if screen:
        _screen[:] = list(screen)
    _dpr[0] = float(dpr or 1.0)
    if storage:
        _storage.update(storage)


def screen_size():
    return tuple(_screen)


def dpr():
    return _dpr[0]


def mouse_global():
    return tuple(_mouse)


# ------------------------------------------------------------------ text measuring
_MEASURE_CACHE = {}


def measure(text, font_css):
    """A text's width as Qt gives it on Windows: each character's advance rounded to whole pixels, then added up
    (the page's own measure is fractional, which makes texts a few pixels narrower than in FreeShape)."""
    key = (text, font_css)
    hit = _MEASURE_CACHE.get(key)
    if hit is not None:
        return hit
    if len(text) > 1:
        w = float(sum(measure(ch, font_css) for ch in text))
        if len(_MEASURE_CACHE) > 20000:
            _MEASURE_CACHE.clear()
        _MEASURE_CACHE[key] = w
        return w
    w = None
    if _chan is not None and hasattr(_chan, "measure"):
        try:
            w = float(_chan.measure(text, font_css))
        except Exception:
            w = None
    if w is None:
        import re
        m = re.search(r"([\d.]+)px", font_css)
        px = float(m.group(1)) if m else 13.0
        bold = any(b in font_css for b in ("600 ", "700 ", "800 ", "900 "))
        mono = "mono" in font_css.lower() or "consolas" in font_css.lower()
        if mono:
            w = len(text) * px * 0.6
        else:
            w = 0.0
            for ch in text:
                w += 0.28 if ch in "il.,:;|'!" else 0.85 if ch in "mwMW" else 0.64 if (ch.isupper() or ch.isdigit()) else 0.53
            w *= px * (1.07 if bold else 1.0)
    w = float(int(w + 0.5)) if text not in ("", "\u200b") else w
    if len(_MEASURE_CACHE) > 20000:
        _MEASURE_CACHE.clear()
    _MEASURE_CACHE[key] = w
    return w


# ------------------------------------------------------------------ storage (the page's localStorage, mirrored)
def storage_get(key):
    return _storage.get(key)


def storage_set(key, value):
    _storage[key] = value
    send_command("storage", [key, value])


# ------------------------------------------------------------------ nodes: what the page shows
_next_id = [0]
nodes = {}                 # id -> the QWidget / QLayout / item the node is for
_ops = []                  # operations not yet sent
_sent_props = {}           # id -> {prop: last value sent}
_paint_dirty = {}          # id -> widget whose paintEvent must run before the next flush
_gl_dirty = {}             # id -> GL widget to draw
_pictures_sent = {}        # picture id -> version sent
_arrays = []               # binary arrays that go with this batch (GL buffers)
_geom_dirty = set()


def new_node(obj, kind):
    _next_id[0] += 1
    nid = _next_id[0]
    nodes[nid] = obj
    _ops.append(["new", nid, kind])
    _sent_props[nid] = {}
    return nid


def set_prop(nid, key, value):
    """Set one property of a node (sent only when it changed)."""
    if nid is None:
        return
    sent = _sent_props.get(nid)
    if sent is None:
        return
    if key in sent and sent[key] == value:
        return
    sent[key] = value
    _ops.append(["set", nid, key, value])


def place(nid, parent_id, index=-1):
    """Put a node into another (or at the top level when parent_id is None)."""
    _ops.append(["place", nid, parent_id, index])


def delete_node(nid):
    if nid in nodes:
        del nodes[nid]
        _sent_props.pop(nid, None)
        _paint_dirty.pop(nid, None)
        _gl_dirty.pop(nid, None)
        _ops.append(["del", nid])


def request_paint(w):
    if w._nid is not None:
        _paint_dirty[w._nid] = w


def request_gl(w):
    if w._nid is not None:
        _gl_dirty[w._nid] = w


def send_command(name, args=None):
    _ops.append(["cmd", name, args])


def add_op(op):
    """Something for the page that is new each time (a picture of the view), so not compared with the last one."""
    _ops.append(op)


def add_array(arr):
    """A binary array (numpy) sent with this batch; ops refer to it as {"@": index}."""
    _arrays.append(arr)
    return {"@": len(_arrays) - 1}


def picture_ref(pm):
    """A picture's id for the page, sending its definition first when the page hasn't got this version."""
    key = pm._pid
    ver = pm._version
    if _pictures_sent.get(key) != ver:
        _pictures_sent[key] = ver
        d = pm.defn()
        if "ops" in d:
            d["ops"] = _resolve_ops(d["ops"])
        _ops.append(["pic", key, d])
    return key


def _resolve_ops(ops):
    return ops


def icon_ref(icon, size=24):
    """An icon for the page: {"n": picture id, "d": …, "on": …} or None."""
    if icon is None or icon.isNull():
        return None
    d = icon.defn(size)
    return {k: picture_ref(v) for k, v in d.items() if v is not None and not v.isNull()} or None


# ------------------------------------------------------------------ actions, shortcuts, pdfs
import weakref

_actions = weakref.WeakSet()
_completers = weakref.WeakSet()
_shortcuts = weakref.WeakSet()
_pdfs = []


def register_action(a):
    _actions.add(a)


def register_shortcut(s):
    _shortcuts.add(s)


def register_pdf(w):
    _pdfs.append(weakref.ref(w))


# ------------------------------------------------------------------ the event loop
_posted = []
_timers = []
_quit = [False]
_depth = [0]
_in_flush = [False]


def post(fn):
    _posted.append(fn)


def add_timer(t):
    if t not in _timers:
        _timers.append(t)


def remove_timer(t):
    if t in _timers:
        _timers.remove(t)


def quit_app():
    _quit[0] = True


def _next_due():
    now = time.monotonic()
    due = [t._due for t in _timers if t._due is not None]
    if _posted or _paint_dirty or _gl_dirty:
        return 0
    if not due:
        return 1000
    return max(0, int((min(due) - now) * 1000))


def _fire_timers():
    now = time.monotonic()
    for t in list(_timers):
        if t._due is not None and t._due <= now + 0.0005:
            try:
                t._fire(now)
            except Exception:
                report_exception()


def _run_posted():
    n = 0
    while _posted and n < 1000:
        fn = _posted.pop(0)
        n += 1
        try:
            fn()
        except Exception:
            report_exception()


def report_exception():
    """An exception in an event handler: printed (as Qt does) and the loop goes on."""
    traceback.print_exc()
    sys.stderr.flush()


def loop_once(max_wait_ms=1000):
    _run_posted()
    _fire_timers()
    try:
        from . import dialogs
        dialogs.check_saved()
        persist_scan()
    except Exception:
        report_exception()
    flush()
    wait = min(_next_due(), max_wait_ms)
    events = _chan.wait(wait) if _chan is not None else []
    for ev in events:
        try:
            from . import dispatch
            dispatch.handle(ev)
        except Exception:
            report_exception()
    _run_posted()
    _fire_timers()


def run_until(cond):
    _depth[0] += 1
    try:
        while not cond() and not _quit[0]:
            loop_once()
    finally:
        _depth[0] -= 1


def run_app():
    run_until(lambda: False)
    return 0


def process_events():
    """QApplication.processEvents(): handle what is waiting, without blocking."""
    if _in_flush[0]:
        return
    _run_posted()
    _fire_timers()
    flush()
    events = _chan.wait(0) if _chan is not None else []
    for ev in events:
        try:
            from . import dispatch
            dispatch.handle(ev)
        except Exception:
            report_exception()
    flush()


def deliver(obj, ev):
    from . import dispatch
    return dispatch.deliver(obj, ev)


# ------------------------------------------------------------------ flushing changes to the page
def flush():
    if _in_flush[0]:
        return
    _in_flush[0] = True
    try:
        _flush_layouts()
        # painting can change more (pictures, sizes): paint first, then send everything
        for _ in range(3):
            if not _paint_dirty:
                break
            dirty = list(_paint_dirty.values())
            _paint_dirty.clear()
            for w in dirty:
                if w._nid is None or w._deleted:
                    continue
                try:
                    w._do_paint()
                except Exception:
                    report_exception()
        if _gl_dirty:
            dirty = list(_gl_dirty.values())
            _gl_dirty.clear()
            for w in dirty:
                if w._nid is None or w._deleted:
                    continue
                try:
                    w._do_gl()
                except Exception:
                    report_exception()
        if not _ops:
            return
        ops = list(_ops)
        _ops.clear()
        arrays = list(_arrays)
        _arrays.clear()
        if _chan is not None:
            _chan.post(json.dumps(ops, separators=(",", ":"), default=_json_default), arrays)
    finally:
        _in_flush[0] = False


def _json_default(o):
    if hasattr(o, "css"):
        return o.css()
    if hasattr(o, "tolist"):
        return o.tolist()
    if isinstance(o, (set, frozenset)):
        return list(o)
    if isinstance(o, bytes):
        return o.decode("latin-1")
    try:
        return float(o)
    except Exception:
        return str(o)


_layout_dirty = []


def layout_changed(lay):
    if lay not in _layout_dirty:
        _layout_dirty.append(lay)


def _flush_layouts():
    while _layout_dirty:
        lay = _layout_dirty.pop(0)
        try:
            lay._sync()
        except Exception:
            report_exception()


# ------------------------------------------------------------------ files kept in the browser
import os as _os

PERSIST_DIRS = ["/home/pyodide/Documents", "/home/pyodide/.local", "/home/pyodide/.config", "/home/pyodide/FreeShape"]
_persist_seen = {}
_persist_last = [0.0]


def send_file(path, data, download=False):
    """A file for the page to keep in the browser's storage (and, if asked, download to the computer)."""
    import numpy as np
    arr = np.frombuffer(bytes(data), dtype=np.uint8)
    _ops.append(["file", path, add_array(arr), bool(download)])
    try:
        _persist_seen[path] = _os.path.getmtime(path)
    except OSError:
        pass


def persist_scan(force=False):
    """Every few seconds: files FreeShape wrote or deleted in its folders go to (or leave) the browser's storage."""
    now = time.monotonic()
    if not force and now - _persist_last[0] < 3.0:
        return
    _persist_last[0] = now
    seen = set()
    for d in PERSIST_DIRS:
        if not _os.path.isdir(d):
            continue
        for root, _dirs, files in _os.walk(d):
            for n in files:
                p = _os.path.join(root, n)
                seen.add(p)
                try:
                    m = _os.path.getmtime(p)
                    size = _os.path.getsize(p)
                except OSError:
                    continue
                if _persist_seen.get(p) != m and size < 64 * 1024 * 1024:
                    with open(p, "rb") as fh:
                        send_file(p, fh.read())
                    _persist_seen[p] = m
    for p in [p for p in _persist_seen if p not in seen and any(p.startswith(d) for d in PERSIST_DIRS)]:
        del _persist_seen[p]
        send_command("fileDeleted", p)


def restore_files(files):
    """At start: the files the browser kept, written back where they were."""
    for path, data in files:
        try:
            _os.makedirs(_os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(data)
            _persist_seen[path] = _os.path.getmtime(path)
        except OSError:
            pass


# ------------------------------------------------------------------ pictures of the 3D view
_grab_serial = [0]


def gl_grab(widget, frame, w, h):
    """Have the page draw this GL frame w x h pixels and give it back as a PNG data URL (no flicker: it puts the
    view back as it was before the screen refreshes)."""
    _grab_serial[0] += 1
    serial = _grab_serial[0]
    set_prop(widget._nid, "glgrab", {"frame": frame, "w": int(w), "h": int(h), "serial": serial})
    return query("glgrabResult", [widget._nid, serial])


def pil_from_data_url(url):
    import base64 as _b64
    import io
    from PIL import Image
    if not url or ";base64," not in url:
        return None
    im = Image.open(io.BytesIO(_b64.b64decode(url.split(",", 1)[1])))
    im.load()
    return im


# ------------------------------------------------------------------ asking the page (a round trip)
def query(kind, args=None):
    """Ask the page something now (after sending what changed): sizes, positions."""
    flush()
    if _chan is None or not hasattr(_chan, "query"):
        return None
    try:
        return _chan.query(kind, args)
    except Exception:
        report_exception()
        return None
