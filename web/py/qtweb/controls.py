"""PySide6.QtWidgets controls for FreeShape in a browser: labels, buttons, text boxes, lists of choices,
spin boxes, sliders, scroll areas, tabs, splitters, group boxes, the main window and the OpenGL view.

Each is an HTML control on the page (ui.js); the state lives here and changes are sent to the page, and what the
user does there comes back as events (dispatch.py) that set the state and emit Qt's signals.
"""
from __future__ import annotations

import math

from . import bridge
from .core import Qt, Flag, QObject, Signal, BoundSignal, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, QEvent, missing
from .gui import (QFont, QFontMetrics, QIcon, QPixmap, QImage, QPalette, QColor, QAction, QKeySequence, QPainter,
                  QValidator)
from .widgets import (QWidget, QSizePolicy, QBoxLayout, QHBoxLayout, QVBoxLayout, QStackedLayout, QLayout,
                      QApplication, QWidgetItem)


def native(cls):
    """A control the page draws itself: its own handlers don't count as the program's (see widgets._wants)."""
    cls._NATIVE_BASE = cls
    cls._NATIVE_PAINT = True
    return cls


# ============================================================================================ frames and labels
@native
class QFrame(QWidget):
    NoFrame, Box, Panel, WinPanel, HLine, VLine, StyledPanel = 0, 1, 2, 3, 4, 5, 6
    Plain, Raised, Sunken = 0x10, 0x20, 0x30
    Shape = Shadow = None

    def __init__(self, parent=None, flags=None, *a, **k):
        self._shape = 0
        self._shadow = 0x10
        self._lw = 1
        super().__init__(parent, flags, *a, **k)

    def setFrameShape(self, s):
        self._shape = int(s)
        bridge.set_prop(self._nid, "frame", self._shape)
        if self._shape == 4:
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        elif self._shape == 5:
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

    def frameShape(self): return Flag(self._shape)
    def setFrameShadow(self, s): self._shadow = int(s)
    def frameShadow(self): return Flag(self._shadow)
    def setFrameStyle(self, s): self.setFrameShape(int(s) & 0x0F); self.setFrameShadow(int(s) & 0xF0)
    def frameStyle(self): return self._shape | self._shadow
    def setLineWidth(self, w): self._lw = int(w)
    def lineWidth(self): return self._lw
    def setMidLineWidth(self, w): pass
    def frameWidth(self): return 0 if self._shape == 0 else self._lw
    def setFrameRect(self, r): pass
    def frameRect(self): return self.rect()


QFrame.Shape = QFrame.Shadow = QFrame


@native
class QLabel(QFrame):
    KIND = "label"
    linkActivated = Signal(str)
    linkHovered = Signal(str)

    def __init__(self, text="", parent=None, flags=None, **k):
        if isinstance(text, QWidget):
            text, parent = "", text
        self._text = ""
        self._pix = None
        self._align = int(Qt.AlignLeft | Qt.AlignVCenter)
        self._wrap = False
        self._fmt = int(Qt.AutoText)
        self._buddy = None
        self._interact = 0
        self._scaled = False
        self._indent = -1
        self._margin = 0
        self._open_links = False
        super().__init__(parent, flags, **k)
        if text:
            self.setText(text)

    def setText(self, t):
        self._text = "" if t is None else str(t)
        self._pix = None
        rich = self._is_rich()
        bridge.set_prop(self._nid, "pix", None)
        bridge.set_prop(self._nid, "text", [self._text, rich])
        if self._container is not None and self.isVisible():
            pass

    def _is_rich(self):
        if self._fmt == int(Qt.RichText):
            return True
        if self._fmt == int(Qt.PlainText):
            return False
        t = self._text.lstrip()
        return t.startswith("<") or ("<" in t and ">" in t and any(tag in t.lower() for tag in
                                                                  ("<b>", "<i>", "<br", "<a ", "<span", "<p", "<font",
                                                                   "<u>", "<table", "<div", "<ul", "<li", "<hr",
                                                                   "<small", "<big", "<sup", "<sub", "<img", "<h1",
                                                                   "<h2", "<h3", "<code", "<pre", "&nbsp;", "<tt")))

    def text(self): return self._text

    def setPixmap(self, pm):
        self._pix = pm
        self._text = ""
        bridge.set_prop(self._nid, "text", None)
        if pm is None or pm.isNull():
            bridge.set_prop(self._nid, "pix", None)
            return
        bridge.set_prop(self._nid, "pix", [bridge.picture_ref(pm), pm._w / pm._dpr, pm._h / pm._dpr, self._scaled])

    def pixmap(self): return self._pix if self._pix is not None else QPixmap()
    def setPicture(self, p): self.setPixmap(p)
    def setMovie(self, m): pass
    def clear(self): self.setText("")
    def setNum(self, n): self.setText(str(n))

    def setAlignment(self, a):
        self._align = int(a)
        bridge.set_prop(self._nid, "align", self._align)

    def alignment(self): return Flag(self._align)

    def setWordWrap(self, b):
        self._wrap = bool(b)
        bridge.set_prop(self._nid, "wrap", self._wrap)

    def wordWrap(self): return self._wrap

    def setTextFormat(self, f):
        self._fmt = int(f)
        if self._text:
            self.setText(self._text)

    def textFormat(self): return Flag(self._fmt)
    def setBuddy(self, w): self._buddy = w
    def buddy(self): return self._buddy

    def setTextInteractionFlags(self, f):
        self._interact = int(f)
        bridge.set_prop(self._nid, "select", bool(self._interact & 1))

    def textInteractionFlags(self): return Flag(self._interact)

    def setOpenExternalLinks(self, b):
        self._open_links = bool(b)
        bridge.set_prop(self._nid, "links", self._open_links)

    def openExternalLinks(self): return self._open_links

    def setScaledContents(self, b):
        self._scaled = bool(b)
        if self._pix is not None:
            self.setPixmap(self._pix)

    def hasScaledContents(self): return self._scaled
    def setIndent(self, n): self._indent = int(n); bridge.set_prop(self._nid, "indent", self._indent)
    def indent(self): return self._indent
    def setMargin(self, m): self._margin = int(m); bridge.set_prop(self._nid, "margin", self._margin)
    def margin(self): return self._margin
    def selectedText(self): return ""
    def hasSelectedText(self): return False
    def setSelection(self, *a): pass

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        if self._pix is not None and not self._pix.isNull():
            return QSize(self._pix.width(), self._pix.height())
        lines = (self._plain() or " ").split("\n")
        return QSize(max(fm.horizontalAdvance(t) for t in lines) + 2 * self._margin, fm.lineSpacing() * len(lines) + 2 * self._margin)

    def minimumSizeHint(self):
        return self.sizeHint()

    def _plain(self):
        if not self._is_rich():
            return self._text
        import re
        t = re.sub(r"<br\s*/?>", "\n", self._text, flags=re.I)
        t = re.sub(r"<[^>]+>", "", t)
        return t.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


# ============================================================================================ buttons
@native
class QAbstractButton(QWidget):
    KIND = "button"
    clicked = Signal(bool)
    toggled = Signal(bool)
    pressed = Signal()
    released = Signal()
    DEFAULT_POLICY = (1, 0)

    def __init__(self, *a, **k):
        parent = next((x for x in a if isinstance(x, QWidget)), k.pop("parent", None))
        text = next((x for x in a if isinstance(x, str)), "")
        icon = next((x for x in a if isinstance(x, QIcon)), None)
        self._text = ""
        self._icon = QIcon()
        self._isz = QSize(16, 16)
        self._checkable = False
        self._checked = False
        self._auto_excl = False
        self._auto_repeat = False
        self._group = None
        self._shortcut = None
        self._down = False
        super().__init__(parent, **k)
        self.setFocusPolicy(Qt.StrongFocus)
        if text:
            self.setText(text)
        if icon is not None:
            self.setIcon(icon)

    def setText(self, t):
        self._text = str(t or "")
        bridge.set_prop(self._nid, "btext", self._text.replace("&&", "\0").replace("&", "").replace("\0", "&"))
        self.updateGeometry()

    def text(self): return self._text

    def setIcon(self, i):
        self._icon = QIcon(i) if i is not None else QIcon()
        self._send_icon()

    def _send_icon(self):
        sz = max(self._isz.width(), self._isz.height())
        bridge.set_prop(self._nid, "icon", bridge.icon_ref(self._icon, int(sz * max(1.0, bridge.dpr()))))
        bridge.set_prop(self._nid, "isz", [self._isz.width(), self._isz.height()])

    def icon(self): return QIcon(self._icon)

    def setIconSize(self, s):
        self._isz = QSize(s)
        self._send_icon()

    def iconSize(self): return QSize(self._isz)

    def setCheckable(self, b):
        self._checkable = bool(b)
        bridge.set_prop(self._nid, "checkable", self._checkable)

    def isCheckable(self): return self._checkable
    def isChecked(self): return self._checked

    def setChecked(self, b):
        b = bool(b)
        if not self._checkable or b == self._checked:
            return
        if not b and self._exclusive_peer_needed():
            return
        self._checked = b
        bridge.set_prop(self._nid, "checked", b)
        if b:
            self._uncheck_peers()
        self.toggled.emit(b)
        self._after_toggle()

    def _after_toggle(self): pass

    def _exclusive_peers(self):
        if self._group is not None and self._group._exclusive:
            return [b for b in self._group._buttons if b is not self]
        if self._auto_excl and isinstance(self._parent, QWidget):
            return [c for c in self._parent._children if isinstance(c, QAbstractButton) and c is not self
                    and c._auto_excl and c._group is None]
        return []

    def _exclusive_peer_needed(self):
        return bool(self._exclusive_peers()) and self._checked and (self._group is None or self._group._exclusive)

    def _uncheck_peers(self):
        for b in self._exclusive_peers():
            if b._checked:
                b._checked = False
                bridge.set_prop(b._nid, "checked", False)
                b.toggled.emit(False)
                b._after_toggle()

    def toggle(self):
        if self._checkable:
            self.setChecked(not self._checked)

    def click(self):
        """What a click does: toggle (if checkable), then clicked(checked)."""
        if not self.isEnabled():
            return
        self.pressed.emit()
        self.released.emit()
        if self._checkable:
            if not (self._checked and self._exclusive_peers() and (self._group is None or self._group._exclusive)):
                self.setChecked(not self._checked)
        self.clicked.emit(self._checked)
        if self._group is not None:
            self._group._clicked(self)
        self._clicked_extra()

    def _clicked_extra(self): pass
    def animateClick(self, *a): bridge.post(self.click)
    def setAutoExclusive(self, b): self._auto_excl = bool(b)
    def autoExclusive(self): return self._auto_excl
    def setAutoRepeat(self, b): self._auto_repeat = bool(b); bridge.set_prop(self._nid, "repeat", self._auto_repeat)
    def autoRepeat(self): return self._auto_repeat
    def setAutoRepeatDelay(self, *a): pass
    def setAutoRepeatInterval(self, *a): pass
    def setShortcut(self, s):
        self._shortcut = QKeySequence(s)
        from .gui import QShortcut
        sc = QShortcut(self._shortcut, self)
        sc.activated.connect(self.animateClick)
    def shortcut(self): return self._shortcut or QKeySequence()
    def group(self): return self._group
    def setDown(self, b): self._down = bool(b); bridge.set_prop(self._nid, "down", self._down)
    def isDown(self): return self._down
    def hitButton(self, p): return self.rect().contains(p)
    def mousePressEvent(self, e): e.accept()
    def mouseReleaseEvent(self, e): e.accept()
    def mouseMoveEvent(self, e): e.accept()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        w = fm.horizontalAdvance(self._text.replace("&", "")) if self._text else 0
        iw = self._isz.width() if not self._icon.isNull() else 0
        return QSize(w + iw + (4 if w and iw else 0) + 16, max(fm.height(), self._isz.height() if iw else 0) + 8)


@native
class QPushButton(QAbstractButton):
    def __init__(self, *a, **k):
        self._default = False
        self._auto_default = True
        self._flat = False
        self._menu = None
        super().__init__(*a, **k)
        bridge.set_prop(self._nid, "bkind", "push")

    def setDefault(self, b):
        self._default = bool(b)
        bridge.set_prop(self._nid, "default", self._default)

    def isDefault(self): return self._default
    def setAutoDefault(self, b): self._auto_default = bool(b)
    def autoDefault(self): return self._auto_default
    def setFlat(self, b): self._flat = bool(b); bridge.set_prop(self._nid, "flat", self._flat)
    def isFlat(self): return self._flat

    def setMenu(self, m):
        self._menu = m
        bridge.set_prop(self._nid, "hasmenu", m is not None)

    def menu(self): return self._menu

    def showMenu(self):
        if self._menu is not None:
            self._menu.exec(self.mapToGlobal(QPoint(0, self.height())))

    def _clicked_extra(self):
        if self._menu is not None:
            self.showMenu()


