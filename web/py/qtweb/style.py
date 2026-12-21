"""QStyle for FreeShape in a browser: style options, standard icons and metrics, graphics effects, and Qt's
drawing of item-view rows (background, check box, icon, text) as the stylesheet says — what delegates call."""
from __future__ import annotations

from . import bridge, qss
from .core import Qt, Flag, EnumNS, QObject, Signal, QPoint, QPointF, QRect, QRectF, QSize, QSizeF
from .gui import (QColor, QPen, QBrush, QFont, QFontMetrics, QFontMetricsF, QIcon, QPixmap, QPainter, QPalette,
                  QPainterPath, QPolygonF)


class QStyle(QObject):
    # states
    State_None, State_Enabled, State_Raised, State_Sunken, State_Off, State_NoChange, State_On = 0, 1, 2, 4, 8, 16, 32
    State_DownArrow, State_Horizontal, State_HasFocus, State_Top, State_Bottom, State_FocusAtBorder = 64, 128, 256, 512, 1024, 2048
    State_AutoRaise, State_MouseOver, State_UpArrow, State_Selected, State_Active, State_Window = 4096, 8192, 16384, 32768, 65536, 131072
    State_Open, State_Children, State_Item, State_Sibling, State_Editing, State_KeyboardFocusChange = 262144, 524288, 1048576, 2097152, 4194304, 8388608
    State_ReadOnly, State_Small, State_Mini = 33554432, 67108864, 134217728
    StateFlag = None
    # primitives / controls / sub-elements (the ones FreeShape uses; others get made-up values)
    PE_PanelItemViewItem, PE_PanelItemViewRow, PE_FrameFocusRect, PE_IndicatorCheckBox, PE_IndicatorBranch = 44, 45, 3, 30, 27
    PE_Frame, PE_FrameLineEdit, PE_PanelButtonTool, PE_IndicatorArrowDown, PE_IndicatorArrowRight = 0, 6, 15, 19, 21
    PE_PanelLineEdit, PE_Widget, PE_IndicatorItemViewItemCheck = 37, 42, 33
    CE_ItemViewItem, CE_PushButton, CE_ToolButtonLabel, CE_MenuItem, CE_CheckBox, CE_RadioButton = 45, 0, 22, 14, 3, 6
    CE_PushButtonLabel, CE_HeaderSection, CE_Header, CE_ShapedFrame, CE_ToolButton = 2, 25, 24, 46, 23
    CC_ToolButton, CC_ComboBox, CC_SpinBox, CC_Slider, CC_ScrollBar = 3, 1, 0, 4, 2
    SE_ItemViewItemText, SE_ItemViewItemDecoration, SE_ItemViewItemCheckIndicator, SE_ItemViewItemFocusRect = 37, 36, 35, 38
    SE_CheckBoxIndicator, SE_LineEditContents, SE_PushButtonContents = 10, 25, 2
    PM_SmallIconSize, PM_LargeIconSize, PM_ToolBarIconSize, PM_ButtonIconSize, PM_ListViewIconSize = 41, 42, 25, 31, 47
    PM_IconViewIconSize, PM_TabBarIconSize, PM_MessageBoxIconSize, PM_ScrollBarExtent, PM_DefaultFrameWidth = 48, 51, 49, 9, 6
    PM_LayoutLeftMargin, PM_LayoutTopMargin, PM_LayoutRightMargin, PM_LayoutBottomMargin = 69, 70, 71, 72
    PM_LayoutHorizontalSpacing, PM_LayoutVerticalSpacing, PM_IndicatorWidth, PM_IndicatorHeight = 73, 74, 37, 38
    PM_FocusFrameHMargin, PM_FocusFrameVMargin, PM_TreeViewIndentation, PM_HeaderMargin, PM_ToolTipLabelFrameWidth = 75, 76, 81, 86, 77
    PM_MenuHMargin, PM_MenuVMargin, PM_MenuPanelWidth, PM_SplitterWidth, PM_TitleBarHeight, PM_SliderLength = 21, 22, 23, 16, 17, 18
    PM_ButtonMargin, PM_DialogButtonsSeparator, PM_TextCursorWidth, PM_ToolBarItemSpacing = 0, 39, 80, 26
    SH_ItemView_ActivateItemOnSingleClick, SH_ToolTip_WakeUpDelay, SH_ToolTip_FallAsleepDelay = 47, 82, 83
    SH_Menu_SubMenuPopupDelay, SH_DialogButtonLayout, SH_Widget_ShareActivation, SH_UnderlineShortcut = 8, 57, 60, 72
    SH_ComboBox_Popup, SH_ScrollBar_LeftClickAbsolutePosition, SH_ToolButtonStyle, SH_FormLayoutLabelAlignment = 68, 75, 104, 89
    SH_Menu_Scrollable, SH_ItemView_ShowDecorationSelected, SH_FormLayoutFieldGrowthPolicy = 30, 28, 90
    SP_TitleBarMenuButton, SP_TitleBarMinButton, SP_TitleBarMaxButton, SP_TitleBarCloseButton = 0, 1, 2, 3
    SP_MessageBoxInformation, SP_MessageBoxWarning, SP_MessageBoxCritical, SP_MessageBoxQuestion = 9, 10, 11, 12
    SP_DesktopIcon, SP_TrashIcon, SP_ComputerIcon, SP_DriveFDIcon, SP_DriveHDIcon, SP_DirOpenIcon = 13, 14, 15, 16, 17, 21
    SP_DirClosedIcon, SP_DirIcon, SP_FileIcon, SP_FileLinkIcon, SP_DialogOkButton, SP_DialogCancelButton = 22, 38, 24, 25, 40, 41
    SP_DialogHelpButton, SP_DialogOpenButton, SP_DialogSaveButton, SP_DialogCloseButton, SP_DialogApplyButton = 42, 43, 44, 45, 46
    SP_DialogResetButton, SP_DialogDiscardButton, SP_DialogYesButton, SP_DialogNoButton = 47, 48, 49, 50
    SP_ArrowUp, SP_ArrowDown, SP_ArrowLeft, SP_ArrowRight, SP_ArrowBack, SP_ArrowForward = 51, 52, 53, 54, 55, 56
    SP_BrowserReload, SP_BrowserStop, SP_MediaPlay, SP_MediaStop, SP_MediaPause, SP_FileDialogNewFolder = 58, 59, 60, 61, 62, 31
    SP_LineEditClearButton, SP_DialogResetButton_, SP_ToolBarHorizontalExtensionButton = 70, 47, 26
    SP_BrowserReload_, SP_FileDialogDetailedView, SP_FileDialogListView, SP_FileDialogBack, SP_FileDialogToParent = 58, 34, 35, 36, 30
    SP_DialogNoButton_, SP_DialogYesToAllButton, SP_VistaShield, SP_CommandLink, SP_MediaVolume = 50, 71, 64, 65, 66
    PrimitiveElement = ControlElement = ComplexControl = SubElement = PixelMetric = StyleHint = StandardPixmap = None
    SubControl = ContentsType = None
    SC_None, SC_ToolButton, SC_ToolButtonMenu, SC_All = 0, 1, 2, 0xFFFFFFFF
    CT_PushButton, CT_ToolButton, CT_ItemViewItem, CT_LineEdit, CT_ComboBox = 0, 6, 25, 14, 8

    def __init__(self, *a):
        super().__init__()

    def name(self): return "fusion"

    # -- metrics and hints
    def pixelMetric(self, m, opt=None, w=None):
        m = int(m)
        return {41: 16, 42: 32, 25: 24, 31: 16, 47: 16, 48: 32, 51: 16, 49: 32, 9: 10, 6: 1, 69: 9, 70: 9, 71: 9,
                72: 9, 73: 6, 74: 6, 37: 14, 38: 14, 75: 2, 76: 1, 81: 20, 86: 4, 77: 1, 21: 4, 22: 4, 23: 1,
                16: 5, 17: 24, 18: 14, 0: 6, 39: 6, 80: 1, 26: 2}.get(m, 0)

    def styleHint(self, h, opt=None, w=None, ret=None):
        h = int(h)
        return {82: 700, 83: 2000, 8: 200, 47: 0, 28: 1}.get(h, 0)

    def layoutSpacing(self, *a): return 6
    def combinedLayoutSpacing(self, *a): return 6

    # -- standard icons
    def standardIcon(self, sp, opt=None, w=None):
        return _standard_icon(int(sp))

    def standardPixmap(self, sp, opt=None, w=None):
        return _standard_icon(int(sp)).pixmap(16, 16)

    def standardPalette(self):
        from .widgets import QApplication
        return QApplication.palette()

    def polish(self, *a): pass
    def unpolish(self, *a): pass
    def generatedIconPixmap(self, mode, pm, opt=None): return pm

    def sizeFromContents(self, ct, opt, size, w=None):
        if int(ct) == 25 and w is not None:
            d = qss.compute(w, "item")
            t, r, b, l = qss.box(d, "padding")
            return QSize(size.width() + int(l + r), size.height() + int(t + b))
        return QSize(size)

    def subElementRect(self, se, opt, w=None):
        r = QRect(opt.rect)
        se = int(se)
        if se in (37, 36, 35):
            parts = _item_layout(opt, w)
            return parts.get({37: "text", 36: "icon", 35: "check"}[se], r)
        return r

    def subControlRect(self, cc, opt, sc, w=None):
        return QRect(opt.rect)

    def hitTestComplexControl(self, *a): return 0

    def itemTextRect(self, fm, r, flags, enabled, text):
        return QRect(r)

    def itemPixmapRect(self, r, flags, pm):
        return QRect(r)

    def drawItemText(self, p, rect, flags, pal, enabled, text, role=None):
        p.drawText(rect, int(flags), text)

    def drawItemPixmap(self, p, rect, align, pm):
        p.drawPixmap(rect, pm)

    # -- drawing
    def drawPrimitive(self, pe, opt, p, w=None):
        pe = int(pe)
        if pe == 44:                                   # an item's background (hover / selected, as styled)
            _draw_item_background(opt, p, w)
        elif pe == 3:
            pass                                       # no focus rectangles (FreeShape's lists hide them)
        elif pe in (30, 33):
            _draw_check(p, QRect(opt.rect), getattr(opt, "checkState", 0) if pe == 33 else
                        (2 if int(opt.state) & 32 else 0))
        elif pe == 27:
            pass
        elif pe in (19, 21):
            _draw_arrow(p, QRect(opt.rect), "down" if pe == 19 else "right", opt)
        elif pe == 15:
            if int(opt.state) & (8192 | 4):
                p.fillRect(opt.rect, QColor(0, 0, 0, 20))

    def drawControl(self, ce, opt, p, w=None):
        ce = int(ce)
        if ce == 45:
            _draw_item(opt, p, w)
        elif ce == 22:
            if not opt.icon.isNull():
                opt.icon.paint(p, opt.rect)
            if opt.text:
                p.drawText(opt.rect, int(Qt.AlignCenter), opt.text)

    def drawComplexControl(self, cc, opt, p, w=None):
        pass


