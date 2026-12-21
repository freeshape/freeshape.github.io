"""PySide6.QtCore for FreeShape in a browser: Qt's names and behaviour, in plain Python.

Part of the Qt stand-in (web/py/qtweb). Widgets are drawn by the web page; this side keeps the program's state
and runs Qt's event loop (bridge.py), so FreeShape's own code runs unchanged.
"""
from __future__ import annotations

import json
import math
import os
import time
import weakref

_MISSING_LOG = set()


def missing(what):
    """A Qt feature the stand-in doesn't have yet: said once (in the browser's console), then ignored."""
    if what not in _MISSING_LOG:
        _MISSING_LOG.add(what)
        print(f"[qtweb] not implemented: {what}", flush=True)


# ============================================================================================ enums and flags
class Flag(int):
    """An int that combines like Qt's flags and enums (a | b, a & b, .value, .name)."""

    def __new__(cls, v=0, name=""):
        o = int.__new__(cls, int(v))
        o._name = name
        return o

    def __or__(self, o): return Flag(int(self) | int(o))
    __ror__ = __or__
    def __and__(self, o): return Flag(int(self) & int(o))
    __rand__ = __and__
    def __xor__(self, o): return Flag(int(self) ^ int(o))
    def __invert__(self): return Flag(~int(self))

    @property
    def value(self):
        return int(self)

    @property
    def name(self):
        return self._name

    def __bool__(self):
        return int(self) != 0

    def __hash__(self):
        return int.__hash__(self)

    def __eq__(self, o):
        try:
            return int(self) == int(o)
        except (TypeError, ValueError):
            return False


_AUTO = [0x40000000]


class EnumNS(type):
    """A class of constants that makes up a value for any name it doesn't list (said once in the console), and
    answers enum-type names (Qt.AlignmentFlag, QPalette.ColorRole …) with itself, as PySide6's nested enums."""

    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name in getattr(cls, "_ENUM_TYPES", ()) or (name[:1].isupper() and name.endswith(
                ("Flag", "Flags", "Role", "Roles", "State", "Policy", "Mode", "Type", "Option", "Options", "Shape",
                 "Style", "Attribute", "Orientation", "Button", "Buttons", "Modifier", "Key", "Hint", "Hints",
                 "Position", "Format", "Group", "Rule", "Reason", "Action", "Actions", "Direction", "Effect",
                 "Area", "Areas", "Corner", "Unit", "Behavior", "Selection", "Condition", "ButtonRole",
                 "StandardButton", "Icon", "Shadow", "TickPosition", "ColorRole", "ColorGroup", "Weight",
                 "Capitalization", "Strategy", "EchoMode", "Location", "Granularity")) and name not in cls.__dict__):
            return cls
        _AUTO[0] += 1
        v = Flag(_AUTO[0], name)
        setattr(cls, name, v)
        return v


def _ns(name, base=(), **values):
    return EnumNS(name, base, {k: Flag(v, k) if isinstance(v, int) and not isinstance(v, bool) else v
                               for k, v in values.items()})


