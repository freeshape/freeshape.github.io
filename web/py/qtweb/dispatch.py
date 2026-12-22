"""What the user does on the page, turned into Qt events and delivered as Qt would: event filters first, mouse and
key events passed up to the parent while ignored, shortcuts before key presses, modal dialogs blocking the rest."""
from __future__ import annotations

import base64
import time

from . import bridge
from .core import Qt, Flag, QEvent, QPoint, QPointF, QCoreApplication, missing
from .gui import (QMouseEvent, QWheelEvent, QKeyEvent, QFocusEvent, QContextMenuEvent, QEnterEvent,
                  QNativeGestureEvent, QHelpEvent, QKeySequence)

_focus = [None]
_modal = []
_mods = [0]
_buttons = [0]
_grab = [None]          # the widget that got the press gets the moves and the release (Qt's implicit grab)


def focus_widget():
    w = _focus[0]
    if w is not None and (w._deleted or not w.isVisible()):
        _focus[0] = None
        return None
    return w


def set_focus(w, reason=7):
    old = _focus[0]
    if w is old:
        return
    _focus[0] = w
    if old is not None and not old._deleted:
        deliver(old, QFocusEvent(QEvent.FocusOut, reason))
    if w is not None:
        bridge.send_command("focus", w._nid)
        deliver(w, QFocusEvent(QEvent.FocusIn, reason))
    from .widgets import QApplication
    app = QApplication.instance()
    if app is not None:
        app.focusChanged.emit(old, w)


def push_modal(w):
    if w not in _modal:
        _modal.append(w)


def pop_modal(w):
    if w in _modal:
        _modal.remove(w)


def modal_top():
    while _modal and (_modal[-1]._deleted or not _modal[-1].isVisible()):
        _modal.pop()
    return _modal[-1] if _modal else None


def popup_top():
    from .menus import QMenu
    return QMenu._open[-1] if QMenu._open else None


_popups = []          # widgets shown as Qt.Popup windows (menus are the page's): the newest open one has the keys


def note_popup(w, shown):
    if w in _popups:
        _popups.remove(w)
    if shown:
        _popups.append(w)


def widget_popup():
    """The open Qt.Popup window, if any: as in Qt, it takes the keyboard and a click outside closes it."""
    while _popups and (_popups[-1]._deleted or not _popups[-1].isVisible()):
        _popups.pop()
    return _popups[-1] if _popups else None


def _outside_popup(w):
    """A press outside the open popup closes it (and goes no further, as in Qt). True when that happened."""
    p = widget_popup()
    if p is None or w is None or p is w or p.isAncestorOf(w):
        return False
    p.close()
    return True


def active_window():
    m = modal_top()
    if m is not None:
        return m
    from .widgets import QApplication
    for w in reversed(QApplication.topLevelWidgets()):
        if w.isVisible() and w._window_kind() == "window":
            return w
    return None


def mods_now():
    return _mods[0]


def buttons_now():
    return _buttons[0]


def _blocked(w):
    """A modal dialog is open and w isn't in it."""
    m = modal_top()
    if m is None or w is None:
        return False
    return not (m is w or m.isAncestorOf(w) or _in_popup(w))


def _in_popup(w):
    win = w.window()
    return win is not None and win._window_kind() in ("popup", "tooltip")


# ------------------------------------------------------------------ delivering
def deliver(obj, ev):
    """QCoreApplication::notify: application event filters, the object's filters, then obj.event(ev)."""
    for f in list(QCoreApplication._filters_global):
        try:
            if f.eventFilter(obj, ev):
                return True
        except Exception:
            bridge.report_exception()
    for f in list(getattr(obj, "_filters", [])):
        try:
            if f.eventFilter(obj, ev):
                return True
        except Exception:
            bridge.report_exception()
    try:
        r = obj.event(ev)
    except Exception:
        bridge.report_exception()
        return True
    return bool(r) if r is not None else True


def _propagate(w, make_event, local):
    """Deliver to w; while the event is ignored, to its parents (positions mapped), as Qt does."""
    from .widgets import QWidget
    x, y = local
    cur = w
    while cur is not None:
        ev = make_event(cur, x, y)
        ev.accept()
        done = deliver(cur, ev)
        if ev.isAccepted() and done is not False:
            return cur
        if cur.isWindow() or Qt.WA_NoMousePropagation in cur._attrs:
            return None
        par = cur.parentWidget()
        if par is None:
            return None
        g = cur._geom
        x, y = x + g.x(), y + g.y()
        cur = par
    return None