for _n in ("StateFlag", "PrimitiveElement", "ControlElement", "ComplexControl", "SubElement", "PixelMetric",
           "StyleHint", "StandardPixmap", "SubControl", "ContentsType"):
    setattr(QStyle, _n, QStyle)


class QCommonStyle(QStyle):
    pass


class QProxyStyle(QCommonStyle):
    def __init__(self, base=None):
        super().__init__()
        self._base = base if isinstance(base, QStyle) else QCommonStyle()

    def baseStyle(self): return self._base
    def setBaseStyle(self, s): self._base = s


class QStyleFactory:
    @staticmethod
    def create(name): return QCommonStyle()
    @staticmethod
    def keys(): return ["Fusion", "Windows"]


# ============================================================================================ style options
class QStyleOption:
    SO_Default, SO_FocusRect, SO_Button, SO_Tab, SO_MenuItem, SO_Frame, SO_ProgressBar, SO_ToolBox = range(8)
    SO_ViewItem = 10
    Version = 1
    Type = 0

    def __init__(self, other=None, *a):
        self.rect = QRect()
        self.state = Flag(QStyle.State_Enabled)
        self.palette = QPalette()
        self.fontMetrics = QFontMetrics(QFont())
        self.direction = Qt.LeftToRight
        self.styleObject = None
        if isinstance(other, QStyleOption):
            self.__dict__.update({k: v for k, v in other.__dict__.items()})
            self.rect = QRect(other.rect)

    def initFrom(self, w):
        self.rect = w.rect()
        st = QStyle.State_Enabled if w.isEnabled() else 0
        st |= QStyle.State_Active
        if w.hasFocus():
            st |= QStyle.State_HasFocus
        self.state = Flag(st)
        self.palette = w.palette()
        self.fontMetrics = w.fontMetrics()
        self.styleObject = w

    def init(self, w):
        self.initFrom(w)


