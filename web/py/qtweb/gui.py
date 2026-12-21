"""PySide6.QtGui for FreeShape in a browser.

QPainter doesn't paint pixels: it writes down what it was asked to draw ("ops") and the web page replays them on
a canvas (paint.js), whose drawing commands are almost QPainter's. Pixmaps and icons are kept the same way (as
ops, or as an image file's bytes), so FreeShape's own icons and custom-drawn widgets look exactly as on the desktop.
"""
from __future__ import annotations

import base64
import colorsys
import math
import os
import struct

from .core import (Qt, Flag, EnumNS, _ns, QObject, Signal, BoundSignal, QPointF, QPoint, QRectF, QRect, QSizeF,
                   QSize, QLineF, missing, QEvent, _EventBase, QByteArray)

# ============================================================================================ colours
_NAMED = {
    "white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0), "green": (0, 128, 0), "blue": (0, 0, 255),
    "yellow": (255, 255, 0), "cyan": (0, 255, 255), "magenta": (255, 0, 255), "gray": (128, 128, 128),
    "grey": (128, 128, 128), "darkgray": (169, 169, 169), "lightgray": (211, 211, 211), "orange": (255, 165, 0),
    "purple": (128, 0, 128), "navy": (0, 0, 128), "darkblue": (0, 0, 139), "darkred": (139, 0, 0),
    "darkgreen": (0, 100, 0), "silver": (192, 192, 192), "maroon": (128, 0, 0), "teal": (0, 128, 128),
    "olive": (128, 128, 0), "lime": (0, 255, 0), "pink": (255, 192, 203), "brown": (165, 42, 42),
    "gold": (255, 215, 0), "steelblue": (70, 130, 180), "dodgerblue": (30, 144, 255), "crimson": (220, 20, 60),
    "orangered": (255, 69, 0), "tomato": (255, 99, 71), "forestgreen": (34, 139, 34), "royalblue": (65, 105, 225),
}
_GLOBAL = {2: (0, 0, 0, 255), 3: (255, 255, 255, 255), 4: (128, 128, 128, 255), 5: (160, 160, 164, 255),
           6: (192, 192, 192, 255), 7: (255, 0, 0, 255), 8: (0, 255, 0, 255), 9: (0, 0, 255, 255),
           10: (0, 255, 255, 255), 11: (255, 0, 255, 255), 12: (255, 255, 0, 255), 13: (128, 0, 0, 255),
           14: (0, 128, 0, 255), 15: (0, 0, 128, 255), 19: (0, 0, 0, 0)}


class QColor:
    __slots__ = ("r", "g", "b", "a", "_valid")
    Rgb, Hsv, Hsl, Invalid = 1, 2, 4, 0
    HexRgb, HexArgb = 0, 1
    NameFormat = None

    def __init__(self, *args):
        self.r, self.g, self.b, self.a = 0, 0, 0, 255
        self._valid = bool(args)
        if not args:
            return
        if len(args) >= 3:
            self.r, self.g, self.b = (max(0, min(255, int(v))) for v in args[:3])
            self.a = max(0, min(255, int(args[3]))) if len(args) > 3 else 255
            return
        v = args[0]
        if isinstance(v, QColor):
            self.r, self.g, self.b, self.a, self._valid = v.r, v.g, v.b, v.a, v._valid
        elif isinstance(v, str):
            self._parse(v)
        elif isinstance(v, int):
            if int(v) in _GLOBAL and isinstance(v, Flag):
                self.r, self.g, self.b, self.a = _GLOBAL[int(v)]
            else:
                self.r, self.g, self.b = (int(v) >> 16) & 255, (int(v) >> 8) & 255, int(v) & 255
        elif v is None:
            self._valid = False

    def _parse(self, s):
        s = s.strip()
        low = s.lower()
        if low == "transparent":
            self.a = 0
        elif s.startswith("#"):
            h = s[1:]
            try:
                if len(h) == 3:
                    h = "".join(ch * 2 for ch in h)
                if len(h) == 8:                     # Qt's #AARRGGBB
                    self.a = int(h[0:2], 16)
                    h = h[2:]
                if len(h) != 6:
                    raise ValueError
                self.r, self.g, self.b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            except ValueError:
                self._valid = False
        elif low.startswith("rgb"):
            try:
                nums = [float(x) for x in low[low.index("(") + 1:low.index(")")].split(",")]
                self.r, self.g, self.b = (int(x) for x in nums[:3])
                if len(nums) > 3:
                    self.a = int(nums[3] * 255) if nums[3] <= 1 and "." in low.split(",")[-1] else int(nums[3])
            except Exception:
                self._valid = False
        elif low in _NAMED:
            self.r, self.g, self.b = _NAMED[low]
        else:
            self._valid = False

    def isValid(self): return self._valid
    def red(self): return self.r
    def green(self): return self.g
    def blue(self): return self.b
    def alpha(self): return self.a
    def redF(self): return self.r / 255.0
    def greenF(self): return self.g / 255.0
    def blueF(self): return self.b / 255.0
    def alphaF(self): return self.a / 255.0
    def setRed(self, v): self.r = int(v)
    def setGreen(self, v): self.g = int(v)
    def setBlue(self, v): self.b = int(v)
    def setAlpha(self, a): self.a = max(0, min(255, int(a)))
    def setAlphaF(self, a): self.a = max(0, min(255, int(round(float(a) * 255))))
    def setRedF(self, v): self.r = int(round(v * 255))
    def setGreenF(self, v): self.g = int(round(v * 255))
    def setBlueF(self, v): self.b = int(round(v * 255))
    def rgb(self): return (0xFF << 24) | (self.r << 16) | (self.g << 8) | self.b
    def rgba(self): return (self.a << 24) | (self.r << 16) | (self.g << 8) | self.b
    def getRgb(self): return (self.r, self.g, self.b, self.a)
    def getRgbF(self): return (self.redF(), self.greenF(), self.blueF(), self.alphaF())
    def toRgb(self): return QColor(self)

    def setRgb(self, r, g=None, b=None, a=255):
        if g is None:                                   # a packed QRgb (0xAARRGGBB)
            v = int(r)
            self.r, self.g, self.b = (v >> 16) & 255, (v >> 8) & 255, v & 255
            self.a, self._valid = (v >> 24) & 255 or 255, True
            return
        self.r, self.g, self.b, self.a, self._valid = int(r), int(g), int(b), int(a), True

    def setRgba(self, v):
        v = int(v)
        self.r, self.g, self.b, self.a, self._valid = (v >> 16) & 255, (v >> 8) & 255, v & 255, (v >> 24) & 255, True

    def setRgbF(self, r, g, b, a=1.0):
        self.setRgb(round(r * 255), round(g * 255), round(b * 255), round(a * 255))

    def setNamedColor(self, s):
        self._valid = True
        self._parse(s)

    @staticmethod
    def fromRgbF(r, g, b, a=1.0):
        return QColor(round(r * 255), round(g * 255), round(b * 255), round(a * 255))

    @staticmethod
    def fromRgb(*a):
        return QColor(*a)

    @staticmethod
    def fromHsvF(h, s, v, a=1.0):
        r, g, b = colorsys.hsv_to_rgb(max(0.0, h), s, v)
        return QColor.fromRgbF(r, g, b, a)

    @staticmethod
    def fromHsv(h, s, v, a=255):
        return QColor.fromHsvF((h % 360) / 360.0 if h >= 0 else 0, s / 255.0, v / 255.0, a / 255.0)

    @staticmethod
    def fromHslF(h, s, l, a=1.0):
        r, g, b = colorsys.hls_to_rgb(max(0.0, h), l, s)
        return QColor.fromRgbF(r, g, b, a)

    @staticmethod
    def fromHsl(h, s, l, a=255):
        return QColor.fromHslF((h % 360) / 360.0 if h >= 0 else 0, s / 255.0, l / 255.0, a / 255.0)

    @staticmethod
    def isValidColor(s):
        return QColor(s).isValid()

    @staticmethod
    def isValidColorName(s):
        return QColor(s).isValid()

    def _hsv(self): return colorsys.rgb_to_hsv(self.redF(), self.greenF(), self.blueF())
    def _hls(self): return colorsys.rgb_to_hls(self.redF(), self.greenF(), self.blueF())
    def hueF(self): return self._hsv()[0] if self._hsv()[1] > 0 else -1.0
    def saturationF(self): return self._hsv()[1]
    def valueF(self): return self._hsv()[2]
    def lightnessF(self): return self._hls()[1]
    def hslSaturationF(self): return self._hls()[2]
    def hue(self): return int(self.hueF() * 359) if self.hueF() >= 0 else -1
    def saturation(self): return int(self.saturationF() * 255)
    def value(self): return int(self.valueF() * 255)
    def lightness(self): return int(self.lightnessF() * 255)
    def getHsvF(self): return (self.hueF(), self.saturationF(), self.valueF(), self.alphaF())
    def getHslF(self): return (self.hueF(), self.hslSaturationF(), self.lightnessF(), self.alphaF())
    def getHsv(self): return (self.hue(), self.saturation(), self.value(), self.a)
    def toHsv(self): return QColor(self)
    def toHsl(self): return QColor(self)
    def spec(self): return QColor.Rgb
    def setHsvF(self, h, s, v, a=1.0):
        c = QColor.fromHsvF(h, s, v, a)
        self.r, self.g, self.b, self.a = c.r, c.g, c.b, c.a

    def name(self, fmt=0):
        if fmt == QColor.HexArgb:
            return f"#{self.a:02x}{self.r:02x}{self.g:02x}{self.b:02x}"
        return f"#{self.r:02x}{self.g:02x}{self.b:02x}"

    def lighter(self, f=150):
        h, s, v = self._hsv()
        v2 = v * f / 100.0
        if v2 > 1.0:
            s = max(0.0, s - (v2 - 1.0))
            v2 = 1.0
        c = QColor.fromHsvF(h, s, v2, self.alphaF())
        return c

    def darker(self, f=200):
        h, s, v = self._hsv()
        return QColor.fromHsvF(h, s, v * 100.0 / f, self.alphaF())

    def css(self):
        if self.a >= 255:
            return f"#{self.r:02x}{self.g:02x}{self.b:02x}"
        return f"rgba({self.r},{self.g},{self.b},{self.a / 255:.3g})"

    def __eq__(self, o):
        if isinstance(o, (str,)) or (isinstance(o, int) and isinstance(o, Flag)):
            o = QColor(o)
        return isinstance(o, QColor) and (self.r, self.g, self.b, self.a) == (o.r, o.g, o.b, o.a)

    def __hash__(self):
        return hash((self.r, self.g, self.b, self.a))

    def __repr__(self):
        return f"QColor({self.css()})"

    def _settings_value(self):
        return self.name(QColor.HexArgb)


QColor.NameFormat = QColor
QColorConstants = EnumNS("QColorConstants", (), {})


def css(c):
    if c is None:
        return None
    if isinstance(c, QColor):
        return c.css()
    if isinstance(c, QBrush):
        return css(c.color())
    return QColor(c).css()


class _Gradient:
    Pad, Reflect, Repeat = 0, 1, 2
    LinearGradient, RadialGradient, ConicalGradient = 0, 1, 2
    ObjectBoundingMode, LogicalMode = 2, 0

    def __init__(self):
        self.stops = []

    def setColorAt(self, t, col):
        self.stops = [s for s in self.stops if s[0] != float(t)] + [(float(t), css(col))]
        self.stops.sort()

    def setStops(self, stops):
        self.stops = sorted((float(t), css(c)) for t, c in stops)

    def stops_(self):
        return self.stops

    def setSpread(self, *a): pass
    def setCoordinateMode(self, *a): pass


class QRadialGradient(_Gradient):
    def __init__(self, *a):
        super().__init__()
        if a and isinstance(a[0], (QPointF, QPoint)):
            self.cx, self.cy = a[0].x(), a[0].y()
            self.r = float(a[1]) if len(a) > 1 else 1.0
        elif len(a) >= 3:
            self.cx, self.cy, self.r = float(a[0]), float(a[1]), float(a[2])
        else:
            self.cx = self.cy = 0.0
            self.r = 1.0

    def op(self):
        return ["rg", self.cx, self.cy, self.r, self.stops]


class QLinearGradient(_Gradient):
    def __init__(self, *a):
        super().__init__()
        if len(a) >= 2 and isinstance(a[0], (QPointF, QPoint)):
            self.p = (a[0].x(), a[0].y(), a[1].x(), a[1].y())
        elif len(a) >= 4:
            self.p = tuple(float(v) for v in a[:4])
        else:
            self.p = (0.0, 0.0, 0.0, 1.0)

    def setStart(self, *a):
        x, y = (a[0].x(), a[0].y()) if len(a) == 1 else a
        self.p = (float(x), float(y), self.p[2], self.p[3])

    def setFinalStop(self, *a):
        x, y = (a[0].x(), a[0].y()) if len(a) == 1 else a
        self.p = (self.p[0], self.p[1], float(x), float(y))

    def op(self):
        return ["lg", *self.p, self.stops]


class QConicalGradient(_Gradient):
    def __init__(self, *a):
        super().__init__()
        self.cx, self.cy, self.angle = (a[0].x(), a[0].y(), float(a[1])) if a and isinstance(a[0], (QPointF, QPoint)) \
            else (tuple(float(v) for v in a[:3]) if len(a) >= 3 else (0.0, 0.0, 0.0))

    def op(self):
        return ["cg", self.cx, self.cy, self.angle, self.stops]


QGradient = _Gradient


class QBrush:
    def __init__(self, c=None, style=None):
        self._style = Qt.SolidPattern
        if isinstance(c, QBrush):
            self.fill, self._style = c.fill, c._style
        elif isinstance(c, _Gradient):
            self.fill = c
        elif c is None or (isinstance(c, Flag) and int(c) == 0 and not isinstance(c, QColor) and c is Qt.NoBrush):
            self.fill = None
            self._style = Qt.NoBrush
        else:
            self.fill = QColor(c)
        if style is not None:
            self._style = style
            if int(style) == 0:
                self.fill = None

    def color(self): return QColor(self.fill) if isinstance(self.fill, QColor) else QColor(0, 0, 0)
    def setColor(self, c): self.fill = QColor(c)
    def style(self): return self._style
    def setStyle(self, s): self._style = s
    def gradient(self): return self.fill if isinstance(self.fill, _Gradient) else None
    def isOpaque(self): return isinstance(self.fill, QColor) and self.fill.a == 255
    def setTransform(self, *a): pass

    def op(self):
        if self.fill is None:
            return None
        if isinstance(self.fill, _Gradient):
            return self.fill.op()
        return self.fill.css()