def _mods_of(ev):
    m = 0
    if ev.get("shift"):
        m |= int(Qt.ShiftModifier)
    if ev.get("ctrl"):
        m |= int(Qt.ControlModifier)
    if ev.get("alt"):
        m |= int(Qt.AltModifier)
    if ev.get("meta"):
        m |= int(Qt.MetaModifier)
    return m


_BTN = {0: int(Qt.LeftButton), 1: int(Qt.MiddleButton), 2: int(Qt.RightButton), 3: int(Qt.BackButton), 4: int(Qt.ForwardButton)}


def _buttons_of(mask):
    out = 0
    if mask & 1:
        out |= int(Qt.LeftButton)
    if mask & 2:
        out |= int(Qt.RightButton)
    if mask & 4:
        out |= int(Qt.MiddleButton)
    return out


# ------------------------------------------------------------------ handling page events
def handle(ev):
    t = ev.get("t")
    fn = _HANDLERS.get(t)
    if fn is None:
        missing(f"page event {t}")
        return
    fn(ev)


def _w(ev):
    return bridge.nodes.get(ev.get("id"))


def _on_geom(ev):
    for nid, x, y, w, h in ev["items"]:
        wd = bridge.nodes.get(nid)
        if wd is not None and hasattr(wd, "_geom_update") and not wd._deleted:
            wd._geom_update(int(x), int(y), int(w), int(h))


def _on_screen(ev):
    bridge._screen[:] = [int(ev["w"]), int(ev["h"])]
    bridge._dpr[0] = float(ev.get("dpr", 1.0))


def _on_mouse(ev):
    w = _w(ev)
    if ev["k"] in ("move", "leave") and not ev.get("bs") and hasattr(w, "_hovering"):
        w._hovering = True
        try:
            _mouse(ev)
        finally:
            w._hovering = False
    else:
        _mouse(ev)


