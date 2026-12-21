"""PySide6.QtWidgets for FreeShape in a browser: the widget base, size policies and layouts.

Every widget and layout is a node the page shows as an HTML element (ui.js). Layouts become CSS flexbox / grid,
set up to share space as Qt's layouts do (stretch factors, size policies). The page lays everything out and
reports sizes back, so width() / height() answer as on the desktop.
"""
from __future__ import annotations

from . import bridge
from . import core as _core
from .core import (Qt, Flag, EnumNS, _ns, QObject, Signal, BoundSignal, QPoint, QPointF, QRect, QRectF, QSize,
                   QSizeF, QEvent, missing, is_qt_name, QMarginsF)
from .gui import (QFont, QFontMetrics, QFontMetricsF, QPalette, QColor, QIcon, QPixmap, QCursor, QPainter,
                  QKeySequence, QAction, QPaintEvent, QResizeEvent, QCloseEvent, QShowEvent, QHideEvent,
                  QMouseEvent, QKeyEvent, QWheelEvent, QFocusEvent, QContextMenuEvent, QMoveEvent, QImage)


# ============================================================================================ size policies
class QSizePolicy:
    GrowFlag, ExpandFlag, ShrinkFlag, IgnoreFlag = 1, 2, 4, 8
    Fixed, Minimum, Maximum, Preferred, Expanding, MinimumExpanding, Ignored = 0, 1, 4, 5, 7, 3, 13
    DefaultType, ButtonBox, CheckBox, ComboBox, Frame, GroupBox, Label, Line, LineEdit, PushButton = (
        1, 2, 4, 8, 16, 32, 64, 128, 256, 512)
    RadioButton, Slider, SpinBox, TabWidget, ToolButton = 1024, 2048, 4096, 8192, 16384
    Policy = ControlType = None

    def __init__(self, h=5, v=5, ctype=None):
        self._h, self._v = int(h), int(v)
        self._hs = self._vs = 0
        self._retain = False
        self._hfw = False

    def horizontalPolicy(self): return Flag(self._h)
    def verticalPolicy(self): return Flag(self._v)
    def setHorizontalPolicy(self, p): self._h = int(p)
    def setVerticalPolicy(self, p): self._v = int(p)
    def setHorizontalStretch(self, s): self._hs = int(s)
    def setVerticalStretch(self, s): self._vs = int(s)
    def horizontalStretch(self): return self._hs
    def verticalStretch(self): return self._vs
    def setRetainSizeWhenHidden(self, b): self._retain = bool(b)
    def retainSizeWhenHidden(self): return self._retain
    def setHeightForWidth(self, b): self._hfw = bool(b)
    def hasHeightForWidth(self): return self._hfw
    def setControlType(self, *a): pass
    def controlType(self): return 1
    def expandingDirections(self):
        return Flag((1 if self._h & 2 else 0) | (2 if self._v & 2 else 0))
    def transposed(self):
        p = QSizePolicy(self._v, self._h)
        p._hs, p._vs = self._vs, self._hs
        return p

    def __eq__(self, o):
        return isinstance(o, QSizePolicy) and (self._h, self._v, self._hs, self._vs) == (o._h, o._v, o._hs, o._vs)


QSizePolicy.Policy = QSizePolicy.ControlType = QSizePolicy


def _grows(p): return bool(int(p) & 1)        # GrowFlag
def _expands(p): return bool(int(p) & 2)      # ExpandFlag


# ============================================================================================ the widget
_WINDOW_TYPES = (1, 3, 5, 7, 9, 11, 13, 15)