Qt = _ns("Qt",
         # alignment
         AlignLeft=0x1, AlignRight=0x2, AlignHCenter=0x4, AlignJustify=0x8, AlignTop=0x20, AlignBottom=0x40,
         AlignVCenter=0x80, AlignCenter=0x84, AlignLeading=0x1, AlignTrailing=0x2, AlignAbsolute=0x10,
         AlignBaseline=0x100,
         Horizontal=1, Vertical=2,
         # text
         TextWordWrap=0x1000, TextSingleLine=0x100, TextShowMnemonic=0x800, TextDontClip=0x200,
         TextExpandTabs=0x400, PlainText=0, RichText=1, AutoText=2, MarkdownText=3,
         TextSelectableByMouse=1, TextSelectableByKeyboard=2, LinksAccessibleByMouse=4, TextBrowserInteraction=13,
         NoTextInteraction=0, TextEditorInteraction=19,
         ElideLeft=0, ElideRight=1, ElideMiddle=2, ElideNone=3,
         # pens and brushes
         NoPen=0, SolidLine=1, DashLine=2, DotLine=3, DashDotLine=4, DashDotDotLine=5, CustomDashLine=6,
         NoBrush=0, SolidPattern=1, Dense4Pattern=6, DiagCrossPattern=14, BDiagPattern=12,
         FlatCap=0x00, SquareCap=0x10, RoundCap=0x20, MiterJoin=0x00, BevelJoin=0x40, RoundJoin=0x80,
         # colours
         white=3, black=2, red=7, green=8, blue=9, cyan=10, magenta=11, yellow=12, gray=5, darkGray=4,
         lightGray=6, transparent=19, darkBlue=15, darkRed=13, darkGreen=14,
         # mouse
         NoButton=0, LeftButton=1, RightButton=2, MiddleButton=4, BackButton=8, ForwardButton=16,
         NoModifier=0, ShiftModifier=0x02000000, ControlModifier=0x04000000, AltModifier=0x08000000,
         MetaModifier=0x10000000, KeypadModifier=0x20000000,
         # keys
         Key_Escape=0x01000000, Key_Tab=0x01000001, Key_Backtab=0x01000002, Key_Backspace=0x01000003,
         Key_Return=0x01000004, Key_Enter=0x01000005, Key_Insert=0x01000006, Key_Delete=0x01000007,
         Key_Pause=0x01000008, Key_Home=0x01000010, Key_End=0x01000011, Key_Left=0x01000012, Key_Up=0x01000013,
         Key_Right=0x01000014, Key_Down=0x01000015, Key_PageUp=0x01000016, Key_PageDown=0x01000017,
         Key_Shift=0x01000020, Key_Control=0x01000021, Key_Meta=0x01000022, Key_Alt=0x01000023,
         Key_CapsLock=0x01000024, Key_F1=0x01000030, Key_F2=0x01000031, Key_F3=0x01000032, Key_F4=0x01000033,
         Key_F5=0x01000034, Key_F6=0x01000035, Key_F7=0x01000036, Key_F8=0x01000037, Key_F9=0x01000038,
         Key_F10=0x01000039, Key_F11=0x0100003a, Key_F12=0x0100003b, Key_Space=0x20, Key_Plus=0x2b,
         Key_Minus=0x2d, Key_Equal=0x3d, Key_Period=0x2e, Key_Comma=0x2c, Key_Slash=0x2f, Key_Asterisk=0x2a,
         Key_BracketLeft=0x5b, Key_BracketRight=0x5d, Key_unknown=0x01ffffff,
         **{f"Key_{c}": ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"},
         **{f"Key_{d}": ord(str(d)) for d in range(10)},
         # cursors (CSS names the page uses)
         ArrowCursor=0, UpArrowCursor=1, CrossCursor=2, WaitCursor=3, IBeamCursor=4, SizeVerCursor=5,
         SizeHorCursor=6, SizeBDiagCursor=7, SizeFDiagCursor=8, SizeAllCursor=9, BlankCursor=10,
         SplitVCursor=11, SplitHCursor=12, PointingHandCursor=13, ForbiddenCursor=14, WhatsThisCursor=15,
         BusyCursor=16, OpenHandCursor=17, ClosedHandCursor=18, DragCopyCursor=19, DragMoveCursor=20,
         # item data
         DisplayRole=0, DecorationRole=1, EditRole=2, ToolTipRole=3, StatusTipRole=4, WhatsThisRole=5,
         FontRole=6, TextAlignmentRole=7, BackgroundRole=8, ForegroundRole=9, CheckStateRole=10,
         SizeHintRole=13, UserRole=0x0100,
         Unchecked=0, PartiallyChecked=1, Checked=2,
         NoItemFlags=0, ItemIsSelectable=1, ItemIsEditable=2, ItemIsDragEnabled=4, ItemIsDropEnabled=8,
         ItemIsUserCheckable=16, ItemIsEnabled=32, ItemIsAutoTristate=64, ItemNeverHasChildren=128,
         ItemIsUserTristate=256,
         MatchExactly=0, MatchContains=1, MatchStartsWith=2, MatchFixedString=8, MatchRecursive=64,
         AscendingOrder=0, DescendingOrder=1,
         # widgets and windows
         ScrollBarAsNeeded=0, ScrollBarAlwaysOff=1, ScrollBarAlwaysOn=2,
         NoFocus=0, TabFocus=1, ClickFocus=2, StrongFocus=11, WheelFocus=15,
         OtherFocusReason=7, MouseFocusReason=0, TabFocusReason=1, ActiveWindowFocusReason=3,
         PopupFocusReason=4, ShortcutFocusReason=5,
         Widget=0, Window=1, Dialog=3, Sheet=5, Drawer=7, Popup=9, Tool=11, ToolTip=13, SplashScreen=15,
         FramelessWindowHint=0x800, WindowStaysOnTopHint=0x40000, WindowTitleHint=0x1000,
         WindowSystemMenuHint=0x2000, WindowMinimizeButtonHint=0x4000, WindowMaximizeButtonHint=0x8000,
         WindowCloseButtonHint=0x08000000, WindowContextHelpButtonHint=0x10000, CustomizeWindowHint=0x02000000,
         NoDropShadowWindowHint=0x40000000, WindowDoesNotAcceptFocus=0x200000, BypassWindowManagerHint=0x400,
         X11BypassWindowManagerHint=0x400, MSWindowsFixedSizeDialogHint=0x100,
         NonModal=0, WindowModal=1, ApplicationModal=2,
         WindowNoState=0, WindowMinimized=1, WindowMaximized=2, WindowFullScreen=4, WindowActive=8,
         WA_TransparentForMouseEvents=51, WA_DeleteOnClose=55, WA_TranslucentBackground=120,
         WA_ShowWithoutActivating=98, WA_StyledBackground=93, WA_Hover=74, WA_NoSystemBackground=9,
         WA_OpaquePaintEvent=4, WA_MacShowFocusRect=88, WA_AlwaysShowToolTips=84, WA_InputMethodEnabled=14,
         WA_NativeWindow=100, WA_QuitOnClose=76, WA_LayoutUsesWidgetRect=92, WA_KeyCompression=33,
         WA_SetCursor=38, WA_UnderMouse=1, WA_AcceptTouchEvents=121, WA_ShowModal=70, WA_NoMousePropagation=73,
         WA_MouseTracking=2,
         ToolButtonIconOnly=0, ToolButtonTextOnly=1, ToolButtonTextBesideIcon=2, ToolButtonTextUnderIcon=3,
         ToolButtonFollowStyle=4,
         NoArrow=0, UpArrow=1, DownArrow=2, LeftArrow=3, RightArrow=4,
         DefaultContextMenu=1, NoContextMenu=0, CustomContextMenu=3, ActionsContextMenu=2, PreventContextMenu=4,
         IgnoreAspectRatio=0, KeepAspectRatio=1, KeepAspectRatioByExpanding=2,
         FastTransformation=0, SmoothTransformation=1,
         LeftToRight=0, RightToLeft=1, LayoutDirectionAuto=2,
         ElideRightFlag=1, CaseInsensitive=0, CaseSensitive=1,
         TopLeftCorner=0, TopRightCorner=1, BottomLeftCorner=2, BottomRightCorner=3,
         LeftDockWidgetArea=1, RightDockWidgetArea=2, TopDockWidgetArea=4, BottomDockWidgetArea=8,
         ZoomNativeGesture=2, PanNativeGesture=3, BeginNativeGesture=0, EndNativeGesture=1,
         MoveAction=2, CopyAction=1, LinkAction=4, IgnoreAction=0,
         WindowShortcut=1, ApplicationShortcut=2, WidgetShortcut=0, WidgetWithChildrenShortcut=3,
         OddEvenFill=0, WindingFill=1, ImhDigitsOnly=0x10000, ImhNone=0, ImhFormattedNumbersOnly=0x40000,
         FindDirectChildrenOnly=0, FindChildrenRecursively=1,
         UniqueConnection=0x80, QueuedConnection=2, DirectConnection=1, AutoConnection=0,
         LocalTime=0, UTC=1, ISODate=1, TextDate=0,
         PointingHand=13, MouseEventNotSynthesized=0,
         )
Qt._ENUM_TYPES = ("AlignmentFlag", "Orientation", "Key", "KeyboardModifier", "KeyboardModifiers", "MouseButton",
                  "MouseButtons", "CursorShape", "ItemDataRole", "CheckState", "ItemFlag", "ItemFlags",
                  "WindowType", "WindowFlags", "WidgetAttribute", "FocusPolicy", "FocusReason",
                  "ScrollBarPolicy", "PenStyle", "BrushStyle", "PenCapStyle", "PenJoinStyle", "GlobalColor",
                  "TextFlag", "TextFormat", "TextInteractionFlag", "TextElideMode", "ToolButtonStyle",
                  "ArrowType", "ContextMenuPolicy", "AspectRatioMode", "TransformationMode", "WindowModality",
                  "WindowState", "WindowStates", "MatchFlag", "SortOrder", "LayoutDirection", "NativeGestureType",
                  "DropAction", "ShortcutContext", "FillRule", "ConnectionType", "CaseSensitivity",
                  "InputMethodHint", "Corner", "DockWidgetArea")

CURSOR_CSS = {0: "default", 1: "n-resize", 2: "crosshair", 3: "wait", 4: "text", 5: "ns-resize", 6: "ew-resize",
              7: "nesw-resize", 8: "nwse-resize", 9: "move", 10: "none", 11: "row-resize", 12: "col-resize",
              13: "pointer", 14: "not-allowed", 15: "help", 16: "progress", 17: "grab", 18: "grabbing",
              19: "copy", 20: "move"}


# ============================================================================================ geometry
class QPointF:
    __slots__ = ("_x", "_y")

    def __init__(self, x=0.0, y=0.0):
        if hasattr(x, "_x"):                               # another point (numbers, numpy's too, go straight on)
            x, y = x.x(), x.y()
        self._x, self._y = float(x), float(y)

    def x(self): return self._x
    def y(self): return self._y
    def setX(self, v): self._x = float(v)
    def setY(self, v): self._y = float(v)
    def toPoint(self): return QPoint(round(self._x), round(self._y))
    def toPointF(self): return QPointF(self)
    def isNull(self): return self._x == 0 and self._y == 0
    def manhattanLength(self): return abs(self._x) + abs(self._y)
    def __add__(self, o): return type(self)(self._x + o.x(), self._y + o.y())
    def __sub__(self, o): return type(self)(self._x - o.x(), self._y - o.y())
    def __mul__(self, k): return type(self)(self._x * k, self._y * k)
    __rmul__ = __mul__
    def __truediv__(self, k): return type(self)(self._x / k, self._y / k)
    def __neg__(self): return type(self)(-self._x, -self._y)
    def __eq__(self, o): return isinstance(o, (QPointF, QPoint)) and self._x == o.x() and self._y == o.y()
    def __hash__(self): return hash((self._x, self._y))
    def __iter__(self): return iter((self._x, self._y))
    def __repr__(self): return f"{type(self).__name__}({self._x:g}, {self._y:g})"

    @staticmethod
    def dotProduct(a, b): return a.x() * b.x() + a.y() * b.y()


class QPoint(QPointF):
    __slots__ = ()

    def __init__(self, x=0, y=0):
        if isinstance(x, (QPointF, QPoint)):
            x, y = x.x(), x.y()
        self._x, self._y = int(round(x)), int(round(y))

    def x(self): return int(self._x)
    def y(self): return int(self._y)


class QSizeF:
    __slots__ = ("_w", "_h")

    def __init__(self, w=-1.0, h=-1.0):
        if isinstance(w, (QSizeF,)):
            w, h = w.width(), w.height()
        self._w, self._h = float(w), float(h)

    def width(self): return self._w
    def height(self): return self._h
    def setWidth(self, v): self._w = v
    def setHeight(self, v): self._h = v
    def isValid(self): return self._w >= 0 and self._h >= 0
    def isEmpty(self): return self._w <= 0 or self._h <= 0
    def isNull(self): return self._w == 0 and self._h == 0
    def expandedTo(self, o): return type(self)(max(self._w, o.width()), max(self._h, o.height()))
    def boundedTo(self, o): return type(self)(min(self._w, o.width()), min(self._h, o.height()))
    def grownBy(self, m): return type(self)(self._w + m.left() + m.right(), self._h + m.top() + m.bottom())
    def scaled(self, *a): return type(self)(a[0], a[1]) if len(a) >= 2 and not isinstance(a[0], QSizeF) else self
    def transposed(self): return type(self)(self._h, self._w)
    def toSize(self): return QSize(self._w, self._h)
    def __eq__(self, o): return isinstance(o, QSizeF) and (self._w, self._h) == (o.width(), o.height())
    def __add__(self, o): return type(self)(self._w + o.width(), self._h + o.height())
    def __mul__(self, k): return type(self)(self._w * k, self._h * k)
    def __repr__(self): return f"{type(self).__name__}({self._w:g}, {self._h:g})"


class QSize(QSizeF):
    __slots__ = ()

    def __init__(self, w=-1, h=-1):
        if isinstance(w, QSizeF):
            w, h = w.width(), w.height()
        self._w, self._h = int(round(w)), int(round(h))

    def width(self): return int(self._w)
    def height(self): return int(self._h)


class QMarginsF:
    def __init__(self, l=0, t=0, r=0, b=0):
        self._m = [l, t, r, b]

    def left(self): return self._m[0]
    def top(self): return self._m[1]
    def right(self): return self._m[2]
    def bottom(self): return self._m[3]


QMargins = QMarginsF


class QRectF:
    __slots__ = ("_x", "_y", "_w", "_h")

    def __init__(self, *a):
        if not a:
            self._x = self._y = self._w = self._h = 0.0
        elif len(a) == 1 and isinstance(a[0], QRectF):
            r = a[0]
            self._x, self._y, self._w, self._h = r._x, r._y, r._w, r._h
        elif len(a) == 2 and isinstance(a[0], (QPointF, QPoint)):
            p, q = a
            if isinstance(q, QSizeF):
                self._x, self._y, self._w, self._h = p.x(), p.y(), q.width(), q.height()
            else:
                self._x, self._y, self._w, self._h = p.x(), p.y(), q.x() - p.x(), q.y() - p.y()
        else:
            self._x, self._y, self._w, self._h = (float(v) for v in a[:4])

    def x(self): return self._x
    def y(self): return self._y
    def width(self): return self._w
    def height(self): return self._h
    def left(self): return self._x
    def top(self): return self._y
    def right(self): return self._x + self._w
    def bottom(self): return self._y + self._h
    def center(self): return QPointF(self._x + self._w / 2, self._y + self._h / 2)
    def topLeft(self): return QPointF(self._x, self._y)
    def topRight(self): return QPointF(self.right(), self._y)
    def bottomLeft(self): return QPointF(self._x, self.bottom())
    def bottomRight(self): return QPointF(self.right(), self.bottom())
    def size(self): return QSizeF(self._w, self._h)
    def isEmpty(self): return self._w <= 0 or self._h <= 0
    def isNull(self): return self._w == 0 and self._h == 0
    def isValid(self): return self._w > 0 and self._h > 0
    def setX(self, v): self._w += self._x - v; self._x = float(v)
    def setY(self, v): self._h += self._y - v; self._y = float(v)
    def setLeft(self, v): self.setX(v)
    def setTop(self, v): self.setY(v)
    def setRight(self, v): self._w = float(v) - self._x
    def setBottom(self, v): self._h = float(v) - self._y
    def setWidth(self, v): self._w = float(v)
    def setHeight(self, v): self._h = float(v)
    def setSize(self, s): self._w, self._h = s.width(), s.height()
    def setRect(self, x, y, w, h): self._x, self._y, self._w, self._h = float(x), float(y), float(w), float(h)
    def moveTo(self, x, y=None):
        if isinstance(x, (QPointF, QPoint)):
            x, y = x.x(), x.y()
        self._x, self._y = float(x), float(y)
    def moveCenter(self, p): self._x, self._y = p.x() - self._w / 2, p.y() - self._h / 2
    def moveTopLeft(self, p): self.moveTo(p)
    def moveLeft(self, v): self._x = float(v)
    def moveTop(self, v): self._y = float(v)
    def moveRight(self, v): self._x = float(v) - self._w
    def moveBottom(self, v): self._y = float(v) - self._h
    def translate(self, dx, dy=None):
        if isinstance(dx, (QPointF, QPoint)):
            dx, dy = dx.x(), dx.y()
        self._x += dx; self._y += dy
    def translated(self, dx, dy=None):
        r = type(self)(self); r.translate(dx, dy); return r
    def adjusted(self, a, b, c, d): return type(self)(self._x + a, self._y + b, self._w - a + c, self._h - b + d)
    def adjust(self, a, b, c, d): self._x += a; self._y += b; self._w += c - a; self._h += d - b
    def normalized(self):
        x, w = (self._x, self._w) if self._w >= 0 else (self._x + self._w, -self._w)
        y, h = (self._y, self._h) if self._h >= 0 else (self._y + self._h, -self._h)
        return type(self)(x, y, w, h)
    def marginsAdded(self, m): return type(self)(self._x - m.left(), self._y - m.top(), self._w + m.left() + m.right(), self._h + m.top() + m.bottom())
    def marginsRemoved(self, m): return type(self)(self._x + m.left(), self._y + m.top(), self._w - m.left() - m.right(), self._h - m.top() - m.bottom())
    def toRect(self): return QRect(self._x, self._y, self._w, self._h)
    def toRectF(self): return QRectF(self)
    def toAlignedRect(self): return QRect(math.floor(self._x), math.floor(self._y), math.ceil(self._w), math.ceil(self._h))

    def contains(self, p, y=None):
        if isinstance(p, QRectF):
            return self.left() <= p.left() and p.right() <= self.right() and self.top() <= p.top() and p.bottom() <= self.bottom()
        if y is not None:
            px, py = float(p), float(y)
        else:
            px, py = p.x(), p.y()
        r = self.normalized()
        return r._x <= px <= r._x + r._w and r._y <= py <= r._y + r._h

    def intersects(self, o):
        a, b = self.normalized(), o.normalized()
        return a.left() < b.right() and b.left() < a.right() and a.top() < b.bottom() and b.top() < a.bottom()

    def intersected(self, o):
        a, b = self.normalized(), o.normalized()
        l, t = max(a.left(), b.left()), max(a.top(), b.top())
        r, bt = min(a.right(), b.right()), min(a.bottom(), b.bottom())
        return type(self)(l, t, max(0, r - l), max(0, bt - t))

    def united(self, o):
        if self.isNull():
            return type(self)(o)
        if o.isNull():
            return type(self)(self)
        a, b = self.normalized(), o.normalized()
        l, t = min(a.left(), b.left()), min(a.top(), b.top())
        return type(self)(l, t, max(a.right(), b.right()) - l, max(a.bottom(), b.bottom()) - t)
    __or__ = united
    __and__ = intersected

    def getRect(self): return (self._x, self._y, self._w, self._h)
    def getCoords(self): return (self._x, self._y, self.right(), self.bottom())
    def __eq__(self, o): return isinstance(o, QRectF) and self.getRect() == o.getRect()
    def __repr__(self): return f"{type(self).__name__}({self._x:g}, {self._y:g}, {self._w:g}, {self._h:g})"


class QRect(QRectF):
    __slots__ = ()

    def __init__(self, *a):
        super().__init__(*a)
        self._x, self._y, self._w, self._h = (int(round(v)) for v in (self._x, self._y, self._w, self._h))

    def x(self): return int(self._x)
    def y(self): return int(self._y)
    def width(self): return int(self._w)
    def height(self): return int(self._h)
    def left(self): return int(self._x)
    def top(self): return int(self._y)
    def right(self): return int(self._x + self._w - 1)          # Qt's QRect: the last pixel inside
    def bottom(self): return int(self._y + self._h - 1)
    def center(self): return QPoint(self._x + (self._w - 1) // 2, self._y + (self._h - 1) // 2)
    def topLeft(self): return QPoint(self._x, self._y)
    def topRight(self): return QPoint(self.right(), self._y)
    def bottomLeft(self): return QPoint(self._x, self.bottom())
    def bottomRight(self): return QPoint(self.right(), self.bottom())
    def size(self): return QSize(self._w, self._h)


class QLineF:
    def __init__(self, *a):
        if len(a) == 2:
            self._p1, self._p2 = QPointF(a[0]), QPointF(a[1])
        elif len(a) == 4:
            self._p1, self._p2 = QPointF(a[0], a[1]), QPointF(a[2], a[3])
        else:
            self._p1, self._p2 = QPointF(), QPointF()

    def p1(self): return self._p1
    def p2(self): return self._p2
    def x1(self): return self._p1.x()
    def y1(self): return self._p1.y()
    def x2(self): return self._p2.x()
    def y2(self): return self._p2.y()
    def dx(self): return self._p2.x() - self._p1.x()
    def dy(self): return self._p2.y() - self._p1.y()
    def length(self): return math.hypot(self.dx(), self.dy())
    def angle(self): return math.degrees(math.atan2(-self.dy(), self.dx())) % 360
    def pointAt(self, t): return QPointF(self._p1.x() + self.dx() * t, self._p1.y() + self.dy() * t)
    def center(self): return self.pointAt(0.5)


QLine = QLineF


# ============================================================================================ objects and signals
class _Slot:
    __slots__ = ("fn", "ref", "name", "nargs")


class BoundSignal:
    def __init__(self, owner=None, name=""):
        self._slots = []
        self._owner = weakref.ref(owner) if owner is not None else None
        self._name = name

    def connect(self, fn, *_type):
        if isinstance(fn, BoundSignal):               # signal to signal
            target = fn
            fn = lambda *a: target.emit(*a)          # noqa: E731
        self._slots.append(fn)
        return True

    def disconnect(self, fn=None):
        if fn is None:
            self._slots = []
            return
        before = len(self._slots)
        self._slots = [s for s in self._slots if s != fn]
        if len(self._slots) == before:
            raise RuntimeError("Failed to disconnect signal")

    def emit(self, *args):
        o = self._owner() if self._owner is not None else None
        if o is not None and getattr(o, "_signals_blocked", False):
            return
        for fn in list(self._slots):
            _call_slot(fn, args, o)

    def __getitem__(self, _types):          # sig[int], sig[str]: the same signal
        return self

    def __call__(self, *args):
        self.emit(*args)


def _call_slot(fn, args, sender=None):
    """Call a slot with as many of the arguments as it takes (Qt drops extras, e.g. clicked(bool) -> fn())."""
    n = _arity(fn)
    prev = QObject._sender
    QObject._sender = sender
    try:
        if n is None or n >= len(args):
            fn(*args)
        else:
            fn(*args[:n])
    finally:
        QObject._sender = prev


_ARITY = {}


def _arity(fn):
    import inspect
    key = getattr(fn, "__func__", fn)
    try:
        hit = _ARITY.get(key)
    except TypeError:
        hit = None
        key = None
    if hit is not None:
        return hit if hit >= 0 else None
    try:
        sig = inspect.signature(fn)
        ps = list(sig.parameters.values())
        if any(p.kind == p.VAR_POSITIONAL for p in ps):
            n = -1
        else:
            n = sum(1 for p in ps if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD))
    except (TypeError, ValueError):
        n = -1
    if key is not None:
        try:
            _ARITY[key] = n
        except TypeError:
            pass
    return n if n >= 0 else None


class Signal:
    """Declared on a class like Qt's Signal(...); each object gets its own list of connections."""

    def __init__(self, *types, name=None, arguments=None):
        self.name = name or "_sig"

    def __set_name__(self, owner, name):
        self.name = name

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        key = "_sig_" + self.name
        d = obj.__dict__
        b = d.get(key)
        if b is None:
            b = d[key] = BoundSignal(obj, self.name)
        return b


def Slot(*a, **k):
    def deco(fn):
        return fn
    if len(a) == 1 and callable(a[0]) and not isinstance(a[0], type):
        return a[0]
    return deco


Property = property


class QObject:
    _sender = None
    destroyed = Signal(object)
    objectNameChanged = Signal(str)

    def __init__(self, parent=None, *a, **kw):
        if "_qo_init" in self.__dict__:
            return
        self.__dict__["_qo_init"] = True
        self._parent = None
        self._children = []
        self._object_name = ""
        self._props = {}
        self._filters = []
        self._signals_blocked = False
        self._deleted = False
        if parent is not None and isinstance(parent, QObject):
            self.setParent(parent)
        for k, v in kw.items():            # PySide6 keyword properties: QLabel(text="x"), clicked=fn …
            sig = getattr(self, k, None)
            if isinstance(sig, BoundSignal):
                sig.connect(v)
            else:
                setter = getattr(self, "set" + k[:1].upper() + k[1:], None)
                if setter is not None:
                    setter(v)

    # -- tree
    def parent(self):
        return self._parent

    def setParent(self, p, *flags):
        if self._parent is p:
            return
        if self._parent is not None:
            try:
                self._parent._children.remove(self)
            except ValueError:
                pass
        self._parent = p
        if p is not None:
            p._children.append(self)

    def children(self):
        return list(self._children)

    def findChildren(self, cls=None, name=None, options=1, *a):
        if isinstance(name, Flag) and not isinstance(name, str):       # findChildren(cls, options)
            name, options = None, name
        out = []
        for c in self._children:
            if (cls is None or isinstance(c, cls)) and (not name or c._object_name == name):
                out.append(c)
            if int(options) != 0:                                        # 0: Qt.FindDirectChildrenOnly
                out.extend(c.findChildren(cls, name, options))
        return out

    def findChild(self, cls=None, name=None, options=1, *a):
        r = self.findChildren(cls, name, options)
        return r[0] if r else None

    def objectName(self):
        return self._object_name

    def setObjectName(self, n):
        self._object_name = str(n)

    def setProperty(self, name, value):
        self._props[name] = value
        return True

    def property(self, name):
        return self._props.get(name)

    def dynamicPropertyNames(self):
        return list(self._props)

    def blockSignals(self, b):
        old = self._signals_blocked
        self._signals_blocked = bool(b)
        return old

    def signalsBlocked(self):
        return self._signals_blocked

    def installEventFilter(self, f):
        if f not in self._filters:
            self._filters.append(f)

    def removeEventFilter(self, f):
        if f in self._filters:
            self._filters.remove(f)

    def eventFilter(self, obj, ev):
        return False

    def event(self, ev):
        if ev.type() == QEvent.Timer:
            self.timerEvent(ev)
            return True
        return False

    def timerEvent(self, ev):
        pass

    def startTimer(self, ms, *a):
        t = QTimer(self)
        tid = id(t)
        t.timeout.connect(lambda: self.timerEvent(QTimerEvent(tid)))
        t.start(ms)
        self.__dict__.setdefault("_obj_timers", {})[tid] = t
        return tid

    def killTimer(self, tid):
        t = self.__dict__.get("_obj_timers", {}).pop(tid, None)
        if t is not None:
            t.stop()

    def sender(self):
        return QObject._sender

    def deleteLater(self):
        from . import bridge
        bridge.post(self._really_delete)

    def _really_delete(self):
        if self._deleted:
            return
        self._deleted = True
        for c in list(self._children):
            c._really_delete()
        self.destroyed.emit(self)
        if self._parent is not None:
            try:
                self._parent._children.remove(self)
            except ValueError:
                pass
            self._parent = None

    def isWidgetType(self):
        return False

    def inherits(self, name):
        return any(c.__name__ == name for c in type(self).__mro__)

    def metaObject(self):
        return _MetaObject(self)

    def thread(self):
        return None

    def moveToThread(self, *a):
        pass

    def tr(self, s, *a):
        return s

    def __getattr__(self, name):
        # Qt methods the stand-in lacks (camelCase, as setFoo / isBar): do nothing, said once. FreeShape's own
        # attributes (snake_case, single words) stay missing, so its hasattr / getattr(…, None) checks still work.
        if not is_qt_name(name):
            raise AttributeError(name)
        missing(f"{type(self).__name__}.{name}")
        return _noop


def _noop(*a, **k):
    return None


def is_qt_name(name):
    """Looks like a Qt method: camelCase with a capital after the first letter, no underscores, not a signal."""
    return (name[:1].islower() and "_" not in name and any(c.isupper() for c in name[1:])
            and not name.endswith(("Changed", "Triggered", "Clicked", "Pressed", "Released", "Activated",
                                   "Requested", "Edited", "Finished", "Entered")))


class _MetaObject:
    def __init__(self, o):
        self.o = o

    def className(self):
        return type(self.o).__name__


class QTimerEvent:
    def __init__(self, tid):
        self._tid = tid

    def timerId(self):
        return self._tid

    def type(self):
        return QEvent.Timer


# ============================================================================================ events
QEvent = _ns("QEvent", None_=0, Timer=1, MouseButtonPress=2, MouseButtonRelease=3, MouseButtonDblClick=4,
             MouseMove=5, KeyPress=6, KeyRelease=7, FocusIn=8, FocusOut=9, Enter=10, Leave=11, Paint=12,
             Move=13, Resize=14, Show=17, Hide=18, Close=19, ParentChange=21, WindowActivate=24,
             WindowDeactivate=25, ShowToParent=26, Wheel=31, FontChange=97, EnabledChange=98,
             ContextMenu=82, StyleChange=100, ToolTip=110, WhatsThis=111, ShortcutOverride=51,
             HoverEnter=127, HoverLeave=128, HoverMove=129, DragEnter=60, DragMove=61, DragLeave=62, Drop=63,
             PaletteChange=39, LayoutRequest=76, ApplicationPaletteChange=38, WindowStateChange=105,
             NativeGesture=197, FileOpen=116, Polish=75, PolishRequest=74, ChildAdded=68, ChildRemoved=71,
             LanguageChange=89, ApplicationStateChange=214, ThemeChange=210, User=1000, Expose=206,
             InputMethod=83, Gesture=198, TouchBegin=194, UpdateRequest=77, DeferredDelete=52,
             KeyboardLayoutChange=169, ScreenChangeInternal=-1)
QEvent._ENUM_TYPES = ("Type",)


class _EventBase:
    def __init__(self, t=0):
        self._t = t
        self._accepted = True

    def type(self): return self._t
    def accept(self): self._accepted = True
    def ignore(self): self._accepted = False
    def isAccepted(self): return self._accepted
    def setAccepted(self, b): self._accepted = bool(b)
    def spontaneous(self): return True


class QEventObj(_EventBase):
    pass


def _make_event_class():
    # QEvent(type) constructs an event, while QEvent.Type names are attributes
    class _QEvent(_EventBase, metaclass=type(QEvent)):
        pass
    for k, v in QEvent.__dict__.items():
        if not k.startswith("__"):
            setattr(_QEvent, k, v)
    _QEvent.__name__ = "QEvent"
    return _QEvent


QEvent = _make_event_class()


# ============================================================================================ timers
class QTimer(QObject):
    timeout = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ms = 0
        self._single = False
        self._due = None

    def start(self, ms=None):
        from . import bridge
        if ms is not None:
            self._ms = int(ms)
        self._due = time.monotonic() + self._ms / 1000.0
        bridge.add_timer(self)

    def stop(self):
        from . import bridge
        self._due = None
        bridge.remove_timer(self)

    def isActive(self): return self._due is not None
    def setSingleShot(self, b): self._single = bool(b)
    def isSingleShot(self): return self._single
    def setInterval(self, ms):
        self._ms = int(ms)
    def interval(self): return self._ms
    def remainingTime(self):
        return -1 if self._due is None else max(0, int((self._due - time.monotonic()) * 1000))
    def setTimerType(self, *a): pass

    def _fire(self, now):
        if self._single:
            self.stop()
        else:
            self._due = now + max(self._ms, 1) / 1000.0
        self.timeout.emit()

    @staticmethod
    def singleShot(ms, *a):
        fn = a[-1]
        t = QTimer()
        t._single = True
        t.timeout.connect(fn if not isinstance(fn, BoundSignal) else fn.emit)
        t._keep = t                                   # (kept alive until it fires)

        def done():
            t._keep = None
        t.timeout.connect(done)
        t.start(ms)


class QElapsedTimer:
    def __init__(self): self._t = None
    def start(self): self._t = time.monotonic()
    restart = start
    def elapsed(self): return int((time.monotonic() - (self._t or time.monotonic())) * 1000)
    def isValid(self): return self._t is not None
    def hasExpired(self, ms): return self.elapsed() > ms


class QEventLoop(QObject):
    ExcludeUserInputEvents = Flag(1)
    AllEvents = Flag(0)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._done = False
        self._code = 0

    def exec(self, *a):
        from . import bridge
        self._done = False
        bridge.run_until(lambda: self._done)
        return self._code
    exec_ = exec

    def quit(self):
        self.exit(0)

    def exit(self, code=0):
        self._done = True
        self._code = code

    def processEvents(self, *a):
        from . import bridge
        bridge.process_events()


class QCoreApplication(QObject):
    aboutToQuit = Signal()
    _instance = None
    _app_name = "FreeShape"
    _org = ""
    _filters_global = []

    def __init__(self, *a):
        super().__init__()
        QCoreApplication._instance = self

    @staticmethod
    def instance():
        return QCoreApplication._instance

    @staticmethod
    def processEvents(*a):
        from . import bridge
        bridge.process_events()

    @staticmethod
    def setApplicationName(n): QCoreApplication._app_name = n
    @staticmethod
    def applicationName(): return QCoreApplication._app_name
    @staticmethod
    def setOrganizationName(n): QCoreApplication._org = n
    @staticmethod
    def organizationName(): return QCoreApplication._org
    @staticmethod
    def setApplicationVersion(v): pass
    @staticmethod
    def applicationDirPath(): return "/home/pyodide"
    @staticmethod
    def applicationFilePath(): return "/home/pyodide/freeshape"
    @staticmethod
    def arguments(): return ["freeshape"]
    @staticmethod
    def applicationPid(): return 1

    _translators = []               # installed, the latest first (Qt asks the last installed first)

    @staticmethod
    def translate(ctx, s, disambiguation=None, n=-1):
        for t in QCoreApplication._translators:
            r = t.translate(ctx, s, disambiguation, n)
            if r:
                return r
        return s

    @staticmethod
    def installTranslator(t):
        if t is None or t.isEmpty():
            return False
        if t in QCoreApplication._translators:
            QCoreApplication._translators.remove(t)
        QCoreApplication._translators.insert(0, t)
        return True

    @staticmethod
    def removeTranslator(t):
        if t in QCoreApplication._translators:
            QCoreApplication._translators.remove(t)
            return True
        return False

    @staticmethod
    def quit():
        from . import bridge
        bridge.quit_app()

    @staticmethod
    def exit(code=0):
        QCoreApplication.quit()

    @staticmethod
    def postEvent(obj, ev, *a):
        from . import bridge
        bridge.post(lambda: obj.event(ev))

    @staticmethod
    def sendEvent(obj, ev):
        from . import bridge
        return bridge.deliver(obj, ev)

    @staticmethod
    def setAttribute(*a): pass

    def installEventFilter(self, f):
        if f not in QCoreApplication._filters_global:
            QCoreApplication._filters_global.append(f)

    def removeEventFilter(self, f):
        if f in QCoreApplication._filters_global:
            QCoreApplication._filters_global.remove(f)

    def exec(self):
        from . import bridge
        return bridge.run_app()
    exec_ = exec


# ============================================================================================ settings, paths, locale
class QSettings(QObject):
    """Kept in the browser's storage (localStorage) under one key per settings file."""
    IniFormat, NativeFormat = Flag(1), Flag(0)
    UserScope = Flag(0)
    _stores = {}

    def __init__(self, *a, **k):
        super().__init__()
        key = "|".join(str(x) for x in a if isinstance(x, str)) or "FreeShape|FreeShape"
        self._key = "qsettings:" + key
        self._group = []
        if self._key not in QSettings._stores:
            from . import bridge
            raw = bridge.storage_get(self._key)
            try:
                QSettings._stores[self._key] = json.loads(raw) if raw else {}
            except Exception:
                QSettings._stores[self._key] = {}
        self._d = QSettings._stores[self._key]

    def _k(self, k):
        return "/".join(self._group + [str(k)])

    def value(self, key, default=None, type=None):
        v = self._d.get(self._k(key), default)
        if type is not None and v is not None:
            try:
                if type is bool:
                    return v if isinstance(v, bool) else str(v).lower() in ("true", "1")
                if type in (int, float, str):
                    return type(v)
                if type is list:
                    return list(v) if isinstance(v, (list, tuple)) else ([] if v in (None, "") else [v])
            except Exception:
                return default
        return v

    def setValue(self, key, v):
        if hasattr(v, "_settings_value"):
            v = v._settings_value()
        try:
            json.dumps(v)
        except TypeError:
            v = str(v)
        self._d[self._k(key)] = v
        self._save()

    def contains(self, key):
        return self._k(key) in self._d

    def remove(self, key):
        p = self._k(key)
        for k in [k for k in self._d if k == p or k.startswith(p + "/") or not key]:
            del self._d[k]
        self._save()

    def allKeys(self):
        pre = "/".join(self._group)
        return [k[len(pre) + 1:] if pre else k for k in self._d if not pre or k.startswith(pre + "/")]

    def childKeys(self):
        return [k for k in self.allKeys() if "/" not in k]

    def childGroups(self):
        return sorted({k.split("/")[0] for k in self.allKeys() if "/" in k})

    def beginGroup(self, g): self._group.append(str(g))
    def endGroup(self):
        if self._group:
            self._group.pop()
    def group(self): return "/".join(self._group)
    def sync(self): self._save()
    def clear(self): self._d.clear(); self._save()
    def fileName(self): return self._key
    def status(self): return 0
    def isWritable(self): return True
    def setFallbacksEnabled(self, *a): pass

    def beginReadArray(self, g):
        self._group.append(str(g))
        return int(self._d.get(self._k("size"), 0))

    def beginWriteArray(self, g, size=-1):
        self._group.append(str(g))
        if size >= 0:
            self._d[self._k("size")] = size
        self._arr_i = None

    def setArrayIndex(self, i):
        if self._arr_i is not None or (self._group and self._group[-1].isdigit()):
            self._group.pop()
        self._group.append(str(i + 1))
        self._arr_i = i

    def endArray(self):
        if getattr(self, "_arr_i", None) is not None:
            self._group.pop()
            self._arr_i = None
        self.endGroup()

    def _save(self):
        from . import bridge
        bridge.storage_set(self._key, json.dumps(self._d))


class QStandardPaths:
    DocumentsLocation, AppDataLocation, AppLocalDataLocation, TempLocation, HomeLocation = 1, 17, 9, 7, 8
    ConfigLocation, GenericDataLocation, DesktopLocation, PicturesLocation, AppConfigLocation = 13, 11, 0, 6, 18
    DownloadLocation, CacheLocation = 14, 10
    StandardLocation = None

    @staticmethod
    def writableLocation(loc):
        base = {1: "/home/pyodide/Documents", 7: "/tmp", 8: "/home/pyodide", 0: "/home/pyodide/Desktop",
                14: "/home/pyodide/Downloads", 6: "/home/pyodide/Pictures"}.get(int(loc), "/home/pyodide/.local/FreeShape")
        os.makedirs(base, exist_ok=True)
        return base

    @staticmethod
    def standardLocations(loc):
        return [QStandardPaths.writableLocation(loc)]

    @staticmethod
    def findExecutable(*a):
        return ""


QStandardPaths.StandardLocation = QStandardPaths


class QLocale:
    C = 1
    English = 31
    _ui = ["en-GB"]

    def __init__(self, *a):
        self._name = a[0] if a and isinstance(a[0], str) else QLocale._ui[0].replace("-", "_")

    @staticmethod
    def system():
        return QLocale()

    _NATIVE = {"en": "English", "de": "Deutsch", "fr": "français", "es": "español", "it": "italiano",
               "ja": "日本語", "zh": "中文", "zh_CN": "简体中文", "zh_TW": "繁體中文", "pt": "português", "pl": "polski", "nl": "Nederlands", "ru": "русский",
               "ko": "한국어", "cs": "čeština", "sv": "svenska", "tr": "Türkçe", "uk": "українська"}

    def name(self): return self._name
    def nativeLanguageName(self):
        full = self._name.replace("-", "_")
        return QLocale._NATIVE.get(full) or QLocale._NATIVE.get(full.split("_")[0], self._name)
    def nativeTerritoryName(self): return ""
    nativeCountryName = nativeTerritoryName
    def languageToString(self, *a): return self.nativeLanguageName()
    def uiLanguages(self): return list(QLocale._ui)
    def decimalPoint(self): return "."
    def groupSeparator(self): return ","
    def toString(self, v, *a): return str(v)
    def language(self): return QLocale.English
    def bcp47Name(self): return self._name.replace("_", "-")
    def measurementSystem(self): return 0


class QTranslator(QObject):
    """Reads Qt's compiled translation files (.qm, as lrelease writes them). For Qt's own texts the page carries
    only the parts FreeShape shows, as .json beside this file (see web/tools/qt_translations.py)."""

    def __init__(self, *a, **k):
        super().__init__()
        self._msgs = {}
        self._file = ""

    def load(self, filename, directory="", search_delimiters="", suffix=".qm", *a, **k):
        if not isinstance(filename, str):
            return False                                   # (QLocale form: not used by FreeShape)
        base = os.path.join(str(directory), filename) if directory else filename
        tries = [base, base + (suffix or ".qm")] if not base.endswith(".qm") else [base]
        tries += [os.path.splitext(x)[0] + ".json" for x in tries]
        for path in tries:
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            try:
                self._msgs = _read_json_tr(data) if path.endswith(".json") else _read_qm(data)
            except Exception:
                self._msgs = {}
                continue
            self._file = path
            return True
        return False

    def isEmpty(self): return not self._msgs
    def filePath(self): return self._file
    def language(self): return os.path.basename(self._file).split(".")[0].split("_", 1)[-1] if self._file else ""

    def translate(self, context, source, disambiguation=None, n=-1):
        ctx, src = str(context or ""), str(source or "")
        cmt = str(disambiguation or "")
        r = self._msgs.get((ctx, src, cmt))
        if r is None and cmt:
            r = self._msgs.get((ctx, src, ""))           # Qt: then without the disambiguation
        return r or ""


def _read_qm(b):
    """The messages of a .qm file: {(context, source, comment): translation}."""
    import struct
    if b[:16] != bytes.fromhex("3cb86418caef9c95cd211cbf60a1bddd"):
        raise ValueError("not a .qm file")
    msgs, i = b"", 16
    while i + 5 <= len(b):
        tag, ln = b[i], struct.unpack(">I", b[i + 1:i + 5])[0]
        if tag == 0x69:
            msgs = b[i + 5:i + 5 + ln]
        i += 5 + ln
    out, cur, j = {}, {}, 0
    while j < len(msgs):
        t = msgs[j]
        j += 1
        if t == 1:                                         # end of a message
            if cur.get("src") is not None and cur.get("tr"):
                out[(cur.get("ctx", ""), cur["src"], cur.get("cmt", ""))] = cur["tr"][0]
            cur = {}
        elif t == 3:                                       # a translation (UTF-16)
            ln = struct.unpack(">I", msgs[j:j + 4])[0]
            j += 4
            if ln == 0xFFFFFFFF:
                cur.setdefault("tr", []).append("")
            else:
                cur.setdefault("tr", []).append(msgs[j:j + ln].decode("utf-16-be"))
                j += ln
        elif t in (6, 7, 8):                               # source text, context, comment (UTF-8)
            ln = struct.unpack(">I", msgs[j:j + 4])[0]
            j += 4
            cur[{6: "src", 7: "ctx", 8: "cmt"}[t]] = msgs[j:j + ln].decode("utf-8")
            j += ln
        elif t == 5:                                       # (a hash: not needed)
            j += 4
        else:
            raise ValueError(f"unknown .qm tag {t}")
    return out


def _read_json_tr(b):
    data = json.loads(b.decode("utf-8"))
    return {(c, s, ""): t for c, msgs in data.items() for s, t in msgs.items()}


class _LibraryPath:
    PrefixPath, DocumentationPath, HeadersPath, LibrariesPath, LibraryExecutablesPath, BinariesPath, PluginsPath, \
        QmlImportsPath, ArchDataPath, DataPath, TranslationsPath, ExamplesPath, TestsPath, SettingsPath = range(14)


class QLibraryInfo:
    TranslationsPath = _LibraryPath.TranslationsPath
    LibraryPath = _LibraryPath

    @staticmethod
    def path(*a):
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "translations")   # Qt's own texts
    location = path

    @staticmethod
    def version(): return _Version()