class QStyleOptionViewItem(QStyleOption):
    Invalid, Beginning, Middle, End, OnlyOne = 0, 1, 2, 3, 4
    None_, WrapText, Alternate, HasCheckIndicator, HasDisplay, HasDecoration = 0, 1, 2, 4, 8, 16
    Left, Right, Top, Bottom = 0, 1, 2, 3
    Position = ViewItemFeature = ViewItemPosition = None

    def __init__(self, other=None, *a):
        self.text = ""
        self.icon = QIcon()
        self.decorationSize = QSize(16, 16)
        self.decorationAlignment = Flag(int(Qt.AlignCenter))
        self.decorationPosition = 0
        self.displayAlignment = Flag(int(Qt.AlignLeft | Qt.AlignVCenter))
        self.textElideMode = Qt.ElideRight
        self.features = Flag(0)
        self.checkState = Flag(0)
        self.font = QFont()
        self.index = None
        self.widget = None
        self.backgroundBrush = QBrush()
        self.viewItemPosition = 0
        self.showDecorationSelected = False
        self.locale = None
        super().__init__(other, *a)


QStyleOptionViewItem.Position = QStyleOptionViewItem.ViewItemFeature = QStyleOptionViewItem.ViewItemPosition = QStyleOptionViewItem


class QStyleOptionButton(QStyleOption):
    None_, Flat, HasMenu, DefaultButton, AutoDefaultButton, CommandLinkButton = 0, 1, 2, 4, 8, 16

    def __init__(self, other=None):
        self.text = ""
        self.icon = QIcon()
        self.iconSize = QSize(16, 16)
        self.features = Flag(0)
        super().__init__(other)