class QWidget(QObject):
    KIND = "w"
    DEFAULT_POLICY = (5, 5)
    RenderFlag = None
    DrawWindowBackground, DrawChildren, IgnoreMask = 1, 2, 4
    customContextMenuRequested = Signal(object)
    windowTitleChanged = Signal(str)
    windowIconChanged = Signal(object)

    def __init__(self, parent=None, flags=None, *a, **kw):
        if "_qw_init" in self.__dict__:
            return
        self.__dict__["_qw_init"] = True
        self._nid = None
        self._deleted = False
        QObject.__init__(self, None)
        self._nid = bridge.new_node(self, self.KIND)
        self._layout = None
        self._container = None              # the layout this widget sits in
        self._wflags = int(flags) if flags is not None else 0
        self._hidden = None                 # None: as its parent; True / False: hidden / shown explicitly
        self._enabled = True
        self._geom = QRect(0, 0, 0, 0)       # as the page last reported it
        self._geom_known = False
        self._free_geom = None              # [x, y, w, h] set by move / resize for a widget not in a layout
        self._minsz = [0, 0]
        self._maxsz = [16777215, 16777215]
        self._policy = QSizePolicy(*self.DEFAULT_POLICY)
        self._font = None
        self._palette = None
        self._sheet = ""
        self._tooltip = ""
        self._cursor = None
        self._focus_policy = Qt.NoFocus
        self._focus_proxy = None
        self._attrs = set()
        self._title = ""
        self._win_icon = None
        self._modality = Qt.NonModal
        self._tracking = False
        self._accept_drops = False
        self._actions = []
        self._ctx_policy = Qt.DefaultContextMenu
        self._effect = None
        self._updates = True
        self._margins = (0, 0, 0, 0)
        self._auto_fill = False
        self._window_state = 0
        self._opacity = 1.0
        self._status_tip = ""
        self._was_shown = False
        bridge.set_prop(self._nid, "cls", _classes(type(self)))
        bridge.set_prop(self._nid, "wants", _wants(type(self)))
        if _bare_subclass(type(self)):
            bridge.set_prop(self._nid, "nobg", True)
        if self._is_painted():
            bridge.set_prop(self._nid, "painted", True)
        if parent is not None:
            # Qt: a child made after its parent is on screen stays hidden until shown (or put in a layout)
            if isinstance(parent, QWidget) and parent.isVisible() and not (
                    flags is not None and (int(flags) & 1)):
                self._hidden = True
                self._auto_hidden = True
            self.setParent(parent, flags)
        else:
            self._place()
        for k, v in kw.items():
            sig = getattr(type(self), k, None)
            if isinstance(sig, Signal):
                getattr(self, k).connect(v)
            else:
                setter = getattr(self, "set" + k[:1].upper() + k[1:], None)
                if setter is not None:
                    setter(v)

    # ---------------------------------------------------------------- what the page needs to know
    @classmethod
    def _is_painted(cls):
        return cls.paintEvent is not QWidget.paintEvent and not getattr(cls, "_NATIVE_PAINT", False) \
            and not _base_paints(cls)

    def isWidgetType(self):
        return True

    # ---------------------------------------------------------------- tree and windows
    def setParent(self, parent, flags=None):
        if flags is not None and not isinstance(flags, QWidget):
            self._wflags = int(flags)
        old = self._parent
        if old is not parent:
            if self._container is not None and (parent is None or self._container.parentWidget() is not parent):
                self._container._forget(self)
            QObject.setParent(self, parent)
            if parent is not None and parent._enabled is False:
                pass
        self._place()

    def isWindow(self):
        return self._parent is None or (self._wflags & 0xFF) in _WINDOW_TYPES and (self._wflags & 1)

    def window(self):
        w = self
        while not w.isWindow() and w._parent is not None:
            w = w._parent
        return w

    def topLevelWidget(self):
        return self.window()

    def parentWidget(self):
        p = self._parent
        return p if isinstance(p, QWidget) else None

    def nativeParentWidget(self):
        return self.window()

    def _place(self):
        """Put the node where it belongs: in its layout, loose in its parent, or at the top as a window."""
        if self._nid is None:
            return
        if self.isWindow():
            kind = self._window_kind()
            bridge.set_prop(self._nid, "win", kind)
            owner = self._parent.window()._nid if self._parent is not None and isinstance(self._parent, QWidget) else None
            bridge.set_prop(self._nid, "owner", owner)
            # the widgets it belongs to: their stylesheets reach this window too, as in Qt (a dialog of the main
            # window looks like the main window)
            chain, p = [], self._parent
            while isinstance(p, QWidget):
                if p._nid is not None:
                    chain.append(str(p._nid))
                p = p._parent
            bridge.set_prop(self._nid, "own", " ".join(chain) or None)
            bridge.place(self._nid, None)
            self._apply_visibility()
            return
        bridge.set_prop(self._nid, "win", None)
        if self._container is not None:
            bridge.layout_changed(self._container)
            self._container._place_child_soon()
        else:
            bridge.set_prop(self._nid, "free", True)
            bridge.place(self._nid, self._parent._nid if isinstance(self._parent, QWidget) else None)
            self._send_free_geom()
        self._apply_visibility()

    def _window_kind(self):
        t = self._wflags & 0xFF
        if t == 9:
            return "popup"
        if t == 13:
            return "tooltip"
        if t == 15:
            return "splash"
        if t in (3, 5, 11) or isinstance(self, QDialogBase):
            return "dialog"
        return "window"

    # ---------------------------------------------------------------- show / hide
    def _apply_visibility(self):
        if self.isWindow():
            shown = self._hidden is False
        else:
            shown = self._hidden is not True
        bridge.set_prop(self._nid, "vis", bool(shown))

    def setVisible(self, v):
        v = bool(v)
        self._auto_hidden = False
        was = self.isVisible()
        if self.isWindow() and v and not self._was_shown:
            self._first_show()
        self._hidden = not v
        self._apply_visibility()
        if self._container is not None:
            bridge.layout_changed(self._container)
        now = self.isVisible()
        if now and not was:
            self._was_shown = True
            self._notify_shown(True)
        elif was and not now:
            self._notify_shown(False)

    def _first_show(self):
        if self._layout is not None:
            bridge.layout_changed(self._layout)
        if self._free_geom is None and self.isWindow():
            pass

    def _first_focusable(self):
        """The first visible, enabled widget inside that takes focus by Tab (Qt's first in the tab order)."""
        for c in self._children:
            if not isinstance(c, QWidget) or c.isWindow() or c._hidden is True or not c.isEnabled():
                continue
            pol = c._focus_proxy or c
            if int(pol.focusPolicy()) & int(Qt.TabFocus):
                return pol
            inner = c._first_focusable()
            if inner is not None:
                return inner
        return None

    def _notify_shown(self, shown):
        try:
            from . import dispatch
            if self.isWindow() and self._window_kind() == "popup" and getattr(self, "KIND", None) != "menu":
                dispatch.note_popup(self, shown)
            dispatch.deliver(self, QShowEvent() if shown else QHideEvent())
            if shown and self.isWindow() and self._window_kind() in ("dialog", "window") and self._parent is not None:
                # as Qt: a window that opens is active, with the focus on its first control (Esc, Enter reach it)
                f = dispatch.focus_widget()
                if f is None or not (f is self or self.isAncestorOf(f)):
                    first = self._first_focusable()
                    if first is not None:
                        dispatch.set_focus(first, Qt.ActiveWindowFocusReason)
        except Exception:
            bridge.report_exception()
        for c in self._children:
            if isinstance(c, QWidget) and not c.isWindow() and c._hidden is not True:
                c._notify_shown(shown)
        if shown:
            self.update()

    def show(self): self.setVisible(True)
    def hide(self): self.setVisible(False)
    def setHidden(self, h): self.setVisible(not h)
    def isHidden(self): return self._hidden is True or (self.isWindow() and self._hidden is not False)

    def isVisible(self):
        w = self
        while w is not None:
            if w._deleted:
                return False
            if w.isWindow():
                return w._hidden is False
            if w._hidden is True:
                return False
            w = w._parent if isinstance(w._parent, QWidget) else None
        return False

    def isVisibleTo(self, anc):
        w = self
        while w is not None and w is not anc:
            if w._hidden is True:
                return False
            w = w.parentWidget()
        return True

    def showNormal(self): self._window_state = 0; bridge.set_prop(self._nid, "wstate", 0); self.show()
    def showMaximized(self): self._window_state = 2; bridge.set_prop(self._nid, "wstate", 2); self.show()
    def showMinimized(self): self._window_state = 1
    def showFullScreen(self): self._window_state = 4; bridge.set_prop(self._nid, "wstate", 2); self.show()
    def isMaximized(self): return self._window_state == 2
    def isMinimized(self): return self._window_state == 1
    def isFullScreen(self): return self._window_state == 4
    def windowState(self): return Flag(self._window_state)
    def setWindowState(self, s):
        self._window_state = int(s)
        bridge.set_prop(self._nid, "wstate", 2 if int(s) & 6 else 0)

    def close(self):
        ev = QCloseEvent()
        from . import dispatch
        dispatch.deliver(self, ev)
        if not ev.isAccepted():
            return False
        self.hide()
        if Qt.WA_DeleteOnClose in self._attrs:
            self.deleteLater()
        return True

    def raise_(self):
        if self.isWindow():
            bridge.send_command("raise", self._nid)
        elif self._container is None:
            bridge.send_command("raise", self._nid)

    def lower(self): bridge.send_command("lower", self._nid)
    def activateWindow(self): bridge.send_command("raise", self.window()._nid)
    def isActiveWindow(self): return self.window().isVisible()
    def stackUnder(self, w): pass

    def _really_delete(self):
        if self._deleted:
            return
        if self._container is not None:
            self._container._forget(self)
        nid = self._nid
        QObject._really_delete(self)
        self._deleted = True
        if nid is not None:
            bridge.delete_node(nid)
            self._nid = None

    # ---------------------------------------------------------------- window properties
    def setWindowTitle(self, t):
        self._title = str(t)
        bridge.set_prop(self._nid, "title", self._title.replace("[*]", ""))
        self.windowTitleChanged.emit(self._title)

    def windowTitle(self): return self._title
    def setWindowIcon(self, i): self._win_icon = i
    def windowIcon(self): return self._win_icon or QIcon()
    def setWindowIconText(self, *a): pass
    def setWindowFilePath(self, *a): pass
    def setWindowModified(self, *a): pass
    def setWindowRole(self, *a): pass

    def setWindowFlags(self, f):
        self._wflags = int(f)
        bridge.set_prop(self._nid, "frameless", bool(self._wflags & 0x800))
        self._place()

    def windowFlags(self): return Flag(self._wflags)

    def setWindowFlag(self, f, on=True):
        self.setWindowFlags((self._wflags | int(f)) if on else (self._wflags & ~int(f)))

    def windowType(self): return Flag(self._wflags & 0xFF)
    def setWindowModality(self, m): self._modality = m
    def windowModality(self): return self._modality
    def isModal(self): return int(self._modality) != 0
    def setWindowOpacity(self, o):
        self._opacity = float(o)
        bridge.set_prop(self._nid, "opacity", self._opacity)
    def windowOpacity(self): return self._opacity
    def windowHandle(self):
        from .gui import QWindow
        return QWindow()
    def screen(self): return QApplication.primaryScreen()
    def winId(self): return self._nid or 0
    def effectiveWinId(self): return self.winId()
    def internalWinId(self): return self.winId()
    def createWinId(self): pass
    def devicePixelRatioF(self): return bridge.dpr()
    def devicePixelRatio(self): return bridge.dpr()
    def logicalDpiX(self): return 96
    def logicalDpiY(self): return 96
    def physicalDpiX(self): return 96

    # ---------------------------------------------------------------- geometry
    def _geom_update(self, x, y, w, h):
        old = self._geom
        self._geom = QRect(x, y, w, h)
        self._geom_known = True
        if (old.width(), old.height()) != (w, h):
            from . import dispatch
            dispatch.deliver(self, QResizeEvent(QSize(w, h), QSize(old.width(), old.height())))
            if self._is_painted():
                self.update()

    def _ensure_geom(self):
        if not self._geom_known and self._nid is not None:
            r = bridge.query("geom", self._nid)
            if r:
                self._geom = QRect(*r[:4])
                self._geom_known = r[2] > 0 or r[3] > 0

    def width(self):
        if self._free_geom is not None and self._free_geom[2] is not None and not self._geom_known:
            return int(self._free_geom[2])
        self._ensure_geom()
        return self._geom.width()

    def height(self):
        if self._free_geom is not None and self._free_geom[3] is not None and not self._geom_known:
            return int(self._free_geom[3])
        self._ensure_geom()
        return self._geom.height()

    def size(self): return QSize(self.width(), self.height())
    def rect(self): return QRect(0, 0, self.width(), self.height())
    def contentsRect(self):
        l, t, r, b = self._margins
        return QRect(l, t, self.width() - l - r, self.height() - t - b)

    def pos(self):
        if self._free_geom is not None and not self._geom_known and self._free_geom[0] is not None:
            return QPoint(self._free_geom[0], self._free_geom[1] or 0)
        r = bridge.query("geom", self._nid)
        if r:
            self._geom = QRect(*r[:4])
        return QPoint(self._geom.x(), self._geom.y())

    def x(self): return self.pos().x()
    def y(self): return self.pos().y()
    def geometry(self):
        p = self.pos()
        return QRect(p.x(), p.y(), self.width(), self.height())
    def frameGeometry(self): return self.geometry()
    def normalGeometry(self): return self.geometry()
    def frameSize(self): return self.size()
    def childrenRect(self): return self.rect()

    def _send_free_geom(self):
        if self._free_geom is not None and (self.isWindow() or self._container is None):
            bridge.set_prop(self._nid, "geom", list(self._free_geom))

    def move(self, x, y=None):
        if isinstance(x, (QPoint, QPointF)):
            x, y = x.x(), x.y()
        g = self._free_geom or [0, 0, None, None]
        self._free_geom = [int(x), int(y), g[2], g[3]]
        self._send_free_geom()
        self._geom = QRect(int(x), int(y), self._geom.width(), self._geom.height())

    def resize(self, w, h=None):
        if isinstance(w, (QSize, QSizeF)):
            w, h = w.width(), w.height()
        g = self._free_geom or [None, None, None, None]
        self._free_geom = [g[0], g[1], int(w), int(h)]
        self._send_free_geom()
        if self.isWindow() or self._container is None:
            old = self._geom
            self._geom = QRect(self._geom.x(), self._geom.y(), int(w), int(h))
            if (old.width(), old.height()) != (int(w), int(h)) and self._geom_known:
                from . import dispatch
                dispatch.deliver(self, QResizeEvent(QSize(int(w), int(h)), old.size()))

    def setGeometry(self, *a):
        r = a[0] if len(a) == 1 else QRect(*a)
        self._free_geom = [int(r.x()), int(r.y()), int(r.width()), int(r.height())]
        self._send_free_geom()
        if self.isWindow() or self._container is None:
            old = self._geom
            self._geom = QRect(r)
            if old.size() != self._geom.size():
                from . import dispatch
                dispatch.deliver(self, QResizeEvent(self._geom.size(), old.size()))

    def adjustSize(self):
        if self.isWindow() or self._container is None:
            bridge.send_command("adjustSize", self._nid)
            self._geom_known = False
            if self._free_geom is not None:
                self._free_geom[2] = self._free_geom[3] = None
                self._send_free_geom()

    def updateGeometry(self):
        if self._container is not None:
            bridge.layout_changed(self._container)
        self._send_hints()

    def _send_hints(self):
        cls = type(self)
        base = getattr(cls, "_NATIVE_BASE", QWidget)        # only FreeShape's own size hints count: the page
        if cls.sizeHint is not base.sizeHint and cls.sizeHint is not QWidget.sizeHint:   # sizes native ones itself
            try:
                s = self.sizeHint()
                bridge.set_prop(self._nid, "hint", [s.width(), s.height()] if s.isValid() else None)
            except Exception:
                pass
        if cls.minimumSizeHint is not base.minimumSizeHint and cls.minimumSizeHint is not QWidget.minimumSizeHint:
            try:
                s = self.minimumSizeHint()
                bridge.set_prop(self._nid, "minhint", [s.width(), s.height()] if s.isValid() else None)
            except Exception:
                pass

    def sizeHint(self):
        if self._layout is not None:
            return self._layout.sizeHint()
        return QSize(-1, -1)

    def minimumSizeHint(self):
        if self._layout is not None:
            return self._layout.minimumSize()
        return QSize(-1, -1)

    def _send_minmax(self):
        bridge.set_prop(self._nid, "mm", [self._minsz[0], self._minsz[1],
                                          self._maxsz[0] if self._maxsz[0] < 16777215 else None,
                                          self._maxsz[1] if self._maxsz[1] < 16777215 else None])
        if self._container is not None:
            bridge.layout_changed(self._container)

    def setMinimumWidth(self, w): self._minsz[0] = int(w); self._send_minmax()
    def setMinimumHeight(self, h): self._minsz[1] = int(h); self._send_minmax()
    def setMaximumWidth(self, w): self._maxsz[0] = int(w); self._send_minmax()
    def setMaximumHeight(self, h): self._maxsz[1] = int(h); self._send_minmax()

    def setMinimumSize(self, w, h=None):
        if isinstance(w, (QSize, QSizeF)):
            w, h = w.width(), w.height()
        self._minsz = [int(w), int(h)]
        self._send_minmax()

    def setMaximumSize(self, w, h=None):
        if isinstance(w, (QSize, QSizeF)):
            w, h = w.width(), w.height()
        self._maxsz = [int(w), int(h)]
        self._send_minmax()

    def setFixedWidth(self, w):
        self._minsz[0] = self._maxsz[0] = int(w)
        self._send_minmax()
        if self.isWindow() or self._container is None:       # as in Qt, the widget takes that size at once
            g = self._free_geom or [None, None, None, None]
            self._free_geom = [g[0], g[1], int(w), g[3]]

    def setFixedHeight(self, h):
        self._minsz[1] = self._maxsz[1] = int(h)
        self._send_minmax()
        if self.isWindow() or self._container is None:
            g = self._free_geom or [None, None, None, None]
            self._free_geom = [g[0], g[1], g[2], int(h)]

    def setFixedSize(self, w, h=None):
        if isinstance(w, (QSize, QSizeF)):
            w, h = w.width(), w.height()
        self._minsz = [int(w), int(h)]
        self._maxsz = [int(w), int(h)]
        self._send_minmax()
        if self.isWindow() or self._container is None:       # as in Qt, the widget takes that size at once
            self.resize(w, h)

    def minimumWidth(self): return self._minsz[0]
    def minimumHeight(self): return self._minsz[1]
    def maximumWidth(self): return self._maxsz[0]
    def maximumHeight(self): return self._maxsz[1]
    def minimumSize(self): return QSize(*self._minsz)
    def maximumSize(self): return QSize(*self._maxsz)
    def sizePolicy(self): return self._policy
    def setSizeIncrement(self, *a): pass
    def setBaseSize(self, *a): pass
    def heightForWidth(self, w): return -1
    def hasHeightForWidth(self): return False

    def setSizePolicy(self, h, v=None):
        if isinstance(h, QSizePolicy):
            self._policy = h
        else:
            self._policy = QSizePolicy(h, v)
        if self._container is not None:
            bridge.layout_changed(self._container)

    def setContentsMargins(self, *a):
        if len(a) == 1:
            m = a[0]
            a = (m.left(), m.top(), m.right(), m.bottom())
        self._margins = tuple(int(x) for x in a)
        bridge.set_prop(self._nid, "pad", list(self._margins))

    def contentsMargins(self): return QMarginsF(*self._margins)
    def getContentsMargins(self): return self._margins

    def mapToGlobal(self, p):
        r = bridge.query("geom", self._nid)
        gx, gy = (r[4], r[5]) if r else (0, 0)
        return type(p)(p.x() + gx, p.y() + gy)

    def mapFromGlobal(self, p):
        r = bridge.query("geom", self._nid)
        gx, gy = (r[4], r[5]) if r else (0, 0)
        return type(p)(p.x() - gx, p.y() - gy)

    def mapTo(self, other, p):
        return other.mapFromGlobal(self.mapToGlobal(p))

    def mapFrom(self, other, p):
        return self.mapFromGlobal(other.mapToGlobal(p))

    def mapToParent(self, p):
        q = self.pos()
        return type(p)(p.x() + q.x(), p.y() + q.y())

    def mapFromParent(self, p):
        q = self.pos()
        return type(p)(p.x() - q.x(), p.y() - q.y())

    def childAt(self, *a):
        p = a[0] if len(a) == 1 else QPoint(a[0], a[1])
        g = self.mapToGlobal(QPoint(p))
        nid = bridge.query("widgetAt", [g.x(), g.y()])
        w = bridge.nodes.get(nid) if nid else None
        while w is not None and isinstance(w, QWidget) and w is not self:
            if w._parent is self or (isinstance(w._parent, QWidget) and self.isAncestorOf(w)):
                return w
            w = w._parent
        return None

    def underMouse(self):
        nid = bridge.query("underMouse", self._nid)
        return bool(nid)

    def isAncestorOf(self, w):
        while w is not None:
            if w is self:
                return True
            if isinstance(w, QWidget) and w.isWindow():
                return False
            w = w._parent
        return False

    # ---------------------------------------------------------------- painting
    def update(self, *a):
        if self._nid is None:
            return
        if self._is_painted() and self._updates:
            bridge.request_paint(self)

    def repaint(self, *a):
        self.update()

    def _paint_ops(self):
        return self._ops_buf

    def _do_paint(self):
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            if not self._geom_known:
                return
        self._ops_buf = []
        from . import dispatch
        dispatch.deliver(self, QPaintEvent(QRect(0, 0, w, h)))
        bridge.set_prop(self._nid, "paint", self._ops_buf)
        self._ops_buf = []

    def setUpdatesEnabled(self, b):
        self._updates = bool(b)
        if b:
            self.update()

    def updatesEnabled(self): return self._updates
    def scroll(self, *a): self.update()

    def grab(self, *a):
        missing("QWidget.grab (pictures of widgets)")
        pm = QPixmap(max(1, self.width()), max(1, self.height()))
        return pm

    def render(self, *a, **k):
        missing("QWidget.render")

    # ---------------------------------------------------------------- state
    def setEnabled(self, b):
        self._enabled = bool(b)
        bridge.set_prop(self._nid, "en", self._enabled)
        self._enabled_changed()

    def _enabled_changed(self):
        for c in self._children:
            if isinstance(c, QWidget):
                c._enabled_changed()

    def setDisabled(self, b): self.setEnabled(not b)

    def isEnabled(self):
        w = self
        while w is not None:
            if not w._enabled:
                return False
            if not isinstance(w, QWidget) or w.isWindow():
                break
            w = w._parent
        return True

    def isEnabledTo(self, anc): return self.isEnabled()

    def setToolTip(self, t):
        self._tooltip = str(t or "")
        bridge.set_prop(self._nid, "tip", self._tooltip)

    def toolTip(self): return self._tooltip
    def setToolTipDuration(self, *a): pass
    def setStatusTip(self, t): self._status_tip = str(t)
    def statusTip(self): return self._status_tip
    def setWhatsThis(self, t): pass
    def whatsThis(self): return ""
    def setAccessibleName(self, *a): pass
    def setAccessibleDescription(self, *a): pass

    def setCursor(self, c):
        self._cursor = c if isinstance(c, QCursor) else QCursor(c)
        from .core import CURSOR_CSS
        bridge.set_prop(self._nid, "cursor", CURSOR_CSS.get(self._cursor._shape, "default"))

    def unsetCursor(self):
        self._cursor = None
        bridge.set_prop(self._nid, "cursor", None)

    def cursor(self): return self._cursor or QCursor(Qt.ArrowCursor)

    def setMouseTracking(self, b):
        self._tracking = bool(b)
        bridge.set_prop(self._nid, "track", self._tracking)

    def hasMouseTracking(self): return self._tracking
    def setTabletTracking(self, *a): pass

    def setAttribute(self, a, on=True):
        if on:
            self._attrs.add(int(a))
        else:
            self._attrs.discard(int(a))
        if int(a) == int(Qt.WA_TransparentForMouseEvents):
            bridge.set_prop(self._nid, "nomouse", on)
        elif int(a) == int(Qt.WA_TranslucentBackground):
            bridge.set_prop(self._nid, "translucent", on)
        elif int(a) == int(Qt.WA_StyledBackground):
            bridge.set_prop(self._nid, "nobg", (not on) and _bare_subclass(type(self)))

    def testAttribute(self, a): return int(a) in self._attrs
    def setAcceptDrops(self, b): self._accept_drops = bool(b); bridge.set_prop(self._nid, "drops", self._accept_drops)
    def acceptDrops(self): return self._accept_drops
    def setAutoFillBackground(self, b):
        self._auto_fill = bool(b)
        bridge.set_prop(self._nid, "autofill", self._auto_fill)
        self._send_palette()
    def autoFillBackground(self): return self._auto_fill
    def setBackgroundRole(self, *a): pass
    def setForegroundRole(self, *a): pass
    def backgroundRole(self): return QPalette.Window
    def foregroundRole(self): return QPalette.WindowText
    def setLayoutDirection(self, *a): pass
    def layoutDirection(self): return Qt.LeftToRight
    def setInputMethodHints(self, *a): pass
    def inputMethodHints(self): return Qt.ImhNone
    def setLocale(self, *a): pass
    def setMask(self, *a): pass
    def clearMask(self): pass

    # ---------------------------------------------------------------- focus
    def setFocusPolicy(self, p):
        self._focus_policy = p
        bridge.set_prop(self._nid, "focusable", int(p) != 0)

    def focusPolicy(self): return self._focus_policy
    def setFocusProxy(self, w): self._focus_proxy = w
    def focusProxy(self): return self._focus_proxy

    def setFocus(self, *a):
        target = self._focus_proxy or self
        from . import dispatch
        dispatch.set_focus(target)

    def clearFocus(self):
        from . import dispatch
        if dispatch.focus_widget() is self:
            dispatch.set_focus(None)

    def hasFocus(self):
        from . import dispatch
        return dispatch.focus_widget() is self

    def focusWidget(self):
        from . import dispatch
        f = dispatch.focus_widget()
        return f if f is not None and self.isAncestorOf(f) else None

    def nextInFocusChain(self): return self
    def previousInFocusChain(self): return self
    def focusNextChild(self): return True
    def focusPreviousChild(self): return True

    @staticmethod
    def setTabOrder(a, b): pass

    # ---------------------------------------------------------------- style, font, palette
    def setStyleSheet(self, s):
        self._sheet = str(s or "")
        from . import qss
        bridge.set_prop(self._nid, "sheet", qss.scoped_css(self._sheet, self._nid, self._depth()) if self._sheet else None)

    def styleSheet(self): return self._sheet

    def _depth(self):
        d, w = 0, self
        while isinstance(w, QWidget) and w._parent is not None:
            d += 1
            w = w._parent
        return d

    def setStyle(self, s): pass
    def style(self): return QApplication.style()

    def setFont(self, f):
        self._font = QFont(f) if f is not None else None
        bridge.set_prop(self._nid, "font", self._font.cssDecl() if self._font is not None else None)
        self.update()

    def font(self):
        if self._font is not None:
            return QFont(self._font)
        p = self.parentWidget()
        return p.font() if p is not None else QApplication.font()

    def fontMetrics(self): return QFontMetrics(self.font())
    def fontInfo(self): return self.font()

    def setPalette(self, p):
        self._palette = QPalette(p)
        self._send_palette()
        self.update()

    def _send_palette(self):
        p = self._palette
        if p is None:
            bridge.set_prop(self._nid, "pal", None)
            return
        d = {}
        for role, name in ((QPalette.Window, "win"), (QPalette.WindowText, "text"), (QPalette.Base, "base"),
                           (QPalette.Text, "itext"), (QPalette.Button, "btn"), (QPalette.ButtonText, "btext"),
                           (QPalette.Highlight, "hl")):
            c = p._c.get((None, int(role))) or p._c.get((0, int(role)))
            if c is not None:
                d[name] = c.css()
        d["fill"] = self._auto_fill
        bridge.set_prop(self._nid, "pal", d)

    def palette(self):
        if self._palette is not None:
            return QPalette(self._palette)
        p = self.parentWidget()
        return p.palette() if p is not None else QApplication.palette()

    def setGraphicsEffect(self, e):
        self._effect = e
        if e is not None:
            e._owner = self
        bridge.set_prop(self._nid, "effect", e._css() if e is not None else None)

    def graphicsEffect(self): return self._effect

    def setObjectName(self, n):
        QObject.setObjectName(self, n)
        bridge.set_prop(self._nid, "name", self._object_name)

    def setProperty(self, name, value):
        QObject.setProperty(self, name, value)
        attrs = {k: _attr_value(v) for k, v in self._props.items() if _attr_value(v) is not None}
        bridge.set_prop(self._nid, "attrs", attrs)
        return True

    # ---------------------------------------------------------------- layout
    def setLayout(self, lay):
        if lay is None:
            return
        if self._layout is not None and self._layout is not lay:
            missing("QWidget.setLayout when it already has one")
            return
        self._layout = lay
        lay._owner = self
        QObject.setParent(lay, self)
        bridge.place(lay._nid, self._nid, 0)
        for w in lay._all_widgets():
            if w._parent is not self:
                w.setParent(self)
        bridge.layout_changed(lay)

    def layout(self): return self._layout

    # ---------------------------------------------------------------- actions and context menus
    def addAction(self, *a):
        if len(a) == 1 and isinstance(a[0], QAction):
            act = a[0]
        else:
            act = QAction(*[x for x in a if isinstance(x, (str, QIcon))], self)
            for x in a:
                if callable(x) and not isinstance(x, (str, QIcon, QAction)):
                    act.triggered.connect(lambda *_a, f=x: f())     # addAction(text, fn): fn() with no arguments
        if act not in self._actions:
            self._actions.append(act)
            self._actions_changed()
        return act

    def addActions(self, acts):
        for a in acts:
            self.addAction(a)

    def insertAction(self, before, act):
        if act in self._actions:
            self._actions.remove(act)
        i = self._actions.index(before) if before in self._actions else len(self._actions)
        self._actions.insert(i, act)
        self._actions_changed()

    def removeAction(self, act):
        if act in self._actions:
            self._actions.remove(act)
            self._actions_changed()

    def actions(self): return list(self._actions)
    def _actions_changed(self): pass

    def setContextMenuPolicy(self, p):
        self._ctx_policy = p
        bridge.set_prop(self._nid, "ctxpol", int(p))

    def contextMenuPolicy(self): return self._ctx_policy

    # ---------------------------------------------------------------- events
    def event(self, ev):
        t = ev.type()
        h = _HANDLERS.get(int(t))
        if h is not None:
            getattr(self, h)(ev)
            if int(t) in _MOUSEISH:
                return ev.isAccepted()
            return True
        if t == QEvent.ContextMenu:
            if int(self._ctx_policy) == int(Qt.CustomContextMenu):
                self.customContextMenuRequested.emit(ev.pos())
                return True
            if int(self._ctx_policy) == int(Qt.ActionsContextMenu) and self._actions:
                from .menus import QMenu
                QMenu.exec_actions(self._actions, ev.globalPos(), self)
                return True
            self.contextMenuEvent(ev)
            return ev.isAccepted()
        if t == QEvent.Close:
            self.closeEvent(ev)
            return True
        return QObject.event(self, ev)

    def mousePressEvent(self, e): e.ignore()
    def mouseReleaseEvent(self, e): e.ignore()
    def mouseDoubleClickEvent(self, e): self.mousePressEvent(e)
    def mouseMoveEvent(self, e): e.ignore()
    def wheelEvent(self, e): e.ignore()
    def keyPressEvent(self, e):
        # as QWidget::keyPressEvent: Escape closes a popup window
        if int(e.key()) == int(Qt.Key_Escape) and self.isWindow() and self._window_kind() == "popup" \
                and getattr(self, "KIND", None) != "menu":
            self.close()
            return
        e.ignore()

    def keyReleaseEvent(self, e): e.ignore()
    def enterEvent(self, e): pass
    def leaveEvent(self, e): pass
    def focusInEvent(self, e): pass
    def focusOutEvent(self, e): pass
    def paintEvent(self, e): pass
    def resizeEvent(self, e): pass
    def moveEvent(self, e): pass
    def showEvent(self, e): pass
    def hideEvent(self, e): pass
    def closeEvent(self, e): e.accept()
    def contextMenuEvent(self, e): e.ignore()
    def changeEvent(self, e): pass
    def dragEnterEvent(self, e): e.ignore()
    def dragMoveEvent(self, e): pass
    def dragLeaveEvent(self, e): pass
    def dropEvent(self, e): pass
    def actionEvent(self, e): pass
    def tabletEvent(self, e): pass
    def inputMethodEvent(self, e): pass

    def __repr__(self):
        return f"<{type(self).__name__} #{self._nid} {self._object_name!r}>"