class _Version:
    def toString(self): return "6.8.0"


class QUrl:
    def __init__(self, s=""):
        self._s = str(s)

    @staticmethod
    def fromLocalFile(p): return QUrl("file://" + str(p))
    def toLocalFile(self): return self._s[7:] if self._s.startswith("file://") else ""
    def toString(self, *a): return self._s
    def isLocalFile(self): return self._s.startswith("file://")
    def isValid(self): return bool(self._s)
    def scheme(self): return self._s.split(":", 1)[0] if ":" in self._s else ""
    def __str__(self): return self._s


class QByteArray(bytes):
    def data(self): return bytes(self)
    def toBase64(self):
        import base64
        return QByteArray(base64.b64encode(bytes(self)))

    @staticmethod
    def fromBase64(b):
        import base64
        return QByteArray(base64.b64decode(bytes(b)))

    def size(self): return len(self)
    def isEmpty(self): return len(self) == 0


class QIODevice:
    ReadOnly, WriteOnly, ReadWrite, Text = Flag(1), Flag(2), Flag(3), Flag(16)
    OpenModeFlag = None


QIODevice.OpenModeFlag = QIODevice


class QBuffer(QObject):
    def __init__(self, ba=None, *a):
        super().__init__()
        self._ba = ba
        self._out = bytearray()

    def open(self, *a): return True
    def close(self): pass
    def write(self, b): self._out.extend(bytes(b)); return len(b)
    def data(self): return QByteArray(bytes(self._out))
    def buffer(self): return self.data()


