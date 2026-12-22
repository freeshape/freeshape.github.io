"""Run FreeShape's main window on the Qt stand-in (web/py) in ordinary Python, with a fake page, to find what the
stand-in is missing before trying it in a browser.

    .venv/Scripts/python web/tools/smoke_desktop.py [--steps N] [--open examples/bracket.fshape]
        --exercise   open every feature's dialog
        --actions    trigger every menu command and toolbar button (Part Studio, Assembly, Drawing)
"""
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "web", "py"), ROOT]
os.environ.setdefault("FREESHAPE_NO_SPLASH", "1")
os.environ.setdefault("FREESHAPE_NO_UPDATE_CHECK", "1")
os.environ.setdefault("FREESHAPE_NO_RECOVERY", "1")


class FakeChannel:
    """Stands in for the page: lays nothing out, but answers size questions with plausible numbers."""

    def __init__(self):
        self.sent = 0
        self.ops = 0
        self.kinds = {}
        self.events = []
        self.modals = []          # (class, title) of modal dialogs answered
        self.quiet = False
        self.deadline = 0          # a command running past this is stopped (it waits for a page that isn't there)

    def wait(self, ms):
        if self.deadline and time.time() > self.deadline:
            self.deadline = 0
            raise TimeoutError("waited over 5 s for the page (a file chooser or another page answer)")
        ev, self.events = self.events, []
        # nobody to click: a modal dialog or menu that waits is answered at once (and noted)
        from qtweb import dispatch
        from qtweb.menus import QMenu
        m = dispatch.modal_top()
        if m is not None and getattr(m, "_in_exec", False):
            texts = [getattr(x, "_text", "") for x in m.findChildren(object) if getattr(x, "_text", "")]
            if not self.quiet:
                print(f"   (dismissed {type(m).__name__}: {' / '.join(t for t in texts[:2] if isinstance(t, str))[:120]})")
            self.modals.append((type(m).__name__, m.windowTitle() if hasattr(m, "windowTitle") else ""))
            m.reject()
        if QMenu._open:
            QMenu._open[-1]._picked(None)
        if getattr(self, "_upload_wait", False):
            pass
        return ev

    def post(self, text, arrays):
        ops = json.loads(text)
        self.sent += 1
        self.ops += len(ops)
        for o in ops:
            if o[0] == "new":
                self.kinds[o[2]] = self.kinds.get(o[2], 0) + 1

    def query(self, kind, args):
        if kind == "geom":
            return [0, 0, 800, 600, 0, 0]
        if kind == "hint":
            return [100, 30]
        return None

    def measure(self, text, font):
        return None


FEATURES = ("extrude revolve sweep loft thicken fillet chamfer draft shell hole thread rib boolean split move mirror "
            "linear_pattern circular_pattern curve_pattern point_pattern plane helix offset_surface fill "
            "constrained_surface delete_face move_face delete_part compound enclose bounding_box explode_part "
            "mate_connector measure_value derived sm_base sm_convert sm_flange sm_hem sm_jog sm_tab frame "
            "frame_trim end_cap gusset cut_list tag_profile").split()


def exercise(w, bridge):
    """Open what a user opens: a Part Studio, every feature's dialog (then Cancel), a sketch, the menus."""
    failures = []

    def step(name, fn):
        try:
            fn()
            for _ in range(3):
                bridge.loop_once(0)
        except Exception:
            failures.append((name, traceback.format_exc(limit=-6)))

    real_report = bridge.report_exception

    def caught():
        failures.append((current[0], traceback.format_exc(limit=-6)))
    bridge.report_exception = caught
    current = ["new studio"]
    step("new studio", w._home_new_studio)
    for f in FEATURES:
        current[0] = f
        step(f"open {f}", lambda f=f: w.start_feature(f))
        dlg = getattr(w, "dialog", None)
        if dlg is not None and hasattr(type(dlg), "reject"):
            step(f"cancel {f}", lambda d=dlg: d.reject())
    current[0] = "sketch"
    step("sketch", lambda: w.start_sketch() if hasattr(w, "start_sketch") else None)
    dlg = getattr(w, "dialog", None)
    if dlg is not None and hasattr(type(dlg), "reject"):
        step("cancel sketch", dlg.reject)
    bridge.report_exception = real_report
    print(f"exercised: {len(FEATURES)} feature dialogs; problems: {len(failures)}")
    seen = set()
    for name, tb in failures:
        last = tb.strip().splitlines()[-1]
        if last in seen:
            continue
        seen.add(last)
        print(f"--- {name}\n{tb}")


SKIP_ACTIONS = ("quit", "exit", "restart", "close", "new window", "check for updates", "report a problem",
                "website", "github", "donate")


def _texts(w):
    from PySide6.QtWidgets import QLabel, QAbstractButton
    out = []
    for c in w.findChildren(object):
        if isinstance(c, (QLabel, QAbstractButton)):
            t = c.text() if hasattr(c, "text") else ""
            if t:
                out.append(t)
    return out