_HANDLERS = {int(QEvent.MouseButtonPress): "mousePressEvent", int(QEvent.MouseButtonRelease): "mouseReleaseEvent",
             int(QEvent.MouseButtonDblClick): "mouseDoubleClickEvent", int(QEvent.MouseMove): "mouseMoveEvent",
             int(QEvent.Wheel): "wheelEvent", int(QEvent.KeyPress): "keyPressEvent",
             int(QEvent.KeyRelease): "keyReleaseEvent", int(QEvent.Enter): "enterEvent",
             int(QEvent.Leave): "leaveEvent", int(QEvent.FocusIn): "focusInEvent",
             int(QEvent.FocusOut): "focusOutEvent", int(QEvent.Paint): "paintEvent",
             int(QEvent.Resize): "resizeEvent", int(QEvent.Move): "moveEvent", int(QEvent.Show): "showEvent",
             int(QEvent.Hide): "hideEvent", int(QEvent.DragEnter): "dragEnterEvent",
             int(QEvent.DragMove): "dragMoveEvent", int(QEvent.DragLeave): "dragLeaveEvent",
             int(QEvent.Drop): "dropEvent"}
_MOUSEISH = {int(QEvent.MouseButtonPress), int(QEvent.MouseButtonRelease), int(QEvent.MouseButtonDblClick),
             int(QEvent.MouseMove), int(QEvent.Wheel), int(QEvent.KeyPress), int(QEvent.KeyRelease)}