def _mouse(ev):
    w = _w(ev)
    _mods[0] = _mods_of(ev)
    _buttons[0] = _buttons_of(ev.get("bs", 0))
    if ev.get("gx") is not None:
        bridge._mouse[:] = [int(ev["gx"]), int(ev["gy"])]
    k = ev["k"]
    if w is None or w._deleted:
        return
    if _blocked(w) and k in ("press", "dbl", "release", "wheel"):
        return
    if k in ("press", "dbl") and _outside_popup(w):
        return
    x, y = float(ev.get("x", 0)), float(ev.get("y", 0))
    gx, gy = float(ev.get("gx", x)), float(ev.get("gy", y))
    mods = _mods[0]
    button = _BTN.get(ev.get("b", 0), 0)
    buttons = _buttons[0]
    if k == "press":
        if w.focusPolicy() and int(w.focusPolicy()) & int(Qt.ClickFocus):
            set_focus(w, Qt.MouseFocusReason)
        else:
            f = w
            while f is not None and not (int(f.focusPolicy()) & int(Qt.ClickFocus)):
                f = f.parentWidget() if not f.isWindow() else None
            if f is not None:
                set_focus(f, Qt.MouseFocusReason)
        got = _propagate(w, lambda cur, xx, yy: QMouseEvent(QEvent.MouseButtonPress, QPointF(xx, yy), QPointF(gx, gy),
                                                            button, buttons, mods), (x, y))
        _grab[0] = got
    elif k == "release":
        target = _grab[0] if _grab[0] is not None and not _grab[0]._deleted else w
        if target is not w and target is not None:
            p = target.mapFromGlobal(QPoint(int(gx), int(gy)))
            x, y = p.x() + (x - int(x)), p.y() + (y - int(y))
        _grab[0] = None
        _propagate(target, lambda cur, xx, yy: QMouseEvent(QEvent.MouseButtonRelease, QPointF(xx, yy), QPointF(gx, gy),
                                                           button, buttons, mods), (x, y))
    elif k == "dbl":
        _propagate(w, lambda cur, xx, yy: QMouseEvent(QEvent.MouseButtonDblClick, QPointF(xx, yy), QPointF(gx, gy),
                                                      button, buttons, mods), (x, y))
    elif k == "move":
        target = _grab[0] if buttons and _grab[0] is not None and not _grab[0]._deleted else w
        if target is not w:
            p = target.mapFromGlobal(QPoint(int(gx), int(gy)))
            x, y = float(p.x()), float(p.y())
        if not buttons and not target._tracking:
            return
        _propagate(target, lambda cur, xx, yy: QMouseEvent(QEvent.MouseMove, QPointF(xx, yy), QPointF(gx, gy),
                                                           0, buttons, mods), (x, y))
    elif k == "wheel":
        dx, dy = float(ev.get("dx", 0)), float(ev.get("dy", 0))
        # the browser's deltas (pixels, down is +) as Qt's (1/8 degree, a notch is 120, up is +)
        ang = QPoint(int(-dx * 1.2), int(-dy * 1.2)) if ev.get("mode", 0) == 0 else QPoint(int(-dx * 40), int(-dy * 40))
        pix = QPoint(int(-dx), int(-dy)) if ev.get("touchpad") else QPoint()
        _propagate(w, lambda cur, xx, yy: QWheelEvent(QPointF(xx, yy), QPointF(gx, gy), pix, ang, buttons, mods), (x, y))
    elif k == "enter":
        deliver(w, QEnterEvent(QEvent.Enter, QPointF(x, y), QPointF(gx, gy), 0, buttons, mods))
    elif k == "leave":
        from .gui import _EventBase
        deliver(w, _EventBase(QEvent.Leave))
    elif k == "ctx":
        if int(w.contextMenuPolicy()) == int(Qt.NoContextMenu):
            return
        _propagate(w, lambda cur, xx, yy: QContextMenuEvent(0, QPoint(int(xx), int(yy)), QPoint(int(gx), int(gy)), mods), (x, y))
    elif k == "pinch":
        deliver(w, QNativeGestureEvent(Qt.ZoomNativeGesture, QPointF(x, y), float(ev.get("v", 0))))
    elif k == "tip":
        deliver(w, QHelpEvent(QEvent.ToolTip, QPoint(int(x), int(y)), QPoint(int(gx), int(gy))))


_KEYMAP = {"Escape": Qt.Key_Escape, "Tab": Qt.Key_Tab, "Backspace": Qt.Key_Backspace, "Enter": Qt.Key_Return,
           "Insert": Qt.Key_Insert, "Delete": Qt.Key_Delete, "Pause": Qt.Key_Pause, "Home": Qt.Key_Home,
           "End": Qt.Key_End, "ArrowLeft": Qt.Key_Left, "ArrowUp": Qt.Key_Up, "ArrowRight": Qt.Key_Right,
           "ArrowDown": Qt.Key_Down, "PageUp": Qt.Key_PageUp, "PageDown": Qt.Key_PageDown, "Shift": Qt.Key_Shift,
           "Control": Qt.Key_Control, "Meta": Qt.Key_Meta, "Alt": Qt.Key_Alt, "CapsLock": Qt.Key_CapsLock,
           " ": Qt.Key_Space, **{f"F{i}": int(Qt.Key_F1) + i - 1 for i in range(1, 13)}}


def _qt_key(ev):
    k = ev.get("key", "")
    if k in _KEYMAP:
        v = int(_KEYMAP[k])
        if v == int(Qt.Key_Tab) and ev.get("shift"):
            v = int(Qt.Key_Backtab)
        if k == "Enter" and ev.get("numpad"):
            v = int(Qt.Key_Enter)
        return v
    code = ev.get("code", "")
    if code.startswith("Key") and len(code) == 4:
        return ord(code[3])
    if code.startswith("Digit") and len(code) == 6:
        return ord(code[5])
    if len(k) == 1:
        return ord(k.upper())
    return int(Qt.Key_unknown)