def exercise_actions(w, bridge, ch):
    """Every menu command and toolbar button, in a Part Studio, an Assembly and a Drawing: triggered, whatever window
    it opens drawn and closed, every error noted. (File choosers and quitting are left out.)"""
    from PySide6.QtWidgets import QApplication, QAbstractButton, QWidget
    from PySide6.QtGui import QAction
    from qtweb import dispatch
    failures, windows, waits = [], [], []
    current = [""]
    real_report = bridge.report_exception

    def caught():
        failures.append((current[0], traceback.format_exc(limit=-8)))
    bridge.report_exception = caught

    def settle():
        for _ in range(3):
            bridge.loop_once(0)

    def tidy():
        """Close what the last command left open (non-modal windows, a feature dialog, a tool)."""
        for top in list(QApplication.topLevelWidgets()):
            if top is not w and top.isVisible() and isinstance(top, QWidget):
                windows.append((current[0], type(top).__name__, top.windowTitle() if hasattr(top, "windowTitle") else ""))
                try:
                    top.close()
                except Exception:
                    caught()
        for c in w.findChildren(QWidget):
            if c.isWindow() and c.isVisible() and c is not w:
                windows.append((current[0], type(c).__name__, c.windowTitle()))
                try:
                    c.close()
                except Exception:
                    caught()
        dlg = getattr(w, "dialog", None)
        if dlg is not None and hasattr(type(dlg), "reject"):
            try:
                dlg.reject()
            except Exception:
                caught()
        try:
            if getattr(w, "mode", "idle") not in ("idle",) and hasattr(w, "_escape"):
                w._escape()
            if getattr(w, "mode", "idle") == "sketch" and hasattr(w, "finish_sketch"):
                w.finish_sketch()
        except Exception:
            caught()
        settle()

    def run(label, fn):
        current[0] = label
        print("  >", label, flush=True)
        n0 = len(failures)
        ch.deadline = time.time() + 5
        try:
            fn()
            settle()
        except TimeoutError:
            waits.append(label)
        except Exception:
            failures.append((label, traceback.format_exc(limit=-8)))
        ch.deadline = 0
        if ch.modals:
            windows.extend((label, k, t) for k, t in ch.modals)
            ch.modals.clear()
        tidy()
        return len(failures) == n0

    contexts = [
        ("Part Studio", lambda: w.open_file(os.path.join(ROOT, "examples", "bracket.fshape")) if hasattr(w, "open_file")
         else w._home_new_studio()),
        ("Assembly", w.new_assembly),
        ("Drawing", w.new_drawing),
    ]
    count = 0
    for ctx, enter in contexts:
        run(f"[{ctx}] enter", enter)
        done = set()
        acts = [a for a in w.findChildren(QAction)]
        for m in w.findChildren(object):
            if hasattr(m, "actions") and type(m).__name__ in ("QMenu", "QMenuBar", "QToolBar"):
                try:
                    acts.extend(m.actions())
                except Exception:
                    pass
        for a in acts:
            t = (a.text() or "").replace("&", "").strip()
            if not t or id(a) in done or a.isSeparator() or not a.isEnabled() or a.menu() is not None:
                continue
            done.add(id(a))
            if any(k in t.lower() for k in SKIP_ACTIONS):
                continue
            count += 1
            run(f"[{ctx}] menu: {t}", a.trigger)
            if a.isCheckable() and a.isChecked() != a.isChecked():
                pass
        for b in w.findChildren(QAbstractButton):
            if not b.isVisible() or not b.isEnabled() or type(b).__name__ in ("QCheckBox", "QRadioButton"):
                continue
            t = (b.text() or b.toolTip() or type(b).__name__).replace("&", "").strip()
            if any(k in t.lower() for k in SKIP_ACTIONS) or id(b) in done:
                continue
            done.add(id(b))
            count += 1
            run(f"[{ctx}] button: {t[:60]}", b.click)
    bridge.report_exception = real_report
    print(f"triggered: {count} commands; problems: {len(failures)}")
    seen = set()
    for name, tb in failures:
        last = tb.strip().splitlines()[-1]
        if last in seen:
            continue
        seen.add(last)
        print(f"--- {name}\n{tb}")
    print(f"waited for the page (file choosers etc., check by hand): {len(waits)}")
    for label in waits:
        print("   ", label)
    print("windows opened:")
    for label, kind, title in windows:
        print(f"   {label}  ->  {kind} {title!r}")


def main():
    steps = 30
    open_path = None
    a = sys.argv[1:]
    if "--steps" in a:
        steps = int(a[a.index("--steps") + 1])
    if "--open" in a:
        open_path = a[a.index("--open") + 1]
    from qtweb import bridge, core
    ch = FakeChannel()
    bridge.set_channel(ch, screen=(1600, 900), dpr=1.0)
    import PySide6
    assert getattr(PySide6, "_qtweb", False), "the stand-in PySide6 must come first"
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv)
    from freeshape import i18n
    i18n.install(app)
    t = time.time()
    from freeshape.ui.mainwindow import MainWindow
    from qtweb import fastview
    fastview.install()                             # as boot.py does in the browser
    print(f"imported in {time.time() - t:.1f}s")
    t = time.time()
    w = MainWindow(open_path)
    w.show()
    print(f"main window built in {time.time() - t:.1f}s")
    for _ in range(steps):
        bridge.loop_once(10)
    if "--exercise" in a:
        exercise(w, bridge)
    if "--actions" in a:
        ch.quiet = True
        exercise_actions(w, bridge, ch)
    print(f"batches sent: {ch.sent}, ops: {ch.ops}, nodes by kind: {ch.kinds}")
    print(f"not implemented ({len(core._MISSING_LOG)}):")
    for m in sorted(core._MISSING_LOG):
        print("   ", m)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        pass
    except Exception:
        traceback.print_exc()