def _attr_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float, str)):
        return str(v)
    return None


_CLASS_CACHE = {}


def _classes(cls):
    hit = _CLASS_CACHE.get(cls)
    if hit is None:
        hit = [c.__name__ for c in cls.__mro__ if c not in (object, QObject) and not c.__name__.startswith("_")]
        _CLASS_CACHE[cls] = hit
    return hit


_WANTS_CACHE = {}
_WANT_METHODS = (("press", "mousePressEvent"), ("release", "mouseReleaseEvent"), ("dbl", "mouseDoubleClickEvent"),
                 ("move", "mouseMoveEvent"), ("wheel", "wheelEvent"), ("enter", "enterEvent"),
                 ("leave", "leaveEvent"), ("key", "keyPressEvent"), ("keyup", "keyReleaseEvent"),
                 ("ctx", "contextMenuEvent"), ("event", "event"))


def _wants(cls):
    """Which events the page must send for this widget: those its class handles itself."""
    hit = _WANTS_CACHE.get(cls)
    if hit is not None:
        return hit
    base = getattr(cls, "_NATIVE_BASE", QWidget)
    out = []
    for key, meth in _WANT_METHODS:
        mine = getattr(cls, meth, None)
        if mine is not None and mine is not getattr(base, meth, None) and mine is not getattr(QWidget, meth, None):
            out.append(key)
    _WANTS_CACHE[cls] = out
    return out