class QStyleOptionToolButton(QStyleOption):
    def __init__(self, other=None):
        self.text = ""
        self.icon = QIcon()
        self.iconSize = QSize(16, 16)
        self.toolButtonStyle = Qt.ToolButtonIconOnly
        self.arrowType = Qt.NoArrow
        self.features = Flag(0)
        self.subControls = Flag(0)
        self.activeSubControls = Flag(0)
        self.font = QFont()
        self.pos = QPoint()
        super().__init__(other)


class QStyleOptionFrame(QStyleOption):
    def __init__(self, other=None):
        self.lineWidth = 1
        self.midLineWidth = 0
        self.features = Flag(0)
        self.frameShape = 0
        super().__init__(other)


class QStyleOptionComplex(QStyleOption):
    def __init__(self, other=None):
        self.subControls = Flag(0)
        self.activeSubControls = Flag(0)
        super().__init__(other)


class QStyleOptionSlider(QStyleOptionComplex):
    def __init__(self, other=None):
        self.minimum = 0
        self.maximum = 100
        self.sliderPosition = 0
        self.sliderValue = 0
        self.orientation = Qt.Horizontal
        super().__init__(other)


class QStyleOptionHeader(QStyleOption):
    def __init__(self, other=None):
        self.text = ""
        self.section = 0
        self.icon = QIcon()
        self.textAlignment = Qt.AlignLeft
        super().__init__(other)


class QStyleOptionTab(QStyleOption):
    def __init__(self, other=None):
        self.text = ""
        self.icon = QIcon()
        self.shape = 0
        super().__init__(other)


class QStyleOptionMenuItem(QStyleOption):
    def __init__(self, other=None):
        self.text = ""
        self.icon = QIcon()
        self.menuItemType = 0
        super().__init__(other)


class QStyleOptionFocusRect(QStyleOption):
    pass


class QStyleOptionComboBox(QStyleOptionComplex):
    def __init__(self, other=None):
        self.currentText = ""
        self.currentIcon = QIcon()
        self.editable = False
        super().__init__(other)


class QStyleOptionSpinBox(QStyleOptionComplex):
    pass


class QStyleOptionProgressBar(QStyleOption):
    def __init__(self, other=None):
        self.minimum = 0
        self.maximum = 100
        self.progress = 0
        self.text = ""
        super().__init__(other)


class QStyleOptionGraphicsItem(QStyleOption):
    pass