def _shortcut_target(combo, w):
    """The QAction / QShortcut a key combination triggers, with Qt's contexts (window, application, widget)."""
    from .gui import QAction, QShortcut
    from .widgets import QWidget
    win = w.window() if w is not None else active_window()
    hits = []
    for a in list(bridge._actions):
        if not a._shortcuts or not a.isEnabled():
            continue
        if not any(s._keys and s._keys[0] == combo for s in a._shortcuts):
            continue
        owners = [o for o in _action_owners(a) if isinstance(o, QWidget)]
        ctx = int(a._ctx)
        if ctx == int(Qt.ApplicationShortcut):
            hits.append(a)
        elif any(o.isVisible() and (o.window() is win or _in_popup(o)) and (ctx != 0 or (w is not None and o.isAncestorOf(w)))
                 for o in owners):
            hits.append(a)
    for s in list(bridge._shortcuts):
        if not s._enabled or not s._key._keys or s._key._keys[0] != combo:
            continue
        par = s.parent()
        if par is None or not isinstance(par, QWidget):
            continue
        ctx = int(s._ctx)
        if ctx == int(Qt.ApplicationShortcut) or (par.isVisible() and par.window() is win and
                                                   (ctx in (1, 2) or (w is not None and (par is w or par.isAncestorOf(w))))):
            hits.append(s)
    return hits


def _action_owners(a):
    from .widgets import QWidget
    out = []
    p = a.parent()
    if isinstance(p, QWidget):
        out.append(p)
    for w in list(bridge.nodes.values()):
        if isinstance(w, QWidget) and a in getattr(w, "_actions", ()):
            out.append(w)
    return out


_EDIT_KEYS = {int(Qt.Key_Backspace), int(Qt.Key_Delete), int(Qt.Key_Left), int(Qt.Key_Right), int(Qt.Key_Home),
              int(Qt.Key_End), int(Qt.Key_Space)}


def _on_key(ev):
    _mods[0] = _mods_of(ev)
    w = _w(ev) or focus_widget() or active_window()
    p = widget_popup()
    if p is not None and not (w is p or (w is not None and p.isAncestorOf(w))):
        f = focus_widget()
        w = f if f is not None and (f is p or p.isAncestorOf(f)) else p
    if w is None:
        return
    if _blocked(w):
        w = modal_top()
    key = _qt_key(ev)
    mods = _mods[0]
    if mods & int(Qt.ShiftModifier) and key == int(Qt.Key_Backtab):
        pass
    text = ev.get("text", "") if not (mods & (int(Qt.ControlModifier) | int(Qt.AltModifier))) else ""
    t = QEvent.KeyPress if ev["k"] == "down" else QEvent.KeyRelease
    in_text = bool(ev.get("inText"))
    if t == QEvent.KeyPress:
        # ShortcutOverride: text boxes keep typing keys and their editing keys for themselves
        typing = in_text and ((len(text) == 1 and not (mods & int(Qt.ControlModifier))) or key in _EDIT_KEYS or
                              (mods & int(Qt.ControlModifier) and key in (ord("A"), ord("C"), ord("V"), ord("X"), ord("Z"), ord("Y"))))
        if not typing and key not in (int(Qt.Key_Shift), int(Qt.Key_Control), int(Qt.Key_Alt), int(Qt.Key_Meta)):
            ovr = QKeyEvent(QEvent.ShortcutOverride, key, mods, text, bool(ev.get("rep")))
            ovr.ignore()
            deliver(w, ovr)
            if not ovr.isAccepted():
                combo = (mods & 0x7E000000) | key
                hits = _shortcut_target(combo, w)
                if hits:
                    from .gui import QAction
                    h = hits[0]
                    if isinstance(h, QAction):
                        h.trigger()
                    else:
                        h.activated.emit()
                    return
    cur = w
    while cur is not None:
        e = QKeyEvent(t, key, mods, text, bool(ev.get("rep")))
        e.accept()
        deliver(cur, e)
        if e.isAccepted():
            return
        if cur.isWindow():
            break
        cur = cur.parentWidget()


def _on_click(ev):
    w = _w(ev)
    if w is None or _blocked(w) or _outside_popup(w):
        return
    if ev.get("part") == "menu":
        w._menu_arrow_clicked()
        return
    w.click()


def _on_toggle(ev):
    w = _w(ev)
    if w is not None and not _blocked(w) and not _outside_popup(w):
        w.click()