class QMimeData(QObject):
    def __init__(self):
        super().__init__()
        self._d = {}

    def setText(self, t): self._d["text/plain"] = t
    def text(self): return self._d.get("text/plain", "")
    def hasText(self): return "text/plain" in self._d
    def setData(self, fmt, b): self._d[fmt] = bytes(b)
    def data(self, fmt): return QByteArray(self._d.get(fmt, b""))
    def hasFormat(self, fmt): return fmt in self._d
    def formats(self): return list(self._d)
    def hasUrls(self): return "urls" in self._d
    def urls(self): return self._d.get("urls", [])
    def setUrls(self, u): self._d["urls"] = list(u)
    def hasImage(self): return False


class QProcess(QObject):
    """No processes in a browser: FreeShape's helper processes (fillets, drawings, STEP) run in-line instead."""
    finished = Signal(int, object)
    errorOccurred = Signal(object)
    readyReadStandardOutput = Signal()
    readyReadStandardError = Signal()
    started = Signal()
    NotRunning, Starting, Running = 0, 1, 2
    NormalExit, CrashExit = 0, 1
    MergedChannels = 1

    def __init__(self, *a):
        super().__init__()

    def start(self, *a, **k):
        missing("QProcess.start (no processes in a browser)")
        from . import bridge
        bridge.post(lambda: self.errorOccurred.emit(0))

    def state(self): return 0
    def waitForStarted(self, *a): return False
    def waitForFinished(self, *a): return True
    def kill(self): pass
    def terminate(self): pass
    def readAllStandardOutput(self): return QByteArray(b"")
    def readAllStandardError(self): return QByteArray(b"")
    def exitCode(self): return 1
    def setProcessChannelMode(self, *a): pass
    def setWorkingDirectory(self, *a): pass
    def setProcessEnvironment(self, *a): pass

    @staticmethod
    def startDetached(*a, **k):
        return False