def _bare_subclass(cls):
    """Qt draws a stylesheet's background on a subclass of plain QWidget only with WA_StyledBackground."""
    if cls is QWidget:
        return False
    for c in cls.__mro__:
        if c.__module__.startswith("qtweb."):
            return c is QWidget
    return False


def _base_paints(cls):
    """A native widget (button, label …) subclassed to paint over itself still shows the native one."""
    return False


class QDialogBase:
    """Marks dialog classes (their windows get a title bar and are modal while exec runs)."""


# ============================================================================================ layouts
class QLayoutItem:
    def __init__(self, align=0):
        self._align = int(align)

    def widget(self): return None
    def layout(self): return None
    def spacerItem(self): return None
    def alignment(self): return Flag(self._align)
    def setAlignment(self, a): self._align = int(a)
    def isEmpty(self): return False
    def sizeHint(self): return QSize(0, 0)
    def minimumSize(self): return QSize(0, 0)
    def maximumSize(self): return QSize(16777215, 16777215)
    def geometry(self): return QRect()
    def expandingDirections(self): return Flag(0)
    def invalidate(self): pass


class QWidgetItem(QLayoutItem):
    def __init__(self, w, align=0):
        super().__init__(align)
        self._w = w

    def widget(self): return self._w
    def isEmpty(self): return self._w.isHidden()
    def sizeHint(self): return self._w.sizeHint()
    def geometry(self): return self._w.geometry()


class QSpacerItem(QLayoutItem):
    def __init__(self, w=0, h=0, hpol=QSizePolicy.Minimum, vpol=QSizePolicy.Minimum):
        super().__init__()
        self._w, self._h = int(w), int(h)
        self._hp, self._vp = int(hpol), int(vpol)
        self._nid = bridge.new_node(self, "spacer")
        self._lay = None

    def changeSize(self, w, h, hpol=QSizePolicy.Minimum, vpol=QSizePolicy.Minimum):
        self._w, self._h, self._hp, self._vp = int(w), int(h), int(hpol), int(vpol)
        if self._lay is not None:
            bridge.layout_changed(self._lay)

    def spacerItem(self): return self
    def sizeHint(self): return QSize(self._w, self._h)
    def isEmpty(self): return True
    def sizePolicy(self): return QSizePolicy(self._hp, self._vp)


class QLayout(QObject, QLayoutItem):
    SetDefaultConstraint, SetNoConstraint, SetMinimumSize, SetFixedSize, SetMaximumSize, SetMinAndMaxSize = range(6)
    SizeConstraint = None
    KIND = "box"

    def __init__(self, parent=None):
        QObject.__init__(self, None)
        QLayoutItem.__init__(self)
        self._nid = bridge.new_node(self, self.KIND)
        self._items = []          # [{"item": QLayoutItem, "stretch": n, "align": flags, ...}]
        self._owner = None        # the widget whose layout this is
        self._parent_lay = None
        self._spacing = -1
        self._margins = None      # None: the style's default
        self._constraint = 0
        self._enabled = True
        bridge.set_prop(self._nid, "cls", [type(self).__name__])
        if isinstance(parent, QWidget):
            parent.setLayout(self)
        elif isinstance(parent, QLayout):
            parent.addLayout(self)

    # tree
    def parentWidget(self):
        lay = self
        while lay is not None:
            if lay._owner is not None:
                return lay._owner
            lay = lay._parent_lay
        return None

    def _all_widgets(self):
        out = []
        for e in self._items:
            it = e["item"]
            if isinstance(it, QWidgetItem):
                out.append(it._w)
            elif isinstance(it, QLayout):
                out.extend(it._all_widgets())
        return out

    def _adopt(self, w):
        pw = self.parentWidget()
        if pw is not None and w._parent is not pw:
            w._container = self
            w.setParent(pw)
        w._container = self
        if getattr(w, "_auto_hidden", False):
            w._auto_hidden = False
            if w._hidden is True:
                w._hidden = None
        bridge.layout_changed(self)
        w._place()

    def _place_child_soon(self):
        bridge.layout_changed(self)

    def _forget(self, w):
        for e in list(self._items):
            if isinstance(e["item"], QWidgetItem) and e["item"]._w is w:
                self._items.remove(e)
        if w._container is self:
            w._container = None
        bridge.layout_changed(self)

    def _add(self, item, index=-1, **props):
        e = {"item": item, "stretch": 0, "align": 0}
        e.update(props)
        if index < 0 or index >= len(self._items):
            self._items.append(e)
        else:
            self._items.insert(index, e)
        if isinstance(item, QWidgetItem):
            w = item._w
            if w._container is not None and w._container is not self:
                w._container._forget(w)
            self._adopt(w)
        elif isinstance(item, QLayout):
            item._parent_lay = self
            QObject.setParent(item, self)
            if item._spacing < 0:
                item._spacing_changed()
            for w in item._all_widgets():
                pw = self.parentWidget()
                if pw is not None and w._parent is not pw:
                    w.setParent(pw)
        elif isinstance(item, QSpacerItem):
            item._lay = self
        bridge.layout_changed(self)
        return e

    # adding
    def addWidget(self, w, *a, **k):
        if w is None:
            return
        stretch = a[0] if a and not isinstance(a[0], Flag) else k.get("stretch", 0)
        align = a[1] if len(a) > 1 else (a[0] if a and isinstance(a[0], Flag) else k.get("alignment", 0))
        self._add(QWidgetItem(w), stretch=int(stretch or 0), align=int(align or 0))

    def addLayout(self, lay, stretch=0):
        self._add(lay, stretch=int(stretch))

    def addItem(self, item):
        if isinstance(item, QWidgetItem):
            self._add(item)
        elif isinstance(item, QLayout):
            self._add(item)
        else:
            self._add(item)

    def addSpacing(self, n):
        self._add(QSpacerItem(n, n, QSizePolicy.Fixed, QSizePolicy.Fixed), fixed=int(n))

    def addStretch(self, s=0):
        self._add(QSpacerItem(0, 0, QSizePolicy.Expanding, QSizePolicy.Expanding), stretch=int(s), spacer=True)

    def addSpacerItem(self, sp):
        self._add(sp)

    def insertWidget(self, i, w, stretch=0, alignment=0):
        self._add(QWidgetItem(w), int(i), stretch=int(stretch), align=int(alignment))

    def insertLayout(self, i, lay, stretch=0):
        self._add(lay, int(i), stretch=int(stretch))

    def insertSpacing(self, i, n):
        self._add(QSpacerItem(n, n, QSizePolicy.Fixed, QSizePolicy.Fixed), int(i), fixed=int(n))

    def insertStretch(self, i, s=0):
        self._add(QSpacerItem(0, 0, QSizePolicy.Expanding, QSizePolicy.Expanding), int(i), stretch=int(s), spacer=True)

    def insertItem(self, i, item):
        self._add(item, int(i))

    def insertSpacerItem(self, i, sp):
        self._add(sp, int(i))

    # finding and removing
    def count(self): return len(self._items)
    def isEmpty(self): return not self._items

    def itemAt(self, i):
        if 0 <= i < len(self._items):
            return self._items[i]["item"]
        return None

    def takeAt(self, i):
        if not 0 <= i < len(self._items):
            return None
        e = self._items.pop(i)
        it = e["item"]
        if isinstance(it, QWidgetItem):
            w = it._w
            if w._container is self:
                w._container = None
                bridge.place(w._nid, None)          # out of the page until put somewhere again
                bridge.set_prop(w._nid, "vis", False)
                w._place_after_take = True
        elif isinstance(it, QLayout):
            it._parent_lay = None
            bridge.place(it._nid, None)
        elif isinstance(it, QSpacerItem):
            bridge.place(it._nid, None)
        bridge.layout_changed(self)
        return it

    def indexOf(self, x):
        for i, e in enumerate(self._items):
            it = e["item"]
            if it is x or (isinstance(it, QWidgetItem) and it._w is x):
                return i
        return -1

    def removeWidget(self, w):
        i = self.indexOf(w)
        if i >= 0:
            self._items.pop(i)
            if w._container is self:
                w._container = None
                w._place()
            bridge.layout_changed(self)

    def removeItem(self, item):
        i = self.indexOf(item)
        if i >= 0:
            self.takeAt(i)

    def replaceWidget(self, old, new, *a):
        i = self.indexOf(old)
        if i < 0:
            return None
        e = self._items[i]
        self.removeWidget(old)
        self._add(QWidgetItem(new), i, stretch=e.get("stretch", 0), align=e.get("align", 0))
        return QWidgetItem(old)

    # settings
    def setSpacing(self, s):
        self._spacing = int(s)
        self._spacing_changed()

    def _spacing_changed(self):
        bridge.layout_changed(self)
        for it in self._items:                       # nested layouts with no spacing of their own use this one
            sub = it["item"]
            if isinstance(sub, QLayout) and sub._spacing < 0:
                sub._spacing_changed()

    def spacing(self):
        if self._spacing >= 0:
            return self._spacing
        if self._parent_lay is not None:            # Qt: inherited from the parent layout
            return self._parent_lay.spacing()
        return 6
    def horizontalSpacing(self): return self.spacing()
    def verticalSpacing(self): return self.spacing()

    def setContentsMargins(self, *a):
        if len(a) == 1:
            m = a[0]
            a = (m.left(), m.top(), m.right(), m.bottom())
        self._margins = tuple(int(x) for x in a)
        bridge.layout_changed(self)

    def setMargin(self, m): self.setContentsMargins(m, m, m, m)
    def contentsMargins(self): return QMarginsF(*self._eff_margins())
    def getContentsMargins(self): return self._eff_margins()

    def _eff_margins(self):
        if self._margins is not None:
            return self._margins
        if self._owner is not None:
            return (11, 11, 11, 11) if self._owner.isWindow() else (9, 9, 9, 9)
        return (0, 0, 0, 0)

    def setAlignment(self, *a):
        if len(a) == 1:
            self._align = int(a[0])
            bridge.layout_changed(self)
            return True
        x, al = a
        i = self.indexOf(x)
        if i >= 0:
            self._items[i]["align"] = int(al)
            bridge.layout_changed(self)
            return True
        return False

    def setStretch(self, i, s):
        if 0 <= i < len(self._items):
            self._items[i]["stretch"] = int(s)
            bridge.layout_changed(self)

    def stretch(self, i):
        return self._items[i]["stretch"] if 0 <= i < len(self._items) else 0

    def setStretchFactor(self, x, s):
        i = self.indexOf(x)
        if i >= 0:
            self._items[i]["stretch"] = int(s)
            bridge.layout_changed(self)
            return True
        return False

    def setSizeConstraint(self, c):
        self._constraint = int(c)
        bridge.layout_changed(self)

    def sizeConstraint(self): return Flag(self._constraint)
    def setEnabled(self, b): self._enabled = bool(b)
    def isEnabled(self): return self._enabled
    def invalidate(self): bridge.layout_changed(self)
    def update(self): bridge.layout_changed(self)
    def activate(self): bridge.flush(); return True
    def setMenuBar(self, w): self.insertWidget(0, w)
    def menuBar(self): return None
    def layout(self): return self
    def widget(self): return None
    def geometry(self):
        pw = self.parentWidget()
        return pw.rect() if pw is not None else QRect()
    def setGeometry(self, r): pass
    def totalSizeHint(self): return self.sizeHint()
    def contentsRect(self): return self.geometry()

    def sizeHint(self):
        """An estimate (the page lays out for real): the sum of the parts' hints."""
        r = bridge.query("hint", self._nid)
        if r:
            return QSize(r[0], r[1])
        return QSize(0, 0)

    def minimumSize(self):
        return self.sizeHint()

    def maximumSize(self): return QSize(16777215, 16777215)

    def _combined_policy(self):
        """How a nested layout grows: as its items do (any that can grow or expand makes it so)."""
        h = v = 0
        for e in self._items:
            p = _policy_of(e["item"])
            h |= p._h
            v |= p._v
        return QSizePolicy(h or 5, v or 5)

    # what the page needs
    def _sync(self):
        if self._nid is None:
            return
        bridge.set_prop(self._nid, "lay", self._lay_props())
        for i, e in enumerate(self._items):
            it = e["item"]
            nid = it._w._nid if isinstance(it, QWidgetItem) else it._nid
            if nid is None:
                continue
            bridge.place(nid, self._nid, i)
            bridge.set_prop(nid, "item", self._item_props(e, i))
            if isinstance(it, QWidgetItem):
                it._w._apply_visibility()

    def _lay_props(self):
        return {"sp": self.spacing(), "m": list(self._eff_margins()), "fixed": self._constraint == 3,
                "minc": self._constraint in (2, 5), "align": getattr(self, "_align", 0)}

    def _item_props(self, e, i):
        return {}

    def __iter__(self):
        return iter([e["item"] for e in self._items])


