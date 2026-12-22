# FreeShape in a web browser

The whole FreeShape program — the same `freeshape/` code as the desktop version, unchanged — running in a web
browser: no install, nothing uploaded (your files stay in your browser and are downloaded when you save).

## Try it on this computer

```
python web/serve.py
```

then open <http://localhost:8800> in Chrome, Edge or Firefox. A start takes about 25 seconds. The first one also
downloads Python, numpy, scipy and OpenCascade (about 60 MB), which the page keeps in the browser's storage for
next time. Most of the rest is OpenCascade setting itself up (about 8 seconds). The browser's console shows how
long each step took.

## Put it on Netlify

`netlify.toml` (in the repository's top folder) says how: Netlify runs `python web/build_web.py`, which makes `_site/`,
and serves it with the two headers the page needs. Either connect the repository in Netlify (each push publishes it)
or run `python web/build_web.py` yourself and drag the `_site` folder onto Netlify's site.

## Put it on GitHub Pages

`.github/workflows/pages.yml` builds `_site/` and publishes it on every push to the main branch of
`freeshape/freeshape.github.io` (Settings → Pages → Source: GitHub Actions), at https://freeshape.github.io/. GitHub
Pages can't send the two headers, so the site's service worker (`sw.js`) adds them: on someone's first visit the
page reloads itself once for that. The same service worker keeps a copy of the site's files and, with
`manifest.webmanifest`, lets Chrome and Edge install FreeShape as an app.

The page counts visits with [GoatCounter](https://www.goatcounter.com): no cookies and no personal data. It uses the
same account as Wirely's site, with the site's name in front of each page so the two don't mix. Visits from this
computer (localhost) aren't counted.

## Bring it up to date with FreeShape

Commit and push FreeShape, then double-click `Update website.bat` in this repository's top folder (with the FreeShape
folder next to it). It merges FreeShape's changes in, builds the site, opens every feature dialog on the stand-in, and
asks before publishing. If something is wrong, or you say no, the merge is undone. This repository's `README.md` and
`.github` are always kept as they are here. Change the program itself (`freeshape/`) only in FreeShape.

## How it works

FreeShape is a Qt program. A browser has no Qt, so `web/py/` stands in for it:

* `PySide6/` and `OpenGL/` are stand-in packages: `import PySide6.QtWidgets` finds `qtweb`, a Qt written in plain Python.
* `qtweb/bridge.py` runs Qt's event loop in a Web Worker (`worker.js`, with [Pyodide](https://pyodide.org)). Clicks
  and keys arrive through shared memory, so `dialog.exec()` waits for an answer exactly as on the desktop.
* Widgets are shown by the page as HTML (`ui.js`, `ui.css`): layouts become CSS flexbox / grid, and FreeShape's Qt
  stylesheets are turned into CSS (`qtweb/qss.py`), with Qt's precedence kept by CSS cascade layers.
* What FreeShape paints itself — icons, the view cube, the feature list's rows, custom widgets — is recorded by the
  stand-in QPainter and replayed on canvases (`paint.js`), so it looks the same.
* The 3D view's OpenGL calls are recorded (`qtweb/glshim.py`) and replayed on WebGL2 (`viewer.js`).
* While the view only turns, moves or zooms, just the camera and the 2D overlay are sent, and the page draws the scene
  it already has (`qtweb/fastview.py`, `glcam` in `ui.js`).
* Drawings exported as PDF are written by `qtweb/pdf.py`; files are kept in the browser (IndexedDB) by `main.js`.

## Checking the stand-in without a browser

```
.venv/Scripts/python web/tools/smoke_desktop.py --exercise
```

builds the main window on the stand-in in ordinary Python, opens every feature's dialog, and lists anything that
fails or that the stand-in doesn't have yet ("not implemented").

## Not there (yet)

* Simulation: gmsh, which fills a part with its mesh, has no build for this browser Python yet. The Simulation button
  says so and links to the desktop download.
* Safari (it lacks the header setting the page uses to load Python from a public server).