class QPen:
    def __init__(self, *args):
        self._color = QColor("black")
        self._width = 1.0
        self._style = Qt.SolidLine
        self._cap = Qt.SquareCap
        self._join = Qt.BevelJoin
        self._dash = None
        self._brush = None
        self._cosmetic = False
        if not args:
            return
        a = args[0]
        if isinstance(a, QPen):
            self.__dict__.update({k: v for k, v in a.__dict__.items()})
            self._color = QColor(a._color)
            return
        if isinstance(a, Flag) and not isinstance(a, QColor) and len(args) == 1 and int(a) <= 6 \
                and a._name.endswith(("Line", "Pen")):
            self._style = a
            return
        if isinstance(a, QBrush):
            self._brush = a
            self._color = a.color()
        elif isinstance(a, _Gradient):
            self._brush = QBrush(a)
        else:
            self._color = QColor(a)
        if len(args) > 1:
            self._width = float(args[1])
        if len(args) > 2:
            self._style = args[2]
        if len(args) > 3:
            self._cap = args[3]
        if len(args) > 4:
            self._join = args[4]

    def color(self): return QColor(self._color)
    def setColor(self, c): self._color = QColor(c); self._brush = None
    def brush(self): return self._brush or QBrush(self._color)
    def setBrush(self, b): self._brush = QBrush(b); self._color = self._brush.color()
    def width(self): return int(self._width)
    def widthF(self): return self._width
    def setWidthF(self, w): self._width = float(w)
    setWidth = setWidthF
    def style(self): return self._style
    def setStyle(self, s): self._style = s
    def capStyle(self): return self._cap
    def setCapStyle(self, c): self._cap = c
    def joinStyle(self): return self._join
    def setJoinStyle(self, j): self._join = j
    def setDashPattern(self, p): self._dash = [float(x) for x in p]; self._style = Qt.CustomDashLine
    def dashPattern(self): return self._dash or []
    def setDashOffset(self, *a): pass
    def setCosmetic(self, b): self._cosmetic = bool(b)
    def isCosmetic(self): return self._cosmetic
    def setMiterLimit(self, *a): pass

    def op(self):
        if int(self._style) == 0:
            return ["pen"]
        cap = {0x00: "butt", 0x10: "square", 0x20: "round"}.get(int(self._cap), "square")
        join = {0x00: "miter", 0x40: "bevel", 0x80: "round"}.get(int(self._join), "bevel")
        col = self._brush.op() if self._brush is not None and isinstance(self._brush.fill, _Gradient) \
            else self._color.css()
        dash = self._dash if int(self._style) == 6 else None
        return ["pen", col, self._width, int(self._style), cap, join, dash]


# ============================================================================================ fonts
class QFont:
    Thin, ExtraLight, Light, Normal, Medium, DemiBold, Bold, ExtraBold, Black = 100, 200, 300, 400, 500, 600, 700, 800, 900
    StyleNormal, StyleItalic, StyleOblique = 0, 1, 2
    Monospace, SansSerif, Serif, TypeWriter, AnyStyle = 7, 0, 1, 7, 5
    PreferAntialias, NoAntialias, PreferDefault = 0x80, 0x100, 1
    MixedCase, AllUppercase, AllLowercase, SmallCaps = 0, 1, 2, 3
    PercentageSpacing, AbsoluteSpacing = 0, 1
    Weight = None
    _default_family = '"Inter", "Segoe UI", Tahoma, "Meiryo UI", "MS UI Gothic", "Helvetica Neue", "Noto Sans", Arial, sans-serif'

    def __init__(self, family=None, size=-1, weight=-1, italic=False):
        self._family = None
        self._px = None
        self._pt = None
        self._weight = 400
        self._italic = False
        self._underline = False
        self._strike = False
        self._letter = 0.0
        self._caps = 0
        self._mono = False
        if isinstance(family, QFont):
            self.__dict__.update(family.__dict__)
            return
        if isinstance(family, str) and family:
            self.setFamily(family)
        elif isinstance(family, (list, tuple)):
            self.setFamilies(family)
        if size is not None and size > 0:
            self._pt = float(size)
        if weight is not None and weight >= 0:
            self._weight = int(weight) if weight > 99 else {50: 400, 75: 700, 63: 600, 57: 500, 25: 300}.get(int(weight), 400)
        self._italic = bool(italic)

    # size
    def setPixelSize(self, px): self._px = float(px); self._pt = None
    def pixelSize(self): return int(round(self.px())) if self._px is not None else -1
    def setPointSizeF(self, pt): self._pt = float(pt); self._px = None
    setPointSize = setPointSizeF
    def pointSizeF(self): return self._pt if self._pt is not None else (self._px * 0.75 if self._px else 9.75)
    def pointSize(self): return int(round(self.pointSizeF()))

    def px(self):
        if self._px is not None:
            return self._px
        if self._pt is not None:
            return self._pt * 4 / 3
        return 13.0

    # weight and style
    def setBold(self, b): self._weight = 700 if b else 400
    def bold(self): return self._weight >= 600
    def setWeight(self, w):
        w = int(w)
        self._weight = w if w > 99 else {50: 400, 75: 700, 63: 600, 57: 500, 25: 300, 0: 100}.get(w, 400)
    def weight(self): return Flag(self._weight)
    def setItalic(self, b): self._italic = bool(b)
    def italic(self): return self._italic
    def setUnderline(self, b): self._underline = bool(b)
    def underline(self): return self._underline
    def setStrikeOut(self, b): self._strike = bool(b)
    def strikeOut(self): return self._strike
    def setLetterSpacing(self, mode, v): self._letter = float(v)
    def letterSpacing(self): return self._letter
    def setCapitalization(self, c): self._caps = int(c)
    def capitalization(self): return self._caps
    def setStyleHint(self, h, *a):
        if int(h) == 7:
            self._mono = True
    def styleHint(self): return 7 if self._mono else 0
    def setStyleStrategy(self, *a): pass
    def setHintingPreference(self, *a): pass
    def setKerning(self, *a): pass
    def setFixedPitch(self, b): self._mono = bool(b)
    def fixedPitch(self): return self._mono

    def setFamily(self, f):
        self._family = str(f)
        low = self._family.lower()
        self._mono = any(m in low for m in ("mono", "courier", "consolas", "menlo"))

    def setFamilies(self, fs):
        if fs:
            self.setFamily(", ".join(f'"{x}"' for x in fs))

    def family(self): return (self._family or "Segoe UI").strip('"')
    def families(self): return [self.family()]
    def defaultFamily(self): return "Segoe UI"
    def key(self): return self.css()
    def toString(self): return self.css()
    def fromString(self, s): return True
    def resolve(self, *a): return QFont(self)
    def exactMatch(self): return True

    def css(self):
        fam = self._family
        if fam is None:
            fam = '"Cascadia Mono", Consolas, "DejaVu Sans Mono", Menlo, monospace' if self._mono else QFont._default_family
        elif not fam.startswith('"') and "," not in fam:
            fam = f'"{fam}", ' + ("monospace" if self._mono else QFont._default_family)
        return f"{'italic ' if self._italic else ''}{self._weight} {self.px():g}px {fam}"

    def cssDecl(self):
        """The font as CSS declarations, for a widget's setFont."""
        d = {"font-weight": str(self._weight), "font-size": f"{self.px():g}px"}
        if self._family is not None:
            d["font-family"] = self.css().split("px ", 1)[1]
        elif self._mono:
            d["font-family"] = '"Cascadia Mono", Consolas, monospace'
        if self._italic:
            d["font-style"] = "italic"
        if self._underline:
            d["text-decoration"] = "underline"
        if self._letter:
            d["letter-spacing"] = f"{self._letter}px"
        if self._caps == 1:
            d["text-transform"] = "uppercase"
        return d

    def __eq__(self, o):
        return isinstance(o, QFont) and self.css() == o.css()

    def __hash__(self):
        return hash(self.css())


QFont.Weight = QFont


def measure_text(text, font):
    from . import bridge
    return bridge.measure(str(text), font.css())