QLayout.SizeConstraint = QLayout


def _policy_of(item):
    if isinstance(item, QWidgetItem):
        return item._w._policy
    if isinstance(item, QSpacerItem):
        return QSizePolicy(item._hp, item._vp)
    if isinstance(item, QLayout):
        return item._combined_policy()
    return QSizePolicy()


class QBoxLayout(QLayout):
    LeftToRight, RightToLeft, TopToBottom, BottomToTop = 0, 1, 2, 3
    Direction = None
    KIND = "box"

    def __init__(self, direction=0, parent=None):
        self._dir = int(direction)
        super().__init__(parent)

    def direction(self): return Flag(self._dir)
    def setDirection(self, d): self._dir = int(d); bridge.layout_changed(self)
    def _horizontal(self): return self._dir in (0, 1)

    def _combined_policy(self):
        h, v = 0, 0
        for e in self._items:
            p = _policy_of(e["item"])
            h |= p._h
            v |= p._v
        return QSizePolicy(h or 5, v or 5)

    def _lay_props(self):
        d = super()._lay_props()
        d["dir"] = {0: "row", 1: "row-reverse", 2: "column", 3: "column-reverse"}[self._dir]
        return d

    def _item_props(self, e, i):
        """How the item shares space, as Qt's QBoxLayout decides it (stretch, else expanding, else growing)."""
        horiz = self._horizontal()
        items = [x for x in self._items if not (isinstance(x["item"], QWidgetItem) and x["item"]._w.isHidden())]
        any_stretch = any(x["stretch"] > 0 for x in items)
        main = lambda p: p._h if horiz else p._v      # noqa: E731
        cross = lambda p: p._v if horiz else p._h     # noqa: E731
        any_expanding = any(_expands(main(_policy_of(x["item"]))) for x in items)
        it = e["item"]
        pol = _policy_of(it)
        if any_stretch:
            grow = e["stretch"]
        elif any_expanding:
            grow = 1 if _expands(main(pol)) else 0
        else:
            grow = 1 if _grows(main(pol)) and not isinstance(it, QSpacerItem) else 0
        if isinstance(it, QSpacerItem) and e.get("fixed") is not None:
            grow = 0
        shrink = 0 if (main(pol) == 0 and not isinstance(it, QLayout)) else 1      # Fixed: never smaller
        align = int(e.get("align") or 0)
        d = {"grow": grow, "shrink": shrink, "align": align, "b0": bool(any_stretch and grow > 0),
             "cross": "stretch" if _grows(cross(pol)) or isinstance(it, QLayout) else "center"}
        if isinstance(it, QSpacerItem):
            d["spacer"] = [it._w, it._h] if e.get("fixed") is None else [e["fixed"], e["fixed"]]
            d["horiz"] = horiz
        return d


QBoxLayout.Direction = QBoxLayout


class QHBoxLayout(QBoxLayout):
    def __init__(self, parent=None):
        super().__init__(QBoxLayout.LeftToRight, parent)


class QVBoxLayout(QBoxLayout):
    def __init__(self, parent=None):
        super().__init__(QBoxLayout.TopToBottom, parent)


class QGridLayout(QLayout):
    KIND = "grid"

    def __init__(self, parent=None):
        self._colstretch = {}
        self._rowstretch = {}
        self._colmin = {}
        self._rowmin = {}
        self._hsp = self._vsp = -1
        super().__init__(parent)

    def addWidget(self, w, row=None, col=0, rowspan=1, colspan=1, alignment=0):
        if row is None:
            row = self.rowCount()
        if isinstance(rowspan, Flag) and colspan == 1 and alignment == 0:
            alignment, rowspan = rowspan, 1
        self._add(QWidgetItem(w), pos=(int(row), int(col), int(rowspan), int(colspan)), align=int(alignment))

    def addLayout(self, lay, row=0, col=0, rowspan=1, colspan=1, alignment=0):
        if isinstance(rowspan, Flag):
            alignment, rowspan = rowspan, 1
        self._add(lay, pos=(int(row), int(col), int(rowspan), int(colspan)), align=int(alignment))

    def addItem(self, item, row=0, col=0, rowspan=1, colspan=1, alignment=0):
        self._add(item, pos=(int(row), int(col), int(rowspan), int(colspan)), align=int(alignment))

    def setColumnStretch(self, c, s): self._colstretch[int(c)] = int(s); bridge.layout_changed(self)
    def setRowStretch(self, r, s): self._rowstretch[int(r)] = int(s); bridge.layout_changed(self)
    def columnStretch(self, c): return self._colstretch.get(c, 0)
    def rowStretch(self, r): return self._rowstretch.get(r, 0)
    def setColumnMinimumWidth(self, c, w): self._colmin[int(c)] = int(w); bridge.layout_changed(self)
    def setRowMinimumHeight(self, r, h): self._rowmin[int(r)] = int(h); bridge.layout_changed(self)
    def setHorizontalSpacing(self, s): self._hsp = int(s); bridge.layout_changed(self)
    def setVerticalSpacing(self, s): self._vsp = int(s); bridge.layout_changed(self)
    def horizontalSpacing(self): return self._hsp if self._hsp >= 0 else self.spacing()
    def verticalSpacing(self): return self._vsp if self._vsp >= 0 else self.spacing()
    def setOriginCorner(self, *a): pass

    def rowCount(self):
        return max([e["pos"][0] + e["pos"][2] for e in self._items if "pos" in e] + [0])

    def columnCount(self):
        return max([e["pos"][1] + e["pos"][3] for e in self._items if "pos" in e] + [0])

    def itemAtPosition(self, r, c):
        for e in self._items:
            pr, pc, rs, cs = e.get("pos", (0, 0, 1, 1))
            if pr <= r < pr + rs and pc <= c < pc + cs:
                return e["item"]
        return None

    def getItemPosition(self, i):
        return tuple(self._items[i].get("pos", (0, 0, 1, 1)))

    def _combined_policy(self):
        return QSizePolicy(5, 5)

    def _lay_props(self):
        d = super()._lay_props()
        ncols, nrows = self.columnCount(), self.rowCount()
        cols = []
        for c in range(ncols):
            s = self._colstretch.get(c, 0)
            expanding = any(_expands(_policy_of(e["item"])._h) for e in self._items
                            if "pos" in e and e["pos"][1] <= c < e["pos"][1] + e["pos"][3])
            mn = self._colmin.get(c, 0)
            if s > 0:
                cols.append(f"minmax({mn}px, {s}fr)")
            elif expanding and not any(self._colstretch.values()):
                cols.append(f"minmax({mn}px, 1fr)")
            else:
                cols.append(f"minmax({mn}px, auto)")
        rows = []
        for r in range(nrows):
            s = self._rowstretch.get(r, 0)
            mn = self._rowmin.get(r, 0)
            rows.append(f"minmax({mn}px, {s}fr)" if s > 0 else f"minmax({mn}px, auto)")
        d["cols"] = " ".join(cols) or "auto"
        d["rows"] = " ".join(rows) or "auto"
        d["hsp"] = self.horizontalSpacing()
        d["vsp"] = self.verticalSpacing()
        return d

    def _item_props(self, e, i):
        r, c, rs, cs = e.get("pos", (0, 0, 1, 1))
        pol = _policy_of(e["item"])
        return {"r": r, "c": c, "rs": rs if rs > 0 else -1, "cs": cs if cs > 0 else -1, "align": int(e.get("align") or 0),
                "hgrow": _grows(pol._h), "vgrow": _grows(pol._v)}