class QStylePainter(QPainter):
    def __init__(self, w=None):
        super().__init__(w)
        self._w = w

    def drawControl(self, ce, opt):
        self._w.style().drawControl(ce, opt, self, self._w)

    def drawPrimitive(self, pe, opt):
        self._w.style().drawPrimitive(pe, opt, self, self._w)

    def drawComplexControl(self, cc, opt):
        self._w.style().drawComplexControl(cc, opt, self, self._w)

    def drawItemText(self, *a):
        pass

    def drawItemPixmap(self, rect, align, pm):
        self.drawPixmap(rect, pm)


# ============================================================================================ graphics effects
class QGraphicsEffect(QObject):
    enabledChanged = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._owner = None
        self._enabled = True

    def setEnabled(self, b):
        self._enabled = bool(b)
        self._resend()

    def isEnabled(self): return self._enabled

    def _resend(self):
        if self._owner is not None:
            bridge.set_prop(self._owner._nid, "effect", self._css())

    def _css(self): return None
    def update(self): self._resend()


class QGraphicsDropShadowEffect(QGraphicsEffect):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._blur = 1.0
        self._off = QPointF(8, 8)
        self._color = QColor(63, 63, 63, 180)

    def setBlurRadius(self, r): self._blur = float(r); self._resend()
    def blurRadius(self): return self._blur

    def setOffset(self, *a):
        self._off = a[0] if len(a) == 1 and isinstance(a[0], (QPointF, QPoint)) else \
            QPointF(a[0], a[1] if len(a) > 1 else a[0])
        self._resend()

    def offset(self): return QPointF(self._off)
    def setXOffset(self, x): self._off = QPointF(x, self._off.y()); self._resend()
    def setYOffset(self, y): self._off = QPointF(self._off.x(), y); self._resend()
    def setColor(self, c): self._color = QColor(c); self._resend()
    def color(self): return QColor(self._color)

    def _css(self):
        if not self._enabled:
            return None
        return {"shadow": f"{self._off.x():g}px {self._off.y():g}px {self._blur / 2:g}px {self._color.css()}"}


class QGraphicsOpacityEffect(QGraphicsEffect):
    opacityChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._op = 0.7

    def setOpacity(self, o):
        self._op = float(o)
        self.opacityChanged.emit(self._op)
        self._resend()

    def opacity(self): return self._op
    def setOpacityMask(self, *a): pass

    def _css(self):
        return {"opacity": self._op} if self._enabled else None


class QGraphicsBlurEffect(QGraphicsEffect):
    def setBlurRadius(self, r): self._r = float(r); self._resend()
    def _css(self): return {"blur": getattr(self, "_r", 5)} if self._enabled else None


class QGraphicsColorizeEffect(QGraphicsEffect):
    def setColor(self, c): pass
    def setStrength(self, s): pass


# ============================================================================================ item drawing
def _item_states(opt):
    st = int(opt.state)
    s = set()
    if st & QStyle.State_Selected:
        s.add("selected")
    if st & QStyle.State_MouseOver:
        s.add("hover")
    if not st & QStyle.State_Enabled:
        s.add("disabled")
    if st & QStyle.State_HasFocus:
        s.add("focus")
    if st & QStyle.State_Open:
        s.add("open")
    if st & QStyle.State_Children:
        s.add("has-children")
    if int(getattr(opt, "features", 0)) & 2:
        s.add("alternate")
    return s


def _item_style(opt, w):
    if w is None:
        return {}
    view = w
    return qss.compute(view, "item", _item_states(opt))


def _draw_item_background(opt, p, w):
    d = _item_style(opt, w)
    r = QRectF(opt.rect)
    t, rr, b, l = qss.box(d, "margin")
    r = r.adjusted(l, t, -rr, -b)
    bg = qss.color(d, "background")
    st = int(opt.state)
    if bg is None:
        if st & QStyle.State_Selected:
            bg = opt.palette.highlight().color().css() if opt.palette is not None else "#1f6fd1"
        elif opt.backgroundBrush is not None and opt.backgroundBrush.op() is not None:
            p.fillRect(r, opt.backgroundBrush)
            bg = None
    radius = qss.px(d.get("border-radius"), 0)
    bw, bc = qss.border(d)
    if bg and bg != "transparent":
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(bg))
        if radius:
            p.drawRoundedRect(r, radius, radius)
        else:
            p.drawRect(r)
        p.restore()
    if bw and bc:
        p.save()
        p.setPen(QPen(QColor(bc), bw))
        p.setBrush(Qt.NoBrush)
        rb = r.adjusted(bw / 2, bw / 2, -bw / 2, -bw / 2)
        if radius:
            p.drawRoundedRect(rb, radius, radius)
        else:
            p.drawRect(rb)
        p.restore()