@native
class QToolButton(QAbstractButton):
    KIND = "button"
    DelayedPopup, MenuButtonPopup, InstantPopup = 0, 1, 2
    ToolButtonPopupMode = None
    triggered = Signal(object)
    DEFAULT_POLICY = (0, 0)

    def __init__(self, *a, **k):
        self._style = int(Qt.ToolButtonIconOnly)
        self._popup = 0
        self._menu = None
        self._default_action = None
        self._arrow = 0
        self._auto_raise = False
        super().__init__(*a, **k)
        self.setFocusPolicy(Qt.TabFocus)
        bridge.set_prop(self._nid, "bkind", "tool")
        bridge.set_prop(self._nid, "tbstyle", self._style)
        self._isz = QSize(16, 16)

    def setToolButtonStyle(self, s):
        self._style = int(s)
        bridge.set_prop(self._nid, "tbstyle", self._style)

    def toolButtonStyle(self): return Flag(self._style)

    def setPopupMode(self, m):
        self._popup = int(m)
        bridge.set_prop(self._nid, "popup", self._popup)
        self.setProperty("popupMode", str(self._popup))

    def popupMode(self): return Flag(self._popup)

    def setMenu(self, m):
        self._menu = m
        bridge.set_prop(self._nid, "hasmenu", m is not None)

    def menu(self): return self._menu

    def showMenu(self):
        m = self._menu or (self._default_action.menu() if self._default_action is not None else None)
        if m is not None:
            bridge.set_prop(self._nid, "down", True)
            m.exec(self.mapToGlobal(QPoint(0, self.height())))
            bridge.set_prop(self._nid, "down", False)

    def setArrowType(self, t):
        self._arrow = int(t)
        bridge.set_prop(self._nid, "arrow", self._arrow)

    def arrowType(self): return Flag(self._arrow)

    def setAutoRaise(self, b):
        self._auto_raise = bool(b)
        bridge.set_prop(self._nid, "autoraise", self._auto_raise)

    def autoRaise(self): return self._auto_raise

    def setDefaultAction(self, act):
        if self._default_action is not None:
            try:
                self._default_action.changed.disconnect(self._sync_action)
            except Exception:
                pass
        self._default_action = act
        if act is None:
            return
        if act not in self._actions:
            self._actions.append(act)
        act.changed.connect(self._sync_action)
        self._sync_action()

    def defaultAction(self): return self._default_action

    def _sync_action(self):
        a = self._default_action
        if a is None:
            return
        QAbstractButton.setText(self, a.iconText())
        if a.icon() is not None and not a.icon().isNull():
            QAbstractButton.setIcon(self, a.icon())
        self.setToolTip(a.toolTip())
        self.setCheckable(a.isCheckable())
        if a.isCheckable():
            self._checked = a.isChecked()
            bridge.set_prop(self._nid, "checked", self._checked)
        self.setEnabled(a.isEnabled())
        self.setVisible(a.isVisible()) if not a.isVisible() else None
        if a.menu() is not None:
            bridge.set_prop(self._nid, "hasmenu", True)

    def click(self):
        if not self.isEnabled():
            return
        if self._popup == 2 and (self._menu is not None or (self._default_action and self._default_action.menu())):
            self.pressed.emit()
            self.showMenu()
            self.released.emit()
            return
        if self._default_action is not None:
            self.pressed.emit()
            self.released.emit()
            self._default_action.trigger()
            self._checked = self._default_action.isChecked()
            bridge.set_prop(self._nid, "checked", self._checked)
            self.clicked.emit(self._checked)
            self.triggered.emit(self._default_action)
            return
        super().click()

    def _menu_arrow_clicked(self):
        self.showMenu()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        txt = self._text.replace("&", "")
        has_icon = not self._icon.isNull()
        iw, ih = (self._isz.width(), self._isz.height()) if has_icon else (0, 0)
        tw = fm.horizontalAdvance(txt) if txt and (self._style != 0 or not has_icon) else 0
        if self._style == 3:
            w, h = max(iw, tw), ih + (fm.height() if tw else 0)
        else:
            w, h = iw + tw + (4 if iw and tw else 0), max(ih, fm.height() if tw else 0)
        return QSize(w + 8 + (10 if self._popup == 1 else 0), h + 8)


QToolButton.ToolButtonPopupMode = QToolButton


@native
class QCheckBox(QAbstractButton):
    KIND = "check"
    stateChanged = Signal(int)
    checkStateChanged = Signal(object)
    DEFAULT_POLICY = (5, 0)

    def __init__(self, *a, **k):
        self._tristate = False
        self._state = 0
        super().__init__(*a, **k)
        self._checkable = True

    def sizeHint(self):
        # Qt with FreeShape's stylesheet: the 14 px box, 6 px spacing and 2 px of focus margin, then the text
        fm = QFontMetrics(self.font())
        w = fm.horizontalAdvance(self._text.replace("&", "")) if self._text else 0
        iw = self._isz.width() + 4 if not self._icon.isNull() else 0
        return QSize(14 + (8 + w if w else 0) + iw, max(fm.height(), 14))

    def setTristate(self, b=True): self._tristate = bool(b)
    def isTristate(self): return self._tristate
    def checkState(self): return Flag(self._state)

    def setCheckState(self, s):
        s = int(s)
        if s == self._state:
            return
        self._state = s
        was = self._checked
        self._checked = s != 0
        bridge.set_prop(self._nid, "checked", s)
        self.stateChanged.emit(s)
        self.checkStateChanged.emit(Flag(s))
        if was != self._checked:
            self.toggled.emit(self._checked)

    def setChecked(self, b):
        self.setCheckState(2 if b else 0)

    def click(self):
        if not self.isEnabled():
            return
        if self._tristate:
            self.setCheckState((self._state + 1) % 3)
        else:
            self.setCheckState(0 if self._state else 2)
        self.clicked.emit(self._checked)
        if self._group is not None:
            self._group._clicked(self)

    def nextCheckState(self): self.click()


@native
class QRadioButton(QAbstractButton):
    KIND = "radio"
    DEFAULT_POLICY = (5, 0)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._checkable = True
        self._auto_excl = True


class QButtonGroup(QObject):
    buttonClicked = Signal(object)
    buttonToggled = Signal(object, bool)
    buttonPressed = Signal(object)
    buttonReleased = Signal(object)
    idClicked = Signal(int)
    idToggled = Signal(int, bool)
    idPressed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._buttons = []
        self._ids = {}
        self._exclusive = True

    def addButton(self, b, bid=-1):
        if b not in self._buttons:
            self._buttons.append(b)
        b._group = self
        self._ids[id(b)] = bid if bid != -1 else -(len(self._buttons) + 1)
        b.toggled.connect(lambda on, bb=b: (self.buttonToggled.emit(bb, on), self.idToggled.emit(self.id(bb), on)))

    def removeButton(self, b):
        if b in self._buttons:
            self._buttons.remove(b)
            b._group = None

    def buttons(self): return list(self._buttons)
    def button(self, bid): return next((b for b in self._buttons if self._ids.get(id(b)) == bid), None)
    def checkedButton(self): return next((b for b in self._buttons if b._checked), None)
    def checkedId(self):
        b = self.checkedButton()
        return self.id(b) if b is not None else -1
    def id(self, b): return self._ids.get(id(b), -1)
    def setId(self, b, bid): self._ids[id(b)] = bid
    def setExclusive(self, b): self._exclusive = bool(b)
    def exclusive(self): return self._exclusive

    def _clicked(self, b):
        self.buttonClicked.emit(b)
        self.idClicked.emit(self.id(b))


# ============================================================================================ text boxes
@native
class QLineEdit(QWidget):
    KIND = "line"
    Normal, NoEcho, Password, PasswordEchoOnEdit = 0, 1, 2, 3
    LeadingPosition, TrailingPosition = 0, 1
    EchoMode = ActionPosition = None
    textChanged = Signal(str)
    textEdited = Signal(str)
    returnPressed = Signal()
    editingFinished = Signal()
    selectionChanged = Signal()
    cursorPositionChanged = Signal(int, int)
    inputRejected = Signal()
    DEFAULT_POLICY = (7, 0)

    def __init__(self, text="", parent=None, **k):
        if isinstance(text, QWidget):
            text, parent = "", text
        self._text = ""
        self._ph = ""
        self._ro = False
        self._echo = 0
        self._maxlen = 32767
        self._validator = None
        self._align = int(Qt.AlignLeft | Qt.AlignVCenter)
        self._clear_btn = False
        self._frame = True
        self._modified = False
        self._cursor = 0
        self._completer = None
        self._edit_actions = []
        self._sel = (0, 0)
        super().__init__(parent, **k)
        self.setFocusPolicy(Qt.StrongFocus)
        if text:
            self.setText(text)

    def setText(self, t):
        t = "" if t is None else str(t)
        self._modified = False
        self._cursor = len(t)
        if t == self._text:
            bridge.set_prop(self._nid, "value", [t, self._serial()])
            return
        self._text = t
        bridge.set_prop(self._nid, "value", [t, self._serial()])
        self.textChanged.emit(t)

    _SERIAL = [0]

    def _serial(self):
        QLineEdit._SERIAL[0] += 1
        return QLineEdit._SERIAL[0]

    def text(self): return self._text
    def displayText(self): return self._text if self._echo == 0 else "•" * len(self._text)

    def _user_text(self, t):
        """Typed on the page."""
        if self._validator is not None:
            st = self._validator.validate(t, len(t))
            state = st[0] if isinstance(st, tuple) else st
            if int(state) == 0:
                bridge.set_prop(self._nid, "value", [self._text, self._serial()])
                self.inputRejected.emit()
                return
        if t == self._text:
            return
        self._text = t
        self._modified = True
        self._cursor = len(t)
        self.textEdited.emit(t)
        self.textChanged.emit(t)
        if self._completer is not None:
            self._completer._typed(self, t)

    def setPlaceholderText(self, t):
        self._ph = str(t or "")
        bridge.set_prop(self._nid, "ph", self._ph)

    def placeholderText(self): return self._ph

    def setReadOnly(self, b):
        self._ro = bool(b)
        bridge.set_prop(self._nid, "ro", self._ro)

    def isReadOnly(self): return self._ro

    def setEchoMode(self, m):
        self._echo = int(m)
        bridge.set_prop(self._nid, "echo", self._echo)

    def echoMode(self): return Flag(self._echo)
    def setMaxLength(self, n): self._maxlen = int(n); bridge.set_prop(self._nid, "maxlen", self._maxlen)
    def maxLength(self): return self._maxlen
    def setValidator(self, v): self._validator = v
    def validator(self): return self._validator

    def hasAcceptableInput(self):
        if self._validator is None:
            return True
        st = self._validator.validate(self._text, len(self._text))
        return int(st[0] if isinstance(st, tuple) else st) == 2

    def setAlignment(self, a):
        self._align = int(a)
        bridge.set_prop(self._nid, "align", self._align)

    def alignment(self): return Flag(self._align)

    def setClearButtonEnabled(self, b):
        self._clear_btn = bool(b)
        bridge.set_prop(self._nid, "clearbtn", self._clear_btn)

    def isClearButtonEnabled(self): return self._clear_btn
    def setFrame(self, b): self._frame = bool(b); bridge.set_prop(self._nid, "noframe", not self._frame)
    def hasFrame(self): return self._frame
    def isModified(self): return self._modified
    def setModified(self, b): self._modified = bool(b)
    def clear(self): self.setText("")
    def selectAll(self): bridge.send_command("select", [self._nid, 0, -1])
    def deselect(self): bridge.send_command("select", [self._nid, self._cursor, self._cursor])

    def setSelection(self, start, n):
        bridge.send_command("select", [self._nid, int(start), int(start) + int(n)])

    def hasSelectedText(self):
        r = bridge.query("selection", self._nid)
        return bool(r and r[1] > r[0])

    def selectedText(self):
        r = bridge.query("selection", self._nid)
        return self._text[r[0]:r[1]] if r else ""

    def selectionStart(self):
        r = bridge.query("selection", self._nid)
        return r[0] if r and r[1] > r[0] else -1

    def cursorPosition(self):
        r = bridge.query("selection", self._nid)
        return r[1] if r else self._cursor

    def setCursorPosition(self, p):
        self._cursor = int(p)
        bridge.send_command("select", [self._nid, int(p), int(p)])

    def end(self, mark=False): self.setCursorPosition(len(self._text))
    def home(self, mark=False): self.setCursorPosition(0)

    def insert(self, s):
        r = bridge.query("selection", self._nid) or [len(self._text), len(self._text)]
        t = self._text[:r[0]] + str(s) + self._text[r[1]:]
        self._user_text(t)
        bridge.set_prop(self._nid, "value", [t, self._serial()])
        bridge.send_command("select", [self._nid, r[0] + len(str(s)), r[0] + len(str(s))])

    def backspace(self):
        if self._text:
            self._user_text(self._text[:-1])
            bridge.set_prop(self._nid, "value", [self._text, self._serial()])

    def undo(self): pass
    def redo(self): pass
    def copy(self): QApplication.clipboard().setText(self.selectedText())
    def cut(self): self.copy()
    def paste(self): self.insert(QApplication.clipboard().text())
    def setInputMask(self, m): pass
    def setDragEnabled(self, b): pass
    def setCursorMoveStyle(self, s): pass
    def setTextMargins(self, *a): pass

    def setCompleter(self, c):
        self._completer = c
        if c is not None:
            c._widget = self
            c.activated.connect(self._completed)

    def _completed(self, text):
        self.setText(text)
        self.textEdited.emit(text)

    def cursorRect(self):
        return QRect(0, 0, 1, self.height())

    def completer(self): return self._completer

    def addAction(self, *a):
        if len(a) == 2 and isinstance(a[1], (int, Flag)) and not isinstance(a[0], str):
            act, pos = a
            if isinstance(act, QIcon):
                act = QAction(act, "", self)
            self._edit_actions.append((act, int(pos)))
            act.changed.connect(self._send_actions)
            self._send_actions()
            return act
        return QWidget.addAction(self, *a)

    def _send_actions(self):
        bridge.set_prop(self._nid, "eacts", [{"i": idx, "icon": bridge.icon_ref(a.icon(), 16), "pos": pos,
                                             "tip": a.toolTip(), "vis": a.isVisible()}
                                            for idx, (a, pos) in enumerate(self._edit_actions)])

    def _edit_action(self, i):
        if 0 <= i < len(self._edit_actions):
            self._edit_actions[i][0].trigger()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(fm.averageCharWidth() * 17 + 12, fm.height() + 10)

    def minimumSizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(fm.averageCharWidth() * 4, fm.height() + 6)

    def createStandardContextMenu(self):
        from .menus import QMenu
        m = QMenu(self)
        m.addAction("Cut", self.cut)
        m.addAction("Copy", self.copy)
        m.addAction("Paste", self.paste)
        m.addSeparator()
        m.addAction("Select All", self.selectAll)
        return m