class QFormLayout(QLayout):
    KIND = "grid"
    LabelRole, FieldRole, SpanningRole = 0, 1, 2
    FieldsStayAtSizeHint, ExpandingFieldsGrow, AllNonFixedFieldsGrow = 0, 1, 2
    DontWrapRows, WrapLongRows, WrapAllRows = 0, 1, 2
    ItemRole = FieldGrowthPolicy = RowWrapPolicy = None

    def __init__(self, parent=None):
        self._rows = []           # [(label item or None, field item or None, spanning)]
        self._label_align = int(Qt.AlignLeft | Qt.AlignVCenter)
        self._growth = 2          # AllNonFixedFieldsGrow: Qt's default on Windows and Linux (Fusion)
        self._hsp = self._vsp = -1
        self._hidden_rows = set()
        super().__init__(parent)

    def _mk(self, x):
        if x is None:
            return None
        if isinstance(x, str):
            from .controls import QLabel
            lab = QLabel(x)
            return QWidgetItem(lab)
        if isinstance(x, QWidget):
            return QWidgetItem(x)
        return x

    def addRow(self, a, b=None):
        self.insertRow(-1, a, b)

    def insertRow(self, i, a, b=None):
        if b is None and not isinstance(a, str):
            row = (None, self._mk(a), True)
        else:
            row = (self._mk(a), self._mk(b), False)
        if i < 0 or i >= len(self._rows):
            self._rows.append(row)
        else:
            self._rows.insert(i, row)
        self._rebuild()

    def setWidget(self, row, role, w):
        while len(self._rows) <= row:
            self._rows.append((None, None, False))
        lab, fld, span = self._rows[row]
        it = self._mk(w)
        if int(role) == 0:
            self._rows[row] = (it, fld, False)
        elif int(role) == 1:
            self._rows[row] = (lab, it, False)
        else:
            self._rows[row] = (None, it, True)
        self._rebuild()

    setLayout_ = setWidget

    def _rebuild(self):
        # the grid's items, from the rows
        olds = {id(e["item"]) for e in self._items}
        self._items = []
        for r, (lab, fld, span) in enumerate(self._rows):
            if lab is not None:
                self._items.append({"item": lab, "stretch": 0, "align": self._label_align, "pos": (r, 0, 1, 1), "label": True})
            if fld is not None:
                self._items.append({"item": fld, "stretch": 0, "align": 0, "pos": (r, 0 if span else 1, 1, 2 if span else 1)})
        for e in self._items:
            it = e["item"]
            if isinstance(it, QWidgetItem):
                self._adopt(it._w)
            elif isinstance(it, QLayout):
                it._parent_lay = self
                QObject.setParent(it, self)
                pw = self.parentWidget()
                for w in it._all_widgets():
                    if pw is not None and w._parent is not pw:
                        w.setParent(pw)
        bridge.layout_changed(self)

    def removeRow(self, x):
        i = x if isinstance(x, int) else self.getWidgetPosition(x)[0]
        if 0 <= i < len(self._rows):
            lab, fld, _s = self._rows.pop(i)
            for it in (lab, fld):
                if isinstance(it, QWidgetItem):
                    it._w.deleteLater()
            self._rebuild()

    def takeRow(self, x):
        i = x if isinstance(x, int) else self.getWidgetPosition(x)[0]
        if 0 <= i < len(self._rows):
            lab, fld, _s = self._rows.pop(i)
            for it in (lab, fld):
                if isinstance(it, QWidgetItem):
                    it._w._container = None
                    bridge.place(it._w._nid, None)
            self._rebuild()
            return (lab, fld)
        return (None, None)

    def setRowVisible(self, x, vis):
        i = x if isinstance(x, int) else self.getWidgetPosition(x)[0]
        if 0 <= i < len(self._rows):
            for it in self._rows[i][:2]:
                if isinstance(it, QWidgetItem):
                    it._w.setVisible(vis)

    def isRowVisible(self, x):
        i = x if isinstance(x, int) else self.getWidgetPosition(x)[0]
        return any(isinstance(it, QWidgetItem) and not it._w.isHidden() for it in self._rows[i][:2])

    def rowCount(self): return len(self._rows)

    def getWidgetPosition(self, w):
        for r, (lab, fld, span) in enumerate(self._rows):
            if isinstance(lab, QWidgetItem) and lab._w is w:
                return (r, QFormLayout.LabelRole)
            if isinstance(fld, QWidgetItem) and fld._w is w:
                return (r, QFormLayout.SpanningRole if span else QFormLayout.FieldRole)
            if fld is w or lab is w:
                return (r, 1)
        return (-1, 0)

    getLayoutPosition = getWidgetPosition

    def itemAt(self, *a):
        if len(a) == 1:
            return super().itemAt(a[0])
        r, role = a
        if not 0 <= r < len(self._rows):
            return None
        lab, fld, span = self._rows[r]
        return lab if int(role) == 0 else fld

    def labelForField(self, w):
        for lab, fld, _s in self._rows:
            if (isinstance(fld, QWidgetItem) and fld._w is w) or fld is w:
                return lab._w if isinstance(lab, QWidgetItem) else None
        return None

    def setLabelAlignment(self, a): self._label_align = int(a); self._rebuild()
    def labelAlignment(self): return Flag(self._label_align)
    def setFormAlignment(self, a): pass
    def setFieldGrowthPolicy(self, p): self._growth = int(p); bridge.layout_changed(self)
    def setRowWrapPolicy(self, p): pass
    def setHorizontalSpacing(self, s): self._hsp = int(s); bridge.layout_changed(self)
    def setVerticalSpacing(self, s): self._vsp = int(s); bridge.layout_changed(self)
    def horizontalSpacing(self): return self._hsp if self._hsp >= 0 else self.spacing()
    def verticalSpacing(self): return self._vsp if self._vsp >= 0 else self.spacing()

    def _forget(self, w):
        for i, (lab, fld, span) in enumerate(self._rows):
            lab2 = None if isinstance(lab, QWidgetItem) and lab._w is w else lab
            fld2 = None if isinstance(fld, QWidgetItem) and fld._w is w else fld
            self._rows[i] = (lab2, fld2, span)
        super()._forget(w)

    def _lay_props(self):
        d = super()._lay_props()
        d["cols"] = "auto minmax(0, 1fr)"
        d["rows"] = " ".join("auto" for _ in self._rows) or "auto"
        d["hsp"] = self.horizontalSpacing()
        d["vsp"] = self.verticalSpacing()
        d["form"] = True
        return d

    def _item_props(self, e, i):
        r, c, rs, cs = e["pos"]
        it = e["item"]
        pol = _policy_of(it)
        if e.get("label"):
            hgrow = False
        elif self._growth == 2:
            hgrow = pol._h != 0 or isinstance(it, QLayout)
        elif self._growth == 1:
            hgrow = _expands(pol._h) or isinstance(it, QLayout)
        else:
            hgrow = False
        return {"r": r, "c": c, "rs": rs, "cs": cs, "align": int(e.get("align") or 0), "hgrow": hgrow,
                "vgrow": _grows(pol._v) and not e.get("label"), "label": bool(e.get("label"))}


QFormLayout.ItemRole = QFormLayout.FieldGrowthPolicy = QFormLayout.RowWrapPolicy = QFormLayout


class QStackedLayout(QLayout):
    KIND = "stack"
    StackOne, StackAll = 0, 1
    currentChanged = Signal(int)
    widgetRemoved = Signal(int)

    def __init__(self, parent=None):
        self._cur = -1
        super().__init__(parent)

    def addWidget(self, w, *a):
        self._add(QWidgetItem(w))
        if self._cur < 0:
            self.setCurrentIndex(0)
        return len(self._items) - 1

    def insertWidget(self, i, w):
        self._add(QWidgetItem(w), int(i))
        if self._cur < 0:
            self.setCurrentIndex(0)
        elif int(i) <= self._cur:
            self._cur += 1
        return int(i)

    def widget(self, i=None):
        if i is None:
            return None
        it = self.itemAt(i)
        return it._w if isinstance(it, QWidgetItem) else None

    def currentIndex(self): return self._cur
    def currentWidget(self): return self.widget(self._cur) if self._cur >= 0 else None

    def setCurrentIndex(self, i):
        i = int(i)
        if not 0 <= i < len(self._items):
            return
        changed = i != self._cur
        self._cur = i
        bridge.layout_changed(self)
        if changed:
            self.currentChanged.emit(i)

    def setCurrentWidget(self, w):
        i = self.indexOf(w)
        if i >= 0:
            self.setCurrentIndex(i)

    def setStackingMode(self, m): pass

    def removeWidget(self, w):
        i = self.indexOf(w)
        super().removeWidget(w)
        if i >= 0:
            if self._cur >= len(self._items):
                self._cur = len(self._items) - 1
            elif i < self._cur:
                self._cur -= 1
            bridge.layout_changed(self)
            self.widgetRemoved.emit(i)

    def _lay_props(self):
        d = super()._lay_props()
        cur = self.currentWidget()
        d["cur"] = cur._nid if cur is not None else None
        return d