def _item_layout(opt, w):
    """Where an item's check box, icon and text go (Qt's QCommonStyle layout, with the stylesheet's padding)."""
    d = _item_style(opt, w)
    r = QRect(opt.rect)
    t, rr, b, l = qss.box(d, "padding")
    mt, mr, mb, ml = qss.box(d, "margin")
    bw, _bc = qss.border(d)
    inner = QRect(int(r.x() + l + ml + bw), int(r.y() + t + mt + bw), int(r.width() - l - rr - ml - mr - 2 * bw),
                  int(r.height() - t - b - mt - mb - 2 * bw))
    x = inner.x()
    out = {}
    m = 3                       # Qt: PM_FocusFrameHMargin + 1 on each side of the check, the icon and the text
    feats = int(getattr(opt, "features", 0))
    if feats & 4:
        cs = 14
        out["check"] = QRect(x + m, inner.y() + (inner.height() - cs) // 2, cs, cs)
        x += cs + 2 * m
    has_icon = feats & 16 or (opt.icon is not None and not opt.icon.isNull())
    if has_icon:
        dw, dh = opt.decorationSize.width(), opt.decorationSize.height()
        out["icon"] = QRect(x + m, inner.y() + (inner.height() - dh) // 2, dw, dh)
        x += dw + 2 * m
    out["text"] = QRect(x, inner.y(), max(0, inner.right() + 1 - x), inner.height())   # (text drawn 3 px in)
    return out


def _draw_item(opt, p, w):
    _draw_item_background(opt, p, w)
    parts = _item_layout(opt, w)
    d = _item_style(opt, w)
    if "check" in parts:
        _draw_check(p, parts["check"], int(getattr(opt, "checkState", 0)))
    if "icon" in parts and opt.icon is not None and not opt.icon.isNull():
        mode = 1 if not int(opt.state) & QStyle.State_Enabled else 0
        pm = opt.icon.pixmap(QSize(parts["icon"].width() * 2, parts["icon"].height() * 2), mode)
        if not pm.isNull():
            p.drawPixmap(QRectF(parts["icon"]), pm)
    if opt.text:
        col = qss.color(d, "color")
        st = int(opt.state)
        if col is None:
            fg = getattr(opt, "_fg", None)
            if fg is not None:
                col = fg
            elif not st & QStyle.State_Enabled:
                col = opt.palette.color(QPalette.Disabled, QPalette.Text).css()
            elif st & QStyle.State_Selected and not qss.color(d, "background"):
                col = opt.palette.color(QPalette.HighlightedText).css()
            else:
                col = opt.palette.color(QPalette.Text).css() if not getattr(opt, "_textcol", None) else opt._textcol
        f = QFont(opt.font)
        if d.get("font-weight"):
            fw = d["font-weight"]
            f.setWeight(700 if fw == "bold" else 400 if fw == "normal" else int(qss.px(fw, 400)))
        if d.get("font-size"):
            f.setPixelSize(int(qss.px(d["font-size"], 13)))
        p.save()
        p.setFont(f)
        p.setPen(QColor(col))
        tr = parts["text"].adjusted(3, 0, -3, 0)            # Qt's text margin inside the text rect
        text = str(opt.text)
        align = int(opt.displayAlignment)
        if int(getattr(opt, "features", 0)) & 1:
            p.drawText(QRectF(tr), align | int(Qt.TextWordWrap), text)
        else:
            mode = int(opt.textElideMode)
            if mode != 3:
                text = QFontMetricsF(f).elidedText(text, mode, tr.width())
            p.drawText(QRectF(tr), align, text)
        p.restore()


def _draw_check(p, r, state):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    from . import qss as _q
    from .widgets import QApplication
    sheet_on = state == 2
    accent = "#1f6fd1"
    border = "#a9b1bb"
    try:
        import freeshape.ui.theme as th           # FreeShape's own colours when available
        accent, border = th.ACCENT, th.BORDER
        base = th.INPUT
    except Exception:
        base = "#ffffff"
    rf = QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5)
    p.setPen(QPen(QColor(accent if sheet_on else border), 1))
    p.setBrush(QColor(accent if sheet_on else base))
    p.drawRoundedRect(rf, 3, 3)
    if state == 2:
        p.setPen(QPen(QColor("white"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y, w, h = rf.x(), rf.y(), rf.width(), rf.height()
        p.drawPolyline(QPolygonF([QPointF(x + w * 0.22, y + h * 0.52), QPointF(x + w * 0.42, y + h * 0.72),
                                  QPointF(x + w * 0.78, y + h * 0.3)]))
    elif state == 1:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(accent))
        p.drawRect(rf.adjusted(3, 3, -3, -3))
    p.restore()


def _draw_arrow(p, r, kind, opt):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    c = r.center()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#6a737d"))
    if kind == "down":
        pts = [QPointF(c.x() - 4, c.y() - 2), QPointF(c.x() + 4, c.y() - 2), QPointF(c.x(), c.y() + 3)]
    else:
        pts = [QPointF(c.x() - 2, c.y() - 4), QPointF(c.x() + 3, c.y()), QPointF(c.x() - 2, c.y() + 4)]
    p.drawPolygon(QPolygonF(pts))
    p.restore()


def _draw_branch(p, r, expanded):
    """A tree's expand/collapse mark as the Windows style draws it: a thin chevron."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    cx, cy = r.x() + r.width() / 2 + 0.5, r.y() + r.height() / 2
    p.setPen(QPen(QColor("#404040"), 1.3, Qt.SolidLine, Qt.FlatCap, Qt.MiterJoin))
    p.setBrush(Qt.NoBrush)
    if expanded:
        pts = [QPointF(cx - 4, cy - 2), QPointF(cx, cy + 1.5), QPointF(cx + 4, cy - 2)]
    else:
        pts = [QPointF(cx - 1.5, cy - 4), QPointF(cx + 2, cy), QPointF(cx - 1.5, cy + 4)]
    p.drawPolyline(QPolygonF(pts))
    p.restore()


_STD_ICONS = {}


def _standard_icon(sp):
    """Simple drawn stand-ins for Qt's standard icons."""
    hit = _STD_ICONS.get(sp)
    if hit is not None:
        return hit
    pm = QPixmap(32, 32)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    ink = QColor("#3b4250")
    p.setPen(QPen(ink, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if sp in (9, 10, 11, 12):
        from .dialogs import _msg_icon
        pm = _msg_icon({9: 1, 10: 2, 11: 3, 12: 4}[sp], 16)
    elif sp in (51, 52, 53, 54, 55, 56):
        dirs = {51: (0, -1), 52: (0, 1), 53: (-1, 0), 54: (1, 0), 55: (-1, 0), 56: (1, 0)}
        dx, dy = dirs[sp]
        p.drawLine(QPointF(8 - dx * 5, 8 - dy * 5), QPointF(8 + dx * 5, 8 + dy * 5))
        p.drawLine(QPointF(8 + dx * 5, 8 + dy * 5), QPointF(8 + dx * 5 - (dx * 3 + dy * 3), 8 + dy * 5 - (dy * 3 + dx * 3)))
        p.drawLine(QPointF(8 + dx * 5, 8 + dy * 5), QPointF(8 + dx * 5 - (dx * 3 - dy * 3), 8 + dy * 5 - (dy * 3 - dx * 3)))
    elif sp in (3, 41, 45, 70, 59):
        p.drawLine(QPointF(4, 4), QPointF(12, 12))
        p.drawLine(QPointF(12, 4), QPointF(4, 12))
    elif sp in (40, 49, 46):
        p.drawPolyline(QPolygonF([QPointF(3, 8), QPointF(7, 12), QPointF(13, 4)]))
    elif sp in (21, 22, 38, 31):
        p.setBrush(QColor("#e8c26a"))
        p.drawRect(QRectF(2, 4, 12, 9))
    elif sp in (24, 25, 44, 43):
        p.drawRect(QRectF(4, 2, 8, 12))
    elif sp == 58:
        p.drawArc(QRectF(3, 3, 10, 10), 30 * 16, 300 * 16)
    elif sp == 14:
        p.drawRect(QRectF(4, 5, 8, 9))
        p.drawLine(QPointF(3, 4), QPointF(13, 4))
    else:
        p.drawEllipse(QRectF(3, 3, 10, 10))
    p.end()
    ic = QIcon(pm)
    _STD_ICONS[sp] = ic
    return ic