QLineEdit.EchoMode = QLineEdit.ActionPosition = QLineEdit


@native
class QAbstractScrollArea(QFrame):
    DEFAULT_POLICY = (7, 7)

    def __init__(self, parent=None, **k):
        self._hpol = self._vpol = 0
        super().__init__(parent, **k)
        self._hbar = QScrollBar(Qt.Horizontal, None)
        self._vbar = QScrollBar(Qt.Vertical, None)
        self._hbar._area, self._vbar._area = self, self

    def setHorizontalScrollBarPolicy(self, p):
        self._hpol = int(p)
        bridge.set_prop(self._nid, "hpol", self._hpol)

    def setVerticalScrollBarPolicy(self, p):
        self._vpol = int(p)
        bridge.set_prop(self._nid, "vpol", self._vpol)

    def horizontalScrollBarPolicy(self): return Flag(self._hpol)
    def verticalScrollBarPolicy(self): return Flag(self._vpol)
    def horizontalScrollBar(self): return self._hbar
    def verticalScrollBar(self): return self._vbar
    def setHorizontalScrollBar(self, b): self._hbar = b; b._area = self
    def setVerticalScrollBar(self, b): self._vbar = b; b._area = self

    def viewport(self):
        return self

    def setViewport(self, w): pass
    def setViewportMargins(self, *a): pass
    def maximumViewportSize(self): return self.size()
    def setSizeAdjustPolicy(self, *a): pass
    def addScrollBarWidget(self, *a): pass
    def setCornerWidget(self, *a): pass

    def _scrolled(self, x, y, mx, my, pw, ph):
        self._hbar._from_page(x, mx, pw)
        self._vbar._from_page(y, my, ph)


@native
class QScrollArea(QAbstractScrollArea):
    KIND = "scroll"

    def __init__(self, parent=None, **k):
        self._widget = None
        self._resizable = False
        self._align = 0
        super().__init__(parent, **k)

    def setWidget(self, w):
        if self._widget is not None and self._widget is not w:
            self._widget._container = None
            self._widget.setParent(None)
        self._widget = w
        w._hidden = None if w._hidden is not False else False
        w._auto_hidden = False
        w._container = _ScrollContainer(self)
        QObject.setParent(w, self)
        bridge.set_prop(w._nid, "free", False)
        bridge.set_prop(w._nid, "win", None)
        bridge.place(w._nid, self._nid, 0)
        bridge.set_prop(w._nid, "item", {"scrollcontent": True})
        w._apply_visibility()

    def widget(self): return self._widget

    def takeWidget(self):
        w = self._widget
        self._widget = None
        if w is not None:
            w._container = None
            bridge.place(w._nid, None)
        return w

    def setWidgetResizable(self, b):
        self._resizable = bool(b)
        bridge.set_prop(self._nid, "resizable", self._resizable)

    def widgetResizable(self): return self._resizable
    def setAlignment(self, a): self._align = int(a); bridge.set_prop(self._nid, "align", self._align)
    def alignment(self): return Flag(self._align)

    def ensureVisible(self, x, y, xm=50, ym=50):
        bridge.send_command("scrollTo", [self._nid, int(x), int(y), int(xm), int(ym)])

    def ensureWidgetVisible(self, w, xm=50, ym=50):
        bridge.send_command("scrollIntoView", [w._nid])


class _ScrollContainer:
    """Stands in for a layout for the scroll area's content widget."""

    def __init__(self, area):
        self._area = area

    def _forget(self, w):
        if self._area._widget is w:
            self._area._widget = None

    def _place_child_soon(self):
        pass

    def _sync(self):
        pass

    def parentWidget(self):
        return self._area


@native
class QAbstractSlider(QWidget):
    valueChanged = Signal(int)
    sliderMoved = Signal(int)
    sliderPressed = Signal()
    sliderReleased = Signal()
    rangeChanged = Signal(int, int)
    actionTriggered = Signal(int)
    SliderNoAction, SliderSingleStepAdd, SliderSingleStepSub, SliderPageStepAdd, SliderPageStepSub, SliderToMinimum, SliderToMaximum, SliderMove = range(8)
    SliderAction = None

    def __init__(self, *a, **k):
        orient = next((x for x in a if isinstance(x, Flag) and int(x) in (1, 2)), Qt.Horizontal)
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        self._min, self._max, self._val = 0, 99, 0
        self._single, self._page = 1, 10
        self._orient = int(orient)
        self._tracking = True
        self._down = False
        self._inverted = False
        super().__init__(parent, **k)
        self._send()

    def _send(self):
        bridge.set_prop(self._nid, "range", [self._min, self._max, self._val, self._single, self._page, self._orient])

    def setRange(self, lo, hi):
        lo, hi = int(lo), int(hi)
        self._min, self._max = lo, max(lo, hi)
        self._send()
        self.rangeChanged.emit(self._min, self._max)
        self.setValue(self._val)

    def setMinimum(self, v): self.setRange(v, max(v, self._max))
    def setMaximum(self, v): self.setRange(min(self._min, v), v)
    def minimum(self): return self._min
    def maximum(self): return self._max

    def setValue(self, v):
        v = max(self._min, min(self._max, int(round(v))))
        if v == self._val:
            return
        self._val = v
        self._send()
        self.valueChanged.emit(v)

    def value(self): return self._val
    def setSingleStep(self, s): self._single = int(s); self._send()
    def singleStep(self): return self._single
    def setPageStep(self, s): self._page = int(s); self._send()
    def pageStep(self): return self._page
    def setOrientation(self, o): self._orient = int(o); self._send()
    def orientation(self): return Flag(self._orient)
    def setTracking(self, b): self._tracking = bool(b)
    def hasTracking(self): return self._tracking
    def setSliderDown(self, b): self._down = bool(b)
    def isSliderDown(self): return self._down
    def sliderPosition(self): return self._val
    def setSliderPosition(self, v): self.setValue(v)
    def setInvertedAppearance(self, b): self._inverted = bool(b)
    def setInvertedControls(self, b): pass
    def triggerAction(self, a):
        a = int(a)
        if a == 1:
            self.setValue(self._val + self._single)
        elif a == 2:
            self.setValue(self._val - self._single)
        elif a == 3:
            self.setValue(self._val + self._page)
        elif a == 4:
            self.setValue(self._val - self._page)

    def _from_page_drag(self, v, phase):
        if phase == "press":
            self._down = True
            self.sliderPressed.emit()
        v = max(self._min, min(self._max, int(v)))
        if v != self._val:
            self._val = v
            self.sliderMoved.emit(v)
            if self._tracking or phase == "release":
                self.valueChanged.emit(v)
        if phase == "release":
            self._down = False
            self.sliderReleased.emit()
            if not self._tracking:
                self.valueChanged.emit(self._val)


QAbstractSlider.SliderAction = QAbstractSlider


@native
class QSlider(QAbstractSlider):
    KIND = "slider"
    NoTicks, TicksAbove, TicksBelow, TicksBothSides = 0, 1, 2, 3
    TicksLeft, TicksRight = 1, 2
    TickPosition = None
    DEFAULT_POLICY = (7, 0)

    def __init__(self, *a, **k):
        self._ticks = 0
        self._tick_int = 0
        super().__init__(*a, **k)
        if self._orient == 2:
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

    def setTickPosition(self, p): self._ticks = int(p); bridge.set_prop(self._nid, "ticks", [self._ticks, self._tick_int])
    def tickPosition(self): return Flag(self._ticks)
    def setTickInterval(self, n): self._tick_int = int(n); bridge.set_prop(self._nid, "ticks", [self._ticks, self._tick_int])
    def tickInterval(self): return self._tick_int


QSlider.TickPosition = QSlider


@native
class QScrollBar(QAbstractSlider):
    KIND = "scrollbar"

    def __init__(self, *a, **k):
        self._area = None
        super().__init__(*a, **k)

    def _from_page(self, v, mx, page):
        changed_range = mx != self._max
        self._min, self._max, self._page = 0, int(mx), int(page)
        if changed_range:
            self.rangeChanged.emit(self._min, self._max)
        if int(v) != self._val:
            self._val = int(v)
            self.valueChanged.emit(self._val)

    def setValue(self, v):
        if self._area is not None:
            v = max(0, int(v))
            if v != self._val:
                self._val = min(v, self._max) if self._max > 0 else v
                horiz = self._orient == 1
                bridge.send_command("scrollSet", [self._area._nid, "x" if horiz else "y", int(v)])
                self.valueChanged.emit(self._val)
            return
        super().setValue(v)

    def maximum(self):
        if self._area is not None:
            r = bridge.query("scroll", self._area._nid)
            if r:
                horiz = self._orient == 1
                self._max = r[2] if horiz else r[3]
                self._val = r[0] if horiz else r[1]
        return self._max

    def value(self):
        if self._area is not None:
            self.maximum()
        return self._val


@native
class QProgressBar(QWidget):
    KIND = "progress"
    valueChanged = Signal(int)
    DEFAULT_POLICY = (7, 0)

    def __init__(self, parent=None, **k):
        self._min, self._max, self._val = 0, 100, -1
        self._fmt = "%p%"
        self._text_vis = True
        self._orient = 1
        super().__init__(parent, **k)
        self._send()

    def _send(self):
        bridge.set_prop(self._nid, "prog", [self._min, self._max, self._val, self.text() if self._text_vis else ""])

    def setRange(self, lo, hi): self._min, self._max = int(lo), int(hi); self._send()
    def setMinimum(self, v): self._min = int(v); self._send()
    def setMaximum(self, v): self._max = int(v); self._send()
    def minimum(self): return self._min
    def maximum(self): return self._max

    def setValue(self, v):
        v = int(v)
        if v != self._val:
            self._val = v
            self._send()
            self.valueChanged.emit(v)

    def value(self): return self._val
    def reset(self): self._val = -1; self._send()
    def setFormat(self, f): self._fmt = str(f); self._send()
    def format(self): return self._fmt
    def setTextVisible(self, b): self._text_vis = bool(b); self._send()
    def isTextVisible(self): return self._text_vis
    def setOrientation(self, o): self._orient = int(o)
    def setInvertedAppearance(self, b): pass
    def setAlignment(self, a): pass

    def text(self):
        if self._val < self._min or self._max <= self._min:
            return ""
        pct = int(round(100 * (self._val - self._min) / (self._max - self._min)))
        return self._fmt.replace("%p", str(pct)).replace("%v", str(self._val)).replace("%m", str(self._max))