# ============================================================================================ the application
class QApplication(QObject):
    """Qt's application object: the stylesheet, palette and font, the clipboard, the screen."""
    focusChanged = Signal(object, object)
    applicationStateChanged = Signal(object)
    paletteChanged = Signal(object)
    fontChanged = Signal(object)
    lastWindowClosed = Signal()
    aboutToQuit = Signal()
    primaryScreenChanged = Signal(object)
    screenAdded = Signal(object)
    _instance = None
    _sheet = ""
    _palette = None
    _font = None
    _style = None
    _override = []
    _clip = None
    _screen = None
    _icon = None
    _name = "FreeShape"

    def __init__(self, *a):
        super().__init__()
        QApplication._instance = self
        from .core import QCoreApplication
        QCoreApplication._instance = self

    def __getattr__(self, name):
        from .core import QCoreApplication
        v = getattr(QCoreApplication, name, None)
        if v is not None:
            return v
        return QObject.__getattr__(self, name)

    @staticmethod
    def instance(): return QApplication._instance

    def exec(self):
        return bridge.run_app()
    exec_ = exec

    @staticmethod
    def quit(): bridge.quit_app()
    @staticmethod
    def exit(code=0): bridge.quit_app()
    @staticmethod
    def processEvents(*a): bridge.process_events()
    @staticmethod
    def sendPostedEvents(*a): bridge.process_events()
    @staticmethod
    def flush(): bridge.flush()

    @staticmethod
    def setStyleSheet(s):
        QApplication._sheet = str(s or "")
        from . import qss
        bridge.send_command("appSheet", qss.app_css(QApplication._sheet))

    @staticmethod
    def styleSheet(): return QApplication._sheet

    @staticmethod
    def setPalette(p, *a):
        QApplication._palette = QPalette(p)
        roles = {"window": QPalette.Window, "text": QPalette.WindowText, "base": QPalette.Base,
                 "itext": QPalette.Text, "btn": QPalette.Button, "btext": QPalette.ButtonText,
                 "hl": QPalette.Highlight, "hltext": QPalette.HighlightedText, "mid": QPalette.Mid,
                 "dark": QPalette.Dark, "light": QPalette.Light, "tipbase": QPalette.ToolTipBase,
                 "tiptext": QPalette.ToolTipText, "place": QPalette.PlaceholderText, "alt": QPalette.AlternateBase,
                 "link": QPalette.Link, "mid2": QPalette.Midlight}
        d = {k: QApplication._palette.color(r).css() for k, r in roles.items()}
        d["disabled"] = QApplication._palette.color(QPalette.Disabled, QPalette.Text).css()
        bridge.send_command("appPalette", d)

    @staticmethod
    def palette(*a): return QPalette(QApplication._palette) if QApplication._palette else QPalette()

    @staticmethod
    def setFont(f, *a):
        QApplication._font = QFont(f)
        bridge.send_command("appFont", QApplication._font.cssDecl())

    @staticmethod
    def font(*a): return QFont(QApplication._font) if QApplication._font else QFont()

    @staticmethod
    def setStyle(s):
        QApplication._style = s if not isinstance(s, str) else None

    @staticmethod
    def style():
        if QApplication._style is None:
            from .style import QCommonStyle
            QApplication._style = QCommonStyle()
        return QApplication._style

    @staticmethod
    def clipboard():
        from .gui import QClipboard
        if QApplication._clip is None:
            QApplication._clip = QClipboard()
        return QApplication._clip

    @staticmethod
    def primaryScreen():
        from .gui import QScreen
        if QApplication._screen is None:
            QApplication._screen = QScreen()
        return QApplication._screen

    @staticmethod
    def screens(): return [QApplication.primaryScreen()]
    @staticmethod
    def screenAt(*a): return QApplication.primaryScreen()

    @staticmethod
    def activeWindow():
        from . import dispatch
        return dispatch.active_window()

    @staticmethod
    def activeModalWidget():
        from . import dispatch
        return dispatch.modal_top()

    @staticmethod
    def activePopupWidget():
        from . import dispatch
        return dispatch.popup_top()

    @staticmethod
    def focusWidget():
        from . import dispatch
        return dispatch.focus_widget()

    @staticmethod
    def widgetAt(*a):
        p = a[0] if len(a) == 1 else QPoint(a[0], a[1])
        nid = bridge.query("widgetAt", [p.x(), p.y()])
        return bridge.nodes.get(nid) if nid else None

    @staticmethod
    def topLevelWidgets():
        return [w for w in list(bridge.nodes.values()) if isinstance(w, QWidget) and w.isWindow()]

    @staticmethod
    def allWidgets():
        return [w for w in list(bridge.nodes.values()) if isinstance(w, QWidget)]

    @staticmethod
    def keyboardModifiers():
        from . import dispatch
        return Flag(dispatch.mods_now())

    queryKeyboardModifiers = keyboardModifiers

    @staticmethod
    def mouseButtons():
        from . import dispatch
        return Flag(dispatch.buttons_now())

    @staticmethod
    def setOverrideCursor(c):
        c = c if isinstance(c, QCursor) else QCursor(c)
        QApplication._override.append(c)
        from .core import CURSOR_CSS
        bridge.send_command("overrideCursor", CURSOR_CSS.get(c._shape, "default"))

    @staticmethod
    def changeOverrideCursor(c):
        if QApplication._override:
            QApplication._override.pop()
        QApplication.setOverrideCursor(c)

    @staticmethod
    def restoreOverrideCursor():
        if QApplication._override:
            QApplication._override.pop()
        from .core import CURSOR_CSS
        c = QApplication._override[-1] if QApplication._override else None
        bridge.send_command("overrideCursor", CURSOR_CSS.get(c._shape, "default") if c else None)

    @staticmethod
    def overrideCursor(): return QApplication._override[-1] if QApplication._override else None

    @staticmethod
    def setWindowIcon(i): QApplication._icon = i
    @staticmethod
    def windowIcon(): return QApplication._icon or QIcon()
    @staticmethod
    def beep(): pass
    @staticmethod
    def setQuitOnLastWindowClosed(*a): pass
    @staticmethod
    def setDoubleClickInterval(*a): pass
    @staticmethod
    def doubleClickInterval(): return 400
    @staticmethod
    def startDragDistance(): return 10
    @staticmethod
    def setStartDragDistance(*a): pass
    @staticmethod
    def setEffectEnabled(*a): pass
    @staticmethod
    def isEffectEnabled(*a): return False
    @staticmethod
    def setHighDpiScaleFactorRoundingPolicy(*a): pass
    @staticmethod
    def platformName(): return "browser"
    @staticmethod
    def applicationState(): return Flag(4)
    @staticmethod
    def setDesktopFileName(*a): pass
    @staticmethod
    def setApplicationDisplayName(*a): pass
    @staticmethod
    def applicationDisplayName(): return "FreeShape"
    @staticmethod
    def setApplicationName(n): QApplication._name = n
    @staticmethod
    def applicationName(): return QApplication._name
    @staticmethod
    def setOrganizationName(*a): pass
    @staticmethod
    def organizationName(): return ""
    @staticmethod
    def setOrganizationDomain(*a): pass
    @staticmethod
    def setApplicationVersion(*a): pass
    @staticmethod
    def applicationVersion(): return ""
    @staticmethod
    def setAttribute(*a): pass
    @staticmethod
    def testAttribute(*a): return False
    @staticmethod
    def styleHints(): return _StyleHints()
    @staticmethod
    def desktop(): return _Desktop()
    @staticmethod
    def setLayoutDirection(*a): pass
    @staticmethod
    def layoutDirection(): return Qt.LeftToRight
    @staticmethod
    def isRightToLeft(): return False
    @staticmethod
    def isLeftToRight(): return True
    @staticmethod
    def closeAllWindows(): pass
    @staticmethod
    def alert(*a): pass
    @staticmethod
    def setCursorFlashTime(*a): pass
    @staticmethod
    def setWheelScrollLines(*a): pass
    @staticmethod
    def wheelScrollLines(): return 3
    @staticmethod
    def keyboardInputInterval(): return 400
    @staticmethod
    def instanceExists(): return QApplication._instance is not None
    # (translate / installTranslator / removeTranslator: QCoreApplication's, which use the installed translators)
    translate = staticmethod(lambda ctx, s, disambiguation=None, n=-1: _core.QCoreApplication.translate(ctx, s, disambiguation, n))
    installTranslator = staticmethod(lambda t: _core.QCoreApplication.installTranslator(t))
    removeTranslator = staticmethod(lambda t: _core.QCoreApplication.removeTranslator(t))
    @staticmethod
    def applicationDirPath(): return "/home/pyodide"
    @staticmethod
    def arguments(): return ["freeshape"]

    def installEventFilter(self, f):
        from .core import QCoreApplication
        QCoreApplication.installEventFilter(self, f)

    def removeEventFilter(self, f):
        from .core import QCoreApplication
        QCoreApplication.removeEventFilter(self, f)

    @staticmethod
    def postEvent(obj, ev, *a):
        bridge.post(lambda: bridge.deliver(obj, ev))

    @staticmethod
    def sendEvent(obj, ev):
        return bridge.deliver(obj, ev)


class _StyleHints:
    def colorScheme(self): return Flag(1)
    def __getattr__(self, n):
        if n.endswith("Changed"):
            return BoundSignal()
        return lambda *a: 400 if "Interval" in n else 0


class _Desktop:
    def screenGeometry(self, *a): return QApplication.primaryScreen().geometry()
    availableGeometry = screenGeometry
    def screenNumber(self, *a): return 0