class QProcessEnvironment:
    @staticmethod
    def systemEnvironment(): return QProcessEnvironment()
    def insert(self, *a): pass
    def value(self, k, d=""): return os.environ.get(k, d)


class QThread(QObject):
    finished = Signal()
    started = Signal()

    def start(self, *a):
        self.started.emit()
        self.run()
        self.finished.emit()

    def run(self): pass
    def wait(self, *a): return True
    def isRunning(self): return False
    def quit(self): pass

    @staticmethod
    def currentThread(): return None

    @staticmethod
    def msleep(ms): time.sleep(ms / 1000)


class QMutex:
    def lock(self): pass
    def unlock(self): pass
    def tryLock(self, *a): return True


class QFile(QObject):
    def __init__(self, path=""):
        super().__init__()
        self._p = str(path)
        self._fh = None

    def exists(self, *a): return os.path.exists(a[0] if a else self._p)
    def open(self, mode):
        try:
            self._fh = open(self._p, "rb" if int(mode) & 2 == 0 else "wb")
            return True
        except OSError:
            return False
    def readAll(self): return QByteArray(self._fh.read()) if self._fh else QByteArray(b"")
    def write(self, b): return self._fh.write(bytes(b)) if self._fh else -1
    def close(self):
        if self._fh:
            self._fh.close()
            self._fh = None
    def fileName(self): return self._p