# ============================================================================================ text editors
@native
class QTextEdit(QAbstractScrollArea):
    KIND = "textedit"
    NoWrap, WidgetWidth, FixedPixelWidth, FixedColumnWidth = 0, 1, 2, 3
    LineWrapMode = None
    textChanged = Signal()
    selectionChanged = Signal()
    cursorPositionChanged = Signal()
    copyAvailable = Signal(bool)
    undoAvailable = Signal(bool)
    redoAvailable = Signal(bool)

    def __init__(self, *a, **k):
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        text = next((x for x in a if isinstance(x, str)), "")
        self._text = ""
        self._html = None
        self._ro = False
        self._ph = ""
        self._wrap = 1
        self._accept_rich = True
        super().__init__(parent, **k)
        self.setFocusPolicy(Qt.StrongFocus)
        if text:
            self.setText(text)

    def _send(self):
        bridge.set_prop(self._nid, "tvalue", [self._text if self._html is None else self._html,
                                              self._html is not None, QLineEdit._serial(self)])

    def setPlainText(self, t):
        self._text = str(t or "")
        self._html = None
        self._send()
        self.textChanged.emit()

    def toPlainText(self):
        if self._html is not None:
            import re
            t = re.sub(r"<br\s*/?>|</p>", "\n", self._html, flags=re.I)
            return re.sub(r"<[^>]+>", "", t).strip("\n")
        return self._text

    def setHtml(self, h):
        self._html = str(h or "")
        self._text = ""
        self._send()
        self.textChanged.emit()

    def toHtml(self): return self._html if self._html is not None else self._text

    def setText(self, t):
        t = str(t or "")
        if t.lstrip().startswith("<"):
            self.setHtml(t)
        else:
            self.setPlainText(t)

    def setMarkdown(self, m): self.setPlainText(m)
    def toMarkdown(self): return self.toPlainText()

    def append(self, t):
        if self._html is not None:
            self.setHtml(self._html + "<br>" + str(t))
        else:
            self.setPlainText(self._text + ("\n" if self._text else "") + str(t))
        bridge.send_command("scrollEnd", self._nid)

    appendPlainText = append

    def appendHtml(self, h):
        self.setHtml((self._html or self._text.replace("\n", "<br>")) + str(h))

    def insertPlainText(self, t):
        self.setPlainText(self._text + str(t))

    def _user_text(self, t):
        if self._html is not None:
            self._html = None
        if t == self._text:
            return
        self._text = t
        self.textChanged.emit()

    def clear(self): self.setPlainText("")
    def setReadOnly(self, b): self._ro = bool(b); bridge.set_prop(self._nid, "ro", self._ro)
    def isReadOnly(self): return self._ro
    def setPlaceholderText(self, t): self._ph = str(t); bridge.set_prop(self._nid, "ph", self._ph)
    def placeholderText(self): return self._ph
    def setLineWrapMode(self, m): self._wrap = int(m); bridge.set_prop(self._nid, "twrap", self._wrap)
    def lineWrapMode(self): return Flag(self._wrap)
    def setWordWrapMode(self, m): pass
    def setAcceptRichText(self, b): self._accept_rich = bool(b)
    def setTabStopDistance(self, d): pass
    def setTabChangesFocus(self, b): pass
    def setUndoRedoEnabled(self, b): pass
    def setOverwriteMode(self, b): pass
    def setCenterOnScroll(self, b): pass
    def setMaximumBlockCount(self, n): pass
    def setFontFamily(self, f): pass
    def setFontPointSize(self, s): pass
    def setTextColor(self, c): pass
    def setCurrentFont(self, f): self.setFont(f)
    def selectAll(self): bridge.send_command("select", [self._nid, 0, -1])
    def copy(self): pass
    def paste(self): pass
    def undo(self): pass
    def redo(self): pass
    def zoomIn(self, *a): pass
    def zoomOut(self, *a): pass
    def blockCount(self): return self.toPlainText().count("\n") + 1

    def moveCursor(self, op, *a):
        if int(op) == 11:
            bridge.send_command("scrollEnd", self._nid)

    def ensureCursorVisible(self): pass

    def textCursor(self):
        from .gui import QTextCursor
        return QTextCursor()

    def setTextCursor(self, c): pass

    def document(self):
        from .gui import QTextDocument
        d = QTextDocument()
        d._html = self.toHtml()
        return d

    def find(self, *a): return False


QTextEdit.LineWrapMode = QTextEdit


@native
class QPlainTextEdit(QTextEdit):
    def setPlainText(self, t):
        QTextEdit.setPlainText(self, t)

    def setHtml(self, h):
        QTextEdit.setPlainText(self, h)


@native
class QTextBrowser(QTextEdit):
    anchorClicked = Signal(object)
    sourceChanged = Signal(object)
    highlighted = Signal(object)

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._ro = True
        self._open_links = False
        bridge.set_prop(self._nid, "ro", True)
        bridge.set_prop(self._nid, "browser", True)

    def setOpenExternalLinks(self, b):
        self._open_links = bool(b)
        bridge.set_prop(self._nid, "links", self._open_links)

    def setOpenLinks(self, b): pass
    def setSource(self, url, *a): pass
    def setSearchPaths(self, p): pass
    def backward(self): pass
    def forward(self): pass
    def home(self): pass
    def reload(self): pass


# ============================================================================================ choices
@native
class QComboBox(QWidget):
    KIND = "combo"
    NoInsert, InsertAtTop, InsertAtCurrent, InsertAtBottom, InsertAfterCurrent, InsertBeforeCurrent, InsertAlphabetically = range(7)
    AdjustToContents, AdjustToContentsOnFirstShow, AdjustToMinimumContentsLengthWithIcon = 0, 1, 2
    InsertPolicy = SizeAdjustPolicy = None
    currentIndexChanged = Signal(int)
    currentTextChanged = Signal(str)
    activated = Signal(int)
    textActivated = Signal(str)
    highlighted = Signal(int)
    textHighlighted = Signal(str)
    editTextChanged = Signal(str)
    DEFAULT_POLICY = (5, 0)

    def __init__(self, parent=None, **k):
        self._items = []          # dicts {t, icon, data: {role: v}, sep, en, tip, font}
        self._cur = -1
        self._editable = False
        self._edit_text = ""
        self._line = None
        self._isz = QSize(16, 16)
        self._max_visible = 10
        self._ph = ""
        self._model = None
        super().__init__(parent, **k)
        self.setFocusPolicy(Qt.StrongFocus)

    def _send_items(self):
        out = []
        for it in self._items:
            d = {"t": it["t"], "sep": it.get("sep", False), "en": it.get("en", True)}
            if it.get("icon") is not None and not it["icon"].isNull():
                d["icon"] = bridge.icon_ref(it["icon"], max(self._isz.width(), 16))
            if it.get("tip"):
                d["tip"] = it["tip"]
            fnt = it["data"].get(int(Qt.FontRole))
            if fnt is not None:
                d["font"] = fnt.cssDecl()
            fg = it["data"].get(int(Qt.ForegroundRole))
            if fg is not None:
                d["fg"] = fg.color().css() if hasattr(fg, "color") else QColor(fg).css()
            out.append(d)
        bridge.set_prop(self._nid, "items", out)
        bridge.set_prop(self._nid, "isz", [self._isz.width(), self._isz.height()])
        self._send_cur()

    def _send_cur(self):
        bridge.set_prop(self._nid, "cur", [self._cur, self.currentText()])

    def addItem(self, *a, **k):
        self.insertItem(len(self._items), *a, **k)

    def addItems(self, texts):
        for t in texts:
            self.insertItem(len(self._items), str(t))

    def insertItem(self, i, *a, **k):
        # Qt's forms: (text, userData=None) and (icon, text, userData=None); the data may equal the text
        a = list(a)
        icon = a.pop(0) if a and isinstance(a[0], (QIcon, QPixmap)) else None
        if isinstance(icon, QPixmap):
            icon = QIcon(icon)
        text = str(a.pop(0)) if a else ""
        data = a.pop(0) if a else k.get("userData")
        i = max(0, min(int(i), len(self._items)))
        self._items.insert(i, {"t": text, "icon": icon, "data": {int(Qt.UserRole): data} if data is not None else {}})
        first = self._cur < 0
        if not first and i <= self._cur:
            self._cur += 1
        self._send_items()
        if first and not self._editable:
            self._set_index(0, user=False)

    def insertItems(self, i, texts):
        for k, t in enumerate(texts):
            self.insertItem(int(i) + k, str(t))

    def insertSeparator(self, i):
        i = max(0, min(int(i), len(self._items)))
        self._items.insert(i, {"t": "", "icon": None, "data": {}, "sep": True, "en": False})
        if i <= self._cur:
            self._cur += 1
        self._send_items()

    def removeItem(self, i):
        if not 0 <= i < len(self._items):
            return
        del self._items[i]
        if i == self._cur:
            self._cur = min(self._cur, len(self._items) - 1)
            self._send_items()
            self.currentIndexChanged.emit(self._cur)
            self.currentTextChanged.emit(self.currentText())
            return
        if i < self._cur:
            self._cur -= 1
        self._send_items()

    def clear(self):
        had = self._cur >= 0
        self._items = []
        self._cur = -1
        self._send_items()
        if had:
            self.currentIndexChanged.emit(-1)
            self.currentTextChanged.emit("")

    def count(self): return len(self._items)
    def currentIndex(self): return self._cur

    def currentText(self):
        if self._editable:
            return self._edit_text
        return self._items[self._cur]["t"] if 0 <= self._cur < len(self._items) else ""

    def currentData(self, role=Qt.UserRole):
        return self.itemData(self._cur, role)

    def setCurrentIndex(self, i):
        self._set_index(int(i), user=False)

    def _set_index(self, i, user=False):
        if i < -1 or i >= len(self._items):
            return
        changed = i != self._cur
        self._cur = i
        if self._editable:
            self._edit_text = self._items[i]["t"] if i >= 0 else ""
            if self._line is not None:
                self._line.setText(self._edit_text)
        self._send_cur()
        if changed:
            self.currentIndexChanged.emit(i)
            self.currentTextChanged.emit(self.currentText())
        if user:
            self.activated.emit(i)
            self.textActivated.emit(self.currentText())

    def setCurrentText(self, t):
        t = str(t)
        if self._editable:
            self._edit_text = t
            if self._line is not None:
                self._line.setText(t)
            self._send_cur()
            self.editTextChanged.emit(t)
            self.currentTextChanged.emit(t)
            return
        i = self.findText(t)
        if i >= 0:
            self.setCurrentIndex(i)

    def setEditText(self, t): self.setCurrentText(t)

    def itemText(self, i): return self._items[i]["t"] if 0 <= i < len(self._items) else ""

    def setItemText(self, i, t):
        if 0 <= i < len(self._items):
            self._items[i]["t"] = str(t)
            self._send_items()

    def itemData(self, i, role=Qt.UserRole):
        if not 0 <= i < len(self._items):
            return None
        if int(role) in (int(Qt.DisplayRole), int(Qt.EditRole)):
            return self._items[i]["t"]
        return self._items[i]["data"].get(int(role))

    def setItemData(self, i, v, role=Qt.UserRole):
        if 0 <= i < len(self._items):
            self._items[i]["data"][int(role)] = v
            if int(role) == int(Qt.ToolTipRole):
                self._items[i]["tip"] = str(v)
            self._send_items()

    def itemIcon(self, i): return self._items[i].get("icon") or QIcon() if 0 <= i < len(self._items) else QIcon()

    def setItemIcon(self, i, icon):
        if 0 <= i < len(self._items):
            self._items[i]["icon"] = icon
            self._send_items()

    def findText(self, t, flags=0):
        t = str(t)
        for i, it in enumerate(self._items):
            if it.get("sep"):
                continue
            if it["t"] == t or (int(flags) & 1 and t.lower() in it["t"].lower()) or \
                    (int(flags) & 8 and it["t"].lower() == t.lower()):
                return i
        return -1

    def findData(self, d, role=Qt.UserRole, *a):
        for i, it in enumerate(self._items):
            if it["data"].get(int(role)) == d:
                return i
        return -1

    def setEditable(self, b):
        self._editable = bool(b)
        if self._editable and self._line is None:
            self._line = _ComboLine(self)
        bridge.set_prop(self._nid, "editable", self._editable)
        if self._editable:
            self._edit_text = self.currentText() if self._cur < 0 else self._items[self._cur]["t"]
            self._send_cur()

    def isEditable(self): return self._editable
    def lineEdit(self): return self._line
    def setLineEdit(self, le): self._line = le
    def setMaxVisibleItems(self, n): self._max_visible = int(n)
    def maxVisibleItems(self): return self._max_visible
    def setMaxCount(self, n): pass
    def setInsertPolicy(self, p): pass
    def setSizeAdjustPolicy(self, p): pass
    def setMinimumContentsLength(self, n): bridge.set_prop(self._nid, "minchars", int(n))
    def setDuplicatesEnabled(self, b): pass
    def setFrame(self, b): pass
    def setPlaceholderText(self, t): self._ph = str(t); bridge.set_prop(self._nid, "ph", self._ph)
    def placeholderText(self): return self._ph
    def setIconSize(self, s): self._isz = QSize(s); self._send_items()
    def iconSize(self): return QSize(self._isz)
    def setValidator(self, v): pass
    def setCompleter(self, c): pass
    def showPopup(self): bridge.send_command("comboPopup", self._nid)
    def hidePopup(self): bridge.send_command("comboPopup", None)
    def setItemDelegate(self, d): pass

    def view(self):
        return _ComboView(self)

    def model(self):
        if self._model is None:
            self._model = _ComboModel(self)
        return self._model

    def setModel(self, m):
        self._model = m
        missing("QComboBox.setModel (a model of your own)")

    def _user_pick(self, i):
        if 0 <= i < len(self._items) and self._items[i].get("en", True):
            self._set_index(i, user=True)

    def _user_edit(self, t):
        self._edit_text = t
        if self._line is not None:
            self._line._text = t
            self._line.textEdited.emit(t)
            self._line.textChanged.emit(t)
        self.editTextChanged.emit(t)
        self.currentTextChanged.emit(t)

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        w = max([fm.horizontalAdvance(it["t"]) for it in self._items] + [fm.horizontalAdvance(self._ph), 40])
        return QSize(w + 34 + (self._isz.width() + 4 if any(it.get("icon") for it in self._items) else 0), fm.height() + 10)


