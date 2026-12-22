"""Starts FreeShape in the worker: links the Qt stand-in to the page, then runs FreeShape's own main()."""
from __future__ import annotations

import json
import os
import sys
import types


class _Channel:
    """The page, as the bridge sees it (the JavaScript functions are in worker.js)."""

    def __init__(self):
        from js import fsWait, fsPost, fsQuery, fsMeasure      # noqa: F401
        self._wait, self._post, self._query, self._measure = fsWait, fsPost, fsQuery, fsMeasure

    def wait(self, ms):
        txt = self._wait(int(ms))
        return json.loads(txt) if txt else []

    def post(self, text, arrays):
        self._post(text, list(arrays))

    def query(self, kind, args):
        r = self._query(kind, json.dumps(args))
        return json.loads(r) if r else None

    def measure(self, text, font):
        return float(self._measure(text, font))


def _ocp_alias():
    """The browser build of OCP is one module: OCP.collections there is OCP.OCP.collections on the desktop."""
    import OCP
    if hasattr(OCP, "collections") and "OCP.OCP" not in sys.modules:
        inner = types.ModuleType("OCP.OCP")
        inner.collections = OCP.collections
        sys.modules["OCP.OCP"] = inner
        sys.modules["OCP.OCP.collections"] = OCP.collections
        if not hasattr(OCP, "__path__"):
            OCP.__path__ = []


DOWNLOAD = "https://github.com/richiewillmott/FreeShape/releases/latest"


def _about_with_download():
    """The browser version's About box: the desktop's, plus where to download the desktop program."""
    from .dialogs import QMessageBox
    plain = QMessageBox.about

    def about(parent, title, text):
        if "FreeShape" in str(title):
            text = str(text) + (f"<p>This is the browser version. <a href='{DOWNLOAD}'>Download FreeShape for "
                                "Windows, Mac or Linux</a> to use it offline.</p>")
        plain(parent, title, text)
    QMessageBox.about = staticmethod(about)


def _simulation_desktop_only():
    """Simulation meshes the part with gmsh, which has no build for the browser: the Simulation button says the
    desktop program has it, in place of the desktop's "pip install …" note."""
    from freeshape.ui import mainwindow
    MW = mainwindow.MainWindow
    plain = MW.toggle_simulation

    def toggle_simulation(self, kind=None):
        if self.mode == "simulation" or self.is_asm or self.is_dwg or self.doc is None:
            return plain(self, kind)
        try:
            import gmsh  # noqa: F401
        except ImportError:
            from .dialogs import QMessageBox
            self._sync_sim_buttons()
            box = QMessageBox(QMessageBox.Information, mainwindow.APP_NAME, "", QMessageBox.Ok, self)
            box.setTextFormat(1)                       # Qt.RichText
            box.setText(mainwindow.tr("Simulation is in the desktop program only: the browser version can't fill a "
                                      "part with the mesh it needs.") +
                        f"<p><a href='{DOWNLOAD}'>{mainwindow.tr('Download FreeShape for Windows, Mac or Linux')}"
                        "</a></p>")
            box.exec()
            return None
        return plain(self, kind)
    MW.toggle_simulation = toggle_simulation


def _timed(what, since):
    """Notes how long a step of the start took (worker.js prints them all once the window shows)."""
    import time
    from js import fsMark
    fsMark(f"{what} ({time.time() - since:.1f}s)")


def _note_shown():
    """The start's times go to the browser's console when the main window first shows."""
    from freeshape.ui import mainwindow
    MW = mainwindow.MainWindow
    plain = MW.show

    def show(self):
        MW.show = plain
        plain(self)
        from . import bridge
        bridge.flush()
        from js import fsReportTimes
        fsReportTimes()
    MW.show = show


def run(cfg):
    import time
    from . import bridge
    storage = dict(cfg.get("storage") or {})
    screen = tuple(cfg.get("screen") or (1280, 800))
    bridge.set_channel(_Channel(), screen=screen, dpr=float(cfg.get("dpr") or 1.0), storage=storage)
    t = time.time()
    _ocp_alias()                        # the longest step: OpenCascade sets itself up (thousands of classes)
    _timed("OpenCascade set up", t)
    os.environ.setdefault("FREESHAPE_NO_SPLASH", "1")
    os.environ.setdefault("FREESHAPE_NO_UPDATE_CHECK", "1")
    os.environ.setdefault("FREESHAPE_WEB", "1")
    os.environ.setdefault("FREESHAPE_NO_STEP_WORKER", "1")      # no processes in a browser: read STEP in-line
    _about_with_download()
    _simulation_desktop_only()
    sys.argv = ["freeshape"]
    t = time.time()
    from freeshape.__main__ import main
    from . import fastview
    fastview.install()                  # turning and zooming the view: only the camera is sent
    _note_shown()
    _timed("FreeShape's code loaded", t)
    try:
        main()
    except SystemExit:
        pass