class QFileInfo:
    def __init__(self, p=""):
        self._p = str(p)

    def exists(self): return os.path.exists(self._p)
    def fileName(self): return os.path.basename(self._p)
    def baseName(self): return os.path.basename(self._p).split(".")[0]
    def completeBaseName(self): return os.path.splitext(os.path.basename(self._p))[0]
    def suffix(self): return os.path.splitext(self._p)[1][1:]
    def absolutePath(self): return os.path.dirname(os.path.abspath(self._p))
    def absoluteFilePath(self): return os.path.abspath(self._p)
    def isDir(self): return os.path.isdir(self._p)
    def isFile(self): return os.path.isfile(self._p)
    def size(self): return os.path.getsize(self._p) if os.path.exists(self._p) else 0


class QDir:
    def __init__(self, p=""):
        self._p = str(p)

    @staticmethod
    def homePath(): return "/home/pyodide"
    @staticmethod
    def tempPath(): return "/tmp"
    @staticmethod
    def currentPath(): return os.getcwd()
    @staticmethod
    def toNativeSeparators(p): return str(p)
    @staticmethod
    def fromNativeSeparators(p): return str(p)
    def exists(self, *a): return os.path.isdir(self._p)
    def mkpath(self, p): os.makedirs(os.path.join(self._p, p), exist_ok=True); return True
    def absolutePath(self): return os.path.abspath(self._p)
    def filePath(self, n): return os.path.join(self._p, n)
    def entryList(self, *a): return sorted(os.listdir(self._p)) if os.path.isdir(self._p) else []