QComboBox.InsertPolicy = QComboBox.SizeAdjustPolicy = QComboBox


class _ComboLine(QObject):
    """The text box of an editable QComboBox (the page draws it inside the combo)."""
    textChanged = Signal(str)
    textEdited = Signal(str)
    returnPressed = Signal()
    editingFinished = Signal()

    def __init__(self, combo):
        super().__init__(combo)
        self._combo = combo
        self._text = ""
        self._validator = None

    def setText(self, t): self._text = str(t)
    def text(self): return self._combo._edit_text
    def selectAll(self): bridge.send_command("select", [self._combo._nid, 0, -1])
    def setValidator(self, v): self._validator = v
    def setPlaceholderText(self, t): self._combo.setPlaceholderText(t)
    def setAlignment(self, a): pass
    def setReadOnly(self, b): pass
    def setCompleter(self, c): pass
    def installEventFilter(self, f): self._combo.installEventFilter(f)
    def setFocus(self, *a): self._combo.setFocus()
    def hasFocus(self): return self._combo.hasFocus()
    def setCursorPosition(self, *a): pass
    def setClearButtonEnabled(self, b): pass


class _ComboView:
    def __init__(self, combo): self._c = combo
    def setMinimumWidth(self, w): bridge.set_prop(self._c._nid, "popupMinW", int(w))
    def setTextElideMode(self, m): pass
    def setRowHidden(self, row, hidden):
        if 0 <= row < len(self._c._items):
            self._c._items[row]["hidden"] = bool(hidden)
            self._c._send_items()
    def setVerticalScrollBarPolicy(self, p): pass
    def setHorizontalScrollBarPolicy(self, p): pass
    def setSpacing(self, s): pass
    def setStyleSheet(self, s): pass
    def setItemDelegate(self, d): pass
    def setMouseTracking(self, b): pass
    def window(self): return self
    def setWindowFlags(self, f): pass
    def installEventFilter(self, f): pass
    def viewport(self): return self
    def setFont(self, f): pass
    def isVisible(self): return False
    def sizeHintForColumn(self, c): return 100
    def setFixedWidth(self, w): pass
    def setMinimumHeight(self, h): pass
    def setAlternatingRowColors(self, b): pass
    def setTextElide(self, *a): pass


class _ComboModel:
    def __init__(self, combo): self._c = combo
    def rowCount(self, *a): return len(self._c._items)
    def item(self, row, col=0): return _ComboItem(self._c, row)
    def index(self, row, col=0, *a):
        from .core import QModelIndex
        return QModelIndex(row, col, _ComboItem(self._c, row), self)
    def setData(self, idx, v, role=Qt.EditRole):
        self._c.setItemData(idx.row(), v, role)
        return True
    def data(self, idx, role=Qt.DisplayRole): return self._c.itemData(idx.row(), role)
    def flags(self, idx): return _ComboItem(self._c, idx.row()).flags()
    def itemFromIndex(self, idx): return _ComboItem(self._c, idx.row())


class _ComboItem:
    def __init__(self, combo, row):
        self._c, self._r = combo, row

    def _it(self): return self._c._items[self._r]
    def setEnabled(self, b): self._it()["en"] = bool(b); self._c._send_items()
    def isEnabled(self): return self._it().get("en", True)
    def flags(self):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable if self.isEnabled() else Qt.NoItemFlags
    def setFlags(self, f):
        self._it()["en"] = bool(int(f) & int(Qt.ItemIsEnabled))
        self._c._send_items()
    def setSelectable(self, b):
        if not b:
            self._it()["en"] = False
            self._c._send_items()
    def setToolTip(self, t): self._it()["tip"] = str(t); self._c._send_items()
    def setFont(self, f): self._it()["data"][int(Qt.FontRole)] = f; self._c._send_items()
    def setForeground(self, b): self._it()["data"][int(Qt.ForegroundRole)] = b; self._c._send_items()
    def setData(self, v, role=Qt.UserRole): self._c.setItemData(self._r, v, role)
    def data(self, role=Qt.UserRole): return self._c.itemData(self._r, role)
    def text(self): return self._it()["t"]
    def setText(self, t): self._c.setItemText(self._r, t)
    def setIcon(self, i): self._c.setItemIcon(self._r, i)


@native
class QFontComboBox(QComboBox):
    currentFontChanged = Signal(object)

    def __init__(self, parent=None, **k):
        super().__init__(parent, **k)
        from .gui import QFontDatabase
        self.addItems(QFontDatabase.families())
        self.currentIndexChanged.connect(lambda i: self.currentFontChanged.emit(self.currentFont()))

    def currentFont(self): return QFont(self.currentText())
    def setCurrentFont(self, f): self.setCurrentText(f.family())
    def setFontFilters(self, f): pass
    def setWritingSystem(self, w): pass


# ============================================================================================ spin boxes
@native
class QAbstractSpinBox(QWidget):
    KIND = "spin"
    UpDownArrows, PlusMinus, NoButtons = 0, 1, 2
    CorrectToPreviousValue, CorrectToNearestValue = 0, 1
    DefaultStepType, AdaptiveDecimalStepType = 0, 1
    StepNone, StepUpEnabled, StepDownEnabled = 0, 1, 2
    ButtonSymbols = CorrectionMode = StepType = StepEnabledFlag = None
    editingFinished = Signal()
    DEFAULT_POLICY = (1, 0)

    def __init__(self, parent=None, **k):
        self._ro = False
        self._buttons = 0
        self._align = int(Qt.AlignLeft | Qt.AlignVCenter)
        self._wrapping = False
        self._tracking = True
        self._special = ""
        self._accel = False
        self._line = _SpinLine(self)
        super().__init__(parent, **k)
        self.setFocusPolicy(Qt.WheelFocus)

    def setReadOnly(self, b): self._ro = bool(b); bridge.set_prop(self._nid, "ro", self._ro)
    def isReadOnly(self): return self._ro
    def setButtonSymbols(self, s): self._buttons = int(s); bridge.set_prop(self._nid, "buttons", self._buttons)
    def buttonSymbols(self): return Flag(self._buttons)
    def setAlignment(self, a): self._align = int(a); bridge.set_prop(self._nid, "align", self._align)
    def alignment(self): return Flag(self._align)
    def setWrapping(self, b): self._wrapping = bool(b)
    def wrapping(self): return self._wrapping
    def setKeyboardTracking(self, b): self._tracking = bool(b)
    def keyboardTracking(self): return self._tracking
    def setSpecialValueText(self, t): self._special = str(t); self._send()
    def specialValueText(self): return self._special
    def setAccelerated(self, b): self._accel = bool(b)
    def setCorrectionMode(self, m): pass
    def setFrame(self, b): pass
    def setGroupSeparatorShown(self, b): pass
    def lineEdit(self): return self._line
    def selectAll(self): bridge.send_command("select", [self._nid, 0, -1])
    def clear(self): bridge.set_prop(self._nid, "value", ["", QLineEdit._serial(self)])
    def text(self): return self._shown_text()
    def stepUp(self): self.stepBy(1)
    def stepDown(self): self.stepBy(-1)
    def stepEnabled(self): return Flag(3)
    def interpretText(self): pass
    def fixup(self, s): return s
    def validate(self, s, pos): return (2, s, pos)

    def _send(self):
        bridge.set_prop(self._nid, "value", [self._shown_text(), QLineEdit._serial(self)])

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(fm.horizontalAdvance(self._shown_text() or "0000") + 36, fm.height() + 10)


QAbstractSpinBox.ButtonSymbols = QAbstractSpinBox.CorrectionMode = QAbstractSpinBox.StepType = QAbstractSpinBox
QAbstractSpinBox.StepEnabledFlag = QAbstractSpinBox


class _SpinLine(QObject):
    textChanged = Signal(str)
    textEdited = Signal(str)
    returnPressed = Signal()
    editingFinished = Signal()

    def __init__(self, spin):
        super().__init__(None)
        self._spin = spin

    def text(self): return self._spin._typed if getattr(self._spin, "_typed", None) is not None else self._spin._shown_text()
    def setText(self, t):
        self._spin._typed = str(t)
        bridge.set_prop(self._spin._nid, "value", [str(t), QLineEdit._serial(self._spin)])
    def selectAll(self): self._spin.selectAll()
    def setAlignment(self, a): self._spin.setAlignment(a)
    def setValidator(self, v): pass
    def installEventFilter(self, f): self._spin.installEventFilter(f)
    def setReadOnly(self, b): self._spin.setReadOnly(b)
    def setCursorPosition(self, p): pass
    def cursorPosition(self): return 0
    def hasFocus(self): return self._spin.hasFocus()
    def setFocus(self, *a): self._spin.setFocus()
    def setPlaceholderText(self, t): pass
    def setStyleSheet(self, s): pass
    def deselect(self): pass


@native
class QDoubleSpinBox(QAbstractSpinBox):
    valueChanged = Signal(float)
    textChanged = Signal(str)

    def __init__(self, parent=None, **k):
        self._min, self._max, self._val = 0.0, 99.99, 0.0
        self._step = 1.0
        self._dec = 2
        self._prefix = self._suffix = ""
        self._typed = None
        self._step_type = 0
        super().__init__(parent, **k)
        self._send()

    def _round(self, v): return round(float(v), self._dec)
    def setDecimals(self, d): self._dec = max(0, int(d)); self._val = self._round(self._val); self._send()
    def decimals(self): return self._dec

    def setRange(self, lo, hi):
        self._min, self._max = self._round(lo), self._round(max(lo, hi))
        self.setValue(self._val)
        self._send()

    def setMinimum(self, v): self.setRange(v, max(v, self._max))
    def setMaximum(self, v): self.setRange(min(self._min, v), v)
    def minimum(self): return self._min
    def maximum(self): return self._max
    def setSingleStep(self, s): self._step = float(s)
    def singleStep(self): return self._step
    def setStepType(self, t): self._step_type = int(t)
    def setPrefix(self, p): self._prefix = str(p); self._send()
    def setSuffix(self, s): self._suffix = str(s); self._send()
    def prefix(self): return self._prefix
    def suffix(self): return self._suffix

    def setValue(self, v):
        v = self._round(max(self._min, min(self._max, float(v))))
        self._typed = None
        if v == self._val:
            self._send()
            return
        self._val = v
        self._send()
        self.valueChanged.emit(v)
        self.textChanged.emit(self._shown_text())

    def value(self): return self._val

    def textFromValue(self, v):
        return f"{v:.{self._dec}f}"

    def valueFromText(self, t):
        t = t.strip()
        if self._prefix and t.startswith(self._prefix):
            t = t[len(self._prefix):]
        if self._suffix and t.endswith(self._suffix):
            t = t[:-len(self._suffix)]
        return float(t.strip().replace(",", "."))

    def _shown_text(self):
        if self._special and self._val == self._min:
            return self._special
        return f"{self._prefix}{self.textFromValue(self._val)}{self._suffix}"

    def cleanText(self): return self.textFromValue(self._val)

    def stepBy(self, n):
        step = self._step
        if self._step_type == 1 and self._val:
            step = 10 ** (math.floor(math.log10(abs(self._val))) - 1)
            step = max(step, 10 ** -self._dec)
        v = self._val + n * step
        if self._wrapping:
            if v > self._max:
                v = self._min
            elif v < self._min:
                v = self._max
        self.setValue(v)

    def _user_text(self, t, commit=False):
        self._typed = t
        self.textChanged.emit(t)
        self._line.textEdited.emit(t)
        if self._tracking or commit:
            try:
                v = self.valueFromText(t)
            except Exception:
                if commit:
                    self._typed = None
                    self._send()
                return
            v = self._round(max(self._min, min(self._max, v)))
            if v != self._val:
                self._val = v
                self.valueChanged.emit(v)
            if commit:
                self._typed = None
                self._send()