def _on_text(ev):
    w = _w(ev)
    if w is None:
        return
    from .controls import QComboBox, QAbstractSpinBox
    v = ev.get("v", "")
    if isinstance(w, QComboBox):
        w._user_edit(v)
    elif isinstance(w, QAbstractSpinBox):
        w._user_text(v, commit=False)
    else:
        w._user_text(v)


def _on_return(ev):
    w = _w(ev)
    if w is None:
        return
    from .controls import QLineEdit, QComboBox, QAbstractSpinBox
    if isinstance(w, QAbstractSpinBox):
        w._user_text(ev.get("v", w._shown_text()), commit=True)
        w._line.returnPressed.emit()
        w.editingFinished.emit()
    elif isinstance(w, QComboBox):
        if w._line is not None:
            w._line.returnPressed.emit()
            w._line.editingFinished.emit()
        t = w._edit_text
        if t and w.findText(t) < 0 and w._editable:
            pass
        w.activated.emit(w.currentIndex())
        w.textActivated.emit(t)
    elif isinstance(w, QLineEdit):
        w.returnPressed.emit()
        w.editingFinished.emit()


def _on_blur(ev):
    w = _w(ev)
    if w is None:
        return
    from .controls import QLineEdit, QAbstractSpinBox, QComboBox
    if isinstance(w, QAbstractSpinBox):
        if getattr(w, "_typed", None) is not None:
            w._user_text(w._typed, commit=True)
        w._line.editingFinished.emit()
        w.editingFinished.emit()
    elif isinstance(w, QLineEdit):
        if w._modified or ev.get("changed"):
            w.editingFinished.emit()
            w._modified = False
    elif isinstance(w, QComboBox) and w._line is not None:
        w._line.editingFinished.emit()
    if focus_widget() is w and not ev.get("keep"):
        pass


def _on_focus(ev):
    w = _w(ev)
    if w is not None and not w._deleted and focus_widget() is not w:
        set_focus(w, Qt.MouseFocusReason if ev.get("mouse") else Qt.TabFocusReason)


def _on_combo(ev):
    w = _w(ev)
    if w is not None and not _blocked(w):
        w._user_pick(int(ev["i"]))


def _on_spin(ev):
    w = _w(ev)
    if w is not None and not w._ro:
        w.stepBy(int(ev["d"]))


def _on_slider(ev):
    w = _w(ev)
    if w is not None:
        w._from_page_drag(ev["v"], ev.get("phase", "move"))


def _on_scroll(ev):
    w = _w(ev)
    if w is not None and hasattr(w, "_scrolled"):
        w._scrolled(ev["x"], ev["y"], ev.get("mx", 0), ev.get("my", 0), ev.get("pw", 0), ev.get("ph", 0))


def _on_tab(ev):
    w = _w(ev)
    if w is None or _blocked(w):
        return
    k = ev.get("k", "click")
    i = int(ev.get("i", -1))
    if k == "click":
        w._user_tab(i)
    elif k == "dbl":
        w.tabBarDoubleClicked.emit(i)
    elif k == "close":
        w.tabCloseRequested.emit(i)
    elif k == "move":
        w.moveTab(i, int(ev["to"]))
    elif k == "ctx":
        from .gui import QContextMenuEvent as CME
        deliver(w, CME(0, QPoint(int(ev.get("x", 0)), int(ev.get("y", 0))), QPoint(int(ev.get("gx", 0)), int(ev.get("gy", 0)))))


def _on_split(ev):
    w = _w(ev)
    if w is not None:
        w._user_sizes(ev["sizes"], ev.get("pos", 0), ev.get("i", 1))


def _on_menu(ev):
    from .menus import QMenu
    m = bridge.nodes.get(ev.get("id"))
    if isinstance(m, QMenu):
        m._picked(ev.get("a"))


def _on_menubar(ev):
    w = _w(ev)
    if w is not None:
        w._open_menu(int(ev["i"]))


def _on_close(ev):
    w = _w(ev)
    if w is not None:
        w.close()


def _on_group(ev):
    w = _w(ev)
    if w is not None:
        w.setChecked(bool(ev["v"]))


def _on_link(ev):
    w = _w(ev)
    if w is not None and hasattr(w, "linkActivated"):
        w.linkActivated.emit(ev.get("href", ""))
        if hasattr(w, "anchorClicked"):
            from .core import QUrl
            w.anchorClicked.emit(QUrl(ev.get("href", "")))