class QDateTime:
    def __init__(self, t=None):
        self._t = time.time() if t is None else t

    @staticmethod
    def currentDateTime(): return QDateTime()
    @staticmethod
    def currentMSecsSinceEpoch(): return int(time.time() * 1000)
    @staticmethod
    def currentSecsSinceEpoch(): return int(time.time())
    def toString(self, fmt=None): return time.strftime("%Y-%m-%d %H:%M", time.localtime(self._t))
    def toMSecsSinceEpoch(self): return int(self._t * 1000)
    def toSecsSinceEpoch(self): return int(self._t)


class QModelIndex:
    def __init__(self, row=-1, col=0, item=None, model=None):
        self._r, self._c, self._item, self._m = row, col, item, model

    def row(self): return self._r
    def column(self): return self._c
    def isValid(self): return self._r >= 0
    def data(self, role=0):
        it = self._item
        return it.data(self._c, role) if hasattr(it, "data") and it is not None and _takes_col(it) else \
            (it.data(role) if it is not None else None)
    def model(self): return self._m
    def parent(self): return QModelIndex()
    def internalPointer(self): return self._item
    def siblingAtColumn(self, c): return QModelIndex(self._r, c, self._item, self._m)
    def __eq__(self, o): return isinstance(o, QModelIndex) and (self._r, self._c, self._item) == (o._r, o._c, o._item)
    def __hash__(self): return hash((self._r, self._c, id(self._item)))