@native
class QSpinBox(QAbstractSpinBox):
    valueChanged = Signal(int)
    textChanged = Signal(str)

    def __init__(self, parent=None, **k):
        self._min, self._max, self._val = 0, 99, 0
        self._step = 1
        self._prefix = self._suffix = ""
        self._typed = None
        self._base = 10
        super().__init__(parent, **k)
        self._send()

    def setRange(self, lo, hi):
        self._min, self._max = int(lo), int(max(lo, hi))
        self.setValue(self._val)
        self._send()

    def setMinimum(self, v): self.setRange(v, max(v, self._max))
    def setMaximum(self, v): self.setRange(min(self._min, v), v)
    def minimum(self): return self._min
    def maximum(self): return self._max
    def setSingleStep(self, s): self._step = int(s)
    def singleStep(self): return self._step
    def setStepType(self, t): pass
    def setPrefix(self, p): self._prefix = str(p); self._send()
    def setSuffix(self, s): self._suffix = str(s); self._send()
    def prefix(self): return self._prefix
    def suffix(self): return self._suffix
    def setDisplayIntegerBase(self, b): self._base = int(b)

    def setValue(self, v):
        v = max(self._min, min(self._max, int(round(float(v)))))
        self._typed = None
        if v == self._val:
            self._send()
            return
        self._val = v
        self._send()
        self.valueChanged.emit(v)
        self.textChanged.emit(self._shown_text())

    def value(self): return self._val
    def textFromValue(self, v): return str(int(v))

    def valueFromText(self, t):
        t = t.strip()
        if self._prefix and t.startswith(self._prefix):
            t = t[len(self._prefix):]
        if self._suffix and t.endswith(self._suffix):
            t = t[:-len(self._suffix)]
        return int(float(t.strip()))

    def _shown_text(self):
        if self._special and self._val == self._min:
            return self._special
        return f"{self._prefix}{self.textFromValue(self._val)}{self._suffix}"

    def cleanText(self): return self.textFromValue(self._val)

    def stepBy(self, n):
        v = self._val + int(n) * self._step
        if self._wrapping:
            if v > self._max:
                v = self._min
            elif v < self._min:
                v = self._max
        self.setValue(v)

    _user_text = QDoubleSpinBox._user_text
    _round = staticmethod(lambda v: int(round(float(v))))


QDoubleSpinBox._round_self = QDoubleSpinBox._round


def _spin_round(self, v):
    return int(round(float(v)))


QSpinBox._round = _spin_round


# ============================================================================================ stacks, tabs, splitters, groups
@native
class QStackedWidget(QFrame):
    currentChanged = Signal(int)
    widgetRemoved = Signal(int)

    def __init__(self, parent=None, **k):
        super().__init__(parent, **k)
        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._stack.currentChanged.connect(self.currentChanged.emit)
        self._stack.widgetRemoved.connect(self.widgetRemoved.emit)

    def addWidget(self, w): return self._stack.addWidget(w)
    def insertWidget(self, i, w): return self._stack.insertWidget(i, w)
    def removeWidget(self, w): self._stack.removeWidget(w)
    def widget(self, i): return self._stack.widget(i)
    def indexOf(self, w): return self._stack.indexOf(w)
    def count(self): return self._stack.count()
    def currentIndex(self): return self._stack.currentIndex()
    def currentWidget(self): return self._stack.currentWidget()
    def setCurrentIndex(self, i): self._stack.setCurrentIndex(i)
    def setCurrentWidget(self, w): self._stack.setCurrentWidget(w)

    def sizeHint(self):
        w = self.currentWidget()
        return w.sizeHint() if w is not None else QSize(-1, -1)


@native
class QTabBar(QWidget):
    KIND = "tabbar"
    RoundedNorth, RoundedSouth, RoundedWest, RoundedEast = 0, 1, 2, 3
    LeftSide, RightSide = 0, 1
    SelectLeftTab, SelectRightTab, SelectPreviousTab = 0, 1, 2
    Shape = ButtonPosition = SelectionBehavior = None
    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)
    tabMoved = Signal(int, int)
    tabBarClicked = Signal(int)
    tabBarDoubleClicked = Signal(int)
    DEFAULT_POLICY = (5, 0)

    def __init__(self, parent=None, **k):
        self._tabs = []        # {t, icon, data, tip, en, vis, color, btns: {side: widget}}
        self._cur = -1
        self._closable = False
        self._movable = False
        self._expanding = True
        self._doc = False
        self._elide = 3
        self._isz = QSize(16, 16)
        self._shape = 0
        self._draw_base = True
        super().__init__(parent, **k)
        self.setFocusPolicy(Qt.TabFocus)

    def _send(self):
        out = []
        for t in self._tabs:
            d = {"t": t["t"], "en": t.get("en", True), "vis": t.get("vis", True)}
            if t.get("icon") is not None and not t["icon"].isNull():
                d["icon"] = bridge.icon_ref(t["icon"], 16)
            if t.get("tip"):
                d["tip"] = t["tip"]
            if t.get("color"):
                d["color"] = t["color"]
            d["btns"] = {str(side): w._nid for side, w in t.get("btns", {}).items() if w is not None}
            out.append(d)
        bridge.set_prop(self._nid, "tabs", out)
        bridge.set_prop(self._nid, "cur", self._cur)
        bridge.set_prop(self._nid, "tabopts", {"closable": self._closable, "movable": self._movable,
                                               "expanding": self._expanding, "doc": self._doc,
                                               "elide": self._elide, "shape": self._shape})

    def addTab(self, *a):
        return self.insertTab(len(self._tabs), *a)

    def insertTab(self, i, *a):
        icon = next((x for x in a if isinstance(x, QIcon)), None)
        text = next((x for x in a if isinstance(x, str)), "")
        i = max(0, min(int(i), len(self._tabs)))
        self._tabs.insert(i, {"t": text, "icon": icon, "data": None, "btns": {}})
        if self._cur < 0:
            self._cur = 0
            self._send()
            self.currentChanged.emit(0)
        else:
            if i <= self._cur:
                self._cur += 1
            self._send()
        return i

    def removeTab(self, i):
        if not 0 <= i < len(self._tabs):
            return
        t = self._tabs.pop(i)
        for w in t.get("btns", {}).values():
            if w is not None:
                w.hide()
        old = self._cur
        if i < self._cur or (i == self._cur and self._cur >= len(self._tabs)):
            self._cur = max(-1, self._cur - 1) if self._tabs else -1
        if not self._tabs:
            self._cur = -1
        self._send()
        if i == old or self._cur != old:
            self.currentChanged.emit(self._cur)

    def count(self): return len(self._tabs)
    def currentIndex(self): return self._cur

    def setCurrentIndex(self, i):
        i = int(i)
        if not 0 <= i < len(self._tabs) or i == self._cur:
            return
        self._cur = i
        self._send()
        self.currentChanged.emit(i)

    def tabText(self, i): return self._tabs[i]["t"] if 0 <= i < len(self._tabs) else ""
    def setTabText(self, i, t):
        if 0 <= i < len(self._tabs):
            self._tabs[i]["t"] = str(t)
            self._send()
    def tabData(self, i): return self._tabs[i]["data"] if 0 <= i < len(self._tabs) else None
    def setTabData(self, i, d):
        if 0 <= i < len(self._tabs):
            self._tabs[i]["data"] = d
    def tabIcon(self, i): return self._tabs[i].get("icon") or QIcon()
    def setTabIcon(self, i, icon):
        if 0 <= i < len(self._tabs):
            self._tabs[i]["icon"] = icon
            self._send()
    def tabToolTip(self, i): return self._tabs[i].get("tip", "")
    def setTabToolTip(self, i, t):
        if 0 <= i < len(self._tabs):
            self._tabs[i]["tip"] = str(t)
            self._send()
    def setTabEnabled(self, i, b):
        if 0 <= i < len(self._tabs):
            self._tabs[i]["en"] = bool(b)
            self._send()
    def isTabEnabled(self, i): return self._tabs[i].get("en", True)
    def setTabVisible(self, i, b):
        if 0 <= i < len(self._tabs):
            self._tabs[i]["vis"] = bool(b)
            self._send()
    def isTabVisible(self, i): return self._tabs[i].get("vis", True)
    def setTabTextColor(self, i, c):
        if 0 <= i < len(self._tabs):
            self._tabs[i]["color"] = QColor(c).css()
            self._send()

    def setTabButton(self, i, side, w):
        if not 0 <= i < len(self._tabs):
            return
        old = self._tabs[i]["btns"].get(int(side))
        if old is not None and old is not w:
            old.hide()
        self._tabs[i]["btns"][int(side)] = w
        if w is not None:
            QObject.setParent(w, self)
            w._container = _TabButtonHolder(self)
            w._hidden = None
            w._auto_hidden = False
            bridge.set_prop(w._nid, "free", False)
            bridge.set_prop(w._nid, "win", None)
            bridge.place(w._nid, self._nid)
            w._apply_visibility()
        self._send()

    def tabButton(self, i, side):
        return self._tabs[i]["btns"].get(int(side)) if 0 <= i < len(self._tabs) else None

    def setTabsClosable(self, b): self._closable = bool(b); self._send()
    def tabsClosable(self): return self._closable
    def setMovable(self, b): self._movable = bool(b); self._send()
    def isMovable(self): return self._movable
    def setExpanding(self, b): self._expanding = bool(b); self._send()
    def expanding(self): return self._expanding
    def setDocumentMode(self, b): self._doc = bool(b); self._send()
    def documentMode(self): return self._doc
    def setElideMode(self, m): self._elide = int(m); self._send()
    def setDrawBase(self, b): self._draw_base = bool(b); bridge.set_prop(self._nid, "drawbase", self._draw_base)
    def setUsesScrollButtons(self, b): pass
    def setShape(self, s): self._shape = int(s); self._send()
    def shape(self): return Flag(self._shape)
    def setSelectionBehaviorOnRemove(self, b): pass
    def setAutoHide(self, b): pass
    def setChangeCurrentOnDrag(self, b): pass
    def setIconSize(self, s): self._isz = QSize(s)
    def iconSize(self): return QSize(self._isz)

    def moveTab(self, a, b):
        if 0 <= a < len(self._tabs) and 0 <= b < len(self._tabs):
            t = self._tabs.pop(a)
            self._tabs.insert(b, t)
            if self._cur == a:
                self._cur = b
            self._send()
            self.tabMoved.emit(a, b)

    def tabAt(self, p):
        r = bridge.query("tabAt", [self._nid, p.x(), p.y()])
        return -1 if r is None else int(r)

    def tabRect(self, i):
        r = bridge.query("tabRect", [self._nid, int(i)])
        return QRect(*r) if r else QRect()

    def _user_tab(self, i):
        self.tabBarClicked.emit(i)
        if 0 <= i < len(self._tabs) and self._tabs[i].get("en", True):
            self.setCurrentIndex(i)

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(sum(fm.horizontalAdvance(t["t"]) + 24 for t in self._tabs), fm.height() + 12)


QTabBar.Shape = QTabBar.ButtonPosition = QTabBar.SelectionBehavior = QTabBar


class _TabButtonHolder:
    def __init__(self, bar): self._bar = bar
    def _forget(self, w):
        for t in self._bar._tabs:
            for k, v in list(t.get("btns", {}).items()):
                if v is w:
                    t["btns"][k] = None
    def _place_child_soon(self): pass
    def _sync(self): pass
    def parentWidget(self): return self._bar