def _on_eact(ev):
    w = _w(ev)
    if w is not None:
        w._edit_action(int(ev["i"]))


def _on_color(ev):
    w = _w(ev)
    if w is not None:
        w._dlg._picked(ev["v"])


def _on_files(ev):
    from . import dialogs
    files = [(f["name"], base64.b64decode(f["data"])) for f in ev.get("files", [])]
    dialogs.files_arrived(ev.get("key"), files)


def _on_complete(ev):
    """A completion picked from the list under a text box."""
    w = _w(ev)
    if w is None:
        return
    from .controls import QCompleter
    for c in [w._completer] + [o for o in list(bridge._completers) if o._widget is w]:
        if isinstance(c, QCompleter) and c._shown:
            c._picked(ev["v"])
            return
    if w._completer is not None:
        w._completer._picked(ev["v"])


def _on_cclose(ev):
    w = _w(ev)
    if w is None:
        return
    for c in list(bridge._completers):
        if c._widget is w:
            c._shown = False


def _on_drop(ev):
    """Files dropped on the window: written to the browser's files, then a drop event (as Qt's with URLs)."""
    from . import dialogs
    from .core import QMimeData, QUrl
    from .gui import QDropEvent, QDragEnterEvent
    files = [(f["name"], base64.b64decode(f["data"])) for f in ev.get("files", [])]
    paths = []
    import os
    os.makedirs(dialogs.DOCS, exist_ok=True)
    for name, data in files:
        p = os.path.join(dialogs.DOCS, os.path.basename(name))
        with open(p, "wb") as fh:
            fh.write(data)
        paths.append(p)
        bridge.send_command("fileStored", p)
    w = _w(ev)
    if w is None:
        return
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
    target = w
    while target is not None and not target.acceptDrops():
        target = target.parentWidget()
    if target is None:
        return
    pos = QPointF(ev.get("x", 0), ev.get("y", 0))
    enter = QDragEnterEvent(QEvent.DragEnter, pos, mime)
    enter.ignore()
    deliver(target, enter)
    if enter.isAccepted():
        deliver(target, QDropEvent(QEvent.Drop, pos, mime))


def _on_savepick(ev):
    from . import dialogs
    dialogs.save_picked(ev)


def _on_quit(ev):
    pass


def _on_dump(ev):
    """Testing aid (window.FSDump() in the console): every visible widget's place, to compare with the desktop."""
    from .widgets import QApplication, QWidget
    out = []

    def walk(w, path, top):
        if not w.isVisible():
            return
        g = w.mapToGlobal(QPoint(0, 0)) - top                 # from its window's corner
        txt = ""
        for m in ("text", "windowTitle"):
            try:
                txt = str(getattr(w, m)() or "")
            except Exception:
                txt = ""
            if txt:
                break
        out.append([path, g.x(), g.y(), w.width(), w.height(), txt[:30]])
        seen = {}
        for c in w.children():
            if isinstance(c, QWidget) and not c.isWindow():
                k = type(c).__name__ + ("#" + c.objectName() if c.objectName() else "")
                seen[k] = seen.get(k, -1) + 1
                walk(c, f"{path}/{k}[{seen[k]}]", top)

    for t in [w for w in QApplication.topLevelWidgets() if w.isVisible()]:
        walk(t, f"{type(t).__name__}#{t.objectName()}", t.mapToGlobal(QPoint(0, 0)))
    bridge.send_command("dumped", out)


_HANDLERS = {
    "geom": _on_geom, "screen": _on_screen, "mouse": _on_mouse, "key": _on_key, "click": _on_click,
    "toggle": _on_toggle, "text": _on_text, "return": _on_return, "blur": _on_blur, "focus": _on_focus,
    "combo": _on_combo, "spin": _on_spin, "slider": _on_slider, "scroll": _on_scroll, "tab": _on_tab,
    "split": _on_split, "menu": _on_menu, "menubar": _on_menubar, "close": _on_close, "group": _on_group,
    "link": _on_link, "eact": _on_eact, "color": _on_color, "files": _on_files, "complete": _on_complete,
    "drop": _on_drop, "quit": _on_quit, "cclose": _on_cclose, "savepick": _on_savepick,
    "dump": _on_dump,
}