QPersistentModelIndex = QModelIndex


def _takes_col(it):
    """Items that hold a value per column (a tree row): a table cell holds one, so its data() takes only the role."""
    from .views import QTreeWidgetItem
    return isinstance(it, QTreeWidgetItem) or hasattr(it, "_cols")


class QAbstractItemModel(QObject):
    dataChanged = Signal(object, object)
    rowsInserted = Signal(object, int, int)
    rowsRemoved = Signal(object, int, int)
    modelReset = Signal()
    layoutChanged = Signal()


QAbstractListModel = QAbstractTableModel = QAbstractItemModel


class QSortFilterProxyModel(QAbstractItemModel):
    pass


class QStringListModel(QAbstractItemModel):
    def __init__(self, items=None, parent=None):
        super().__init__(parent)
        self._items = list(items or [])

    def setStringList(self, items): self._items = list(items)
    def stringList(self): return list(self._items)
    def rowCount(self, *a): return len(self._items)


def qVersion():
    return "6.8.0"


def qInstallMessageHandler(*a):
    return None


class QRegularExpression:
    CaseInsensitiveOption = 1

    def __init__(self, pat="", *a):
        import re
        self._re = re.compile(pat)

    def match(self, s):
        return _ReMatch(self._re.match(s))


class _ReMatch:
    def __init__(self, m): self._m = m
    def hasMatch(self): return self._m is not None
    def captured(self, i=0): return self._m.group(i) if self._m else ""


class QSysInfo:
    @staticmethod
    def productType(): return "browser"
    @staticmethod
    def kernelType(): return "browser"
    @staticmethod
    def prettyProductName(): return "Web browser"
    @staticmethod
    def currentCpuArchitecture(): return "wasm32"


class QOperatingSystemVersion:
    @staticmethod
    def current(): return QOperatingSystemVersion()
    def majorVersion(self): return 0


class QCommandLineParser:
    def __init__(self, *a): pass
    def __getattr__(self, n): return _noop