@native
class QTabWidget(QWidget):
    North, South, West, East = 0, 1, 2, 3
    Rounded, Triangular = 0, 1
    TabPosition = TabShape = None
    currentChanged = Signal(int)
    tabCloseRequested = Signal(int)
    tabBarClicked = Signal(int)
    tabBarDoubleClicked = Signal(int)

    def __init__(self, parent=None, **k):
        super().__init__(parent, **k)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._bar = QTabBar()
        self._bar.setExpanding(False)
        self._stack = QStackedWidget()
        self._bar_row = QHBoxLayout()
        self._bar_row.setContentsMargins(0, 0, 0, 0)
        self._bar_row.addWidget(self._bar)
        self._bar_row.addStretch(1)
        lay.addLayout(self._bar_row)
        lay.addWidget(self._stack, 1)
        self._stack.setObjectName("qt_tabwidget_stackedwidget")
        self._bar.currentChanged.connect(self._on_tab)
        self._bar.tabCloseRequested.connect(self.tabCloseRequested.emit)
        self._bar.tabBarClicked.connect(self.tabBarClicked.emit)
        self._bar.tabBarDoubleClicked.connect(self.tabBarDoubleClicked.emit)
        self._corner = {}

    def _on_tab(self, i):
        if i >= 0:
            self._stack.setCurrentIndex(i)
        self.currentChanged.emit(i)

    def addTab(self, w, *a):
        return self.insertTab(self.count(), w, *a)

    def insertTab(self, i, w, *a):
        self._stack.insertWidget(i, w)
        return self._bar.insertTab(i, *a)

    def removeTab(self, i):
        w = self._stack.widget(i)
        if w is not None:
            self._stack.removeWidget(w)
        self._bar.removeTab(i)

    def clear(self):
        while self.count():
            self.removeTab(0)

    def count(self): return self._bar.count()
    def widget(self, i): return self._stack.widget(i)
    def indexOf(self, w): return self._stack.indexOf(w)
    def currentIndex(self): return self._bar.currentIndex()
    def currentWidget(self): return self._stack.currentWidget()
    def setCurrentIndex(self, i): self._bar.setCurrentIndex(i)
    def setCurrentWidget(self, w): self.setCurrentIndex(self.indexOf(w))
    def tabBar(self): return self._bar
    def tabText(self, i): return self._bar.tabText(i)
    def setTabText(self, i, t): self._bar.setTabText(i, t)
    def setTabIcon(self, i, icon): self._bar.setTabIcon(i, icon)
    def setTabToolTip(self, i, t): self._bar.setTabToolTip(i, t)
    def setTabEnabled(self, i, b): self._bar.setTabEnabled(i, b)
    def setTabVisible(self, i, b): self._bar.setTabVisible(i, b)
    def isTabEnabled(self, i): return self._bar.isTabEnabled(i)
    def setTabsClosable(self, b): self._bar.setTabsClosable(b)
    def setMovable(self, b): self._bar.setMovable(b)
    def setDocumentMode(self, b): self._bar.setDocumentMode(b)
    def setTabPosition(self, p): pass
    def setTabShape(self, s): pass
    def setElideMode(self, m): self._bar.setElideMode(m)
    def setUsesScrollButtons(self, b): pass
    def setIconSize(self, s): self._bar.setIconSize(s)
    def setTabBarAutoHide(self, b): pass

    def setCornerWidget(self, w, corner=Qt.TopRightCorner):
        self._corner[int(corner)] = w
        self._bar_row.addWidget(w)

    def cornerWidget(self, corner=Qt.TopRightCorner): return self._corner.get(int(corner))


QTabWidget.TabPosition = QTabWidget.TabShape = QTabWidget


@native
class QSplitter(QFrame):
    KIND = "split"
    splitterMoved = Signal(int, int)
    DEFAULT_POLICY = (7, 7)

    def __init__(self, *a, **k):
        orient = next((x for x in a if isinstance(x, Flag) and int(x) in (1, 2)), Qt.Horizontal)
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        self._orient = int(orient)
        self._widgets = []
        self._stretch = {}
        self._sizes = None
        self._handle_w = 5
        self._collapsible = {}
        self._children_collapsible = True
        self._opaque = True
        super().__init__(parent, **k)
        self._send()

    def _send(self):
        bridge.set_prop(self._nid, "split", {"orient": self._orient, "hw": self._handle_w,
                                             "stretch": [self._stretch.get(i, 0) for i in range(len(self._widgets))],
                                             "kids": [w._nid for w in self._widgets],
                                             "collapsible": [self.isCollapsible(i) for i in range(len(self._widgets))]})

    def addWidget(self, w):
        self.insertWidget(len(self._widgets), w)

    def insertWidget(self, i, w):
        if w in self._widgets:
            self._widgets.remove(w)
        i = max(0, min(int(i), len(self._widgets)))
        self._widgets.insert(i, w)
        if w._container is not None and not isinstance(w._container, _SplitHolder):
            w._container._forget(w)
        w._container = _SplitHolder(self)
        if getattr(w, "_auto_hidden", False):
            w._auto_hidden = False
            w._hidden = None
        QObject.setParent(w, self)
        bridge.set_prop(w._nid, "free", False)
        bridge.set_prop(w._nid, "win", None)
        for k, ww in enumerate(self._widgets):
            bridge.place(ww._nid, self._nid, k)
        w._apply_visibility()
        self._send()

    def replaceWidget(self, i, w):
        old = self.widget(i)
        if old is not None:
            self._widgets.remove(old)
            old._container = None
            bridge.place(old._nid, None)
        self.insertWidget(i, w)
        return old

    def widget(self, i): return self._widgets[i] if 0 <= i < len(self._widgets) else None
    def indexOf(self, w): return self._widgets.index(w) if w in self._widgets else -1
    def count(self): return len(self._widgets)

    def setSizes(self, sizes):
        self._sizes = [int(s) for s in sizes]
        bridge.set_prop(self._nid, "sizes", [self._sizes, QLineEdit._serial(self)])

    def sizes(self):
        r = bridge.query("splitSizes", self._nid)
        if r:
            return [int(x) for x in r]
        return list(self._sizes or [0] * len(self._widgets))

    def setStretchFactor(self, i, s):
        self._stretch[int(i)] = int(s)
        self._send()

    def setOrientation(self, o): self._orient = int(o); self._send()
    def orientation(self): return Flag(self._orient)
    def setHandleWidth(self, w): self._handle_w = int(w); self._send()
    def handleWidth(self): return self._handle_w
    def setChildrenCollapsible(self, b): self._children_collapsible = bool(b); self._send()
    def childrenCollapsible(self): return self._children_collapsible
    def setCollapsible(self, i, b): self._collapsible[int(i)] = bool(b); self._send()
    def isCollapsible(self, i): return self._collapsible.get(int(i), self._children_collapsible)
    def setOpaqueResize(self, b): self._opaque = bool(b)
    def handle(self, i): return _SplitHandle(self, i)
    def saveState(self): return bytes(str(self.sizes()), "utf-8")
    def restoreState(self, s):
        try:
            self.setSizes(eval(bytes(s).decode()))
            return True
        except Exception:
            return False

    def _forget(self, w):
        if w in self._widgets:
            self._widgets.remove(w)
            self._send()

    def _user_sizes(self, sizes, pos, idx):
        self._sizes = [int(s) for s in sizes]
        self.splitterMoved.emit(int(pos), int(idx))


class _SplitHolder:
    def __init__(self, sp): self._sp = sp
    def _forget(self, w): self._sp._forget(w)
    def _place_child_soon(self): pass
    def _sync(self): pass
    def parentWidget(self): return self._sp


class _SplitHandle:
    def __init__(self, sp, i): self._sp, self._i = sp, i
    def setEnabled(self, b): pass
    def setStyleSheet(self, s): pass
    def setCursor(self, c): pass
    def hide(self): pass
    def show(self): pass
    def installEventFilter(self, f): pass
    def setFixedWidth(self, w): pass
    def setVisible(self, b): pass


QSplitterHandle = _SplitHandle


@native
class QGroupBox(QWidget):
    KIND = "group"
    toggled = Signal(bool)
    clicked = Signal(bool)

    def __init__(self, *a, **k):
        title = next((x for x in a if isinstance(x, str)), "")
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        self._title = ""
        self._checkable = False
        self._checked = True
        self._flat = False
        super().__init__(parent, **k)
        self.setTitle(title)

    def setTitle(self, t): self._title = str(t); bridge.set_prop(self._nid, "gtitle", self._title)
    def title(self): return self._title

    def setCheckable(self, b):
        self._checkable = bool(b)
        bridge.set_prop(self._nid, "gcheck", [self._checkable, self._checked])

    def isCheckable(self): return self._checkable

    def setChecked(self, b):
        b = bool(b)
        if b == self._checked:
            return
        self._checked = b
        bridge.set_prop(self._nid, "gcheck", [self._checkable, self._checked])
        for c in self._children:
            if isinstance(c, QWidget):
                c.setEnabled(b)
        self.toggled.emit(b)

    def isChecked(self): return self._checked
    def setFlat(self, b): self._flat = bool(b); bridge.set_prop(self._nid, "flat", self._flat)
    def isFlat(self): return self._flat
    def setAlignment(self, a): pass


# ============================================================================================ main windows and bars
@native
class QStatusBar(QWidget):
    KIND = "status"
    messageChanged = Signal(str)
    DEFAULT_POLICY = (7, 0)

    def __init__(self, parent=None, **k):
        super().__init__(parent, **k)
        self._msg = ""
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(6, 2, 6, 2)
        self._lay.setSpacing(6)
        self._label = QLabel()
        self._lay.addWidget(self._label, 1)
        self._perm_index = 1
        self._timer = None

    def showMessage(self, m, ms=0):
        self._msg = str(m)
        self._label.setText(self._msg)
        self.messageChanged.emit(self._msg)
        if ms:
            from .core import QTimer
            if self._timer is None:
                self._timer = QTimer(self)
                self._timer.setSingleShot(True)
                self._timer.timeout.connect(self.clearMessage)
            self._timer.start(ms)

    def clearMessage(self):
        self._msg = ""
        self._label.setText("")
        self.messageChanged.emit("")

    def currentMessage(self): return self._msg

    def addWidget(self, w, stretch=0):
        self._lay.insertWidget(self._perm_index - 1 if self._perm_index > 1 else 1, w, stretch)
        self._perm_index += 1

    def insertWidget(self, i, w, stretch=0):
        self._lay.insertWidget(i, w, stretch)
        self._perm_index += 1

    def addPermanentWidget(self, w, stretch=0):
        self._lay.addWidget(w, stretch)

    def insertPermanentWidget(self, i, w, stretch=0):
        self._lay.addWidget(w, stretch)

    def removeWidget(self, w):
        self._lay.removeWidget(w)
        w.hide()

    def setSizeGripEnabled(self, b): pass


@native
class QMenuBar(QWidget):
    KIND = "menubar"
    triggered = Signal(object)
    hovered = Signal(object)
    DEFAULT_POLICY = (7, 0)

    def __init__(self, parent=None, **k):
        super().__init__(parent, **k)
        self._menus = []

    def addMenu(self, m):
        from .menus import QMenu
        if isinstance(m, str):
            m = QMenu(m, self)
        self._menus.append(m)
        self._send()
        return m

    def addAction(self, *a):
        act = QWidget.addAction(self, *a)
        self._send()
        return act

    def addSeparator(self): pass
    def clear(self): self._menus = []; self._send()
    def setNativeMenuBar(self, b): pass
    def setCornerWidget(self, *a): pass

    def _send(self):
        bridge.set_prop(self._nid, "menus", [m.title().replace("&", "") for m in self._menus])

    def _open_menu(self, i):
        if 0 <= i < len(self._menus):
            r = bridge.query("menubarItem", [self._nid, i])
            p = QPoint(r[0], r[1]) if r else self.mapToGlobal(QPoint(0, self.height()))
            self._menus[i].exec(p)


@native
class QToolBar(QWidget):
    actionTriggered = Signal(object)
    orientationChanged = Signal(object)
    visibilityChanged = Signal(bool)
    DEFAULT_POLICY = (5, 0)

    def __init__(self, *a, **k):
        title = next((x for x in a if isinstance(x, str)), "")
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        super().__init__(parent, **k)
        self._title = title
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(4, 2, 4, 2)
        self._lay.setSpacing(2)
        self._isz = QSize(24, 24)
        self._style = int(Qt.ToolButtonIconOnly)
        self._btns = {}

    def addAction(self, *a):
        act = QWidget.addAction(self, *a)
        b = QToolButton()
        b.setIconSize(self._isz)
        b.setToolButtonStyle(self._style)
        b.setAutoRaise(True)
        b.setDefaultAction(act)
        self._btns[id(act)] = b
        self._lay.addWidget(b)
        return act

    def addWidget(self, w):
        self._lay.addWidget(w)
        act = QAction(self)
        return act

    def insertWidget(self, before, w):
        self._lay.addWidget(w)

    def addSeparator(self):
        f = QFrame()
        f.setFrameShape(QFrame.VLine)
        self._lay.addWidget(f)
        return QAction(self)

    def widgetForAction(self, a): return self._btns.get(id(a))
    def setIconSize(self, s): self._isz = QSize(s)
    def iconSize(self): return QSize(self._isz)
    def setToolButtonStyle(self, s): self._style = int(s)
    def setMovable(self, b): pass
    def setFloatable(self, b): pass
    def setOrientation(self, o): pass
    def toggleViewAction(self): return QAction(self._title, self)
    def clear(self):
        while self._lay.count():
            it = self._lay.takeAt(0)
            if isinstance(it, QWidgetItem):
                it._w.deleteLater()


