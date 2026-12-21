"""Builds the browser version of FreeShape into a folder any static web host can serve (Netlify: see netlify.toml).

    python web/build_web.py              # -> _site/

What goes in the folder:
  index.html, main.js, worker.js, ui.js, paint.js, viewer.js, ui.css   the page
  app.zip       FreeShape's Python code (freeshape/) and the Qt stand-in (web/py/), unpacked by the worker
  favicon.png   the tab icon
  _headers      the two headers the page needs (Netlify reads this file; netlify.toml says the same)

Python itself (Pyodide), numpy, scipy and OpenCascade (OCP.wasm) load from public servers (jsDelivr and PyPI) the
first time; the worker keeps them in the browser's storage, so later visits download nothing. app.zip carries
FreeShape compiled for the browser's Python (3.14) as well, so the browser doesn't compile it on every start. The
desktop program is not changed by any of this.
"""
from __future__ import annotations

import io
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATIC = ["index.html", "main.js", "worker.js", "ui.js", "paint.js", "viewer.js", "ui.css", "sw.js", "manifest.webmanifest",
          "icons/freeshape-192.png", "icons/freeshape-512.png"]
HEADERS = """/*
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Embedder-Policy: credentialless
/app.zip
  Cache-Control: no-cache
/*.js
  Cache-Control: no-cache
"""


PYODIDE_PYTHON = (3, 14)      # the Python in the Pyodide the worker loads (worker.js: PYODIDE_VERSION)


def _pyc(source: bytes, arcname: str):
    """The file compiled the way Python's importer stores it, for the browser to use instead of compiling it on
    every start. Only when this Python is the browser's version (otherwise the browser compiles as before). The
    .pyc is "unchecked": it is used whatever the date the zip gives the .py beside it."""
    if sys.version_info[:2] != PYODIDE_PYTHON:
        return None
    import importlib.util
    from importlib import _bootstrap_external as be
    try:
        code = compile(source, "/home/pyodide/app/" + arcname, "exec", dont_inherit=True)
    except SyntaxError:
        return None
    return be._code_to_hash_pyc(code, importlib.util.source_hash(source), checked=False)


def app_zip(path, compresslevel=9):
    """freeshape/ and web/py/ as one zip (what the worker unpacks), each .py with its compiled .pyc."""
    import importlib.util
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=compresslevel) as z:
        for top, arc_top in ((os.path.join(ROOT, "freeshape"), "freeshape"), (os.path.join(HERE, "py"), "web/py")):
            for r, dirs, files in os.walk(top):
                dirs[:] = [d for d in dirs if d != "__pycache__"]
                for f in sorted(files):
                    if f.endswith((".pyc", ".pyo", ".ts")):          # (.ts: translators' sources; the app reads .qm)
                        continue
                    full = os.path.join(r, f)
                    arc = os.path.join(arc_top, os.path.relpath(full, top)).replace("\\", "/")
                    z.write(full, arc)
                    if f.endswith(".py"):
                        with open(full, "rb") as fh:
                            pyc = _pyc(fh.read(), arc)
                        if pyc is not None:
                            z.writestr(importlib.util.cache_from_source(arc).replace("\\", "/"), pyc)


def build(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    for name in STATIC:
        os.makedirs(os.path.dirname(os.path.join(out, name)), exist_ok=True)
        shutil.copy2(os.path.join(HERE, name), os.path.join(out, name))
    open(os.path.join(out, ".nojekyll"), "w").close()        # GitHub Pages: serve the files as they are
    logo = os.path.join(ROOT, "freeshape", "assets", "logo_32.png")
    if os.path.exists(logo):
        shutil.copy2(logo, os.path.join(out, "favicon.png"))
    app_zip(os.path.join(out, "app.zip"))
    with open(os.path.join(out, "_headers"), "w", encoding="utf-8") as fh:
        fh.write(HEADERS)
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _d, fs in os.walk(out) for f in fs)
    print(f"built {out} ({size / 1e6:.1f} MB)")


if __name__ == "__main__":
    build(os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(ROOT, "_site"))