class QFontMetricsF:
    def __init__(self, font, *a):
        self.f = QFont(font) if isinstance(font, QFont) else QFont()

    def horizontalAdvance(self, text, *a):
        if isinstance(text, str) and "\n" in text:
            return max(measure_text(t, self.f) for t in text.split("\n"))
        return float(measure_text(text, self.f))

    width = horizontalAdvance

    # Segoe UI's (FreeShape's font on Windows), hinted to whole pixels as Qt does there
    def height(self): return float(self.ascent() + self.descent())
    def lineSpacing(self): return float(math.floor(self.f.px() * 1.3301 + 0.5))
    def ascent(self): return float(math.floor(self.f.px() * 1.0791 + 0.5))
    def descent(self): return float(math.floor(self.f.px() * 0.2510 + 0.5))
    def capHeight(self): return self.f.px() * 0.7
    def xHeight(self): return self.f.px() * 0.5
    def leading(self): return 0.0
    def averageCharWidth(self): return self.f.px() * 0.55
    def maxWidth(self): return self.f.px()
    def averageCharWidth(self): return self.f.px() * 0.55

    def boundingRect(self, *a):
        if len(a) == 1:
            text = str(a[0])
            lines = text.split("\n")
            w = max(measure_text(t, self.f) for t in lines) if lines else 0
            return self._rect(0, -self.ascent(), w, self.lineSpacing() * len(lines))
        if isinstance(a[0], (QRectF, QRect)):
            r, flags, text = a[0], a[1], str(a[2])
            lines = self._wrap(text, r.width()) if int(flags) & int(Qt.TextWordWrap) else text.split("\n")
            w = max((measure_text(t, self.f) for t in lines), default=0)
            return self._rect(r.x(), r.y(), w, self.lineSpacing() * len(lines))
        x, y, w, h, flags, text = a[:6]
        return self.boundingRect(QRectF(x, y, w, h), flags, text)

    def tightBoundingRect(self, text):
        return self._rect(0, -self.capHeight(), measure_text(text, self.f), self.capHeight())

    def _rect(self, x, y, w, h):
        return QRectF(x, y, w, h)

    def _wrap(self, text, width):
        out = []
        for para in str(text).split("\n"):
            line = ""
            for word in para.split(" "):
                t = (line + " " + word) if line else word
                if line and measure_text(t, self.f) > width:
                    out.append(line)
                    line = word
                else:
                    line = t
            out.append(line)
        return out

    def elidedText(self, text, mode, width, *a):
        text = str(text)
        if measure_text(text, self.f) <= width:
            return text
        ell = "…"
        lo, hi = 0, len(text)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            cand = (text[:mid] + ell) if int(mode) == 1 else (ell + text[len(text) - mid:]) if int(mode) == 0 \
                else (text[:mid // 2] + ell + text[len(text) - (mid - mid // 2):])
            if measure_text(cand, self.f) <= width:
                lo = mid
            else:
                hi = mid - 1
        mid = lo
        return (text[:mid] + ell) if int(mode) == 1 else (ell + text[len(text) - mid:]) if int(mode) == 0 \
            else (text[:mid // 2] + ell + text[len(text) - (mid - mid // 2):])


class QFontMetrics(QFontMetricsF):
    def horizontalAdvance(self, text, *a): return int(math.ceil(super().horizontalAdvance(text)))
    width = horizontalAdvance
    def height(self): return int(math.ceil(super().height()))
    def lineSpacing(self): return int(math.ceil(super().lineSpacing()))
    def ascent(self): return int(math.ceil(super().ascent()))
    def descent(self): return int(math.ceil(super().descent()))
    def _rect(self, x, y, w, h): return QRect(x, y, math.ceil(w), math.ceil(h))


class QFontDatabase:
    GeneralFont, FixedFont, TitleFont, SmallestReadableFont = 0, 1, 2, 3
    SystemFont = None

    @staticmethod
    def systemFont(kind):
        f = QFont()
        if int(kind) == 1:
            f._mono = True
        return f

    @staticmethod
    def families(*a): return ["Segoe UI", "Arial", "Consolas", "Times New Roman", "Inter"]
    @staticmethod
    def addApplicationFont(*a): return 0
    @staticmethod
    def applicationFontFamilies(*a): return ["Segoe UI"]


QFontDatabase.SystemFont = QFontDatabase


# ============================================================================================ transforms and paths
class QTransform:
    TxNone, TxTranslate, TxScale, TxRotate, TxShear, TxProject = 0, 1, 2, 4, 8, 16

    def __init__(self, m11=1.0, m12=0.0, m21=0.0, m22=1.0, dx=0.0, dy=0.0, *more):
        if isinstance(m11, QTransform):
            self.m = list(m11.m)
            return
        if more:                                    # the 3x3 form: m11 m12 m13 m21 m22 m23 m31 m32 m33
            a = [m11, m12, m21, m22, dx, dy, *more]
            self.m = [float(a[0]), float(a[1]), float(a[3]), float(a[4]), float(a[6]), float(a[7])]
            return
        self.m = [float(m11), float(m12), float(m21), float(m22), float(dx), float(dy)]

    def m11(self): return self.m[0]
    def m12(self): return self.m[1]
    def m21(self): return self.m[2]
    def m22(self): return self.m[3]
    def dx(self): return self.m[4]
    def dy(self): return self.m[5]
    def m31(self): return self.m[4]
    def m32(self): return self.m[5]
    def m13(self): return 0.0
    def m23(self): return 0.0
    def m33(self): return 1.0
    def isIdentity(self): return self.m == [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    def isInvertible(self): return abs(self.determinant()) > 1e-12
    def determinant(self): return self.m[0] * self.m[3] - self.m[1] * self.m[2]
    def type(self): return 0 if self.isIdentity() else 4
    def reset(self): self.m = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]

    def _mul(self, o):                          # self then o
        a, b = self.m, o.m
        return QTransform(a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
                          a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
                          a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])

    def __mul__(self, o): return self._mul(o)

    def translate(self, dx, dy):
        self.m = QTransform(1, 0, 0, 1, dx, dy)._mul(self).m
        return self

    def scale(self, sx, sy):
        self.m = QTransform(sx, 0, 0, sy, 0, 0)._mul(self).m
        return self

    def rotate(self, deg, *a):
        r = math.radians(deg)
        c, s = math.cos(r), math.sin(r)
        self.m = QTransform(c, s, -s, c, 0, 0)._mul(self).m
        return self

    def shear(self, sh, sv):
        self.m = QTransform(1, sv, sh, 1, 0, 0)._mul(self).m
        return self

    @staticmethod
    def fromTranslate(dx, dy): return QTransform(1, 0, 0, 1, dx, dy)
    @staticmethod
    def fromScale(sx, sy): return QTransform(sx, 0, 0, sy, 0, 0)

    def inverted(self):
        d = self.determinant()
        if abs(d) < 1e-15:
            return QTransform(), False
        a, b, c, e, x, y = self.m
        inv = QTransform(e / d, -b / d, -c / d, a / d, (c * y - e * x) / d, (b * x - a * y) / d)
        return inv, True

    def _map(self, x, y):
        a, b, c, d, e, f = self.m
        return a * x + c * y + e, b * x + d * y + f

    def map(self, *a):
        if len(a) == 2:
            return self._map(float(a[0]), float(a[1]))
        p = a[0]
        if isinstance(p, (QPointF, QPoint)):
            x, y = self._map(p.x(), p.y())
            return type(p)(x, y)
        if isinstance(p, QLineF):
            return QLineF(self.map(p.p1()), self.map(p.p2()))
        if isinstance(p, QPolygonF):
            return type(p)([self.map(q) for q in p])
        if isinstance(p, QPainterPath):
            return p._transformed(self)
        if isinstance(p, (QRectF, QRect)):
            return self.mapRect(p)
        return p

    def mapRect(self, r):
        pts = [self._map(r.left(), r.top()), self._map(r.left() + r.width(), r.top()),
               self._map(r.left(), r.top() + r.height()), self._map(r.left() + r.width(), r.top() + r.height())]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return type(r)(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    def mapToPolygon(self, r):
        return QPolygonF([self.map(QPointF(x, y)) for x, y in ((r.left(), r.top()), (r.right(), r.top()),
                                                               (r.right(), r.bottom()), (r.left(), r.bottom()))])

    def __eq__(self, o): return isinstance(o, QTransform) and self.m == o.m
    def __repr__(self): return f"QTransform({self.m})"


class QPolygonF(list):
    def __init__(self, pts=()):
        if isinstance(pts, (QRectF, QRect)):
            r = pts
            pts = [QPointF(r.left(), r.top()), QPointF(r.right(), r.top()), QPointF(r.right(), r.bottom()),
                   QPointF(r.left(), r.bottom()), QPointF(r.left(), r.top())]
        super().__init__(p if type(p) is QPointF else QPointF(p) for p in pts)

    def append(self, p): super().append(p if isinstance(p, QPointF) else QPointF(p))
    def size(self): return len(self)
    def count(self, *a): return len(self) if not a else list.count(self, *a)
    def isEmpty(self): return not self
    def at(self, i): return self[i]
    def first(self): return self[0]
    def last(self): return self[-1]
    def isClosed(self): return len(self) > 1 and self[0] == self[-1]
    def translated(self, dx, dy=None):
        if isinstance(dx, (QPointF, QPoint)):
            dx, dy = dx.x(), dx.y()
        return type(self)([QPointF(p.x() + dx, p.y() + dy) for p in self])
    def translate(self, dx, dy=None):
        t = self.translated(dx, dy)
        self[:] = t
    def boundingRect(self):
        if not self:
            return QRectF()
        xs, ys = [p.x() for p in self], [p.y() for p in self]
        return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
    def containsPoint(self, p, rule=None):
        x, y = p.x(), p.y()
        inside = False
        n = len(self)
        for i in range(n):
            a, b = self[i], self[(i + 1) % n]
            if (a.y() > y) != (b.y() > y):
                xi = a.x() + (y - a.y()) * (b.x() - a.x()) / ((b.y() - a.y()) or 1e-12)
                if x < xi:
                    inside = not inside
        return inside
    def toPolygon(self): return QPolygon(self)
    def toPolygonF(self): return QPolygonF(self)
    def flat(self):
        out = []
        for p in self:
            out += [p.x(), p.y()]
        return out
    def __lshift__(self, p):
        self.append(p)
        return self
    def united(self, o): return QPolygonF(list(self) + list(o))
    def intersects(self, o): return self.boundingRect().intersects(o.boundingRect())


QPolygon = QPolygonF


class QPainterPath:
    OddEvenFill, WindingFill = 0, 1
    MoveToElement, LineToElement, CurveToElement = 0, 1, 2

    def __init__(self, start=None):
        self.cmds = []
        self._cur = (0.0, 0.0)
        self._start = (0.0, 0.0)
        self._pts = []
        self._fill = 0
        if isinstance(start, QPainterPath):
            self.cmds = [list(c) for c in start.cmds]
            self._cur, self._start, self._pts, self._fill = start._cur, start._start, list(start._pts), start._fill
        elif start is not None:
            self.moveTo(start)

    @staticmethod
    def _xy(a, b):
        if isinstance(a, (QPointF, QPoint)):
            return a.x(), a.y()
        return float(a), float(b)

    def moveTo(self, x, y=None):
        x, y = self._xy(x, y)
        self.cmds.append(["M", x, y])
        self._cur = self._start = (x, y)
        self._pts.append((x, y))

    def lineTo(self, x, y=None):
        x, y = self._xy(x, y)
        if not self.cmds:
            self.moveTo(0, 0)
        self.cmds.append(["L", x, y])
        self._cur = (x, y)
        self._pts.append((x, y))

    def quadTo(self, *a):
        if isinstance(a[0], (QPointF, QPoint)):
            a = (a[0].x(), a[0].y(), a[1].x(), a[1].y())
        a = tuple(float(v) for v in a)
        self.cmds.append(["Q", *a])
        self._pts += [(a[0], a[1]), (a[2], a[3])]
        self._cur = (a[2], a[3])

    def cubicTo(self, *a):
        if isinstance(a[0], (QPointF, QPoint)):
            a = (a[0].x(), a[0].y(), a[1].x(), a[1].y(), a[2].x(), a[2].y())
        a = tuple(float(v) for v in a)
        self.cmds.append(["C", *a])
        self._pts += [(a[0], a[1]), (a[2], a[3]), (a[4], a[5])]
        self._cur = (a[4], a[5])

    def arcTo(self, *a):
        """Qt: a line from the current point to the start of the arc, then the arc (degrees, anticlockwise)."""
        if isinstance(a[0], (QRectF, QRect)):
            r, start, sweep = a[0], float(a[1]), float(a[2])
            x, y, w, h = r.x(), r.y(), r.width(), r.height()
        else:
            x, y, w, h, start, sweep = (float(v) for v in a[:6])
        cx, cy, rx, ry = x + w / 2, y + h / 2, w / 2, h / 2
        s = math.radians(start)
        sp = (cx + rx * math.cos(s), cy - ry * math.sin(s))
        if not self.cmds:
            self.moveTo(*sp)
        self.cmds.append(["A", cx, cy, rx, ry, start, sweep])
        e = math.radians(start + sweep)
        self._cur = (cx + rx * math.cos(e), cy - ry * math.sin(e))
        self._pts += self._arc_pts(cx, cy, rx, ry, start, sweep)

    @staticmethod
    def _arc_pts(cx, cy, rx, ry, start, sweep):
        n = max(2, int(abs(sweep) / 10) + 1)
        return [(cx + rx * math.cos(math.radians(start + sweep * i / n)),
                 cy - ry * math.sin(math.radians(start + sweep * i / n))) for i in range(n + 1)]

    def arcMoveTo(self, *a):
        if isinstance(a[0], (QRectF, QRect)):
            r, ang = a[0], float(a[1])
            x, y, w, h = r.x(), r.y(), r.width(), r.height()
        else:
            x, y, w, h, ang = (float(v) for v in a[:5])
        t = math.radians(ang)
        self.moveTo(x + w / 2 + w / 2 * math.cos(t), y + h / 2 - h / 2 * math.sin(t))

    def closeSubpath(self):
        self.cmds.append(["Z"])
        self._cur = self._start

    def addRect(self, r, *a):
        if not isinstance(r, (QRectF, QRect)):
            r = QRectF(r, *a)
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        self.cmds += [["M", x, y], ["L", x + w, y], ["L", x + w, y + h], ["L", x, y + h], ["Z"]]
        self._pts += [(x, y), (x + w, y + h)]
        self._cur = self._start = (x, y)

    def addRoundedRect(self, r, rx, ry=None, *a):
        if not isinstance(r, (QRectF, QRect)):
            r, rx, ry = QRectF(r, rx, ry, a[0]), a[1], a[2] if len(a) > 2 else a[1]
        ry = rx if ry is None else ry
        x, y, w, h = r.x(), r.y(), r.width(), r.height()
        self.cmds.append(["RR", x, y, w, h, float(rx), float(ry)])
        self._pts += [(x, y), (x + w, y + h)]

    def addEllipse(self, c, rx=None, ry=None, *a):
        if isinstance(c, (QRectF, QRect)):
            rx, ry = c.width() / 2, c.height() / 2
            c = c.center()
        elif not isinstance(c, (QPointF, QPoint)):          # x, y, w, h
            x, y, w, h = float(c), float(rx), float(ry), float(a[0])
            c, rx, ry = QPointF(x + w / 2, y + h / 2), w / 2, h / 2
        self.cmds.append(["E", c.x(), c.y(), float(rx), float(ry)])
        self._pts += [(c.x() - rx, c.y() - ry), (c.x() + rx, c.y() + ry)]

    def addPolygon(self, poly):
        # (the view cube adds dozens of these each frame while it turns: straight to the commands)
        xy = [(q._x, q._y) if type(q) is QPointF else self._xy(q, None) for q in poly]
        if xy:
            x0, y0 = xy[0]
            self.cmds.append(["M", x0, y0])
            self.cmds.extend(["L", x, y] for x, y in xy[1:])
            self._pts.extend(xy)
            self._start = (x0, y0)
            self._cur = xy[-1]

    def addPath(self, other):
        self.cmds += [list(c) for c in other.cmds]
        self._pts += other._pts

    def connectPath(self, other):
        self.addPath(other)

    def addText(self, *a):
        if isinstance(a[0], (QPointF, QPoint)):
            x, y, font, text = a[0].x(), a[0].y(), a[1], a[2]
        else:
            x, y, font, text = float(a[0]), float(a[1]), a[2], a[3]
        self.cmds.append(["T", x, y, font.css(), str(text)])
        w = measure_text(text, font)
        self._pts += [(x, y - font.px()), (x + w, y)]

    def subtracted(self, other):
        out = QPainterPath(self)
        out.cmds.append(["X", [list(c) for c in other.cmds]])
        return out

    def united(self, other):
        out = QPainterPath(self)
        out.addPath(other)
        return out

    def intersected(self, other):
        return QPainterPath(self)

    def simplified(self): return QPainterPath(self)
    def toReversed(self): return QPainterPath(self)
    def currentPosition(self): return QPointF(*self._cur)
    def isEmpty(self): return not self.cmds
    def elementCount(self): return len(self.cmds)
    def setFillRule(self, r): self._fill = int(r)
    def fillRule(self): return self._fill
    def clear(self): self.__init__()

    def _transformed(self, t):
        out = QPainterPath()
        for c in self.cmds:
            k = c[0]
            if k in ("M", "L"):
                x, y = t._map(c[1], c[2])
                out.cmds.append([k, x, y])
            elif k == "Q":
                a = t._map(c[1], c[2]) + t._map(c[3], c[4])
                out.cmds.append(["Q", *a])
            elif k == "C":
                a = t._map(c[1], c[2]) + t._map(c[3], c[4]) + t._map(c[5], c[6])
                out.cmds.append(["C", *a])
            else:
                out.cmds.append(["TF", *t.m, [list(c)]])
        out._pts = [t._map(x, y) for x, y in self._pts]
        return out

    def translated(self, dx, dy=None):
        if isinstance(dx, (QPointF, QPoint)):
            dx, dy = dx.x(), dx.y()
        return self._transformed(QTransform.fromTranslate(dx, dy))

    def translate(self, dx, dy=None):
        t = self.translated(dx, dy)
        self.cmds, self._pts = t.cmds, t._pts

    def boundingRect(self):
        if not self._pts:
            return QRectF()
        xs = [p[0] for p in self._pts]
        ys = [p[1] for p in self._pts]
        return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))

    controlPointRect = boundingRect

    def _polys(self):
        """The path flattened to polygons (one per subpath)."""
        polys, cur = [], []
        x0 = y0 = 0.0
        for c in self.cmds:
            k = c[0]
            if k == "M":
                if len(cur) > 1:
                    polys.append(cur)
                cur = [(c[1], c[2])]
                x0, y0 = c[1], c[2]
            elif k == "L":
                cur.append((c[1], c[2]))
            elif k == "Q":
                p0 = cur[-1] if cur else (x0, y0)
                for i in range(1, 9):
                    t = i / 8
                    cur.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[1] + t * t * c[3],
                                (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[2] + t * t * c[4]))
            elif k == "C":
                p0 = cur[-1] if cur else (x0, y0)
                for i in range(1, 13):
                    t = i / 12
                    mt = 1 - t
                    cur.append((mt ** 3 * p0[0] + 3 * mt * mt * t * c[1] + 3 * mt * t * t * c[3] + t ** 3 * c[5],
                                mt ** 3 * p0[1] + 3 * mt * mt * t * c[2] + 3 * mt * t * t * c[4] + t ** 3 * c[6]))
            elif k == "A":
                cur += self._arc_pts(*c[1:7])
            elif k == "E":
                if len(cur) > 1:
                    polys.append(cur)
                polys.append(self._arc_pts(c[1], c[2], c[3], c[4], 0, 360))
                cur = []
            elif k == "RR":
                if len(cur) > 1:
                    polys.append(cur)
                x, y, w, h = c[1:5]
                polys.append([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
                cur = []
            elif k == "Z":
                if cur:
                    cur.append(cur[0])
                    polys.append(cur)
                cur = []
        if len(cur) > 1:
            polys.append(cur)
        return polys

    def toFillPolygons(self, *a):
        return [QPolygonF([QPointF(x, y) for x, y in p]) for p in self._polys()]

    def toSubpathPolygons(self, *a):
        return self.toFillPolygons()

    def toFillPolygon(self, *a):
        polys = self._polys()
        return QPolygonF([QPointF(x, y) for p in polys for x, y in p])

    def contains(self, pt):
        if isinstance(pt, (QRectF, QRect)):
            return all(self.contains(q) for q in (pt.topLeft(), pt.bottomRight()))
        cuts = [c for c in self.cmds if c[0] == "X"]
        inside = False
        for poly in self._polys():
            if QPolygonF([QPointF(x, y) for x, y in poly]).containsPoint(pt):
                inside = not inside
        for cut in cuts:
            sub = QPainterPath()
            sub.cmds = cut[1]
            if sub.contains(pt):
                inside = False
        return inside

    def intersects(self, r):
        if isinstance(r, QPainterPath):
            return self.boundingRect().intersects(r.boundingRect())
        if not self.boundingRect().intersects(r):
            return False
        for poly in self._polys():
            for x, y in poly:
                if r.contains(QPointF(x, y)):
                    return True
        return self.contains(r.center())

    def _lengths(self):
        pts = [p for poly in self._polys() for p in poly]
        seg = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
        return pts, seg

    def length(self):
        return sum(self._lengths()[1])

    def percentAtLength(self, l):
        total = self.length()
        return 0.0 if total == 0 else max(0.0, min(1.0, l / total))

    def pointAtPercent(self, t):
        pts, seg = self._lengths()
        if not pts:
            return QPointF()
        if len(pts) == 1:
            return QPointF(*pts[0])
        target = max(0.0, min(1.0, t)) * sum(seg)
        acc = 0.0
        for (a, b), s in zip(zip(pts, pts[1:]), seg):
            if acc + s >= target and s > 0:
                f = (target - acc) / s
                return QPointF(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            acc += s
        return QPointF(*pts[-1])

    def angleAtPercent(self, t):
        pts, seg = self._lengths()
        if len(pts) < 2:
            return 0.0
        target = max(0.0, min(1.0, t)) * sum(seg)
        acc = 0.0
        for (a, b), s in zip(zip(pts, pts[1:]), seg):
            if acc + s >= target - 1e-9 and s > 0:
                return math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0])) % 360
            acc += s
        a, b = pts[-2], pts[-1]
        return math.degrees(math.atan2(-(b[1] - a[1]), b[0] - a[0])) % 360

    def slopeAtPercent(self, t):
        a = math.radians(self.angleAtPercent(t))
        return -math.tan(a)

    def op(self):
        return self.cmds


class QPainterPathStroker:
    def __init__(self, pen=None):
        self._w = pen.widthF() if pen is not None else 1.0

    def setWidth(self, w): self._w = float(w)
    def setCapStyle(self, *a): pass
    def setJoinStyle(self, *a): pass
    def setDashPattern(self, *a): pass
    def setCurveThreshold(self, *a): pass

    def createStroke(self, path):
        """A band around the path: as its outline polygons, widened (good enough for hit tests)."""
        out = QPainterPath()
        h = self._w / 2
        for poly in path._polys():
            for (x0, y0), (x1, y1) in zip(poly, poly[1:]):
                dx, dy = x1 - x0, y1 - y0
                L = math.hypot(dx, dy) or 1.0
                nx, ny = -dy / L * h, dx / L * h
                out.addPolygon(QPolygonF([QPointF(x0 + nx, y0 + ny), QPointF(x1 + nx, y1 + ny),
                                          QPointF(x1 - nx, y1 - ny), QPointF(x0 - nx, y0 - ny),
                                          QPointF(x0 + nx, y0 + ny)]))
                out.closeSubpath()
        return out


class QRegion:
    def __init__(self, *a):
        self._r = QRect(*a) if a and not isinstance(a[0], QPolygonF) else QRect()

    def boundingRect(self): return self._r
    def isEmpty(self): return self._r.isEmpty()
    def contains(self, p): return self._r.contains(p)


# ============================================================================================ pictures: pixmaps, images, icons
_PIC_ID = [0]


class QPixmap:
    """A picture: drawing ops (drawn with QPainter), or an image file's bytes. Sent to the page once, by id."""

    def __init__(self, *a):
        _PIC_ID[0] += 1
        self._pid = _PIC_ID[0]
        self._w = self._h = 0
        self._dpr = 1.0
        self._ops = []
        self._data = None             # data: URL of an image file
        self._fill = None
        self._version = 0
        self._ops_dpr = 1.0           # the pixel ratio when it was painted: the ops are in its logical units
        self._pil = None              # real pixels (a Pillow image), for pictures of the 3D view and PNG files
        self._fit = False             # the image file is to be resized to _w x _h when its pixels are needed
        if not a:
            return
        x = a[0]
        if isinstance(x, (QPixmap,)):
            self._copy_from(x)
        elif isinstance(x, str):
            self.load(x)
        elif isinstance(x, (QSize, QSizeF)):
            self._w, self._h = int(x.width()), int(x.height())
        elif isinstance(x, (int, float)):
            self._w, self._h = int(x), int(a[1] if len(a) > 1 else x)

    def _copy_from(self, o):
        self._w, self._h, self._dpr = o._w, o._h, o._dpr
        self._pil = getattr(o, "_pil", None)
        self._fit = getattr(o, "_fit", False)
        self._ops_dpr = getattr(o, "_ops_dpr", 1.0)
        if getattr(o, "_src", None):
            self._src = o._src
        self._ops, self._data, self._fill = list(o._ops), o._data, o._fill

    def load(self, path, *a):
        try:
            with open(path, "rb") as fh:
                b = fh.read()
        except OSError:
            return False
        ext = os.path.splitext(path)[1].lower()
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml",
                ".gif": "image/gif", ".bmp": "image/bmp", ".ico": "image/x-icon"}.get(ext, "image/png")
        self._data = f"data:{mime};base64," + base64.b64encode(b).decode()
        self._w, self._h = _image_size(b, ext)
        self._version += 1
        return True

    def loadFromData(self, b, fmt=None, *a):
        b = bytes(b)
        mime = "image/svg+xml" if b.lstrip()[:5] in (b"<?xml", b"<svg ") else "image/png"
        self._data = f"data:{mime};base64," + base64.b64encode(b).decode()
        self._w, self._h = _image_size(b, ".svg" if "svg" in mime else ".png")
        self._version += 1
        return True

    @staticmethod
    def fromImage(img, *a):
        p = QPixmap()
        p._copy_from(img)
        return p

    def toImage(self):
        i = QImage()
        i._copy_from(self)
        return i

    def isNull(self): return self._w <= 0 or self._h <= 0
    def width(self): return int(self._w / self._dpr)
    def height(self): return int(self._h / self._dpr)
    def size(self): return QSize(self.width(), self.height())
    def rect(self): return QRect(0, 0, self.width(), self.height())
    def deviceIndependentSize(self): return QSizeF(self._w / self._dpr, self._h / self._dpr)
    def setDevicePixelRatio(self, d): self._dpr = float(d) or 1.0
    def devicePixelRatio(self): return self._dpr
    def devicePixelRatioF(self): return self._dpr
    def depth(self): return 32
    def hasAlpha(self): return True
    def hasAlphaChannel(self): return True
    def cacheKey(self): return self._pid * 1000 + self._version
    # ---- real pixels
    @classmethod
    def _from_pil(cls, im, dpr=1.0):
        p = cls()
        p._pil = im
        p._w, p._h = im.size
        p._dpr = float(dpr or 1.0)
        p._version += 1
        return p

    def _ensure_pil(self):
        """The picture as pixels: decoded from its file, or drawn by the page from its ops."""
        if self._pil is not None:
            return self._pil
        import io
        from PIL import Image
        url = self._data
        if not url and (self._ops or self._fill):
            from . import bridge
            url = bridge.query("rasterize", {"pic": bridge.picture_ref(self), "w": max(1, self._w), "h": max(1, self._h)})
        if not url or ";base64," not in url:
            return None
        try:
            im = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
            im.load()
        except Exception:
            return None
        im = im.convert("RGBA")
        if self._fit and self._w and self._h and im.size != (self._w, self._h):
            im = im.resize((self._w, self._h), Image.LANCZOS)
        self._pil = im
        self._fit = False
        return self._pil

    def _png_data_url(self):
        import io
        buf = io.BytesIO()
        self._pil.save(buf, "PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    def save(self, path, fmt=None, quality=-1, *a, **k):
        im = self._ensure_pil()
        if im is None:
            return False
        kind = (str(fmt) if fmt else os.path.splitext(str(path))[1][1:] or "png").upper().replace("JPG", "JPEG")
        try:
            if kind == "JPEG":
                im = im.convert("RGB")
            opts = {"quality": int(quality)} if kind == "JPEG" and int(quality) >= 0 else {}
            os.makedirs(os.path.dirname(os.path.abspath(str(path))), exist_ok=True)
            im.save(str(path), kind, **opts)
            return True
        except Exception:
            return False
    def setMask(self, *a): pass
    def mask(self): return QBitmap()

    def fill(self, c=None):
        self._ops = []
        col = QColor(c) if c is not None else QColor(255, 255, 255)
        self._fill = col.css() if col.a > 0 else None
        self._data = None
        self._version += 1

    def scaled(self, *a, **k):
        if isinstance(a[0], (QSize, QSizeF)):
            w, h = a[0].width(), a[0].height()
            mode = a[1] if len(a) > 1 else 0
        else:
            w, h = a[0], a[1]
            mode = a[2] if len(a) > 2 else 0
        p = type(self)()
        p._copy_from(self)
        if self._w and self._h and int(mode) == 1:       # KeepAspectRatio
            k = min(w / self._w, h / self._h)
            w, h = self._w * k, self._h * k
        if self._pil is None and self._data and not self._ops:
            # an image file: the page draws it at the new size, and its pixels are only resized when needed
            # (copy, save, …): this way Pillow isn't loaded at start-up just for the app's icon
            p._w, p._h, p._dpr = max(1, int(round(w))), max(1, int(round(h))), 1.0
            p._fit = True
            p._version += 1
            return p
        if self._pil is not None:
            from PIL import Image
            p._data = None
            p._pil = self._pil.resize((max(1, int(round(w))), max(1, int(round(h)))), Image.LANCZOS)
            p._w, p._h, p._dpr = p._pil.size[0], p._pil.size[1], 1.0
            p._version += 1
            return p
        p._src = getattr(self, "_src", None) or (self._w / self._ops_dpr, self._h / self._ops_dpr)   # the ops' units
        p._w, p._h, p._dpr = int(round(w)), int(round(h)), 1.0
        return p

    def scaledToWidth(self, w, *a):
        return self.scaled(w, self._h * w / self._w if self._w else w, 0)

    def scaledToHeight(self, h, *a):
        return self.scaled(self._w * h / self._h if self._h else h, h, 0)

    def copy(self, *a):
        p = type(self)()
        p._copy_from(self)
        if a and self._ensure_pil() is not None:            # copy(rect) / copy(x, y, w, h): a piece of it
            if len(a) == 1:
                r = a[0]
                x, y, w, h = int(r.x()), int(r.y()), int(r.width()), int(r.height())
            else:
                x, y, w, h = (int(v) for v in a[:4])
            p._pil = self._pil.crop((x, y, x + w, y + h))
            p._w, p._h = p._pil.size
            p._data = None
            p._ops = []
            p._version += 1
        return p

    def transformed(self, *a, **k):
        return self.copy()

    def mirrored(self, *a):
        return self.copy()

    def convertToFormat(self, *a):
        return self.copy()

    def defn(self):
        """What the page needs to draw this picture."""
        d = {"w": self._w, "h": self._h, "dpr": self._dpr}
        src = getattr(self, "_src", None) or (self._w / self._ops_dpr, self._h / self._ops_dpr)
        d["sw"], d["sh"] = src
        if self._pil is not None and not self._data:
            self._data = self._png_data_url()
        if self._data:
            d["data"] = self._data
        if self._ops:
            d["ops"] = self._ops
        if self._fill:
            d["fill"] = self._fill
        return d


def _image_size(b, ext):
    try:
        if b[:8] == b"\x89PNG\r\n\x1a\n":
            w, h = struct.unpack(">II", b[16:24])
            return int(w), int(h)
        if ext == ".svg" or b.lstrip()[:1] == b"<":
            import re
            s = b[:2000].decode("utf-8", "ignore")
            m = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', s)
            if m:
                return int(float(m.group(1))), int(float(m.group(2)))
            w = re.search(r'width="([\d.]+)', s)
            h = re.search(r'height="([\d.]+)', s)
            if w and h:
                return int(float(w.group(1))), int(float(h.group(1)))
            return 24, 24
        if b[:2] == b"\xff\xd8":
            i = 2
            while i < len(b):
                if b[i] != 0xFF:
                    break
                marker = b[i + 1]
                ln = struct.unpack(">H", b[i + 2:i + 4])[0]
                if marker in (0xC0, 0xC2):
                    h, w = struct.unpack(">HH", b[i + 5:i + 9])
                    return w, h
                i += 2 + ln
        if b[:4] == b"\x00\x00\x01\x00":           # .ico: the first image
            w, h = b[6] or 256, b[7] or 256
            return w, h
    except Exception:
        pass
    return 32, 32


class QBitmap(QPixmap):
    pass


class QImage(QPixmap):
    Format_Invalid, Format_Mono, Format_RGB32, Format_ARGB32, Format_ARGB32_Premultiplied = 0, 1, 4, 5, 6
    Format_RGB888, Format_RGBA8888, Format_RGBA8888_Premultiplied, Format_Grayscale8, Format_RGBX8888 = 13, 17, 18, 24, 16
    Format_Indexed8 = 3
    Format = None

    def __init__(self, *a):
        if a and isinstance(a[0], (bytes, bytearray, memoryview)) and len(a) >= 3:
            super().__init__()
            w, h = int(a[1]), int(a[2])
            fmt = int(a[-1]) if len(a) >= 4 else QImage.Format_RGBA8888
            data = bytes(a[0])
            from PIL import Image
            mode = {13: "RGB", 17: "RGBA", 18: "RGBA", 16: "RGBX", 24: "L"}.get(fmt, "RGBA")
            bpl = int(a[3]) if len(a) >= 5 else None
            try:
                im = Image.frombuffer(mode, (w, h), data, "raw", mode, bpl or 0, 1)
                self._pil = im.convert("RGBA")
            except Exception:
                self._pil = None
            self._w, self._h = w, h
            return
        if len(a) >= 2 and isinstance(a[0], (int, float)) and isinstance(a[1], (int, float)):
            super().__init__(int(a[0]), int(a[1]))
            return
        super().__init__(*a)

    def width(self): return int(self._w)                 # (a QImage's size is in pixels)
    def height(self): return int(self._h)
    def size(self): return QSize(self._w, self._h)
    def rect(self): return QRect(0, 0, self._w, self._h)
    def format(self): return QImage.Format_ARGB32
    def pixel(self, x, y): return 0
    def pixelColor(self, x, y): return QColor(0, 0, 0, 0)
    def setPixel(self, *a): pass
    def setPixelColor(self, *a): pass
    def bits(self): return memoryview(bytearray(max(1, self._w * self._h * 4)))
    constBits = bits
    def bytesPerLine(self): return self._w * 4
    def sizeInBytes(self): return self._w * self._h * 4
    def isGrayscale(self): return False
    def allGray(self): return False
    def scanLine(self, i): return memoryview(bytearray(self._w * 4))


QImage.Format = QImage


class QIcon:
    Normal, Disabled, Active, Selected = 0, 1, 2, 3
    On, Off = 0, 1
    Mode = State = None
    _theme = ""

    def __init__(self, x=None, *a):
        self._pix = []        # [(QPixmap, mode, state)]
        self._engine = None
        if isinstance(x, QIcon):
            self._pix = list(x._pix)
            self._engine = x._engine
        elif isinstance(x, QPixmap):
            self._pix.append((x, 0, 1))
        elif isinstance(x, str) and x:
            p = QPixmap(x)
            if not p.isNull():
                self._pix.append((p, 0, 1))
        elif x is not None and hasattr(x, "paint"):          # a QIconEngine
            self._engine = x

    def addFile(self, path, size=None, mode=0, state=1):
        p = QPixmap(path)
        if not p.isNull():
            self._pix.append((p, int(mode), int(state)))

    def addPixmap(self, pm, mode=0, state=1):
        self._pix.append((pm, int(mode), int(state)))

    def isNull(self): return not self._pix and self._engine is None

    def pixmap(self, *a, **k):
        if isinstance(a[0] if a else None, (QSize, QSizeF)):
            w, h = a[0].width(), a[0].height()
            mode = a[1] if len(a) > 1 else 0
        elif a:
            w = a[0]
            h = a[1] if len(a) > 1 and isinstance(a[1], (int, float)) and not isinstance(a[1], Flag) else w
            mode = 0
        else:
            w = h = 16
            mode = 0
        if self._engine is not None:
            pm = QPixmap(int(w), int(h))
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            self._engine.paint(p, QRect(0, 0, int(w), int(h)), mode, 1)
            p.end()
            return pm
        best = self._best(w, int(mode) if mode is not None else 0)
        if best is None:
            return QPixmap()
        return best.scaled(int(w), int(h), Qt.KeepAspectRatio)

    def _best(self, w, mode=0, state=None):
        cands = [p for p, m, s in self._pix if m == mode and (state is None or s == state)] or \
                [p for p, m, s in self._pix if state is None or s == state] or [p for p, _m, _s in self._pix]
        if not cands:
            return None
        return min(cands, key=lambda p: (p._w < w, abs(p._w - w)))

    def availableSizes(self, *a):
        return [QSize(p.width(), p.height()) for p, _m, _s in self._pix]

    def paint(self, painter, rect, *a):
        painter.drawPixmap(rect, self.pixmap(rect.width(), rect.height()))

    def defn(self, size=24, state=None):
        """The icon's pictures for the page: {"n": normal, "d": disabled, "on": checked}."""
        if self._engine is not None:
            pm = self.pixmap(size, size)
            return {"n": pm}
        out = {}
        for key, mode, st in (("n", 0, None), ("d", 1, None), ("on", 0, 0)):
            if key != "n" and not any(m == mode and (st is None or s == st) for _p, m, s in self._pix):
                continue
            b = self._best(size, mode, st)
            if b is not None:
                out[key] = b
        return out

    @staticmethod
    def fromTheme(name, fallback=None):
        return QIcon(fallback) if fallback is not None else QIcon()

    @staticmethod
    def hasThemeIcon(name): return False
    @staticmethod
    def themeName(): return QIcon._theme
    @staticmethod
    def setThemeName(n): QIcon._theme = n
    @staticmethod
    def themeSearchPaths(): return []
    @staticmethod
    def setThemeSearchPaths(p): pass
    @staticmethod
    def setFallbackThemeName(n): pass

    def __bool__(self):
        return True


QIcon.Mode = QIcon.State = QIcon


class QIconEngine:
    def paint(self, painter, rect, mode, state): pass
    def pixmap(self, size, mode, state):
        pm = QPixmap(size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        self.paint(p, QRect(0, 0, size.width(), size.height()), mode, state)
        p.end()
        return pm
    def clone(self): return self


class QPicture(QPixmap):
    def play(self, painter):
        painter.ops.extend(self._ops)
        return True


# ============================================================================================ the recording painter
class QPainter:
    Antialiasing, TextAntialiasing, SmoothPixmapTransform, LosslessImageRendering = 1, 2, 4, 64
    RenderHint = None
    CompositionMode_SourceOver, CompositionMode_Source, CompositionMode_Clear = 0, 3, 2
    CompositionMode_DestinationIn, CompositionMode_DestinationOut, CompositionMode_Multiply = 6, 8, 13
    CompositionMode_SourceIn, CompositionMode_SourceAtop, CompositionMode_Plus = 5, 9, 12
    CompositionMode_Screen, CompositionMode_Darken, CompositionMode_Lighten = 14, 16, 17
    CompositionMode_Xor, CompositionMode_DestinationOver = 11, 1
    CompositionMode = None
    _COMP = {0: "source-over", 3: "copy", 2: "destination-out", 6: "destination-in", 8: "destination-out",
             13: "multiply", 5: "source-in", 9: "source-atop", 12: "lighter", 14: "screen", 16: "darken",
             17: "lighten", 11: "xor", 1: "destination-over"}

    def __init__(self, target=None):
        self.ops = []
        self._active = False
        self._dev = None
        if target is not None:
            self.begin(target)

    def begin(self, target):
        self._dev = target
        self._pen = QPen(QColor(0, 0, 0))
        self._brush = QBrush()
        self._font = QFont(getattr(target, "font", lambda: QFont())()) if hasattr(target, "font") and callable(getattr(target, "font")) else QFont()
        self._opacity = 1.0
        self._stack = []
        self._xf = QTransform()
        self._clip = None
        self._hints = 0
        self._bgmode = 0
        if isinstance(target, QPixmap):
            self.ops = target._ops
            target._ops_dpr = target._dpr
            target._data = None
            target._version += 1
        elif hasattr(target, "_paint_ops"):
            self.ops = target._paint_ops()
            if isinstance(target, QPdfWriter):
                target.__dict__.setdefault("_painters", []).append(self)
        elif isinstance(target, list):
            self.ops = target
        self._active = True
        self.ops.append(["font", self._font.css()])
        self.ops.append(self._pen.op())
        self.ops.append(["brush"])
        return True

    def end(self):
        if self._active and isinstance(self._dev, QPixmap):
            self._dev._version += 1
        if self._active and isinstance(self._dev, QPdfWriter):
            from . import pdf
            pdf.write(self._dev)
        self._active = False
        return True

    def isActive(self): return self._active
    def device(self): return self._dev
    def paintEngine(self): return None

    # ---- state
    def setRenderHint(self, h, on=True):
        self._hints = (self._hints | int(h)) if on else (self._hints & ~int(h))

    def setRenderHints(self, h, on=True): self.setRenderHint(h, on)
    def renderHints(self): return Flag(self._hints)
    def testRenderHint(self, h): return bool(self._hints & int(h))

    def save(self):
        self.ops.append(["save"])
        self._stack.append((QPen(self._pen), QBrush(self._brush), QFont(self._font), self._opacity,
                            QTransform(self._xf), self._clip))

    def restore(self):
        if self._stack:
            self.ops.append(["restore"])
            self._pen, self._brush, self._font, self._opacity, self._xf, self._clip = self._stack.pop()

    def translate(self, dx, dy=None):
        if isinstance(dx, (QPointF, QPoint)):
            dx, dy = dx.x(), dx.y()
        dx, dy = float(dx), float(dy)
        self._xf = QTransform.fromTranslate(dx, dy)._mul(self._xf)
        self.ops.append(["tr", dx, dy])

    def rotate(self, deg):
        if deg:
            self._xf = QTransform().rotate(deg)._mul(self._xf)
            self.ops.append(["rot", float(deg)])

    def scale(self, sx, sy):
        self._xf = QTransform.fromScale(sx, sy)._mul(self._xf)
        self.ops.append(["sc", float(sx), float(sy)])

    def shear(self, sh, sv):
        self.setTransform(QTransform(1, sv, sh, 1, 0, 0), True)

    def setTransform(self, t, combine=False):
        self._xf = t._mul(self._xf) if combine else QTransform(t)
        self.ops.append(["tf", 1 if combine else 0, *t.m])

    setWorldTransform = setTransform

    def transform(self): return QTransform(self._xf)
    worldTransform = transform
    deviceTransform = transform
    combinedTransform = transform

    def resetTransform(self):
        self._xf = QTransform()
        self.ops.append(["reset"])

    def setWorldMatrixEnabled(self, *a): pass
    def setViewTransformEnabled(self, *a): pass
    def setViewport(self, *a): pass
    def setWindow(self, *a): pass
    def window(self): return QRect(0, 0, *self._dev_size())
    def viewport(self): return QRect(0, 0, *self._dev_size())

    def _dev_size(self):
        d = self._dev
        try:
            return int(d.width()), int(d.height())
        except Exception:
            return 100, 100

    def setOpacity(self, a):
        self._opacity = float(a)
        self.ops.append(["alpha", float(a)])

    def opacity(self): return self._opacity

    def setCompositionMode(self, m):
        self.ops.append(["comp", QPainter._COMP.get(int(m), "source-over")])

    def compositionMode(self): return 0
    def setBackgroundMode(self, m): self._bgmode = int(m)
    def setBackground(self, b): pass
    def background(self): return QBrush()
    def setLayoutDirection(self, *a): pass

    def setPen(self, pen, *a):
        if pen is None:
            pen = QPen(Qt.NoPen)
        elif isinstance(pen, QPen):
            pen = QPen(pen)
        elif isinstance(pen, Flag) and not isinstance(pen, QColor) and pen._name in ("NoPen", "SolidLine", "DashLine", "DotLine"):
            pen = QPen(pen) if pen._name == "NoPen" else QPen(QColor(0, 0, 0), 1.0, pen)
        else:
            pen = QPen(QColor(pen), 1.0)
        self._pen = pen
        self.ops.append(pen.op())

    def pen(self): return QPen(self._pen)

    def setBrush(self, b, *a):
        if b is None or (isinstance(b, Flag) and not isinstance(b, QColor) and b._name == "NoBrush"):
            self._brush = QBrush()
        elif isinstance(b, QBrush):
            self._brush = QBrush(b)
        else:
            self._brush = QBrush(b)
        o = self._brush.op()
        self.ops.append(["brush"] if o is None else ["brush", o])

    def brush(self): return QBrush(self._brush)

    def setFont(self, f):
        self._font = QFont(f)
        self.ops.append(["font", self._font.css()])

    def font(self): return QFont(self._font)
    def fontMetrics(self): return QFontMetrics(self._font)
    def fontInfo(self): return self._font

    def setClipRect(self, *a):
        if len(a) >= 4:
            r = QRectF(*a[:4])
            op = a[4] if len(a) > 4 else 1
        else:
            r = QRectF(a[0])
            op = a[1] if len(a) > 1 else 1
        if int(op) == 0:                           # NoClip
            self.ops.append(["noclip"])
            return
        self.ops.append(["clip", r.x(), r.y(), r.width(), r.height()])

    def setClipPath(self, path, op=1):
        if int(op) == 0:
            self.ops.append(["noclip"])
            return
        self.ops.append(["clippath", path.op(), path.fillRule()])

    def setClipRegion(self, reg, *a):
        r = reg.boundingRect()
        self.ops.append(["clip", r.x(), r.y(), r.width(), r.height()])

    def setClipping(self, on):
        if not on:
            self.ops.append(["noclip"])

    def hasClipping(self): return False
    def clipBoundingRect(self): return QRectF(0, 0, *self._dev_size())

    # ---- drawing
    @staticmethod
    def _rect(a):
        if len(a) >= 4 and not isinstance(a[0], (QRectF, QRect, QPointF, QPoint)):
            return float(a[0]), float(a[1]), float(a[2]), float(a[3]), a[4:]
        r = a[0]
        if isinstance(r, (QPointF, QPoint)):
            s = a[1]
            return r.x(), r.y(), s.width(), s.height(), a[2:]
        if isinstance(r, QRect):            # QRect is pixel-inclusive: Qt draws it 1 px wider and taller
            return float(r.x()), float(r.y()), float(r.width()), float(r.height()), a[1:]
        return r.x(), r.y(), r.width(), r.height(), a[1:]

    def drawLine(self, *a):
        if len(a) == 1:
            ln = a[0]
            x1, y1, x2, y2 = ln.x1(), ln.y1(), ln.x2(), ln.y2()
        elif len(a) == 2:
            x1, y1, x2, y2 = a[0].x(), a[0].y(), a[1].x(), a[1].y()
        else:
            x1, y1, x2, y2 = (float(v) for v in a[:4])
        self.ops.append(["line", x1, y1, x2, y2])

    def drawLines(self, *a):
        items = a[0] if len(a) == 1 else a
        items = list(items)
        if items and isinstance(items[0], (QPointF, QPoint)):
            for i in range(0, len(items) - 1, 2):
                self.drawLine(items[i], items[i + 1])
        else:
            for ln in items:
                self.drawLine(ln)

    def drawRect(self, *a):
        x, y, w, h, _ = self._rect(a)
        self.ops.append(["rect", x, y, w, h])

    def drawRects(self, rects):
        for r in rects:
            self.drawRect(r)

    def drawRoundedRect(self, *a, **k):
        x, y, w, h, rest = self._rect(a)
        rx = float(rest[0]) if rest else 0.0
        ry = float(rest[1]) if len(rest) > 1 else rx
        mode = rest[2] if len(rest) > 2 else k.get("mode", 0)
        if int(mode) == 1:                           # Qt.RelativeSize: percent of half the side
            rx, ry = rx / 100 * w / 2, ry / 100 * h / 2
        self.ops.append(["rrect", x, y, w, h, rx, ry])

    drawRoundRect = drawRoundedRect

    def fillRect(self, *a):
        x, y, w, h, rest = self._rect(a)
        b = rest[0] if rest else self._brush
        if isinstance(b, QBrush):
            o = b.op()
        elif isinstance(b, _Gradient):
            o = b.op()
        else:
            o = QColor(b).css()
        if o is not None:
            self.ops.append(["fill", x, y, w, h, o])

    def eraseRect(self, *a):
        x, y, w, h, _ = self._rect(a)
        self.ops.append(["erase", x, y, w, h])

    def drawEllipse(self, *a):
        if len(a) == 3 and isinstance(a[0], (QPointF, QPoint)):
            c, rx, ry = a
            self.ops.append(["ell", c.x(), c.y(), float(rx), float(ry)])
            return
        x, y, w, h, _ = self._rect(a)
        self.ops.append(["ell", x + w / 2, y + h / 2, w / 2, h / 2])

    def drawArc(self, *a):
        x, y, w, h, rest = self._rect(a)
        self.ops.append(["arc", x + w / 2, y + h / 2, w / 2, h / 2, rest[0] / 16.0, rest[1] / 16.0])

    def drawPie(self, *a):
        x, y, w, h, rest = self._rect(a)
        self.ops.append(["pie", x + w / 2, y + h / 2, w / 2, h / 2, rest[0] / 16.0, rest[1] / 16.0])

    def drawChord(self, *a):
        x, y, w, h, rest = self._rect(a)
        self.ops.append(["chord", x + w / 2, y + h / 2, w / 2, h / 2, rest[0] / 16.0, rest[1] / 16.0])

    @staticmethod
    def _flat_pts(a):
        if len(a) == 1 and isinstance(a[0], (list, tuple)):
            pts = a[0]
        elif len(a) >= 2 and isinstance(a[1], int) and not isinstance(a[0], (QPointF, QPoint)):
            pts = list(a[0])[:a[1]]
        else:
            pts = [p for p in a if isinstance(p, (QPointF, QPoint))]
        out = []
        for p in pts:
            out += [p.x(), p.y()]
        return out

    def drawPolygon(self, *a):
        rule = a[-1] if a and isinstance(a[-1], Flag) and len(a) > 1 else None
        if rule is not None:
            a = a[:-1]
        self.ops.append(["poly", 1, self._flat_pts(a), int(rule) if rule is not None else 0])

    def drawConvexPolygon(self, *a):
        self.drawPolygon(*a)

    def drawPolyline(self, *a):
        self.ops.append(["poly", 0, self._flat_pts(a), 0])

    def drawPoint(self, *a):
        if len(a) == 1:
            x, y = a[0].x(), a[0].y()
        else:
            x, y = float(a[0]), float(a[1])
        self.ops.append(["points", [x, y]])

    def drawPoints(self, *a):
        self.ops.append(["points", self._flat_pts(a)])

    def drawPath(self, path):
        self.ops.append(["path", path.op(), path.fillRule()])

    def fillPath(self, path, brush):
        b = brush if isinstance(brush, QBrush) else QBrush(brush)
        self.ops.append(["fillpath", path.op(), b.op(), path.fillRule()])

    def strokePath(self, path, pen):
        self.ops.append(["strokepath", path.op(), QPen(pen).op()])

    def drawText(self, *a):
        # drawText(QPointF, text) / (x, y, text) / (QRectF, flags, text[, boundingRect]) / (x, y, w, h, flags, text)
        if len(a) == 2 and isinstance(a[0], (QPointF, QPoint)):
            self.ops.append(["text", a[0].x(), a[0].y(), 0, 0, -1, str(a[1])])
            return
        if len(a) == 3 and not isinstance(a[0], (QRectF, QRect)):
            self.ops.append(["text", float(a[0]), float(a[1]), 0, 0, -1, str(a[2])])
            return
        if isinstance(a[0], (QRectF, QRect)):
            r = a[0]
            if isinstance(a[1], str):          # drawText(rect, text[, option])
                flags, text = 0, a[1]
                opt = a[2] if len(a) > 2 else None
                if opt is not None and hasattr(opt, "alignment"):
                    flags = int(opt.alignment()) | (int(Qt.TextWordWrap) if getattr(opt, "_wrap", False) else 0)
            else:
                flags, text = int(a[1]), str(a[2])
            self.ops.append(["text", r.x(), r.y(), r.width(), r.height(), flags, str(text)])
            return
        x, y, w, h, flags, text = a[:6]
        self.ops.append(["text", float(x), float(y), float(w), float(h), int(flags), str(text)])

    def drawStaticText(self, *a):
        p, st = a if len(a) == 2 else (QPointF(a[0], a[1]), a[2])
        self.ops.append(["text", p.x(), p.y(), 0, 0, -2, str(st.text())])

    def boundingRect(self, *a):
        fm = QFontMetricsF(self._font)
        if isinstance(a[0], (QRectF, QRect)):
            r, flags, text = a[0], int(a[1]), str(a[2])
        else:
            r, flags, text = QRectF(*a[:4]), int(a[4]), str(a[5])
        b = fm.boundingRect(r, flags, text)
        x = r.x() + (r.width() - b.width() if flags & 2 else (r.width() - b.width()) / 2 if flags & 4 else 0)
        y = r.y() + (r.height() - b.height() if flags & 0x40 else (r.height() - b.height()) / 2 if flags & 0x80 else 0)
        return QRectF(x, y, b.width(), b.height())

    def drawPixmap(self, *a):
        # (x, y, pm) / (QPoint, pm) / (QRect, pm[, src]) / (x, y, w, h, pm) / (target, pm, source)
        pm = next((v for v in a if isinstance(v, QPixmap)), None)
        if pm is None:
            return
        i = a.index(pm)
        head = a[:i]
        if len(head) == 1 and isinstance(head[0], (QPointF, QPoint)):
            x, y, w, h = head[0].x(), head[0].y(), pm._w / pm._dpr, pm._h / pm._dpr
        elif len(head) == 1:
            r = head[0]
            x, y, w, h = r.x(), r.y(), r.width(), r.height()
        elif len(head) == 2:
            x, y, w, h = float(head[0]), float(head[1]), pm._w / pm._dpr, pm._h / pm._dpr
        elif len(head) >= 4:
            x, y, w, h = (float(v) for v in head[:4])
            if w <= 0:
                w = pm._w / pm._dpr
            if h <= 0:
                h = pm._h / pm._dpr
        else:
            x = y = 0.0
            w, h = pm._w / pm._dpr, pm._h / pm._dpr
        from . import bridge
        self.ops.append(["pix", x, y, w, h, bridge.picture_ref(pm)])

    def drawImage(self, *a):
        self.drawPixmap(*a)

    def drawTiledPixmap(self, *a):
        self.drawPixmap(*a)

    def drawPicture(self, *a):
        pic = a[-1]
        p = a[0] if len(a) == 2 else QPointF(a[0], a[1])
        self.save()
        self.translate(p.x(), p.y())
        self.ops.extend(pic._ops)
        self.restore()

    def beginNativePainting(self): pass
    def endNativePainting(self): pass
    def layoutDirection(self): return 0


QPainter.RenderHint = QPainter.CompositionMode = QPainter


class QStaticText:
    def __init__(self, t=""):
        self._t = str(t)

    def text(self): return self._t
    def setText(self, t): self._t = str(t)
    def setTextFormat(self, *a): pass
    def setTextWidth(self, *a): pass
    def size(self): return QSizeF(measure_text(self._t, QFont()), 16)


class QTextOption:
    WordWrap, NoWrap, WrapAnywhere, WrapAtWordBoundaryOrAnywhere = 1, 0, 3, 4
    WrapMode = None

    def __init__(self, align=0):
        self._align = align
        self._wrap = False

    def setWrapMode(self, m): self._wrap = int(m) != 0
    def setAlignment(self, a): self._align = a
    def alignment(self): return self._align


QTextOption.WrapMode = QTextOption


# ============================================================================================ palette
class QPalette:
    WindowText, Button, Light, Midlight, Dark, Mid, Text, BrightText, ButtonText, Base, Window, Shadow = range(12)
    Highlight, HighlightedText, Link, LinkVisited, AlternateBase, NoRole, ToolTipBase, ToolTipText = range(12, 20)
    PlaceholderText, Accent = 20, 21
    Foreground, Background = 0, 10
    Active, Disabled, Inactive, Normal, All = 0, 1, 2, 0, 5
    ColorRole = ColorGroup = None
    _DEFAULT = {0: "#1f2328", 1: "#ffffff", 2: "#ffffff", 3: "#d5d9de", 4: "#6a737d", 5: "#d5d9de", 6: "#1f2328",
                7: "#d93025", 8: "#1f2328", 9: "#ffffff", 10: "#f5f6f8", 11: "#000000", 12: "#1f6fd1",
                13: "#ffffff", 14: "#1f6fd1", 15: "#6f42c1", 16: "#f5f6f8", 18: "#ffffff", 19: "#1f2328",
                20: "#6a737d", 21: "#1f6fd1"}

    def __init__(self, *a):
        self._c = {}
        if a and isinstance(a[0], QPalette):
            self._c = dict(a[0]._c)

    def setColor(self, *a):
        if len(a) == 3:
            grp, role, c = a
        else:
            grp, (role, c) = None, a
        self._c[(int(grp) if grp is not None else None, int(role))] = QColor(c)

    def setBrush(self, *a):
        b = a[-1]
        self.setColor(*a[:-1], b.color() if isinstance(b, QBrush) else b)

    def color(self, *a):
        role = int(a[-1])
        grp = int(a[0]) if len(a) == 2 else None
        c = self._c.get((grp, role)) or self._c.get((None, role))
        return QColor(c) if c is not None else QColor(QPalette._DEFAULT.get(role, "#000000"))

    def brush(self, *a): return QBrush(self.color(*a))
    def window(self): return self.brush(QPalette.Window)
    def windowText(self): return self.brush(QPalette.WindowText)
    def base(self): return self.brush(QPalette.Base)
    def text(self): return self.brush(QPalette.Text)
    def button(self): return self.brush(QPalette.Button)
    def buttonText(self): return self.brush(QPalette.ButtonText)
    def highlight(self): return self.brush(QPalette.Highlight)
    def highlightedText(self): return self.brush(QPalette.HighlightedText)
    def mid(self): return self.brush(QPalette.Mid)
    def dark(self): return self.brush(QPalette.Dark)
    def light(self): return self.brush(QPalette.Light)
    def midlight(self): return self.brush(QPalette.Midlight)
    def shadow(self): return self.brush(QPalette.Shadow)
    def toolTipBase(self): return self.brush(QPalette.ToolTipBase)
    def toolTipText(self): return self.brush(QPalette.ToolTipText)
    def placeholderText(self): return self.brush(QPalette.PlaceholderText)
    def link(self): return self.brush(QPalette.Link)
    def alternateBase(self): return self.brush(QPalette.AlternateBase)
    def setCurrentColorGroup(self, *a): pass
    def resolve(self, *a): return QPalette(self)


QPalette.ColorRole = QPalette.ColorGroup = QPalette


# ============================================================================================ keys, actions, shortcuts
_KEYNAMES = {int(Qt.Key_Escape): "Esc", int(Qt.Key_Tab): "Tab", int(Qt.Key_Backspace): "Backspace",
             int(Qt.Key_Return): "Return", int(Qt.Key_Enter): "Enter", int(Qt.Key_Delete): "Del",
             int(Qt.Key_Insert): "Ins", int(Qt.Key_Home): "Home", int(Qt.Key_End): "End",
             int(Qt.Key_Left): "Left", int(Qt.Key_Up): "Up", int(Qt.Key_Right): "Right", int(Qt.Key_Down): "Down",
             int(Qt.Key_PageUp): "PgUp", int(Qt.Key_PageDown): "PgDown", int(Qt.Key_Space): "Space",
             **{int(Qt.Key_F1) + i: f"F{i + 1}" for i in range(12)}}
_NAMEKEYS = {v.lower(): k for k, v in _KEYNAMES.items()}
_NAMEKEYS.update({"escape": int(Qt.Key_Escape), "delete": int(Qt.Key_Delete), "pgup": int(Qt.Key_PageUp),
                  "pageup": int(Qt.Key_PageUp), "pagedown": int(Qt.Key_PageDown), "pgdown": int(Qt.Key_PageDown),
                  "ins": int(Qt.Key_Insert), "enter": int(Qt.Key_Enter), "return": int(Qt.Key_Return),
                  "backspace": int(Qt.Key_Backspace)})
_MODS = (("Ctrl", int(Qt.ControlModifier)), ("Alt", int(Qt.AltModifier)), ("Shift", int(Qt.ShiftModifier)),
         ("Meta", int(Qt.MetaModifier)))


def key_to_text(combo, native=False):
    """A key as text: native, in the interface's language as Qt writes it in menus (Ctrl is "Strg" in German)."""
    combo = int(combo)
    mods, key = combo & 0x7E000000, combo & ~0x7E000000
    parts = [n for n, m in _MODS if mods & m]
    if key:
        parts.append(_KEYNAMES.get(key, chr(key).upper() if 32 <= key < 0x110000 else ""))
    if native:
        from .core import QCoreApplication
        parts = [QCoreApplication.translate("QShortcut", p) for p in parts]
    return "+".join(parts)


def text_to_key(s):
    s = s.strip()
    if not s:
        return 0
    parts = s.replace("++", "+Plus").split("+")
    combo = 0
    for p in parts[:-1]:
        combo |= {"ctrl": int(Qt.ControlModifier), "control": int(Qt.ControlModifier), "alt": int(Qt.AltModifier),
                  "shift": int(Qt.ShiftModifier), "meta": int(Qt.MetaModifier), "cmd": int(Qt.ControlModifier),
                  "win": int(Qt.MetaModifier)}.get(p.strip().lower(), 0)
    k = parts[-1].strip()
    if k.lower() == "plus":
        k = "+"
    key = _NAMEKEYS.get(k.lower())
    if key is None:
        key = ord(k.upper()) if len(k) == 1 else 0
    return combo | key


class QKeySequence:
    NativeText, PortableText = 0, 1
    StandardKey = SequenceFormat = None
    # the standard keys, as Qt gives them on Windows / Linux
    Undo, Redo, Copy, Cut, Paste, Delete, SelectAll, Save, SaveAs, Open, New, Close, Quit, Print, Find, Refresh, \
        HelpContents, ZoomIn, ZoomOut, Preferences, Back, Forward, Replace, Deselect = (
            "Ctrl+Z", "Ctrl+Y", "Ctrl+C", "Ctrl+X", "Ctrl+V", "Del", "Ctrl+A", "Ctrl+S", "Ctrl+Shift+S", "Ctrl+O",
            "Ctrl+N", "Ctrl+W", "Ctrl+Q", "Ctrl+P", "Ctrl+F", "F5", "F1", "Ctrl++", "Ctrl+-", "", "Alt+Left",
            "Alt+Right", "Ctrl+H", "Ctrl+Shift+A")
    UnknownKey = ""
    ExactMatch, PartialMatch, NoMatch = 2, 1, 0

    def __init__(self, *a):
        self._keys = []
        if not a:
            return
        x = a[0]
        if isinstance(x, QKeySequence):
            self._keys = list(x._keys)
        elif isinstance(x, str):
            self._keys = [text_to_key(p) for p in x.split(",") if p.strip()] if x else []
        elif isinstance(x, int):
            self._keys = [int(k) for k in a if int(k)]
        elif hasattr(x, "toCombined"):
            self._keys = [x.toCombined()]

    def toString(self, fmt=1, *a):
        return ", ".join(key_to_text(k, native=int(fmt) == 0) for k in self._keys)

    def isEmpty(self): return not self._keys
    def count(self): return len(self._keys)
    def __getitem__(self, i): return _KeyCombo(self._keys[i])
    def __len__(self): return len(self._keys)
    def __eq__(self, o):
        if isinstance(o, str):
            o = QKeySequence(o)
        return isinstance(o, QKeySequence) and self._keys == o._keys
    def __hash__(self): return hash(tuple(self._keys))
    def __str__(self): return self.toString()
    def matches(self, o): return 2 if self == o else 0
    def combined(self): return self._keys[0] if self._keys else 0

    @staticmethod
    def fromString(s, *a): return QKeySequence(s)

    @staticmethod
    def keyBindings(k): return [QKeySequence(k)] if k else []

    @staticmethod
    def listFromString(s, *a): return [QKeySequence(p) for p in s.split(";") if p.strip()]


QKeySequence.StandardKey = QKeySequence.SequenceFormat = QKeySequence


class _KeyCombo(int):
    def toCombined(self): return int(self)
    def key(self): return Flag(int(self) & ~0x7E000000)
    def keyboardModifiers(self): return Flag(int(self) & 0x7E000000)


class QKeyCombination(_KeyCombo):
    def __new__(cls, mods=0, key=None):
        if key is None:
            key, mods = mods, 0
        return int.__new__(cls, int(mods) | int(key))


class QAction(QObject):
    triggered = Signal(bool)
    toggled = Signal(bool)
    changed = Signal()
    hovered = Signal()
    enabledChanged = Signal(bool)
    visibleChanged = Signal()
    NoRole, TextHeuristicRole, ApplicationSpecificRole, AboutRole, PreferencesRole, QuitRole = range(6)
    MenuRole = Priority = None

    def __init__(self, *a, **k):
        parent = None
        text, icon = "", None
        for x in a:
            if isinstance(x, str):
                text = x
            elif isinstance(x, QIcon):
                icon = x
            elif isinstance(x, QObject):
                parent = x
        super().__init__(parent)
        self._text = text
        self._icon = icon or QIcon()
        self._enabled = True
        self._visible = True
        self._checkable = False
        self._checked = False
        self._shortcuts = []
        self._ctx = Qt.WindowShortcut
        self._data = None
        self._tooltip = ""
        self._status = ""
        self._menu = None
        self._group = None
        self._sep = False
        self._font = None
        self._auto_repeat = True
        for kk, v in k.items():
            if kk == "triggered":
                self.triggered.connect(v)
            elif kk == "shortcut":
                self.setShortcut(v)
            elif kk == "checkable":
                self.setCheckable(v)
        from . import bridge
        bridge.register_action(self)

    def text(self): return self._text
    def setText(self, t): self._text = str(t); self._changed()
    def iconText(self): return self._text.replace("&", "")
    def setIconText(self, t): pass
    def icon(self): return self._icon
    def setIcon(self, i): self._icon = QIcon(i) if i is not None else QIcon(); self._changed()
    def isEnabled(self): return self._enabled and (self._group is None or self._group._enabled)
    def setEnabled(self, b):
        b = bool(b)
        if b != self._enabled:
            self._enabled = b
            self.enabledChanged.emit(b)
            self._changed()
    def setDisabled(self, b): self.setEnabled(not b)
    def isVisible(self): return self._visible
    def setVisible(self, b):
        if bool(b) != self._visible:
            self._visible = bool(b)
            self.visibleChanged.emit()
            self._changed()
    def isCheckable(self): return self._checkable
    def setCheckable(self, b): self._checkable = bool(b); self._changed()
    def isChecked(self): return self._checked

    def setChecked(self, b):
        b = bool(b)
        if b == self._checked:
            return
        self._checked = b
        if b and self._group is not None and self._group._exclusive:
            for o in self._group._actions:
                if o is not self and o._checked:
                    o._checked = False
                    o.toggled.emit(False)
                    o._changed()
        self.toggled.emit(b)
        self._changed()

    def toggle(self): self.setChecked(not self._checked)

    def trigger(self):
        if not self.isEnabled():
            return
        if self._checkable:
            if self._group is not None and self._group._exclusive and self._checked:
                pass
            else:
                self.setChecked(not self._checked)
        self.triggered.emit(self._checked)
        if self._group is not None:
            self._group.triggered.emit(self)

    activate = lambda self, *a: self.trigger()    # noqa: E731

    def shortcut(self): return QKeySequence(self._shortcuts[0]) if self._shortcuts else QKeySequence()
    def shortcuts(self): return [QKeySequence(s) for s in self._shortcuts]

    def setShortcut(self, s):
        s = QKeySequence(s) if not isinstance(s, QKeySequence) else s
        self._shortcuts = [s] if not s.isEmpty() else []
        self._changed()

    def setShortcuts(self, lst):
        if not isinstance(lst, (list, tuple)):
            lst = QKeySequence.keyBindings(lst)
        self._shortcuts = [QKeySequence(s) for s in lst if not QKeySequence(s).isEmpty()]
        self._changed()

    def setShortcutContext(self, c): self._ctx = c
    def shortcutContext(self): return self._ctx
    def setAutoRepeat(self, b): self._auto_repeat = bool(b)
    def data(self): return self._data
    def setData(self, d): self._data = d
    def toolTip(self): return self._tooltip or self._text.replace("&", "")
    def setToolTip(self, t): self._tooltip = str(t); self._changed()
    def statusTip(self): return self._status
    def setStatusTip(self, t): self._status = str(t)
    def whatsThis(self): return ""
    def setWhatsThis(self, t): pass
    def menu(self): return self._menu
    def setMenu(self, m): self._menu = m; self._changed()
    def isSeparator(self): return self._sep
    def setSeparator(self, b): self._sep = bool(b)
    def actionGroup(self): return self._group
    def setActionGroup(self, g):
        if g is not None:
            g.addAction(self)
    def font(self): return QFont(self._font) if self._font else QFont()
    def setFont(self, f): self._font = QFont(f); self._changed()
    def setMenuRole(self, *a): pass
    def setPriority(self, *a): pass
    def setIconVisibleInMenu(self, *a): pass
    def setShortcutVisibleInContextMenu(self, *a): pass
    def priority(self): return 0
    def associatedWidgets(self): return []
    def associatedObjects(self): return []

    def _changed(self):
        self.changed.emit()


QAction.MenuRole = QAction.Priority = QAction


class QActionGroup(QObject):
    triggered = Signal(object)
    hovered = Signal(object)
    ExclusionPolicy = None
    None_, Exclusive, ExclusiveOptional = 0, 1, 2

    def __init__(self, parent=None):
        super().__init__(parent)
        self._actions = []
        self._exclusive = True
        self._enabled = True
        self._visible = True

    def addAction(self, a, *rest):
        if isinstance(a, str):
            a = QAction(a, self)
        if a not in self._actions:
            self._actions.append(a)
        a._group = self
        if a._checked and self._exclusive:
            for o in self._actions:
                if o is not a and o._checked:
                    o._checked = False
        return a

    def removeAction(self, a):
        if a in self._actions:
            self._actions.remove(a)
            a._group = None

    def actions(self): return list(self._actions)
    def checkedAction(self): return next((a for a in self._actions if a._checked), None)
    def setExclusive(self, b): self._exclusive = bool(b)
    def isExclusive(self): return self._exclusive
    def setExclusionPolicy(self, p): self._exclusive = int(p) != 0
    def setEnabled(self, b): self._enabled = bool(b)
    def isEnabled(self): return self._enabled
    def setVisible(self, b):
        self._visible = bool(b)
        for a in self._actions:
            a.setVisible(b)


QActionGroup.ExclusionPolicy = QActionGroup


class QShortcut(QObject):
    activated = Signal()
    activatedAmbiguously = Signal()

    def __init__(self, key=None, parent=None, member=None, *a, **k):
        if isinstance(key, QObject) and parent is None:
            key, parent = None, key
        super().__init__(parent)
        self._key = QKeySequence(key) if key is not None else QKeySequence()
        self._enabled = True
        self._ctx = Qt.WindowShortcut
        self._auto_repeat = True
        if callable(member):
            self.activated.connect(member)
        if "activated" in k:
            self.activated.connect(k["activated"])
        from . import bridge
        bridge.register_shortcut(self)

    def setKey(self, k): self._key = QKeySequence(k)
    def key(self): return self._key
    def setEnabled(self, b): self._enabled = bool(b)
    def isEnabled(self): return self._enabled
    def setContext(self, c): self._ctx = c
    def context(self): return self._ctx
    def setAutoRepeat(self, b): self._auto_repeat = bool(b)
    def parentWidget(self): return self._parent


class QCursor:
    def __init__(self, shape=0, *a):
        self._shape = shape._shape if isinstance(shape, QCursor) else (int(shape) if not isinstance(shape, QPixmap) else 0)

    def shape(self): return Flag(self._shape)
    def setShape(self, s): self._shape = int(s)

    @staticmethod
    def pos(*a):
        from . import bridge
        return QPoint(*bridge.mouse_global())

    @staticmethod
    def setPos(*a): pass


class QValidator(QObject):
    Invalid, Intermediate, Acceptable = 0, 1, 2
    State = None

    def validate(self, s, pos): return (QValidator.Acceptable, s, pos)
    def fixup(self, s): return s


QValidator.State = QValidator


class QIntValidator(QValidator):
    def __init__(self, *a):
        super().__init__(a[-1] if a and isinstance(a[-1], QObject) else None)
        nums = [x for x in a if isinstance(x, (int, float)) and not isinstance(x, bool)]
        self._lo, self._hi = (nums[0], nums[1]) if len(nums) >= 2 else (-2 ** 31, 2 ** 31 - 1)

    def setRange(self, lo, hi): self._lo, self._hi = lo, hi
    def setBottom(self, v): self._lo = v
    def setTop(self, v): self._hi = v

    def validate(self, s, pos):
        if s in ("", "-", "+"):
            return (QValidator.Intermediate, s, pos)
        try:
            v = int(s)
        except ValueError:
            return (QValidator.Invalid, s, pos)
        return (QValidator.Acceptable if self._lo <= v <= self._hi else QValidator.Intermediate, s, pos)


class QDoubleValidator(QValidator):
    StandardNotation, ScientificNotation = 0, 1

    def __init__(self, *a):
        super().__init__(a[-1] if a and isinstance(a[-1], QObject) else None)
        nums = [x for x in a if isinstance(x, (int, float)) and not isinstance(x, bool)]
        self._lo, self._hi = (nums[0], nums[1]) if len(nums) >= 2 else (-1e308, 1e308)

    def setRange(self, lo, hi, *a): self._lo, self._hi = lo, hi
    def setBottom(self, v): self._lo = v
    def setTop(self, v): self._hi = v
    def setDecimals(self, d): pass
    def setNotation(self, n): pass
    def setLocale(self, *a): pass

    def validate(self, s, pos):
        if s in ("", "-", "+", ".", "-."):
            return (QValidator.Intermediate, s, pos)
        try:
            v = float(s)
        except ValueError:
            return (QValidator.Invalid, s, pos)
        return (QValidator.Acceptable if self._lo <= v <= self._hi else QValidator.Intermediate, s, pos)


class QRegularExpressionValidator(QValidator):
    def __init__(self, rx=None, parent=None):
        super().__init__(parent)
        import re
        pat = getattr(rx, "_re", None)
        self._re = pat if pat is not None else re.compile(str(rx or ".*"))

    def validate(self, s, pos):
        return (QValidator.Acceptable if self._re.fullmatch(s) else QValidator.Intermediate, s, pos)


class QSurfaceFormat:
    CoreProfile, CompatibilityProfile, NoProfile = 1, 2, 0
    DoubleBuffer = 2
    _default = None

    def __init__(self, *a): pass
    def __getattr__(self, n):
        if n.startswith("set"):
            return lambda *a, **k: None
        raise AttributeError(n)
    @staticmethod
    def setDefaultFormat(f): QSurfaceFormat._default = f
    @staticmethod
    def defaultFormat(): return QSurfaceFormat()
    def samples(self): return 4
    def depthBufferSize(self): return 24


class QOpenGLContext:
    @staticmethod
    def currentContext(): return None


class QScreen(QObject):
    def geometry(self):
        from . import bridge
        w, h = bridge.screen_size()
        return QRect(0, 0, w, h)

    availableGeometry = geometry
    virtualGeometry = geometry

    def size(self): return self.geometry().size()
    def availableSize(self): return self.geometry().size()
    def devicePixelRatio(self):
        from . import bridge
        return bridge.dpr()
    def logicalDotsPerInch(self): return 96.0
    def physicalDotsPerInch(self): return 96.0
    def name(self): return "browser"
    def refreshRate(self): return 60.0
    def grabWindow(self, *a): return QPixmap()


_SCREEN = None


class QClipboard(QObject):
    dataChanged = Signal()
    Clipboard, Selection = 0, 1
    Mode = None

    def __init__(self):
        super().__init__()
        self._text = ""
        self._mime = None

    def setText(self, t, *a):
        self._text = str(t)
        from . import bridge
        bridge.send_command("clipboard", self._text)
        self.dataChanged.emit()

    def text(self, *a):
        return self._text

    def setMimeData(self, m, *a):
        self._mime = m
        if m is not None and m.hasText():
            self.setText(m.text())

    def mimeData(self, *a):
        from .core import QMimeData
        if self._mime is not None:
            return self._mime
        m = QMimeData()
        if self._text:
            m.setText(self._text)
        return m

    def clear(self, *a): self._text = ""; self._mime = None
    def setImage(self, *a): pass
    def setPixmap(self, *a): pass
    def image(self, *a): return QImage()
    def pixmap(self, *a): return QPixmap()


QClipboard.Mode = QClipboard
_CLIP = None


class QDesktopServices:
    @staticmethod
    def openUrl(url):
        from . import bridge
        bridge.send_command("openUrl", str(url))
        return True


class QStandardItem:
    def __init__(self, *a):
        self._text = ""
        self._icon = QIcon()
        self._data = {}
        self._rows = []
        self._parent = None
        self._flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        self._enabled = True
        for x in a:
            if isinstance(x, str):
                self._text = x
            elif isinstance(x, QIcon):
                self._icon = x

    def text(self): return self._text
    def setText(self, t): self._text = str(t)
    def icon(self): return self._icon
    def setIcon(self, i): self._icon = i
    def data(self, role=Qt.UserRole + 1): return self._data.get(int(role))
    def setData(self, v, role=Qt.UserRole + 1): self._data[int(role)] = v
    def setFlags(self, f): self._flags = f
    def flags(self): return self._flags
    def setEnabled(self, b): self._enabled = bool(b)
    def isEnabled(self): return self._enabled
    def setSelectable(self, b): pass
    def setEditable(self, b): pass
    def setToolTip(self, t): self._data[int(Qt.ToolTipRole)] = t
    def setFont(self, f): self._data[int(Qt.FontRole)] = f
    def setForeground(self, b): self._data[int(Qt.ForegroundRole)] = b
    def setBackground(self, b): self._data[int(Qt.BackgroundRole)] = b
    def setCheckable(self, b): pass
    def setCheckState(self, s): self._data[int(Qt.CheckStateRole)] = s
    def checkState(self): return self._data.get(int(Qt.CheckStateRole), Qt.Unchecked)
    def appendRow(self, it):
        it._parent = self
        self._rows.append(it)
    def rowCount(self): return len(self._rows)
    def child(self, r, c=0): return self._rows[r] if 0 <= r < len(self._rows) else None
    def parent(self): return self._parent
    def row(self): return self._parent._rows.index(self) if self._parent else 0


class QStandardItemModel(QObject):
    def __init__(self, *a):
        super().__init__(a[-1] if a and isinstance(a[-1], QObject) else None)
        self._root = QStandardItem()

    def appendRow(self, it): self._root.appendRow(it)
    def item(self, r, c=0): return self._root.child(r)
    def rowCount(self, *a): return self._root.rowCount()
    def clear(self): self._root = QStandardItem()
    def invisibleRootItem(self): return self._root
    def index(self, r, c=0, *a):
        from .core import QModelIndex
        return QModelIndex(r, c, self.item(r), self)
    def itemFromIndex(self, idx): return idx.internalPointer()
    def setRowCount(self, n): self._root._rows = self._root._rows[:n]
    def removeRow(self, r, *a):
        if 0 <= r < self._root.rowCount():
            del self._root._rows[r]


class QTextDocument(QObject):
    def __init__(self, *a):
        super().__init__()
        self._html = ""
        self._w = -1

    def setHtml(self, h): self._html = str(h)
    def toHtml(self): return self._html
    def setPlainText(self, t): self._html = str(t)
    def toPlainText(self):
        import re
        return re.sub(r"<[^>]+>", "", self._html)
    def setTextWidth(self, w): self._w = w
    def setDefaultFont(self, f): pass
    def setDocumentMargin(self, m): pass
    def setDefaultStyleSheet(self, s): pass
    def idealWidth(self): return measure_text(self.toPlainText(), QFont())
    def size(self):
        n = max(1, len(self.toPlainText()) * 7 // max(1, int(self._w if self._w > 0 else 400)) + 1)
        return QSizeF(self._w if self._w > 0 else self.idealWidth(), 17 * n)
    def drawContents(self, p, *a):
        p.drawText(QRectF(0, 0, self._w if self._w > 0 else 400, 1000), int(Qt.TextWordWrap), self.toPlainText())


class QTextCursor:
    End, Start = 11, 1
    MoveOperation = None

    def __init__(self, *a): pass
    def movePosition(self, *a): return True
    def insertText(self, *a): pass
    def setPosition(self, *a): pass
    def position(self): return 0
    def select(self, *a): pass
    def selectedText(self): return ""
    def hasSelection(self): return False


QTextCursor.MoveOperation = QTextCursor


class QTextCharFormat:
    def __init__(self, *a): pass
    def __getattr__(self, n):
        if n.startswith("set"):
            return lambda *a: None
        raise AttributeError(n)


class QSyntaxHighlighter(QObject):
    def __init__(self, *a): super().__init__()
    def setFormat(self, *a): pass
    def rehighlight(self): pass


class QPageSize:
    A4, A3, A2, A1, A0, Letter, Legal, Tabloid, Custom = 0, 8, 7, 6, 5, 2, 3, 29, 30
    Millimeter, Point, Inch = 0, 1, 2
    PageSizeId = Unit = None

    def __init__(self, *a):
        self._a = a

    def size(self, unit=0):
        sizes = {0: (210, 297), 8: (297, 420), 7: (420, 594), 6: (594, 841), 5: (841, 1189), 2: (215.9, 279.4),
                 3: (215.9, 355.6), 29: (279.4, 431.8)}
        if self._a and isinstance(self._a[0], QSizeF):
            return self._a[0]
        return QSizeF(*sizes.get(int(self._a[0]) if self._a else 0, (210, 297)))

    def id(self): return int(self._a[0]) if self._a and isinstance(self._a[0], int) else 30


QPageSize.PageSizeId = QPageSize.Unit = QPageSize


class QPageLayout:
    Portrait, Landscape = 0, 1
    Millimeter, Point = 0, 1
    Orientation = Unit = None

    def __init__(self, *a):
        self._size = a[0] if a else QPageSize(0)
        self._orient = a[1] if len(a) > 1 else 0

    def pageSize(self): return self._size
    def orientation(self): return self._orient
    def setOrientation(self, o): self._orient = o


QPageLayout.Orientation = QPageLayout.Unit = QPageLayout


class QPdfWriter(QObject):
    """PDF pages drawn with QPainter: the ops are kept and turned into a PDF by the page (pdf.js)."""

    def __init__(self, path):
        super().__init__()
        self._path = str(path)
        self._pages = [[]]
        self._size = QSizeF(210, 297)
        self._res = 1200
        self._landscape = False
        self._title = ""
        from . import bridge
        bridge.register_pdf(self)

    def setPageSize(self, s):
        self._size = s.size(0) if isinstance(s, QPageSize) else s
        return True

    def setPageOrientation(self, o):
        self._landscape = int(o) == 1
        return True

    def setPageLayout(self, lay):
        self.setPageSize(lay.pageSize())
        self.setPageOrientation(lay.orientation())
        return True

    def setPageMargins(self, *a): return True
    def setResolution(self, r): self._res = int(r)
    def resolution(self): return self._res
    def setTitle(self, t): self._title = str(t)
    def setCreator(self, t): pass

    def _mm(self):
        w, h = self._size.width(), self._size.height()
        return (h, w) if self._landscape and w < h else (w, h)

    def width(self): return int(self._mm()[0] / 25.4 * self._res)
    def height(self): return int(self._mm()[1] / 25.4 * self._res)
    def pageLayout(self): return QPageLayout(QPageSize(self._size), 1 if self._landscape else 0)
    def logicalDpiX(self): return self._res
    def logicalDpiY(self): return self._res
    def physicalDpiX(self): return self._res
    def devicePixelRatio(self): return 1

    def newPage(self):
        self._pages.append([])
        for p in list(getattr(self, "_painters", [])):
            p.ops = self._pages[-1]
        return True

    def _paint_ops(self):
        return self._pages[-1]


class QPagedPaintDevice(QObject):
    pass


class _GuiAppMeta(type):
    def __getattr__(cls, name):
        # QGuiApplication.screenAt(), .primaryScreen(), .clipboard() …: the one application object has them all
        from .widgets import QApplication
        return getattr(QApplication, name)

    def __instancecheck__(cls, obj):
        from .widgets import QApplication
        return isinstance(obj, QApplication)


class QGuiApplication(metaclass=_GuiAppMeta):
    """The application object's GUI side (QApplication adds the widgets): its class methods are QApplication's."""


# ============================================================================================ input events
class QInputEvent(_EventBase):
    def __init__(self, t, mods=0):
        super().__init__(t)
        self._mods = Flag(int(mods))

    def modifiers(self): return self._mods
    def timestamp(self): return 0
    def device(self): return None
    def pointingDevice(self): return None


class QMouseEvent(QInputEvent):
    def __init__(self, t, pos=None, *a, **k):
        # QMouseEvent(type, localPos, [scenePos,] globalPos, button, buttons, modifiers)
        rest = [x for x in a]
        pts = [p for p in rest if isinstance(p, (QPointF, QPoint))]
        ints = [x for x in rest if not isinstance(x, (QPointF, QPoint))]
        super().__init__(t, ints[2] if len(ints) > 2 else 0)
        self._pos = QPointF(pos) if pos is not None else QPointF()
        self._gpos = QPointF(pts[-1]) if pts else QPointF(self._pos)
        self._button = Flag(int(ints[0])) if ints else Qt.NoButton
        self._buttons = Flag(int(ints[1])) if len(ints) > 1 else Qt.NoButton

    def position(self): return QPointF(self._pos)
    def pos(self): return self._pos.toPoint()
    def localPos(self): return QPointF(self._pos)
    def scenePosition(self): return QPointF(self._pos)
    def globalPosition(self): return QPointF(self._gpos)
    def globalPos(self): return self._gpos.toPoint()
    def windowPos(self): return QPointF(self._pos)
    def x(self): return int(self._pos.x())
    def y(self): return int(self._pos.y())
    def globalX(self): return int(self._gpos.x())
    def globalY(self): return int(self._gpos.y())
    def button(self): return self._button
    def buttons(self): return self._buttons
    def source(self): return 0
    def flags(self): return 0


class QHoverEvent(QMouseEvent):
    def oldPos(self): return self._pos.toPoint()
    def oldPosF(self): return QPointF(self._pos)


class QEnterEvent(QMouseEvent):
    pass


class QWheelEvent(QInputEvent):
    def __init__(self, pos=None, gpos=None, pixel=None, angle=None, buttons=0, mods=0, *a):
        super().__init__(QEvent.Wheel, mods)
        self._pos = QPointF(pos) if pos is not None else QPointF()
        self._gpos = QPointF(gpos) if gpos is not None else QPointF(self._pos)
        self._pixel = QPoint(pixel) if pixel is not None else QPoint()
        self._angle = QPoint(angle) if angle is not None else QPoint()
        self._buttons = Flag(int(buttons))

    def position(self): return QPointF(self._pos)
    def pos(self): return self._pos.toPoint()
    def globalPosition(self): return QPointF(self._gpos)
    def globalPos(self): return self._gpos.toPoint()
    def angleDelta(self): return QPoint(self._angle)
    def pixelDelta(self): return QPoint(self._pixel)
    def buttons(self): return self._buttons
    def phase(self): return 0
    def inverted(self): return False
    def source(self): return 0
    def x(self): return int(self._pos.x())
    def y(self): return int(self._pos.y())


class QKeyEvent(QInputEvent):
    def __init__(self, t, key=0, mods=0, text="", autorep=False, count=1):
        super().__init__(t, mods)
        self._key = Flag(int(key))
        self._text = str(text)
        self._auto = bool(autorep)

    def key(self): return self._key
    def text(self): return self._text
    def isAutoRepeat(self): return self._auto
    def count(self): return 1
    def nativeVirtualKey(self): return 0
    def nativeScanCode(self): return 0
    def nativeModifiers(self): return 0
    def keyCombination(self): return QKeyCombination(int(self._mods), int(self._key))

    def matches(self, std):
        seq = QKeySequence(std)
        return bool(seq._keys) and seq._keys[0] == (int(self._mods) & 0x7E000000) | int(self._key)


class QFocusEvent(_EventBase):
    def __init__(self, t, reason=7):
        super().__init__(t)
        self._reason = Flag(int(reason))

    def reason(self): return self._reason
    def gotFocus(self): return self._t == QEvent.FocusIn
    def lostFocus(self): return self._t == QEvent.FocusOut


class QPaintEvent(_EventBase):
    def __init__(self, rect=None):
        super().__init__(QEvent.Paint)
        self._r = rect if rect is not None else QRect()

    def rect(self): return QRect(self._r)
    def region(self): return QRegion(self._r)


class QResizeEvent(_EventBase):
    def __init__(self, size, old):
        super().__init__(QEvent.Resize)
        self._s, self._o = size, old

    def size(self): return QSize(self._s)
    def oldSize(self): return QSize(self._o)


class QMoveEvent(_EventBase):
    def __init__(self, pos, old):
        super().__init__(QEvent.Move)
        self._p, self._o = pos, old

    def pos(self): return self._p
    def oldPos(self): return self._o


class QCloseEvent(_EventBase):
    def __init__(self):
        super().__init__(QEvent.Close)


class QShowEvent(_EventBase):
    def __init__(self):
        super().__init__(QEvent.Show)


class QHideEvent(_EventBase):
    def __init__(self):
        super().__init__(QEvent.Hide)


class QContextMenuEvent(QInputEvent):
    Mouse, Keyboard, Other = 0, 1, 2

    def __init__(self, reason, pos, gpos=None, mods=0):
        super().__init__(QEvent.ContextMenu, mods)
        self._pos = QPoint(pos)
        self._gpos = QPoint(gpos) if gpos is not None else QPoint(pos)

    def pos(self): return QPoint(self._pos)
    def globalPos(self): return QPoint(self._gpos)
    def x(self): return self._pos.x()
    def y(self): return self._pos.y()
    def globalX(self): return self._gpos.x()
    def globalY(self): return self._gpos.y()
    def reason(self): return 0


class QHelpEvent(_EventBase):
    def __init__(self, t, pos, gpos):
        super().__init__(t)
        self._pos, self._gpos = QPoint(pos), QPoint(gpos)

    def pos(self): return self._pos
    def globalPos(self): return self._gpos
    def x(self): return self._pos.x()
    def y(self): return self._pos.y()


class QNativeGestureEvent(QInputEvent):
    def __init__(self, gtype, pos, value):
        super().__init__(QEvent.NativeGesture)
        self._g, self._p, self._v = gtype, QPointF(pos), float(value)

    def gestureType(self): return self._g
    def value(self): return self._v
    def position(self): return QPointF(self._p)
    def pos(self): return self._p.toPoint()
    def globalPosition(self): return QPointF(self._p)


class QDropEvent(_EventBase):
    def __init__(self, t, pos, mime):
        super().__init__(t)
        self._pos, self._mime = QPointF(pos), mime

    def mimeData(self): return self._mime
    def position(self): return QPointF(self._pos)
    def pos(self): return self._pos.toPoint()
    def acceptProposedAction(self): self.accept()
    def setDropAction(self, *a): pass
    def dropAction(self): return Qt.CopyAction
    def proposedAction(self): return Qt.CopyAction
    def source(self): return None
    def keyboardModifiers(self): return Qt.NoModifier
    def modifiers(self): return Qt.NoModifier


class QDragEnterEvent(QDropEvent):
    pass


class QDragMoveEvent(QDropEvent):
    pass


class QDragLeaveEvent(_EventBase):
    def __init__(self):
        super().__init__(QEvent.DragLeave)


class QDrag(QObject):
    def __init__(self, src):
        super().__init__(src)
        self._mime = None

    def setMimeData(self, m): self._mime = m
    def mimeData(self): return self._mime
    def setPixmap(self, *a): pass
    def setHotSpot(self, *a): pass
    def exec(self, *a):
        missing("QDrag.exec (drag and drop between widgets)")
        return Qt.IgnoreAction
    exec_ = exec


class QInputMethodEvent(_EventBase):
    pass


class QTouchEvent(_EventBase):
    pass


class QStatusTipEvent(_EventBase):
    def __init__(self, tip=""):
        super().__init__(112)
        self._tip = tip

    def tip(self): return self._tip


class QWindowStateChangeEvent(_EventBase):
    def oldState(self): return Qt.WindowNoState


class QActionEvent(_EventBase):
    def __init__(self, t, action, before=None):
        super().__init__(t)
        self._a = action

    def action(self): return self._a


class QWindow(QObject):
    def screen(self):
        from . import widgets
        return widgets.QApplication.primaryScreen()

    def devicePixelRatio(self):
        from . import bridge
        return bridge.dpr()

    def setTitle(self, *a): pass
    def requestActivate(self): pass
    def winId(self): return 1


class QColorSpace:
    SRgb = 1

    def __init__(self, *a): pass