@native
class QDockWidget(QWidget):
    DockWidgetClosable, DockWidgetMovable, DockWidgetFloatable, NoDockWidgetFeatures = 1, 2, 4, 0
    visibilityChanged = Signal(bool)
    topLevelChanged = Signal(bool)

    def __init__(self, *a, **k):
        title = next((x for x in a if isinstance(x, str)), "")
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        super().__init__(parent, **k)
        self._title = title
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._w = None

    def setWidget(self, w):
        if self._w is not None:
            self._lay.removeWidget(self._w)
        self._w = w
        self._lay.addWidget(w)

    def widget(self): return self._w
    def setFeatures(self, f): pass
    def setAllowedAreas(self, a): pass
    def setTitleBarWidget(self, w): pass
    def setFloating(self, b): pass
    def toggleViewAction(self): return QAction(self._title, self)


@native
class QMainWindow(QWidget):
    iconSizeChanged = Signal(object)
    toolButtonStyleChanged = Signal(object)
    AnimatedDocks, AllowNestedDocks, AllowTabbedDocks, ForceTabbedDocks, VerticalTabs, GroupedDragging = 1, 2, 4, 8, 16, 32
    DockOption = None

    def __init__(self, parent=None, flags=None, **k):
        super().__init__(parent, flags, **k)
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(0)
        self._menubar = None
        self._menu_widget = None
        self._toolbars = QVBoxLayout()
        self._toolbars.setSpacing(0)
        self._toolbars.setContentsMargins(0, 0, 0, 0)
        self._middle = QHBoxLayout()
        self._middle.setSpacing(0)
        self._middle.setContentsMargins(0, 0, 0, 0)
        self._left_docks = QVBoxLayout()
        self._right_docks = QVBoxLayout()
        self._central = None
        self._status = None
        self._outer.addLayout(self._toolbars)
        self._outer.addLayout(self._middle, 1)
        self._middle.addLayout(self._left_docks)
        self._middle.addLayout(self._right_docks)

    def setCentralWidget(self, w):
        if self._central is not None:
            self._middle.removeWidget(self._central)
            self._central.deleteLater()
        self._central = w
        self._middle.insertWidget(1, w, 1)

    def centralWidget(self): return self._central

    def takeCentralWidget(self):
        w = self._central
        if w is not None:
            self._middle.removeWidget(w)
        self._central = None
        return w

    def menuBar(self):
        if self._menubar is None:
            self._menubar = QMenuBar()
            self._outer.insertWidget(0, self._menubar)
        return self._menubar

    def setMenuBar(self, mb):
        self._menubar = mb
        self._outer.insertWidget(0, mb)

    def setMenuWidget(self, w):
        self._menu_widget = w
        self._outer.insertWidget(0, w)

    def menuWidget(self): return self._menu_widget or self._menubar

    def statusBar(self):
        if self._status is None:
            self.setStatusBar(QStatusBar())
        return self._status

    def setStatusBar(self, sb):
        if self._status is not None:
            self._outer.removeWidget(self._status)
            self._status.hide()
        self._status = sb
        if sb is not None:
            self._outer.addWidget(sb)

    def addToolBar(self, *a):
        tb = next((x for x in a if isinstance(x, QToolBar)), None)
        if tb is None:
            title = next((x for x in a if isinstance(x, str)), "")
            tb = QToolBar(title)
        self._toolbars.addWidget(tb)
        return tb

    def insertToolBar(self, before, tb): self._toolbars.addWidget(tb)
    def addToolBarBreak(self, *a): pass
    def removeToolBar(self, tb): self._toolbars.removeWidget(tb); tb.hide()

    def addDockWidget(self, area, dock, *a):
        (self._left_docks if int(area) == 1 else self._right_docks).addWidget(dock)

    def removeDockWidget(self, dock): dock.hide()
    def splitDockWidget(self, *a): pass
    def tabifyDockWidget(self, *a): pass
    def setDockOptions(self, o): pass
    def setCorner(self, *a): pass
    def setUnifiedTitleAndToolBarOnMac(self, b): pass
    def setIconSize(self, s): pass
    def setToolButtonStyle(self, s): pass
    def setAnimated(self, b): pass
    def setDocumentMode(self, b): pass
    def saveState(self, *a): return b""
    def restoreState(self, *a): return True
    def saveGeometry(self): return b""
    def restoreGeometry(self, *a): return True
    def createPopupMenu(self): return None


QMainWindow.DockOption = QMainWindow


@native
class QSizeGrip(QWidget):
    pass


@native
class QRubberBand(QWidget):
    Line, Rectangle = 0, 1
    Shape = None

    def __init__(self, shape=1, parent=None):
        super().__init__(parent)
        bridge.set_prop(self._nid, "rubber", True)


QRubberBand.Shape = QRubberBand


class QToolTip:
    @staticmethod
    def showText(pos, text, w=None, rect=None, msecs=-1):
        bridge.send_command("tooltip", [pos.x(), pos.y(), str(text or "")])

    @staticmethod
    def hideText():
        bridge.send_command("tooltip", None)

    @staticmethod
    def isVisible(): return False
    @staticmethod
    def text(): return ""
    @staticmethod
    def setFont(f): pass
    @staticmethod
    def setPalette(p): pass
    @staticmethod
    def font(): return QFont()


class QWhatsThis:
    @staticmethod
    def showText(*a): pass
    @staticmethod
    def enterWhatsThisMode(): pass


class QCompleter(QObject):
    """Offers completions under a text box: as you type (set with QLineEdit.setCompleter), or when the program
    calls complete() (FreeShape's # variables). The page shows the list; picking one says activated(text)."""
    PopupCompletion, UnfilteredPopupCompletion, InlineCompletion = 0, 2, 1
    CaseInsensitivelySortedModel, CaseSensitivelySortedModel, UnsortedModel = 2, 1, 0
    CompletionMode = ModelSorting = None
    activated = Signal(str)
    highlighted = Signal(str)

    def __init__(self, *a):
        from .core import QStringListModel
        from .gui import QStandardItemModel
        items = next((x for x in a if isinstance(x, (list, tuple))), None)
        model = next((x for x in a if isinstance(x, (QStringListModel, QStandardItemModel))), None)
        parent = next((x for x in a if isinstance(x, QObject) and x is not model), None)
        super().__init__(parent)
        self._list = list(items or [])
        self._model = model
        self._widget = None
        self._case = 1
        self._filter = 2                 # Qt.MatchStartsWith
        self._max = 7
        self._prefix = ""
        self._role = int(Qt.EditRole)
        self._mode = 0
        self._matches = []
        self._shown = False
        self._popup = _CompleterPopup(self)
        bridge._completers.add(self)

    def setModel(self, m):
        self._model = m

    def model(self):
        from .core import QStringListModel
        if self._model is None:
            self._model = QStringListModel(self._list)
        return self._model

    def _entries(self):
        """[(shown text, completion text)] from the model."""
        from .core import QStringListModel
        from .gui import QStandardItemModel
        m = self._model
        if isinstance(m, QStringListModel):
            return [(t, t) for t in m.stringList()]
        if isinstance(m, QStandardItemModel):
            out = []
            for r in range(m.rowCount()):
                it = m.item(r)
                if it is None:
                    continue
                shown = it.text()
                comp = it.data(self._role) if self._role not in (int(Qt.DisplayRole), int(Qt.EditRole)) else shown
                out.append((shown, str(comp if comp is not None else shown)))
            return out
        return [(str(t), str(t)) for t in self._list]

    def _update_matches(self):
        p = self._prefix if self._case else self._prefix.lower()
        out = []
        for shown, comp in self._entries():
            c = comp if self._case else comp.lower()
            if self._mode == 2 or (c.startswith(p) if self._filter == 2 else (p in c if self._filter == 1 else c.endswith(p))):
                out.append((shown, comp))
        self._matches = out

    def setCaseSensitivity(self, c): self._case = int(c)
    def caseSensitivity(self): return Flag(self._case)
    def setFilterMode(self, m): self._filter = int(m)
    def setCompletionMode(self, m): self._mode = int(m)
    def setModelSorting(self, s): pass
    def setMaxVisibleItems(self, n): self._max = int(n)
    def setCompletionRole(self, r): self._role = int(r)
    def setCompletionColumn(self, c): pass
    def setWrapAround(self, b): pass
    def setPopup(self, p): pass
    def popup(self): return self._popup
    def widget(self): return self._widget
    def setWidget(self, w): self._widget = w

    def setCompletionPrefix(self, p):
        self._prefix = str(p)
        self._update_matches()

    def completionPrefix(self): return self._prefix
    def completionCount(self): return len(self._matches)
    def currentCompletion(self): return self._matches[0][1] if self._matches else ""
    def currentRow(self): return 0
    def setCurrentRow(self, r): return 0 <= r < len(self._matches)

    def complete(self, rect=None):
        if self._widget is None:
            return
        self._update_matches()
        if not self._matches:
            self._popup.hide()
            return
        self._shown = True
        bridge.set_prop(self._widget._nid, "cpop", [{"t": s, "v": c} for s, c in self._matches[:200]])

    def _typed(self, w, t):
        """Typed in a box this completer belongs to (QLineEdit.setCompleter): offer what starts with the text."""
        self.setCompletionPrefix(t)
        if t and self._matches:
            self.complete()
        else:
            self._popup.hide()

    def _picked(self, text):
        self._shown = False
        bridge.set_prop(self._widget._nid, "cpop", None) if self._widget is not None else None
        self.activated.emit(text)


class _CompleterPopup:
    def __init__(self, c): self._c = c
    def isVisible(self): return self._c._shown
    def hide(self):
        if self._c._shown and self._c._widget is not None:
            bridge.set_prop(self._c._widget._nid, "cpop", None)
        self._c._shown = False
    def setStyleSheet(self, s): pass
    def installEventFilter(self, f): pass
    def setItemDelegate(self, d): pass
    def setMinimumWidth(self, w): pass
    def setFont(self, f): pass
    def sizeHintForColumn(self, c):
        from .gui import QFontMetrics, QFont
        fm = QFontMetrics(QFont())
        return max([fm.horizontalAdvance(s) for s, _c in self._c._matches] + [80])
    def setCurrentIndex(self, *a): pass
    def selectionModel(self): return None
    def model(self): return self._c.model()


QCompleter.CompletionMode = QCompleter.ModelSorting = QCompleter


# ============================================================================================ the OpenGL view
@native
class QOpenGLWidget(QWidget):
    """FreeShape's 3D view: its OpenGL calls are recorded (glshim.py) and replayed on WebGL by the page."""
    KIND = "gl"
    frameSwapped = Signal()
    aboutToCompose = Signal()
    resized = Signal()
    UpdateBehavior = None
    NoPartialUpdate, PartialUpdate = 0, 1

    def __init__(self, parent=None, flags=None, **k):
        self._gl_ready = False
        self._fmt = None
        super().__init__(parent, flags, **k)

    def setFormat(self, f): self._fmt = f
    def format(self): return self._fmt
    def makeCurrent(self):
        glshim.CURRENT[0] = self
        if not self._gl_ready and self.width() > 0:
            self._gl_ready = True
            glshim.begin_frame()
            self.initializeGL()
            self.resizeGL(self.width(), self.height())
            glshim.R.take()

    def doneCurrent(self): pass
    def context(self): return None
    def isValid(self): return True
    def defaultFramebufferObject(self): return 0
    def setUpdateBehavior(self, b): pass
    def setTextureFormat(self, f): pass

    def update(self, *a):
        if self._nid is not None and self._updates:
            bridge.request_gl(self)

    repaint = update

    def initializeGL(self): pass
    def resizeGL(self, w, h): pass
    def paintGL(self): pass

    def _geom_update(self, x, y, w, h):
        old = self._geom
        QWidget._geom_update(self, x, y, w, h)
        if (old.width(), old.height()) != (w, h) and w > 0 and h > 0:
            if self._gl_ready:
                self.resizeGL(w, h)
            self.update()

    def _do_gl(self):
        from . import glshim
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            return
        glshim.CURRENT[0] = self
        glshim.begin_frame()
        if not self._gl_ready:
            self._gl_ready = True
            self.initializeGL()
            self.resizeGL(w, h)
        self.paintGL()
        overlay = getattr(self, "_overlay_ops", None)
        frame = glshim.end_frame()
        bridge.set_prop(self._nid, "glframe", frame)
        self.frameSwapped.emit()

    def _paint_ops(self):
        # QPainter(self) inside paintGL draws the 2D overlay on top of the 3D picture
        return glshim.overlay_list()

    def grabFramebuffer(self):
        """A picture of the view as paintGL draws it now (FreeShape's thumbnails), drawn by the page."""
        w, h = self.width(), self.height()
        dpr = bridge.dpr()
        if w <= 0 or h <= 0:
            return QImage()
        self.makeCurrent()
        glshim.begin_frame()
        self.paintGL()
        frame = glshim.end_frame()
        frame["overlay"] = []
        im = bridge.pil_from_data_url(bridge.gl_grab(self, frame, int(w * dpr), int(h * dpr)))
        if im is None:
            return QImage()
        img = QImage._from_pil(im.convert("RGBA"), dpr)
        self.update()                                   # (the page put the view back; draw it fresh anyway)
        return img


from . import glshim  # noqa: E402
