"""Item views for FreeShape in a browser: QListWidget, QTreeWidget, QTableWidget (and their items), QHeaderView,
item delegates and selection models.

As in Qt, the view draws its rows itself (here into a canvas the page shows inside a scroll area), through the item
delegate and the style (style.py) as the stylesheet says, and handles the mouse and keys itself. So FreeShape's own
delegates (the feature list's eye) and its mouse handling on the view work unchanged.
"""
from __future__ import annotations

import time

from . import bridge, qss
from .core import (Qt, Flag, QObject, Signal, QPoint, QPointF, QRect, QRectF, QSize, QEvent, QModelIndex, missing,
                   QAbstractItemModel)
from .gui import (QColor, QBrush, QFont, QFontMetrics, QFontMetricsF, QIcon, QPixmap, QPainter, QPen, QPalette,
                  QPaintEvent, QMouseEvent, QKeyEvent)
from .widgets import QWidget, QApplication, QSizePolicy
from .controls import QAbstractScrollArea, QLineEdit, QScrollBar, native
from .style import QStyle, QStyleOptionViewItem, QStyleOptionHeader


# ============================================================================================ items
class QListWidgetItem:
    Type, UserType = 0, 1000
    ItemType = None

    def __init__(self, *a):
        self._data = {}
        self._flags = int(Qt.ItemIsSelectable | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsDragEnabled)
        self._view = None
        self._hidden = False
        self._selected = False
        self._hint = None
        self._type = 0
        for x in a:
            if isinstance(x, str):
                self._data[0] = x
            elif isinstance(x, QIcon):
                self._data[1] = x
            elif isinstance(x, QListWidget):
                self._view_pending = x
            elif isinstance(x, int) and not isinstance(x, bool):
                self._type = int(x)
        v = getattr(self, "_view_pending", None)
        if v is not None:
            v.addItem(self)

    def _changed(self, role=None):
        if self._view is not None:
            self._view._item_changed(self, role)

    def text(self): return str(self._data.get(0, "") or "")
    def setText(self, t): self._data[0] = str(t); self._changed(0)
    def icon(self): return self._data.get(1) or QIcon()
    def setIcon(self, i): self._data[1] = i; self._changed(1)
    def toolTip(self): return str(self._data.get(3, "") or "")
    def setToolTip(self, t): self._data[3] = str(t)
    def statusTip(self): return str(self._data.get(4, "") or "")
    def setStatusTip(self, t): self._data[4] = str(t)
    def whatsThis(self): return ""
    def setWhatsThis(self, t): pass
    def font(self): return self._data.get(6) or QFont()
    def setFont(self, f): self._data[6] = QFont(f); self._changed(6)
    def textAlignment(self): return self._data.get(7, int(Qt.AlignLeft | Qt.AlignVCenter))
    def setTextAlignment(self, a): self._data[7] = int(a); self._changed(7)
    def background(self): return self._data.get(8) or QBrush()
    def setBackground(self, b): self._data[8] = QBrush(b); self._changed(8)
    def foreground(self): return self._data.get(9) or QBrush()
    def setForeground(self, b): self._data[9] = QBrush(b); self._changed(9)
    def checkState(self): return Flag(int(self._data.get(10, 0) or 0))
    def setCheckState(self, s): self._data[10] = int(s); self._changed(10)
    def sizeHint(self): return self._hint or QSize(-1, -1)
    def setSizeHint(self, s): self._hint = QSize(s); self._changed(13)
    def flags(self): return Flag(self._flags)
    def setFlags(self, f): self._flags = int(f); self._changed()
    def isHidden(self): return self._hidden
    def setHidden(self, b): self._hidden = bool(b); self._changed()
    def isSelected(self): return self._selected
    def setSelected(self, b):
        if self._view is not None:
            self._view._set_selected(self, bool(b))
        else:
            self._selected = bool(b)
    def listWidget(self): return self._view
    def type(self): return self._type
    def clone(self):
        c = type(self)()
        c._data = dict(self._data)
        c._flags = self._flags
        return c

    def data(self, role):
        role = int(role)
        if role == 2:
            role = 0
        return self._data.get(role)

    def setData(self, role, v):
        role = int(role)
        if role == 2:
            role = 0
        self._data[role] = v
        self._changed(role)

    def __lt__(self, o):
        return self.text() < o.text()


QListWidgetItem.ItemType = QListWidgetItem


class QTreeWidgetItem:
    Type, UserType = 0, 1000
    ShowIndicator, DontShowIndicator, DontShowIndicatorWhenChildless = 0, 1, 2
    ChildIndicatorPolicy = ItemType = None

    def __init__(self, *a):
        self._cols = {}            # col -> {role: value}
        self._kids = []
        self._parent = None
        self._view = None
        self._flags = int(Qt.ItemIsSelectable | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled)
        self._expanded = False
        self._hidden = False
        self._selected = False
        self._disabled = False
        self._indicator = 2
        self._span = False
        self._hint = {}
        self._type = 0
        parent = None
        for x in a:
            if isinstance(x, (list, tuple)):
                for i, t in enumerate(x):
                    self._cols.setdefault(i, {})[0] = str(t)
            elif isinstance(x, QTreeWidgetItem):
                parent = x
            elif isinstance(x, QTreeWidget):
                parent = x
            elif isinstance(x, int) and not isinstance(x, bool):
                self._type = int(x)
        if isinstance(parent, QTreeWidgetItem):
            parent.addChild(self)
        elif isinstance(parent, QTreeWidget):
            parent.addTopLevelItem(self)

    def _changed(self):
        v = self.treeWidget()
        if v is not None:
            v._item_changed(self, None)

    def treeWidget(self):
        it = self
        while it._parent is not None:
            it = it._parent
        return it._view

    # data
    def text(self, c=0): return str(self._cols.get(c, {}).get(0, "") or "")
    def setText(self, c, t): self._cols.setdefault(c, {})[0] = str(t); self._emit_changed(c)
    def icon(self, c=0): return self._cols.get(c, {}).get(1) or QIcon()
    def setIcon(self, c, i): self._cols.setdefault(c, {})[1] = i; self._changed()
    def toolTip(self, c=0): return str(self._cols.get(c, {}).get(3, "") or "")
    def setToolTip(self, c, t): self._cols.setdefault(c, {})[3] = str(t)
    def setStatusTip(self, c, t): pass
    def setWhatsThis(self, c, t): pass
    def font(self, c=0): return self._cols.get(c, {}).get(6) or QFont()
    def setFont(self, c, f): self._cols.setdefault(c, {})[6] = QFont(f); self._changed()
    def textAlignment(self, c=0): return self._cols.get(c, {}).get(7, int(Qt.AlignLeft | Qt.AlignVCenter))
    def setTextAlignment(self, c, a): self._cols.setdefault(c, {})[7] = int(a); self._changed()
    def background(self, c=0): return self._cols.get(c, {}).get(8) or QBrush()
    def setBackground(self, c, b): self._cols.setdefault(c, {})[8] = QBrush(b); self._changed()
    def foreground(self, c=0): return self._cols.get(c, {}).get(9) or QBrush()
    def setForeground(self, c, b): self._cols.setdefault(c, {})[9] = QBrush(b); self._changed()
    def checkState(self, c=0): return Flag(int(self._cols.get(c, {}).get(10, 0) or 0))
    def setCheckState(self, c, s): self._cols.setdefault(c, {})[10] = int(s); self._emit_changed(c)
    def sizeHint(self, c=0): return self._hint.get(c, QSize(-1, -1))
    def setSizeHint(self, c, s): self._hint[c] = QSize(s); self._changed()

    def data(self, c, role):
        role = int(role)
        if role == 2:
            role = 0
        return self._cols.get(int(c), {}).get(role)

    def setData(self, c, role, v):
        role = int(role)
        if role == 2:
            role = 0
        self._cols.setdefault(int(c), {})[role] = v
        self._emit_changed(c)

    def _emit_changed(self, c):
        v = self.treeWidget()
        if v is not None:
            v._item_changed(self, None)
            v.itemChanged.emit(self, int(c))

    def columnCount(self): return max(list(self._cols) + [-1]) + 1
    def flags(self): return Flag(self._flags)
    def setFlags(self, f): self._flags = int(f); self._changed()
    def isHidden(self): return self._hidden
    def setHidden(self, b): self._hidden = bool(b); self._changed()
    def isDisabled(self): return self._disabled
    def setDisabled(self, b): self._disabled = bool(b); self._changed()
    def isSelected(self): return self._selected
    def setSelected(self, b):
        v = self.treeWidget()
        if v is not None:
            v._set_selected(self, bool(b))
        else:
            self._selected = bool(b)
    def isExpanded(self): return self._expanded
    def setExpanded(self, b):
        b = bool(b)
        if b == self._expanded:
            return
        self._expanded = b
        v = self.treeWidget()
        if v is not None:
            v._item_changed(self, None)
            (v.itemExpanded if b else v.itemCollapsed).emit(self)
    def setFirstColumnSpanned(self, b): self._span = bool(b); self._changed()
    def isFirstColumnSpanned(self): return self._span
    def setChildIndicatorPolicy(self, p): self._indicator = int(p); self._changed()
    def childIndicatorPolicy(self): return Flag(self._indicator)
    def type(self): return self._type

    # children
    def parent(self): return self._parent
    def child(self, i): return self._kids[i] if 0 <= i < len(self._kids) else None
    def childCount(self): return len(self._kids)
    def indexOfChild(self, c): return self._kids.index(c) if c in self._kids else -1

    def addChild(self, c):
        self.insertChild(len(self._kids), c)

    def addChildren(self, cs):
        for c in cs:
            self.addChild(c)

    def insertChild(self, i, c):
        if c._parent is not None:
            c._parent.removeChild(c)
        c._parent = self
        self._kids.insert(max(0, min(int(i), len(self._kids))), c)
        self._changed()

    def insertChildren(self, i, cs):
        for k, c in enumerate(cs):
            self.insertChild(i + k, c)

    def removeChild(self, c):
        if c in self._kids:
            self._kids.remove(c)
            c._parent = None
            v = self.treeWidget()
            if v is not None:
                v._forget_item(c)
            self._changed()

    def takeChild(self, i):
        c = self.child(i)
        if c is not None:
            self.removeChild(c)
        return c

    def takeChildren(self):
        out = list(self._kids)
        for c in out:
            self.removeChild(c)
        return out

    def sortChildren(self, col, order=0):
        self._kids.sort(key=lambda it: it.text(col), reverse=int(order) == 1)
        self._changed()

    def clone(self):
        c = type(self)()
        c._cols = {k: dict(v) for k, v in self._cols.items()}
        c._flags = self._flags
        for k in self._kids:
            c.addChild(k.clone())
        return c

    def __lt__(self, o):
        v = self.treeWidget()
        col = v._sort_col if v is not None else 0
        return self.text(col) < o.text(col)


QTreeWidgetItem.ChildIndicatorPolicy = QTreeWidgetItem.ItemType = QTreeWidgetItem


class QTableWidgetItem:
    Type, UserType = 0, 1000
    ItemType = None

    def __init__(self, *a):
        self._data = {}
        self._flags = int(Qt.ItemIsSelectable | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsEditable
                          | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled)
        self._view = None
        self._selected = False
        self._type = 0
        self._hint = None
        for x in a:
            if isinstance(x, str):
                self._data[0] = x
            elif isinstance(x, QIcon):
                self._data[1] = x
            elif isinstance(x, int) and not isinstance(x, bool):
                self._type = int(x)

    def _changed(self, emit=True):
        if self._view is not None:
            self._view._item_changed(self, None)
            if emit:
                self._view._cell_changed(self)

    def text(self): return str(self._data.get(0, "") if self._data.get(0) is not None else "")
    def setText(self, t): self._data[0] = str(t); self._changed()
    def icon(self): return self._data.get(1) or QIcon()
    def setIcon(self, i): self._data[1] = i; self._changed(False)
    def toolTip(self): return str(self._data.get(3, "") or "")
    def setToolTip(self, t): self._data[3] = str(t)
    def setStatusTip(self, t): pass
    def setWhatsThis(self, t): pass
    def font(self): return self._data.get(6) or QFont()
    def setFont(self, f): self._data[6] = QFont(f); self._changed(False)
    def textAlignment(self): return self._data.get(7, int(Qt.AlignLeft | Qt.AlignVCenter))
    def setTextAlignment(self, a): self._data[7] = int(a); self._changed(False)
    def background(self): return self._data.get(8) or QBrush()
    def setBackground(self, b): self._data[8] = QBrush(b); self._changed(False)
    def foreground(self): return self._data.get(9) or QBrush()
    def setForeground(self, b): self._data[9] = QBrush(b); self._changed(False)
    def checkState(self): return Flag(int(self._data.get(10, 0) or 0))
    def setCheckState(self, s): self._data[10] = int(s); self._changed()
    def flags(self): return Flag(self._flags)
    def setFlags(self, f): self._flags = int(f); self._changed(False)
    def isSelected(self): return self._selected
    def setSelected(self, b):
        if self._view is not None:
            self._view._set_selected(self, bool(b))
        else:
            self._selected = bool(b)
    def sizeHint(self): return self._hint or QSize(-1, -1)
    def setSizeHint(self, s): self._hint = QSize(s)
    def tableWidget(self): return self._view
    def row(self): return self._view.row(self) if self._view is not None else -1
    def column(self): return self._view.column(self) if self._view is not None else -1
    def type(self): return self._type

    def data(self, role):
        role = int(role)
        if role == 2:
            role = 0
        return self._data.get(role)

    def setData(self, role, v):
        role = int(role)
        if role == 2:
            role = 0
        self._data[role] = v
        self._changed()

    def clone(self):
        c = type(self)()
        c._data = dict(self._data)
        c._flags = self._flags
        return c

    def __lt__(self, o):
        try:
            return float(self.text()) < float(o.text())
        except ValueError:
            return self.text() < o.text()


QTableWidgetItem.ItemType = QTableWidgetItem


# ============================================================================================ delegates and selection
class QAbstractItemDelegate(QObject):
    commitData = Signal(object)
    closeEditor = Signal(object, object)
    sizeHintChanged = Signal(object)
    NoHint, EditNextItem, EditPreviousItem, SubmitModelCache, RevertModelCache = range(5)
    EndEditHint = None

    def paint(self, p, opt, index):
        w = opt.widget
        st = w.style() if w is not None else QApplication.style()
        st.drawControl(QStyle.CE_ItemViewItem, opt, p, w)

    def sizeHint(self, opt, index):
        w = opt.widget
        fm = QFontMetrics(opt.font)
        text = str(index.data(Qt.DisplayRole) or "")
        tw = fm.horizontalAdvance(text) + 6 if text else 0      # Qt's 3 px each side of text, icon and check
        h = fm.height()
        pad = 2                               # Qt: a row is its tallest part + 2, + 4 with an icon
        icon = index.data(Qt.DecorationRole)
        if icon is not None and hasattr(icon, "isNull") and not icon.isNull():
            tw += opt.decorationSize.width() + 6
            h = max(h, opt.decorationSize.height())
            pad = 4
        if index.data(Qt.CheckStateRole) is not None:
            tw += 20
            h = max(h, 14)
        base = QSize(tw, h + pad)
        if w is not None:
            base = (w.style()).sizeFromContents(QStyle.CT_ItemViewItem, opt, base, w)
        return base

    def createEditor(self, parent, opt, index):
        return QLineEdit(parent)

    def setEditorData(self, editor, index):
        if isinstance(editor, QLineEdit):
            editor.setText(str(index.data(Qt.EditRole) or ""))

    def setModelData(self, editor, model, index):
        if isinstance(editor, QLineEdit):
            model.setData(index, editor.text(), Qt.EditRole)

    def updateEditorGeometry(self, editor, opt, index):
        pass

    def destroyEditor(self, editor, index):
        editor.deleteLater()

    def editorEvent(self, ev, model, opt, index):
        return False

    def helpEvent(self, *a):
        return False

    def initStyleOption(self, opt, index):
        _init_option(opt, index)


QAbstractItemDelegate.EndEditHint = QAbstractItemDelegate


class QStyledItemDelegate(QAbstractItemDelegate):
    def displayText(self, v, locale=None):
        return "" if v is None else str(v)


QItemDelegate = QStyledItemDelegate


def _init_option(opt, index):
    """QStyledItemDelegate::initStyleOption: the option's text, icon, check state, font, colours from the item."""
    if index is None or not index.isValid():
        return
    text = index.data(Qt.DisplayRole)
    feats = int(opt.features)
    if text is not None and str(text) != "":
        opt.text = str(text)
        feats |= QStyleOptionViewItem.HasDisplay
    icon = index.data(Qt.DecorationRole)
    if isinstance(icon, QIcon) and not icon.isNull():
        opt.icon = icon
        feats |= QStyleOptionViewItem.HasDecoration
    elif isinstance(icon, QPixmap):
        opt.icon = QIcon(icon)
        feats |= QStyleOptionViewItem.HasDecoration
    cs = index.data(Qt.CheckStateRole)
    if cs is not None:
        opt.checkState = Flag(int(cs))
        feats |= QStyleOptionViewItem.HasCheckIndicator
    f = index.data(Qt.FontRole)
    if isinstance(f, QFont):
        opt.font = QFont(f)
        opt.fontMetrics = QFontMetrics(f)
    al = index.data(Qt.TextAlignmentRole)
    if al is not None:
        opt.displayAlignment = Flag(int(al))
    fg = index.data(Qt.ForegroundRole)
    if fg is not None:
        c = fg.color() if isinstance(fg, QBrush) else QColor(fg)
        if c.isValid():
            opt._fg = c.css()
    bg = index.data(Qt.BackgroundRole)
    if bg is not None:
        opt.backgroundBrush = bg if isinstance(bg, QBrush) else QBrush(bg)
    opt.features = Flag(feats)
    opt.index = index


class QItemSelectionRange:
    def __init__(self, top, bottom=None):
        self._top = top
        self._bottom = bottom or top

    def top(self): return self._top.row()
    def bottom(self): return self._bottom.row()
    def left(self): return self._top.column()
    def right(self): return self._bottom.column()
    def topLeft(self): return self._top
    def bottomRight(self): return self._bottom
    def indexes(self): return [self._top]


class QItemSelection(list):
    def indexes(self): return [r._top for r in self]
    def select(self, a, b): self.append(QItemSelectionRange(a, b))
    def contains(self, idx): return any(r._top == idx for r in self)


class QItemSelectionModel(QObject):
    NoUpdate, Clear, Select, Deselect, Toggle, Current, Rows, Columns = 0, 1, 2, 4, 8, 16, 32, 64
    SelectCurrent, ToggleCurrent, ClearAndSelect = 18, 24, 3
    SelectionFlag = SelectionFlags = None
    selectionChanged = Signal(object, object)
    currentChanged = Signal(object, object)
    currentRowChanged = Signal(object, object)
    currentColumnChanged = Signal(object, object)
    modelChanged = Signal(object)

    def __init__(self, view):
        super().__init__(view)
        self._view = view

    def model(self): return self._view.model()
    def hasSelection(self): return bool(self._view._selected_items())

    def selectedIndexes(self):
        return [self._view.indexFromItem(it) for it in self._view._selected_items()]

    def selectedRows(self, col=0):
        out, seen = [], set()
        for it in self._view._selected_items():
            idx = self._view.indexFromItem(it)
            key = (idx.row(), id(getattr(it, "_parent", None)))
            if key not in seen:
                seen.add(key)
                out.append(QModelIndex(idx.row(), col, it if not isinstance(it, QTableWidgetItem) else self._view.item(idx.row(), col), self._view.model()))
        return out

    def selection(self):
        s = QItemSelection()
        for idx in self.selectedIndexes():
            s.append(QItemSelectionRange(idx))
        return s

    def currentIndex(self): return self._view.currentIndex()

    def isSelected(self, idx):
        it = idx.internalPointer()
        return bool(it is not None and getattr(it, "_selected", False))

    def isRowSelected(self, row, *a):
        it = self._view._item_at_row(row)
        return bool(it is not None and it._selected)

    def select(self, what, flags):
        f = int(flags)
        if f & 1:
            self._view.clearSelection()
        idxs = what.indexes() if hasattr(what, "indexes") else [what]
        for idx in idxs:
            it = idx.internalPointer()
            if it is not None:
                self._view._set_selected(it, not (f & 4) and (not (f & 8) or not it._selected))

    def setCurrentIndex(self, idx, flags):
        it = idx.internalPointer() if idx is not None else None
        self._view._set_current(it, select=bool(int(flags) & 2), clear=bool(int(flags) & 1))

    def clearSelection(self): self._view.clearSelection()
    def clear(self): self._view.clearSelection()
    def reset(self): self._view.clearSelection()
    def clearCurrentIndex(self): self._view._set_current(None)


QItemSelectionModel.SelectionFlag = QItemSelectionModel.SelectionFlags = QItemSelectionModel


class _ViewModel(QAbstractItemModel):
    """The model of a QListWidget / QTreeWidget / QTableWidget, as far as FreeShape asks it things."""

    def __init__(self, view):
        super().__init__(view)
        self._view = view

    def rowCount(self, parent=None):
        if parent is not None and parent.isValid() and isinstance(parent.internalPointer(), QTreeWidgetItem):
            return parent.internalPointer().childCount()
        return self._view._top_count()

    def columnCount(self, parent=None): return self._view._col_count()

    def index(self, row, col=0, parent=None):
        if parent is not None and parent.isValid() and isinstance(parent.internalPointer(), QTreeWidgetItem):
            it = parent.internalPointer().child(row)
        else:
            it = self._view._top_item(row, col)
        return QModelIndex(row, col, it, self) if it is not None else QModelIndex()

    def data(self, idx, role=Qt.DisplayRole):
        return idx.data(role) if idx is not None and idx.isValid() else None

    def setData(self, idx, value, role=Qt.EditRole):
        it = idx.internalPointer()
        if it is None:
            return False
        if isinstance(it, QTreeWidgetItem):
            it.setData(idx.column(), role, value)
        else:
            it.setData(role, value)
        return True

    def flags(self, idx):
        it = idx.internalPointer()
        return it.flags() if it is not None else Flag(0)

    def parent(self, idx=None):
        return QModelIndex()

    def hasChildren(self, idx=None):
        it = idx.internalPointer() if idx is not None else None
        return isinstance(it, QTreeWidgetItem) and it.childCount() > 0

    def sort(self, col, order=0):
        self._view.sortItems(col, order)


# ============================================================================================ the header
class QHeaderView(QObject):
    Interactive, Stretch, Fixed, ResizeToContents, Custom = 0, 1, 2, 3, 2
    ResizeMode = None
    sectionResized = Signal(int, int, int)
    sectionClicked = Signal(int)
    sectionPressed = Signal(int)
    sectionDoubleClicked = Signal(int)
    sortIndicatorChanged = Signal(int, object)
    sectionMoved = Signal(int, int, int)
    sectionCountChanged = Signal(int, int)
    customContextMenuRequested = Signal(object)

    def __init__(self, orient=Qt.Horizontal, view=None):
        super().__init__(view)
        self._view = view
        self._orient = int(orient)
        self._hidden = False
        self._modes = {}
        self._default_mode = 0
        self._sizes = {}
        self._default_size = 100 if self._orient == 1 else 30
        self._stretch_last = False
        self._min_size = 20
        self._highlight = False
        self._click = False
        self._sort = (-1, 0)
        self._sort_shown = False
        self._align = int(Qt.AlignLeft | Qt.AlignVCenter)
        self._hidden_sections = set()
        self._labels = {}

    def _changed(self):
        if self._view is not None:
            self._view._relayout_soon()

    def setVisible(self, b): self._hidden = not b; self._changed()
    def hide(self): self.setVisible(False)
    def show(self): self.setVisible(True)
    def isHidden(self): return self._hidden
    def isVisible(self): return not self._hidden

    def setSectionResizeMode(self, *a):
        if len(a) == 1:
            self._default_mode = int(a[0])
        else:
            self._modes[int(a[0])] = int(a[1])
        self._changed()

    def sectionResizeMode(self, i): return Flag(self._modes.get(int(i), self._default_mode))
    def setResizeMode(self, *a): self.setSectionResizeMode(*a)
    def setStretchLastSection(self, b): self._stretch_last = bool(b); self._changed()
    def stretchLastSection(self): return self._stretch_last
    def setDefaultSectionSize(self, s): self._default_size = int(s); self._changed()
    def defaultSectionSize(self): return self._default_size
    def setMinimumSectionSize(self, s): self._min_size = int(s)
    def minimumSectionSize(self): return self._min_size
    def setMaximumSectionSize(self, s): pass

    def resizeSection(self, i, s):
        old = self.sectionSize(i)
        self._sizes[int(i)] = int(s)
        self._changed()
        if old != int(s):
            self.sectionResized.emit(int(i), old, int(s))

    def sectionSize(self, i):
        if self._view is not None:
            sizes = self._view._section_sizes(self._orient)
            if 0 <= i < len(sizes):
                return sizes[i]
        return self._sizes.get(int(i), self._default_size)

    def sectionPosition(self, i):
        return sum(self.sectionSize(k) for k in range(int(i)))

    def sectionViewportPosition(self, i):
        off = self._view._scroll[0] if self._view is not None and self._orient == 1 else \
            self._view._scroll[1] if self._view is not None else 0
        return self.sectionPosition(i) - off

    def logicalIndexAt(self, *a):
        """The section at a position in the viewport (scrolled), as Qt."""
        p = a[0] if a else 0
        if len(a) == 2 and not hasattr(p, "x"):
            p = a[0] if self._orient == 1 else a[1]
        x = p.x() if hasattr(p, "x") and self._orient == 1 else p.y() if hasattr(p, "y") else int(p)
        x += self.sectionViewportPosition(0) * -1
        acc = 0
        for i in range(self.count()):
            s = self.sectionSize(i)
            if acc <= x < acc + s:
                return i
            acc += s
        return -1

    def count(self):
        return self._view._col_count() if self._view is not None and self._orient == 1 else \
            self._view.rowCount() if self._view is not None and hasattr(self._view, "rowCount") else 0

    def length(self): return sum(self.sectionSize(i) for i in range(self.count()))
    def setSectionHidden(self, i, b):
        (self._hidden_sections.add if b else self._hidden_sections.discard)(int(i))
        self._changed()
    def isSectionHidden(self, i): return int(i) in self._hidden_sections
    def hideSection(self, i): self.setSectionHidden(i, True)
    def showSection(self, i): self.setSectionHidden(i, False)
    def setHighlightSections(self, b): self._highlight = bool(b)
    def setSectionsClickable(self, b): self._click = bool(b)
    def setClickable(self, b): self._click = bool(b)
    def sectionsClickable(self): return self._click
    def setSectionsMovable(self, b): pass
    def setSortIndicator(self, i, order): self._sort = (int(i), int(order)); self._changed()
    def setSortIndicatorShown(self, b): self._sort_shown = bool(b); self._changed()
    def sortIndicatorSection(self): return self._sort[0]
    def sortIndicatorOrder(self): return Flag(self._sort[1])
    def setDefaultAlignment(self, a): self._align = int(a); self._changed()
    def defaultAlignment(self): return Flag(self._align)
    def setFixedHeight(self, h): self._fixed_h = int(h); self._changed()
    def setFixedWidth(self, w): self._fixed_w = int(w); self._changed()
    def setMinimumHeight(self, h): pass
    def setStyleSheet(self, s): pass
    def setFont(self, f): self._font = QFont(f); self._changed()
    def setCascadingSectionResizes(self, b): pass
    def setFirstSectionMovable(self, b): pass
    def setContextMenuPolicy(self, p): self._ctx_policy = int(p)
    def contextMenuPolicy(self): return Flag(getattr(self, "_ctx_policy", 1))
    def setToolTip(self, t): pass

    def mapToGlobal(self, p):
        """Header coordinates (its own strip, above the rows) to the screen."""
        v = self._view
        if v is None:
            return QPoint(int(p.x()), int(p.y()))
        g = QWidget.mapToGlobal(v, QPoint(0, 0))
        return QPoint(int(p.x()) + g.x() + v._vheader_w(), int(p.y()) + g.y())
    def viewport(self): return self._view.viewport() if self._view is not None else None
    def height(self): return self._view._header_h() if self._view is not None and self._orient == 1 else 0
    def width(self): return self._view._vheader_w() if self._view is not None and self._orient == 2 else 0
    def sizeHint(self): return QSize(self.length(), self.height())
    def resizeSections(self, mode=None): self._changed()
    def installEventFilter(self, f): pass
    def setMouseTracking(self, b): pass
    def setUpdatesEnabled(self, b): pass
    def update(self): self._changed()
    def reset(self): self._changed()
    def model(self): return self._view.model() if self._view is not None else None


QHeaderView.ResizeMode = QHeaderView


class _Viewport:
    """view.viewport(): the area the rows are drawn in (below the header), in Qt's viewport coordinates."""

    def __init__(self, view):
        self._v = view

    def _paint_ops(self):
        if getattr(self._v, "_ops_buf", None) is None:
            self._v._ops_buf = []
        return self._v._ops_buf

    def font(self):
        return self._v.font()

    def rect(self):
        w, h = self._v._viewport_size()
        return QRect(0, 0, w, h)

    def width(self): return self._v._viewport_size()[0]
    def height(self): return self._v._viewport_size()[1]
    def size(self): return QSize(*self._v._viewport_size())
    def update(self, *a): self._v.update()
    def repaint(self, *a): self._v.update()
    def setToolTip(self, t): self._v._vp_tip = str(t or ""); bridge.set_prop(self._v._nid, "tip", self._v._vp_tip)
    def toolTip(self): return getattr(self._v, "_vp_tip", "")
    def setCursor(self, c): self._v.setCursor(c)
    def unsetCursor(self): self._v.unsetCursor()
    def cursor(self): return self._v.cursor()
    def setMouseTracking(self, b): self._v.setMouseTracking(b)
    def installEventFilter(self, f): self._v.installEventFilter(f)
    def removeEventFilter(self, f): self._v.removeEventFilter(f)
    def setAttribute(self, *a): self._v.setAttribute(*a)
    def mapToGlobal(self, p):
        g = self._v.mapToGlobal(QPoint(0, 0))
        return type(p)(p.x() + g.x(), p.y() + g.y() + self._v._header_h())
    def mapFromGlobal(self, p):
        g = self._v.mapToGlobal(QPoint(0, 0))
        return type(p)(p.x() - g.x(), p.y() - g.y() - self._v._header_h())
    def mapTo(self, other, p): return other.mapFromGlobal(self.mapToGlobal(p))
    def mapFrom(self, other, p): return self.mapFromGlobal(other.mapToGlobal(p))
    def setAcceptDrops(self, b): pass
    def underMouse(self): return self._v.underMouse()
    def hasFocus(self): return self._v.hasFocus()
    def setFocus(self, *a): self._v.setFocus()
    def isVisible(self): return self._v.isVisible()
    def window(self): return self._v.window()
    def parentWidget(self): return self._v
    def setStyleSheet(self, s): pass
    def setAutoFillBackground(self, b): pass
    def setBackgroundRole(self, r): pass
    def grab(self, *a): return QPixmap()
    def devicePixelRatioF(self): return bridge.dpr()
    def setContentsMargins(self, *a): pass
    def contentsRect(self): return self.rect()
    def __eq__(self, o): return isinstance(o, _Viewport) and o._v is self._v or o is self._v
    def __hash__(self): return hash(id(self._v))


# ============================================================================================ the view base
@native
class QAbstractItemView(QAbstractScrollArea):
    KIND = "itemview"
    NoSelection, SingleSelection, MultiSelection, ExtendedSelection, ContiguousSelection = 0, 1, 2, 3, 4
    SelectItems, SelectRows, SelectColumns = 0, 1, 2
    NoEditTriggers, CurrentChanged, DoubleClicked, SelectedClicked, EditKeyPressed, AnyKeyPressed, AllEditTriggers = 0, 1, 2, 4, 8, 16, 31
    NoDragDrop, DragOnly, DropOnly, DragDrop, InternalMove = 0, 1, 2, 3, 4
    ScrollPerItem, ScrollPerPixel = 0, 1
    EnsureVisible, PositionAtTop, PositionAtBottom, PositionAtCenter = 0, 1, 2, 3
    AboveItem, BelowItem, OnItem, OnViewport = 0, 1, 2, 3
    SelectionMode = SelectionBehavior = EditTrigger = EditTriggers = DragDropMode = ScrollMode = None
    ScrollHint = DropIndicatorPosition = CursorAction = None
    MoveUp, MoveDown, MoveLeft, MoveRight, MoveHome, MoveEnd, MovePageUp, MovePageDown, MoveNext, MovePrevious = range(10)
    clicked = Signal(object)
    doubleClicked = Signal(object)
    pressed = Signal(object)
    activated = Signal(object)
    entered = Signal(object)
    viewportEntered = Signal()
    iconSizeChanged = Signal(object)
    _NATIVE_PAINT = False

    def __init__(self, parent=None, **k):
        self._sel_mode = 1
        self._sel_behavior = 0
        self._edit_triggers = 2 | 8
        self._drag_mode = 0
        self._isz = QSize(16, 16)
        self._delegate = None
        self._col_delegates = {}
        self._current = None
        self._anchor = None
        self._hover = None
        self._scroll = [0, 0]
        self._rows_cache = None
        self._relayout_pending = True
        self._editor = None
        self._editor_item = None
        self._item_widgets = {}           # id(item) -> (item, widget)
        self._row_ops = {}                # id(item) -> (what it depends on, y, its painting): rows that haven't changed
        self._hovering = False            # the mouse is only passing over (dispatch.py): just the rows it left and entered change
        self._painted_hover = None
        self._alt_rows = False
        self._spacing = 0
        self._elide = int(Qt.ElideRight)
        self._press = None
        self._wrap = False
        self._uniform = False
        self._show_grid = True
        self._vp = _Viewport(self)
        self._sel_model = None
        self._model = None
        self._vp_tip = ""
        self._text_elide = int(Qt.ElideRight)
        self._auto_scroll = True
        self._drop_ind = True
        self._drag_rows = None
        super().__init__(parent, **k)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        bridge.set_prop(self._nid, "wants", ["press", "release", "dbl", "move", "enter", "leave", "key", "ctx", "event"])
        bridge.set_prop(self._nid, "painted", True)

    @classmethod
    def _is_painted(cls):
        return True

    # ---- settings
    def setSelectionMode(self, m): self._sel_mode = int(m)
    def selectionMode(self): return Flag(self._sel_mode)
    def setSelectionBehavior(self, b): self._sel_behavior = int(b)
    def selectionBehavior(self): return Flag(self._sel_behavior)
    def setEditTriggers(self, t): self._edit_triggers = int(t)
    def editTriggers(self): return Flag(self._edit_triggers)
    def setDragDropMode(self, m): self._drag_mode = int(m)
    def dragDropMode(self): return Flag(self._drag_mode)
    def setDragEnabled(self, b):
        if b and self._drag_mode == 0:
            self._drag_mode = 1
    def setDropIndicatorShown(self, b): self._drop_ind = bool(b)
    def setDragDropOverwriteMode(self, b): pass
    def setDefaultDropAction(self, a): pass
    def setAutoScroll(self, b): self._auto_scroll = bool(b)
    def setIconSize(self, s): self._isz = QSize(s); self._relayout_soon()
    def iconSize(self): return QSize(self._isz)
    def setAlternatingRowColors(self, b): self._alt_rows = bool(b); self.update()
    def alternatingRowColors(self): return self._alt_rows
    def setTextElideMode(self, m): self._text_elide = int(m); self.update()
    def textElideMode(self): return Flag(self._text_elide)
    def setVerticalScrollMode(self, m): pass
    def setHorizontalScrollMode(self, m): pass
    def setTabKeyNavigation(self, b): pass
    def setAutoFillBackground(self, b): pass
    def setWordWrap(self, b): self._wrap = bool(b); self._relayout_soon()
    def setUniformItemSizes(self, b): self._uniform = bool(b)
    def setItemDelegate(self, d): self._delegate = d; self.update()
    def itemDelegate(self, *a):
        if self._delegate is None:
            self._delegate = QStyledItemDelegate(self)
        return self._delegate
    def setItemDelegateForColumn(self, c, d): self._col_delegates[int(c)] = d
    def setItemDelegateForRow(self, r, d): pass
    def viewport(self): return self._vp
    def model(self):
        if self._model is None:
            self._model = _ViewModel(self)
        return self._model
    def setModel(self, m): missing(f"{type(self).__name__}.setModel")
    def selectionModel(self):
        if self._sel_model is None:
            self._sel_model = QItemSelectionModel(self)
        return self._sel_model
    def setSelectionModel(self, m): self._sel_model = m
    def reset(self): self._relayout_soon()
    def doItemsLayout(self): self._relayout_soon()
    def scheduleDelayedItemsLayout(self): self._relayout_soon()
    def executeDelayedItemsLayout(self): self._relayout()
    def setRootIndex(self, i): pass
    def rootIndex(self): return QModelIndex()
    def setIndexWidget(self, idx, w): self.setItemWidget(idx.internalPointer(), w)
    def indexWidget(self, idx): return self.itemWidget(idx.internalPointer())
    def openPersistentEditor(self, item, *a): self.editItem(item, *a)
    def closePersistentEditor(self, item, *a): self._close_editor(True)
    def isPersistentEditorOpen(self, *a): return self._editor is not None
    def edit(self, idx, *a):
        it = idx.internalPointer() if isinstance(idx, QModelIndex) else idx
        if it is not None:
            self.editItem(it, idx.column() if isinstance(idx, QModelIndex) else 0)
        return True
    def setSpacing(self, s): self._spacing = int(s); self._relayout_soon()
    def spacing(self): return self._spacing
    def setDirtyRegion(self, *a): self.update()
    def sizeHintForRow(self, r):
        rows = self._rows()
        return rows[r]["h"] if 0 <= r < len(rows) else -1
    def sizeHintForColumn(self, c): return 100
    def setGridSize(self, s): self._grid = QSize(s); self._relayout_soon()
    def gridSize(self): return getattr(self, "_grid", QSize())

    # ---- what the subclasses provide
    def _all_items(self): return []
    def _top_count(self): return 0
    def _top_item(self, row, col=0): return None
    def _col_count(self): return 1
    def _item_at_row(self, row):
        rows = self._rows()
        return rows[row]["item"] if 0 <= row < len(rows) else None
    def _header_h(self): return 0
    def _vheader_w(self): return 0
    def _section_sizes(self, orient): return []
    def indexFromItem(self, it, col=0): return QModelIndex(-1)
    def itemFromIndex(self, idx): return idx.internalPointer() if idx is not None else None

    # ---- layout of the rows
    def _geom_update(self, x, y, w, h):
        old = (self._geom.width(), self._geom.height())
        super()._geom_update(x, y, w, h)
        if old != (w, h):
            self._relayout_soon()             # rows as wide as the view, and the widgets set on rows, follow (Qt)

    def update(self, *a):
        if not (self._hovering and self._hover_is_local()):
            self._row_ops.clear()
        super().update(*a)

    def _hover_is_local(self):
        """Do this view's rows look different only where the mouse is? (Qt's own do, and those with FreeShape's eye;
        others may keep track of the mouse in their own way.)"""
        return hasattr(self, "_eye_hover_row") or (
            not self._col_delegates and type(self._delegate) in (type(None), QStyledItemDelegate))

    def _relayout_soon(self):
        self._rows_cache = None
        self._row_ops.clear()
        bridge.layout_changed(self)
        self.update()

    def _sync(self):
        """(bridge calls this when something changed) lay out the rows, tell the page the content size."""
        self._relayout()

    def _relayout(self):
        self._rows_cache = None
        rows = self._rows()
        w, h = self._content_size(rows)
        bridge.set_prop(self._nid, "content", [int(w), int(h), self._header_h(), self._vheader_w()])
        for key, (it, wdg) in list(self._item_widgets.items()):
            r = self._content_rect(it, widget=True)
            if r is None or wdg._deleted:
                if wdg is not None and not wdg._deleted:
                    bridge.set_prop(wdg._nid, "vis", False)
                continue
            bridge.set_prop(wdg._nid, "geom", [r.x(), r.y(), r.width(), r.height()])
            wdg._geom = QRect(0, 0, r.width(), r.height())
            wdg._geom_known = True
            wdg._apply_visibility()
        if self._editor is not None and self._editor_item is not None:
            r = self._content_rect(self._editor_item, getattr(self, "_editor_col", 0), text_only=True)
            if r is not None:
                bridge.set_prop(self._editor._nid, "geom", [r.x(), r.y(), r.width(), r.height()])

    def _rows(self):
        if self._rows_cache is None:
            self._rows_cache = self._build_rows()
        return self._rows_cache

    def _build_rows(self):
        return []

    def _content_size(self, rows):
        if not rows:
            return 0, 0
        last = rows[-1]
        return max(r.get("w", 0) for r in rows), last["y"] + last["h"] + self._spacing

    def _viewport_size(self):
        c = getattr(self, "_client", None)
        if c is not None and self._geom_known:
            return c
        w, h = self.width(), self.height()
        return max(0, w - self._vheader_w()), max(0, h - self._header_h())

    def _row_of(self, item):
        for i, r in enumerate(self._rows()):
            if r["item"] is item:
                return i
        return -1

    def _row_height(self, item, opt, col=0):
        idx = self.indexFromItem(item, col)
        hint = item.sizeHint() if not isinstance(item, QTreeWidgetItem) else item.sizeHint(col)
        if hint is not None and hint.height() > 0:
            return hint.height()
        wd = self._item_widgets.get(id(item))
        if wd is not None:
            s = wd[1].sizeHint()
            mh = wd[1].minimumHeight()
            if wd[1]._minsz[1] == wd[1]._maxsz[1] and wd[1]._minsz[1] > 0:
                return wd[1]._minsz[1]
            if s.isValid() and s.height() > 0:
                return max(s.height(), mh)
        d = self._delegate_for(col)
        s = d.sizeHint(opt, idx)
        return max(1, s.height())

    def _delegate_for(self, col):
        return self._col_delegates.get(col) or self.itemDelegate()

    def _option(self, item, rect, col=0, row=0):
        opt = QStyleOptionViewItem()
        opt.initFrom(self)
        opt.rect = QRect(rect)
        opt.widget = self
        opt.font = self.font()
        opt.fontMetrics = QFontMetrics(opt.font)
        opt.decorationSize = QSize(self._isz)
        opt.textElideMode = Flag(self._text_elide)
        st = int(opt.state)
        sel = item is not None and item._selected
        if sel:
            st |= QStyle.State_Selected
        if item is not None and self._hover is item:
            st |= QStyle.State_MouseOver
        if item is not None and not self._item_enabled(item):
            st &= ~QStyle.State_Enabled
        if item is not None and item is self._current and self.hasFocus():
            st |= QStyle.State_HasFocus
        if isinstance(item, QTreeWidgetItem):
            if item._expanded:
                st |= QStyle.State_Open
            if item._kids:
                st |= QStyle.State_Children
        opt.state = Flag(st)
        if self._alt_rows and row % 2 == 1:
            opt.features = Flag(int(opt.features) | QStyleOptionViewItem.Alternate)
        if self._wrap:
            opt.features = Flag(int(opt.features) | QStyleOptionViewItem.WrapText)
        if item is not None:
            _init_option(opt, self.indexFromItem(item, col))
        return opt

    def _item_enabled(self, item):
        return bool(item._flags & int(Qt.ItemIsEnabled)) and not getattr(item, "_disabled", False) and self.isEnabled()

    # ---- geometry questions
    def visualItemRect(self, item):
        r = self._content_rect(item)
        if r is None:
            return QRect()
        return r.translated(-self._scroll[0], -self._scroll[1])

    def visualRect(self, idx):
        it = idx.internalPointer() if idx is not None else None
        if it is None:
            return QRect()
        r = self._content_rect(it, idx.column())
        return r.translated(-self._scroll[0], -self._scroll[1]) if r is not None else QRect()

    def _content_rect(self, item, col=0, text_only=False, widget=False):
        for r in self._rows():
            if r["item"] is item:
                rect = QRect(r.get("x", 0), r["y"], r.get("rw", self._viewport_size()[0]), r["h"])
                if widget or text_only:
                    # Qt (QStyledItemDelegate::updateEditorGeometry): a row's widget or editor sits in its text
                    # area, inside the stylesheet's item padding
                    from .style import _item_layout
                    t = _item_layout(self._option(item, rect, 0), self).get("text")
                    if t is not None and t.width() > 0:
                        return t
                return rect
        return None

    def itemAt(self, *a):
        p = a[0] if len(a) == 1 else QPoint(a[0], a[1])
        return self._hit(p.x(), p.y())[0]

    def indexAt(self, p):
        it, col = self._hit(p.x(), p.y())
        return self.indexFromItem(it, col) if it is not None else QModelIndex()

    def _hit(self, x, y):
        cx, cy = x + self._scroll[0], y + self._scroll[1]
        for r in self._rows():
            if r["y"] <= cy < r["y"] + r["h"] + self._spacing and r.get("x", 0) <= cx < r.get("x", 0) + r.get("rw", 10 ** 6):
                return r["item"], self._col_at(cx)
        return None, 0

    def _col_at(self, cx):
        return 0

    def scrollToItem(self, item, hint=0):
        r = self._content_rect(item)
        if r is None:
            return
        vw, vh = self._viewport_size()
        y = self._scroll[1]
        if int(hint) == 1 or r.y() < y:
            y = r.y()
        elif int(hint) == 2 or r.y() + r.height() > y + vh:
            y = r.y() + r.height() - vh
        elif int(hint) == 3:
            y = r.y() - (vh - r.height()) // 2
        y = max(0, y)
        if y != self._scroll[1]:
            self._scroll[1] = y
            bridge.send_command("scrollSet", [self._nid, "y", int(y)])
            self.update()

    def scrollTo(self, idx, hint=0):
        it = idx.internalPointer() if idx is not None else None
        if it is not None:
            self.scrollToItem(it, hint)

    def scrollToTop(self):
        self._scroll[1] = 0
        bridge.send_command("scrollSet", [self._nid, "y", 0])
        self.update()

    def scrollToBottom(self):
        rows = self._rows()
        if rows:
            self.scrollToItem(rows[-1]["item"])

    def _scrolled(self, x, y, mx, my, pw, ph):
        super()._scrolled(x, y, mx, my, pw, ph)
        if [int(x), int(y)] != self._scroll:
            self._scroll = [int(x), int(y)]
            super().update()                      # the same rows, further up or down
        client = (int(pw), int(ph))
        if pw > 0 and client != getattr(self, "_client", None):
            self._client = client                  # the page's inner area: Qt's viewport (no frame, no scroll bars)
            self._relayout_soon()

    # ---- selection and the current item
    def _selected_items(self):
        return [it for it in self._all_items() if it._selected]

    def selectedItems(self): return self._selected_items()

    def selectedIndexes(self):
        return [self.indexFromItem(it) for it in self._selected_items()]

    def _set_selected(self, item, on, emit=True):
        if item is None or item._selected == on:
            return False
        if on and self._sel_mode == 1:
            for o in self._all_items():
                if o is not item and o._selected:
                    o._selected = False
        item._selected = on
        self.update()
        if emit:
            self._selection_changed()
        return True

    def clearSelection(self):
        changed = False
        for it in self._all_items():
            if it._selected:
                it._selected = False
                changed = True
        if changed:
            self.update()
            self._selection_changed()

    def selectAll(self):
        if self._sel_mode in (2, 3, 4):
            for it in self._all_items():
                if not it._hidden and self._item_enabled(it) and it._flags & int(Qt.ItemIsSelectable):
                    it._selected = True
            self.update()
            self._selection_changed()

    def _selection_changed(self):
        self.itemSelectionChanged.emit() if hasattr(self, "itemSelectionChanged") else None
        if self._sel_model is not None:
            self._sel_model.selectionChanged.emit(None, None)

    def currentIndex(self):
        return self.indexFromItem(self._current) if self._current is not None else QModelIndex()

    def setCurrentIndex(self, idx):
        self._set_current(idx.internalPointer() if idx is not None else None, select=True, clear=True)

    def _set_current(self, item, select=False, clear=False):
        prev = self._current
        if clear:
            for it in self._all_items():
                if it._selected and it is not item:
                    it._selected = False
        if select and item is not None and item._flags & int(Qt.ItemIsSelectable) and self._sel_mode != 0:
            item._selected = True
        self._current = item
        self.update()
        if item is not prev:
            self._current_changed(item, prev)
            if self._sel_model is not None:
                self._sel_model.currentChanged.emit(self.indexFromItem(item) if item else QModelIndex(),
                                                    self.indexFromItem(prev) if prev else QModelIndex())
                self._sel_model.currentRowChanged.emit(self.indexFromItem(item) if item else QModelIndex(),
                                                       self.indexFromItem(prev) if prev else QModelIndex())
        if clear or select:
            self._selection_changed()

    def _current_changed(self, item, prev):
        pass

    # ---- painting
    def _do_paint(self):
        self._ops_buf = []
        p = QPainter(self)
        vw, vh = self._viewport_size()
        p.setClipRect(QRectF(0, 0, vw, vh))
        self.paintEvent(QPaintEvent(QRect(0, 0, vw, vh)))
        p.end()
        ops = self._ops_buf
        self._ops_buf = []
        bridge.set_prop(self._nid, "paint", ops)
        hops = self._paint_header()
        bridge.set_prop(self._nid, "hpaint", hops)

    def paintEvent(self, e):
        # QPainter(self.viewport()) in the code paints here, in viewport coordinates
        p = QPainter(self)
        rows = self._rows()
        vw, vh = self._viewport_size()
        sx, sy = self._scroll
        bg = qss.color(qss.compute(self), "background")
        if bg and bg != "transparent":
            p.fillRect(QRectF(0, 0, vw, vh), QColor(bg))
        for i, r in enumerate(rows):
            y = r["y"] - sy
            if y + r["h"] < 0 or y > vh:
                continue
            self._paint_row_or_reuse(p, r, i, y, sx, vw)
        self._painted_hover = self._hover
        self._paint_drop_indicator(p)
        p.end()

    def _paint_row_or_reuse(self, p, r, i, y, sx, vw):
        """A row as it was painted last time, moved to where it is now; painted afresh if it may look different."""
        item = r["item"]
        key = (i, r.get("x", 0), r.get("rw"), r["h"], sx, vw)
        kept = self._row_ops.get(id(item))
        if kept is not None and kept[0] == key and item is not self._hover and item is not self._painted_hover:
            if kept[1] == y:
                p.ops.extend(kept[2])
            else:
                p.ops += [["save"], ["tr", 0, y - kept[1]], *kept[2], ["restore"]]
            return
        start = len(p.ops)
        self._paint_row(p, r, i, y, sx)
        ops = p.ops[start:]
        if any(o[0] == "reset" or (o[0] == "tf" and not o[1]) for o in ops):
            self._row_ops.pop(id(item), None)                 # placed absolutely: it can't be moved
        else:
            self._row_ops[id(item)] = (key, y, ops)

    # ---- dragging rows within the view (InternalMove / DragDrop), as Qt's item views do
    def _dnd_on(self):
        return self._drag_mode in (3, 4)

    def _row_rect(self, item):
        for r in self._rows():
            if r["item"] is item:
                sx, sy = self._scroll
                return QRect(r.get("x", 0) - sx, r["y"] - sy, r.get("rw", self._viewport_size()[0]), r["h"])
        return None

    def _dnd_target(self, x, y):
        """Where a drop at (x, y) goes: (item, "above"|"below"|"on") or (None, "viewport"); None when it can't."""
        item, _c = self._hit(x, y)
        if item is None:
            return (None, "viewport")
        r = self._row_rect(item)
        m = max(2, min(12, round(r.height() / 5.5)))
        if y - r.top() < m:
            where = "above"
        elif r.bottom() - y < m:
            where = "below"
        elif item._flags & int(Qt.ItemIsDropEnabled):
            where = "on"
        else:
            where = "above" if y < r.center().y() else "below"
        # not onto or into what is being dragged
        dragged = self._dnd["items"]
        anc = item if where == "on" else getattr(item, "_parent", None)
        while anc is not None:
            if anc in dragged:
                return None
            anc = getattr(anc, "_parent", None)
        if where == "on" and item in dragged:
            return None
        return (item, where)

    def _paint_drop_indicator(self, p):
        d = getattr(self, "_dnd", None)
        if not d or not d.get("target") or d["target"][0] is None:
            return
        item, where = d["target"]
        r = self._row_rect(item)
        if r is None:
            return
        p.save()
        p.setPen(QPen(QColor("#1f2328"), 1))
        p.setBrush(Qt.NoBrush)
        if where == "on":
            p.drawRect(QRectF(r.x() + 0.5, r.y() + 0.5, r.width() - 1, r.height() - 1))
        else:
            yy = r.top() if where == "above" else r.bottom() + 1
            p.drawLine(QPointF(r.left(), yy + 0.5), QPointF(r.right(), yy + 0.5))
        p.restore()

    def _dnd_move(self, x, y):
        d = self._dnd
        d["target"] = self._dnd_target(x, y)
        vh = self._viewport_size()[1]
        sb = self.verticalScrollBar()
        if sb is not None and (y < 16 or y > vh - 16):                 # Qt scrolls while dragging near an edge
            sb.setValue(sb.value() + (-16 if y < 16 else 16))
        self.update()

    def _dnd_drop(self, x, y):
        d = self._dnd
        d["target"] = self._dnd_target(x, y)
        if d["target"] is not None:
            from .gui import QDropEvent
            view = self

            class _Drop(QDropEvent):
                def dropAction(self): return Qt.MoveAction
                def proposedAction(self): return Qt.MoveAction
                def source(self): return view
            ev = _Drop(QEvent.Drop, QPointF(x, y), None)
            try:
                self.dropEvent(ev)
            except Exception:
                bridge.report_exception()
        self._dnd = None
        self.update()

    def _dragged_items(self, pressed):
        rows = [r["item"] for r in self._rows()]
        sel = [it for it in rows if it._selected and it._flags & int(Qt.ItemIsDragEnabled)]
        return sel if pressed in sel else [pressed]

    def _paint_row(self, p, r, i, y, sx):
        item = r["item"]
        rect = QRect(r.get("x", 0) - sx, y, r.get("rw", self._viewport_size()[0]), r["h"])
        opt = self._option(item, rect, 0, i)
        d = self._delegate_for(0)
        if id(item) in self._item_widgets:
            return
        d.paint(p, opt, self.indexFromItem(item, 0))

    def _paint_ops(self):
        return self._ops_buf

    def _paint_header(self):
        return None

    # ---- events
    # ---- the header strip above the rows (clicks sort, edges resize, right-click asks for a menu), as QHeaderView
    def _hheader_obj(self):
        h = getattr(self, "_hheader", None) or getattr(self, "_header", None)
        return h if isinstance(h, QHeaderView) and h._orient == 1 and not h._hidden and self._header_h() > 0 else None

    def _header_edge(self, h, x):
        """The section whose right edge is under x (±4 px), for resizing; -1 if none."""
        for i in range(h.count()):
            if h.isSectionHidden(i):
                continue
            right = h.sectionViewportPosition(i) + h.sectionSize(i)
            if abs(x - right) <= 4 and int(h.sectionResizeMode(i)) == 0:
                return i
        return -1

    def _header_mouse(self, e, kind):
        h = self._hheader_obj()
        drag = getattr(self, "_hdr_drag", None)
        if h is None:
            return False
        pos = e.position()
        x, y = pos.x(), pos.y()
        if kind == "move" and drag is not None:
            i, x0, s0 = drag
            h.resizeSection(i, max(h.minimumSectionSize(), int(s0 + x - x0)))
            return True
        if kind == "release" and drag is not None:
            self._hdr_drag = None
            return True
        if y >= 0:
            return False
        if kind == "press":
            if e.button() == Qt.RightButton:
                if int(h.contextMenuPolicy()) == int(Qt.CustomContextMenu):
                    h.customContextMenuRequested.emit(QPoint(int(x), int(y + self._header_h())))
                return True
            edge = self._header_edge(h, x)
            if edge >= 0:
                self._hdr_drag = (edge, x, h.sectionSize(edge))
                return True
            i = h.logicalIndexAt(QPoint(int(x), 0))
            self._hdr_press = i
            if i >= 0:
                h.sectionPressed.emit(i)
            return True
        if kind == "release":
            i = h.logicalIndexAt(QPoint(int(x), 0))
            if e.button() == Qt.LeftButton and i >= 0 and i == getattr(self, "_hdr_press", -1):
                h.sectionClicked.emit(i)
                if getattr(self, "_sorting", False) or h.sectionsClickable():
                    order = 1 - int(h.sortIndicatorOrder()) if h.sortIndicatorSection() == i else 0
                    h.setSortIndicator(i, order)
                    h.sortIndicatorChanged.emit(i, Flag(order))
                    if getattr(self, "_sorting", False):
                        try:
                            self.sortItems(i, order)
                        except TypeError:
                            self.sortItems(order)
            self._hdr_press = -1
            return True
        if kind == "dbl":
            i = h.logicalIndexAt(QPoint(int(x), 0))
            if i >= 0:
                h.sectionDoubleClicked.emit(i)
            return True
        return kind == "move"

    def mousePressEvent(self, e):
        if self._header_mouse(e, "press"):
            e.accept()
            return
        pos = e.position()
        item, col = self._hit(pos.x(), pos.y())
        self._press = (item, col, e.button())
        self._press_pos = (pos.x(), pos.y())
        self._dnd = None
        self._defer_sel = None
        if self._editor is not None:
            self._close_editor(True)
        if item is None:
            if e.button() == Qt.LeftButton and self._sel_mode in (1, 2, 3, 4) and not (int(e.modifiers()) & int(Qt.ControlModifier)):
                self.clearSelection()
            e.accept()
            return
        if self._branch_click(item, pos):
            e.accept()
            return
        if self._check_click(item, col, pos):
            e.accept()
            return
        if not self._item_enabled(item):
            e.accept()
            return
        mods = int(e.modifiers())
        if e.button() == Qt.RightButton and item._selected:
            self._set_current(item)
        elif self._sel_mode == 3 and mods & int(Qt.ShiftModifier) and self._anchor is not None:
            self._select_range(self._anchor, item, keep=bool(mods & int(Qt.ControlModifier)))
            self._set_current(item)
        elif self._sel_mode == 3 and mods & int(Qt.ControlModifier):
            self._set_selected(item, not item._selected, emit=False)
            self._anchor = item
            self._set_current(item)
            self._selection_changed()
        elif self._sel_mode == 2:
            self._set_selected(item, not item._selected, emit=False)
            self._set_current(item)
            self._selection_changed()
        elif item._selected and self._dnd_on() and e.button() == Qt.LeftButton and self._sel_mode in (2, 3):
            self._defer_sel = item                       # may be the start of dragging the selection
            self._set_current(item)
        else:
            self._anchor = item
            self._set_current(item, select=self._sel_mode != 0, clear=True)
        self.pressed.emit(self.indexFromItem(item, col))
        self._item_pressed(item, col)
        e.accept()

    def _item_pressed(self, item, col): pass

    def _select_range(self, a, b, keep=False):
        rows = [r["item"] for r in self._rows()]
        if a not in rows or b not in rows:
            return
        i, j = sorted((rows.index(a), rows.index(b)))
        for k, it in enumerate(rows):
            want = i <= k <= j
            if want and it._flags & int(Qt.ItemIsSelectable) and self._item_enabled(it):
                it._selected = True
            elif not keep:
                it._selected = False
        self.update()
        self._selection_changed()

    def _branch_click(self, item, pos): return False

    def _check_click(self, item, col, pos):
        if not (item._flags & int(Qt.ItemIsUserCheckable)):
            return False
        idx = self.indexFromItem(item, col)
        if idx.data(Qt.CheckStateRole) is None:
            return False
        r = self.visualItemRect(item) if col == 0 else self.visualRect(idx)
        opt = self._option(item, r, col)
        from .style import _item_layout
        cr = _item_layout(opt, self).get("check")
        if cr is None or not cr.adjusted(-3, -3, 3, 3).contains(pos.toPoint() if hasattr(pos, "toPoint") else pos):
            return False
        cur = int(idx.data(Qt.CheckStateRole) or 0)
        new = 0 if cur == 2 else 2
        if isinstance(item, QTreeWidgetItem):
            item.setCheckState(col, new)
        else:
            item.setCheckState(new)
            if isinstance(item, QListWidgetItem) and self is item._view:
                self.itemChanged.emit(item)
        return True

    def mouseMoveEvent(self, e):
        if self._header_mouse(e, "move"):
            e.accept()
            return
        pos = e.position()
        if getattr(self, "_dnd", None):
            self._dnd_move(pos.x(), pos.y())
            e.accept()
            return
        press = getattr(self, "_press", None)
        if press is not None and press[0] is not None and press[2] == Qt.LeftButton and self._dnd_on() \
                and int(e.buttons()) & int(Qt.LeftButton) and press[0]._flags & int(Qt.ItemIsDragEnabled):
            px, py = self._press_pos
            if abs(pos.x() - px) + abs(pos.y() - py) >= QApplication.startDragDistance():
                self._defer_sel = None
                self._dnd = {"items": self._dragged_items(press[0]), "target": None}
                self._dnd_move(pos.x(), pos.y())
                e.accept()
                return
        item, col = self._hit(pos.x(), pos.y())
        if item is not self._hover:
            self._hover = item
            self.update()
            if item is not None:
                self.entered.emit(self.indexFromItem(item, col))
                self._item_entered(item, col)
        if int(e.buttons()) & int(Qt.LeftButton) and self._sel_mode == 3 and self._anchor is not None and item is not None \
                and self._drag_mode == 0:
            self._select_range(self._anchor, item)
            self._set_current(item)
        e.accept()

    def _item_entered(self, item, col): pass

    def mouseReleaseEvent(self, e):
        if self._header_mouse(e, "release"):
            e.accept()
            return
        pos = e.position()
        if getattr(self, "_dnd", None):
            self._press = None
            self._dnd_drop(pos.x(), pos.y())
            e.accept()
            return
        item, col = self._hit(pos.x(), pos.y())
        press = self._press
        self._press = None
        if getattr(self, "_defer_sel", None) is not None:
            it, self._defer_sel = self._defer_sel, None
            self._anchor = it
            self._set_current(it, select=True, clear=True)
            self._selection_changed()
        if press is not None and item is not None and press[0] is item:
            self.clicked.emit(self.indexFromItem(item, col))
            self._item_clicked(item, col)
        e.accept()

    def _item_clicked(self, item, col): pass

    def mouseDoubleClickEvent(self, e):
        if self._header_mouse(e, "dbl"):
            e.accept()
            return
        pos = e.position()
        item, col = self._hit(pos.x(), pos.y())
        if item is None:
            e.accept()
            return
        self.doubleClicked.emit(self.indexFromItem(item, col))
        self._item_double_clicked(item, col)
        if self._edit_triggers & 2 and item._flags & int(Qt.ItemIsEditable):
            self.editItem(item, col)
        else:
            self.activated.emit(self.indexFromItem(item, col))
            self._item_activated(item, col)
        e.accept()

    def _item_double_clicked(self, item, col): pass
    def _item_activated(self, item, col): pass

    def leaveEvent(self, e):
        if self._hover is not None:
            self._hover = None
            self.update()

    def keyPressEvent(self, e):
        k = int(e.key())
        rows = [r["item"] for r in self._rows() if self._item_enabled(r["item"])]
        cur = self._current
        i = rows.index(cur) if cur in rows else -1
        mods = int(e.modifiers())
        target = None
        if k == int(Qt.Key_Down):
            target = rows[min(len(rows) - 1, i + 1)] if rows else None
        elif k == int(Qt.Key_Up):
            target = rows[max(0, i - 1)] if rows and i > 0 else (rows[0] if rows else None)
        elif k == int(Qt.Key_Home):
            target = rows[0] if rows else None
        elif k == int(Qt.Key_End):
            target = rows[-1] if rows else None
        elif k == int(Qt.Key_PageDown):
            target = rows[min(len(rows) - 1, i + 10)] if rows else None
        elif k == int(Qt.Key_PageUp):
            target = rows[max(0, i - 10)] if rows else None
        elif k in (int(Qt.Key_Return), int(Qt.Key_Enter)) and cur is not None:
            self.activated.emit(self.indexFromItem(cur))
            self._item_activated(cur, 0)
            e.accept()
            return
        elif k == int(Qt.Key_F2) and cur is not None and cur._flags & int(Qt.ItemIsEditable) and self._edit_triggers & 8:
            self.editItem(cur, 0)
            e.accept()
            return
        elif k == int(Qt.Key_Space) and cur is not None and cur._flags & int(Qt.ItemIsUserCheckable):
            idx = self.indexFromItem(cur)
            if idx.data(Qt.CheckStateRole) is not None:
                new = 0 if int(idx.data(Qt.CheckStateRole)) == 2 else 2
                if isinstance(cur, QTreeWidgetItem):
                    cur.setCheckState(0, new)
                else:
                    cur.setCheckState(new)
                e.accept()
                return
        elif k == ord("A") and mods & int(Qt.ControlModifier):
            self.selectAll()
            e.accept()
            return
        elif self._tree_key(k):
            e.accept()
            return
        if target is not None:
            if mods & int(Qt.ShiftModifier) and self._sel_mode == 3 and self._anchor is not None:
                self._select_range(self._anchor, target)
                self._set_current(target)
            else:
                self._anchor = target
                self._set_current(target, select=self._sel_mode != 0, clear=self._sel_mode in (1, 3, 4))
            self.scrollToItem(target)
            e.accept()
            return
        e.ignore()

    def _tree_key(self, k): return False

    def wheelEvent(self, e): e.ignore()

    def contextMenuEvent(self, e):
        e.ignore()

    def event(self, ev):
        if ev.type() == QEvent.ToolTip:
            return True
        return super().event(ev)

    # ---- editing in place
    def editItem(self, item, col=0):
        if item is None:
            return
        self._close_editor(True)
        d = self._delegate_for(col)
        idx = self.indexFromItem(item, col)
        r = self._content_rect(item, col, text_only=True)
        if r is None:
            return
        ed = d.createEditor(self, self._option(item, r, col), idx)
        if ed is None:
            return
        self._editor, self._editor_item, self._editor_col = ed, item, col
        ed._container = None
        bridge.set_prop(ed._nid, "free", True)
        bridge.set_prop(ed._nid, "inview", True)
        ed._hidden = None
        ed._auto_hidden = False
        bridge.place(ed._nid, self._nid)
        d.setEditorData(ed, idx)
        bridge.set_prop(ed._nid, "geom", [r.x(), r.y(), r.width(), r.height()])
        ed._apply_visibility()
        ed.setFocus()
        if isinstance(ed, QLineEdit):
            ed.selectAll()
            ed.returnPressed.connect(lambda: self._close_editor(True))
            ed.editingFinished.connect(lambda: self._close_editor(True))

    def _close_editor(self, commit):
        ed, item, col = self._editor, self._editor_item, getattr(self, "_editor_col", 0)
        if ed is None:
            return
        self._editor = self._editor_item = None
        if commit and item is not None:
            d = self._delegate_for(col)
            d.setModelData(ed, self.model(), self.indexFromItem(item, col))
        ed.hide()
        ed.deleteLater()
        self.setFocus()
        self.update()

    def closeEditor(self, ed, hint=0):
        self._close_editor(False)

    def commitData(self, ed):
        pass

    def isPersistentEditorOpen_(self, *a): return self._editor is not None

    # ---- widgets on rows
    def setItemWidget(self, item, *a):
        w = a[-1]
        if w is None:
            self.removeItemWidget(item)
            return
        old = self._item_widgets.get(id(item))
        if old is not None and old[1] is not w:
            old[1].deleteLater()
        self._item_widgets[id(item)] = (item, w)
        if w._container is not None:
            w._container._forget(w)
        from .core import QObject as _QO
        _QO.setParent(w, self)
        w._container = None
        w._hidden = None
        w._auto_hidden = False
        bridge.set_prop(w._nid, "free", True)
        bridge.set_prop(w._nid, "inview", True)
        bridge.set_prop(w._nid, "win", None)
        bridge.place(w._nid, self._nid)
        w._apply_visibility()
        self._relayout_soon()

    def itemWidget(self, item, *a):
        e = self._item_widgets.get(id(item))
        return e[1] if e is not None else None

    def removeItemWidget(self, item, *a):
        e = self._item_widgets.pop(id(item), None)
        if e is not None:
            e[1].deleteLater()
            self._relayout_soon()

    def _forget_item(self, it):
        if self._current is it:
            self._current = None
        if self._hover is it:
            self._hover = None
        if self._anchor is it:
            self._anchor = None
        e = self._item_widgets.pop(id(it), None)
        if e is not None:
            e[1].deleteLater()

    def _item_changed(self, item, role):
        self._relayout_soon()

    def sizeHint(self):
        return QSize(256, 192)


for _n in ("SelectionMode", "SelectionBehavior", "EditTrigger", "EditTriggers", "DragDropMode", "ScrollMode",
           "ScrollHint", "DropIndicatorPosition", "CursorAction"):
    setattr(QAbstractItemView, _n, QAbstractItemView)


# ============================================================================================ lists
@native
class QListWidget(QAbstractItemView):
    ListMode, IconMode = 0, 1
    LeftToRight, TopToBottom = 0, 1
    Static, Free, Snap = 0, 1, 2
    Fixed, Adjust = 0, 1
    ViewMode = Flow = Movement = ResizeMode = LayoutMode = None
    itemClicked = Signal(object)
    itemDoubleClicked = Signal(object)
    itemActivated = Signal(object)
    itemChanged = Signal(object)
    itemPressed = Signal(object)
    itemEntered = Signal(object)
    itemSelectionChanged = Signal()
    currentItemChanged = Signal(object, object)
    currentRowChanged = Signal(int)
    currentTextChanged = Signal(str)
    _NATIVE_PAINT = False

    def __init__(self, parent=None, **k):
        self._items = []
        self._view_mode = 0
        self._flow = 1
        self._wrapping = False
        self._sorting = False
        super().__init__(parent, **k)
        self._isz = QSize(24, 24)          # Qt's list-view icon size (trees and tables use the small one, 16)
        self._isz_set = False

    def setIconSize(self, s):
        self._isz_set = True
        super().setIconSize(s)

    def _all_items(self): return self._items
    def _top_count(self): return len(self._items)
    def _top_item(self, row, col=0): return self._items[row] if 0 <= row < len(self._items) else None
    def indexFromItem(self, it, col=0):
        return QModelIndex(self._items.index(it), 0, it, self.model()) if it in self._items else QModelIndex()

    def setViewMode(self, m):
        self._view_mode = int(m)
        if not getattr(self, "_isz_set", True):
            self._isz = QSize(32, 32) if self._view_mode == 1 else QSize(24, 24)     # icon view: the large size
        if self._view_mode == 1:
            self._flow = 0
            self._wrapping = True
        self._relayout_soon()

    def viewMode(self): return Flag(self._view_mode)
    def setFlow(self, f): self._flow = int(f); self._relayout_soon()
    def setWrapping(self, b): self._wrapping = bool(b); self._relayout_soon()
    def setMovement(self, m): pass
    def setResizeMode(self, m): pass
    def setLayoutMode(self, m): pass
    def setBatchSize(self, n): pass
    def setSortingEnabled(self, b): self._sorting = bool(b)
    def isSortingEnabled(self): return self._sorting
    def setSelectionRectVisible(self, b): pass

    # items
    def addItem(self, x):
        self.insertItem(len(self._items), x)

    def addItems(self, texts):
        for t in texts:
            self.addItem(str(t))

    def insertItem(self, row, x):
        it = QListWidgetItem(x) if isinstance(x, str) else x
        if it._view is not None and it._view is not self:
            it._view.takeItem(it._view.row(it))
        it._view = self
        row = max(0, min(int(row), len(self._items)))
        self._items.insert(row, it)
        if self._sorting:
            self._items.sort()
        self._relayout_soon()

    def insertItems(self, row, texts):
        for k, t in enumerate(texts):
            self.insertItem(row + k, str(t))

    def takeItem(self, row):
        if not 0 <= row < len(self._items):
            return None
        it = self._items.pop(row)
        was_current = it is self._current
        was_sel = it._selected
        self._forget_item(it)
        it._view = None
        it._selected = False
        self._relayout_soon()
        if was_current:
            nxt = self._items[min(row, len(self._items) - 1)] if self._items else None
            self._set_current(nxt, select=False)
        if was_sel:
            self._selection_changed()
        return it

    def item(self, row): return self._items[row] if 0 <= row < len(self._items) else None
    def row(self, it): return self._items.index(it) if it in self._items else -1
    def count(self): return len(self._items)

    def clear(self):
        had_sel = any(it._selected for it in self._items)
        prev = self._current
        for it in self._items:
            self._forget_item(it)
            it._view = None
        self._items = []
        self._current = None
        self._relayout_soon()
        if prev is not None:
            self._current_changed(None, prev)
        if had_sel:
            self._selection_changed()

    def currentItem(self): return self._current
    def currentRow(self): return self.row(self._current) if self._current is not None else -1

    def setCurrentItem(self, it, flags=None):
        if flags is not None:
            self._set_current(it, select=bool(int(flags) & 2), clear=bool(int(flags) & 1))
        else:
            self._set_current(it, select=self._sel_mode != 0, clear=self._sel_mode in (1, 3, 4))

    def setCurrentRow(self, row, flags=None):
        self.setCurrentItem(self.item(row) if row >= 0 else None, flags)

    def _current_changed(self, item, prev):
        self.currentItemChanged.emit(item, prev)
        self.currentRowChanged.emit(self.row(item) if item is not None else -1)
        self.currentTextChanged.emit(item.text() if item is not None else "")

    def findItems(self, text, flags=0):
        f = int(flags)
        out = []
        for it in self._items:
            t = it.text()
            if (f & 1 and text.lower() in t.lower()) or (f & 2 and t.startswith(text)) or t == text or \
                    (f & 8 and t.lower() == text.lower()):
                out.append(it)
        return out

    def sortItems(self, order=0):
        self._items.sort(reverse=int(order) == 1)
        self._relayout_soon()

    def itemFromIndex(self, idx):
        return idx.internalPointer() if idx is not None and idx.isValid() else None

    def items(self, *a): return list(self._items)

    # rows
    def _build_rows(self):
        rows = []
        y = self._spacing
        vw = self._viewport_size()[0]
        if self._view_mode == 1 or (self._flow == 0 and self._wrapping):
            grid = getattr(self, "_grid", QSize())
            x = self._spacing
            row_h = 0
            for it in self._items:
                if it._hidden:
                    continue
                opt = self._option(it, QRect(0, 0, 100, 100))
                if grid.isValid() and grid.width() > 0:
                    w, h = grid.width(), grid.height()
                else:
                    s = self._delegate_for(0).sizeHint(opt, self.indexFromItem(it))
                    h0 = it.sizeHint()
                    w = h0.width() if h0.width() > 0 else max(s.width(), self._isz.width() + 16)
                    h = h0.height() if h0.height() > 0 else s.height() + self._isz.height() if self._view_mode == 1 else s.height()
                if x + w > vw and x > self._spacing:
                    x = self._spacing
                    y += row_h + self._spacing
                    row_h = 0
                rows.append({"item": it, "x": x, "y": y, "h": h, "rw": w, "w": x + w})
                x += w + self._spacing
                row_h = max(row_h, h)
            return rows
        for it in self._items:
            if it._hidden:
                continue
            opt = self._option(it, QRect(0, 0, vw, 20))
            h = self._row_height(it, opt)
            hint = it.sizeHint()
            iw = hint.width() if hint.width() > 0 else self._delegate_for(0).sizeHint(opt, self.indexFromItem(it)).width()
            rows.append({"item": it, "y": y, "h": h, "w": iw})        # (wider than the view: it scrolls sideways)
            y += h + self._spacing
        return rows

    def _paint_row(self, p, r, i, y, sx):
        item = r["item"]
        if id(item) in self._item_widgets:
            return
        rect = QRect(r.get("x", 0) - sx, y, r.get("rw", self._viewport_size()[0]), r["h"])
        opt = self._option(item, rect, 0, i)
        if self._view_mode == 1:
            opt.decorationPosition = 2
            opt.displayAlignment = Flag(int(Qt.AlignHCenter | Qt.AlignTop))
        self._delegate_for(0).paint(p, opt, self.indexFromItem(item))

    # signals from the base
    def _item_pressed(self, item, col): self.itemPressed.emit(item)
    def _item_clicked(self, item, col): self.itemClicked.emit(item)
    def _item_double_clicked(self, item, col): self.itemDoubleClicked.emit(item)
    def _item_activated(self, item, col): self.itemActivated.emit(item)
    def _item_entered(self, item, col):
        if self._tracking:
            self.itemEntered.emit(item)

    def _item_changed(self, item, role):
        super()._item_changed(item, role)
        if role in (0, 10) and item in self._items:
            self.itemChanged.emit(item)

    def _set_selected(self, item, on, emit=True):
        return super()._set_selected(item, on, emit)

    def dropEvent(self, e):
        """QListView::dropEvent for a move inside the list: the dragged rows go, in order, to the drop line
        (dropping on the middle of a row that takes drops moves nothing in a list, as in Qt)."""
        d = getattr(self, "_dnd", None)
        if not d or not d.get("target"):
            return
        item, where = d["target"]
        if where == "on":
            return
        r = len(self._items) if item is None else self.row(item) + (1 if where == "below" else 0)
        moving = sorted((it for it in d["items"] if it in self._items), key=self._items.index)
        for it in moving:
            i = self._items.index(it)
            if r != i and r != i + 1:
                self._items.pop(i)
                self._items.insert(r - 1 if i < r else r, it)
                i = self._items.index(it)
            r = i + 1
        self._relayout_soon()
        self.update()
        e.accept()

    def mimeData(self, items): return None

    def supportedDropActions(self): return Qt.MoveAction


for _n in ("ViewMode", "Flow", "Movement", "ResizeMode", "LayoutMode"):
    setattr(QListWidget, _n, QListWidget)


@native
class QListView(QListWidget):
    pass


# ============================================================================================ trees
@native
class QTreeWidget(QAbstractItemView):
    itemClicked = Signal(object, int)
    itemDoubleClicked = Signal(object, int)
    itemActivated = Signal(object, int)
    itemChanged = Signal(object, int)
    itemPressed = Signal(object, int)
    itemEntered = Signal(object, int)
    itemExpanded = Signal(object)
    itemCollapsed = Signal(object)
    itemSelectionChanged = Signal()
    currentItemChanged = Signal(object, object)
    expanded = Signal(object)
    collapsed = Signal(object)
    _NATIVE_PAINT = False

    def __init__(self, parent=None, **k):
        self._root = QTreeWidgetItem()
        self._ncols = 1
        self._header = None
        self._indent = 20
        self._root_deco = True
        self._items_expandable = True
        self._expand_dbl = True
        self._sort_col = 0
        self._sorting = False
        self._header_hidden = False
        super().__init__(parent, **k)
        self._root._view = self
        self._header = QHeaderView(Qt.Horizontal, self)
        self._header._stretch_last = True
        self._header._labels = {0: "1"}

    def header(self): return self._header
    def headerItem(self):
        it = QTreeWidgetItem([self._header._labels.get(i, "") for i in range(self._ncols)])
        return it
    def setHeaderItem(self, it):
        self._header._labels = {i: it.text(i) for i in range(it.columnCount())}
        self.setColumnCount(max(self._ncols, it.columnCount()))
    def setHeaderLabels(self, labels):
        self._header._labels = {i: str(t) for i, t in enumerate(labels)}
        self.setColumnCount(max(1, len(labels)))
    def setHeaderLabel(self, t): self.setHeaderLabels([t])
    def setHeaderHidden(self, b): self._header_hidden = bool(b); self._relayout_soon()
    def isHeaderHidden(self): return self._header_hidden
    def setColumnCount(self, n): self._ncols = max(1, int(n)); self._relayout_soon()
    def columnCount(self): return self._ncols
    def _col_count(self): return self._ncols
    def setIndentation(self, n): self._indent = int(n); self._relayout_soon()
    def indentation(self): return self._indent
    def setRootIsDecorated(self, b): self._root_deco = bool(b); self._relayout_soon()
    def rootIsDecorated(self): return self._root_deco
    def setItemsExpandable(self, b): self._items_expandable = bool(b)
    def setExpandsOnDoubleClick(self, b): self._expand_dbl = bool(b)
    def setAnimated(self, b): pass
    def setAllColumnsShowFocus(self, b): pass
    def setUniformRowHeights(self, b): pass
    def setSortingEnabled(self, b): self._sorting = bool(b)
    def isSortingEnabled(self): return self._sorting
    def setColumnWidth(self, c, w): self._header.resizeSection(c, w)
    def columnWidth(self, c): return self._header.sectionSize(c)
    def setColumnHidden(self, c, b): self._header.setSectionHidden(c, b)
    def isColumnHidden(self, c): return self._header.isSectionHidden(c)
    def resizeColumnToContents(self, c): self._header._sizes.pop(int(c), None); self._header._modes.setdefault(int(c), 3); self._relayout_soon()
    def setFirstItemColumnSpanned(self, it, b): it.setFirstColumnSpanned(b)

    def invisibleRootItem(self): return self._root
    def topLevelItemCount(self): return self._root.childCount()
    def topLevelItem(self, i): return self._root.child(i)
    def indexOfTopLevelItem(self, it): return self._root.indexOfChild(it)
    def addTopLevelItem(self, it): self._root.addChild(it)
    def addTopLevelItems(self, its): self._root.addChildren(its)
    def dropEvent(self, e):
        """QTreeWidget::dropEvent for a move inside the tree: the dragged rows are taken out, then put back at the
        drop line, or as the last children of the row dropped on."""
        d = getattr(self, "_dnd", None)
        if not d or not d.get("target"):
            return
        item, where = d["target"]
        if where == "viewport":
            parent, row = self._root, -1
        elif where == "on":
            parent, row = item, -1
        else:
            parent = item._parent if item._parent is not None else self._root
            row = parent._kids.index(item) + (1 if where == "below" else 0)
        anchor = parent._kids[row] if 0 <= row < len(parent._kids) else None
        taken = []
        for it in d["items"]:
            if it._parent is not None:
                it._parent.removeChild(it)
            taken.append(it)
        for it in taken:
            if row == -1:
                parent.insertChild(len(parent._kids), it)
            else:
                r = parent._kids.index(anchor) if anchor is not None and anchor in parent._kids else row
                parent.insertChild(min(r, len(parent._kids)), it)
        e.accept()

    def insertTopLevelItem(self, i, it): self._root.insertChild(i, it)
    def insertTopLevelItems(self, i, its): self._root.insertChildren(i, its)
    def takeTopLevelItem(self, i): return self._root.takeChild(i)

    def clear(self):
        prev = self._current
        for it in self._all_items():
            self._forget_item(it)
        self._root._kids = []
        self._current = None
        self._relayout_soon()
        if prev is not None:
            self.currentItemChanged.emit(None, prev)
        self._selection_changed()

    def _walk(self, it=None, only_visible=False):
        it = it or self._root
        for c in it._kids:
            yield c
            if not only_visible or c._expanded:
                yield from self._walk(c, only_visible)

    def _all_items(self): return list(self._walk())
    def _top_count(self): return self._root.childCount()
    def _top_item(self, row, col=0): return self._root.child(row)

    def indexFromItem(self, it, col=0):
        if it is None:
            return QModelIndex()
        par = it._parent or self._root
        return QModelIndex(par.indexOfChild(it), col, it, self.model())

    def itemFromIndex(self, idx):
        return idx.internalPointer() if idx is not None and idx.isValid() else None

    def currentItem(self): return self._current
    def currentColumn(self): return 0

    def setCurrentItem(self, it, col=0, flags=None):
        if flags is not None:
            self._set_current(it, select=bool(int(flags) & 2), clear=bool(int(flags) & 1))
        else:
            self._set_current(it, select=self._sel_mode != 0, clear=self._sel_mode in (1, 3, 4))

    def _current_changed(self, item, prev):
        self.currentItemChanged.emit(item, prev)

    def expandItem(self, it): it.setExpanded(True)
    def collapseItem(self, it): it.setExpanded(False)

    def expandAll(self):
        for it in self._walk():
            it._expanded = True
        self._relayout_soon()

    def collapseAll(self):
        for it in self._walk():
            it._expanded = False
        self._relayout_soon()

    def expand(self, idx): self.expandItem(idx.internalPointer())
    def collapse(self, idx): self.collapseItem(idx.internalPointer())
    def isExpanded(self, idx): return idx.internalPointer()._expanded
    def setExpanded(self, idx, b): idx.internalPointer().setExpanded(b)
    def expandToDepth(self, d):
        def go(it, depth):
            for c in it._kids:
                c._expanded = depth < d
                go(c, depth + 1)
        go(self._root, 0)
        self._relayout_soon()

    def findItems(self, text, flags=0, col=0):
        f = int(flags)
        src = self._walk() if f & 64 else iter(self._root._kids)
        out = []
        for it in src:
            t = it.text(col)
            if t == text or (f & 1 and text.lower() in t.lower()) or (f & 2 and t.startswith(text)):
                out.append(it)
        return out

    def sortItems(self, col, order=0):
        self._sort_col = int(col)

        def go(it):
            it._kids.sort(key=lambda c: c.text(col), reverse=int(order) == 1)
            for c in it._kids:
                go(c)
        go(self._root)
        self._relayout_soon()

    def itemAbove(self, it):
        rows = [r["item"] for r in self._rows()]
        i = rows.index(it) if it in rows else -1
        return rows[i - 1] if i > 0 else None

    def itemBelow(self, it):
        rows = [r["item"] for r in self._rows()]
        i = rows.index(it) if it in rows else -1
        return rows[i + 1] if 0 <= i < len(rows) - 1 else None

    def editItem(self, item, col=0):
        super().editItem(item, col)

    # rows and columns
    def _header_h(self):
        if self._header_hidden or self._header._hidden:
            return 0
        return getattr(self._header, "_fixed_h", None) or QFontMetrics(self.font()).height() + 10

    def _section_sizes(self, orient=1):
        vw = self._viewport_size()[0]
        n = self._ncols
        sizes = []
        for c in range(n):
            if c in self._header._hidden_sections:
                sizes.append(0)
                continue
            mode = self._header._modes.get(c, self._header._default_mode)
            if mode == 3:
                sizes.append(self._content_width(c))
            elif c in self._header._sizes:
                sizes.append(self._header._sizes[c])
            else:
                sizes.append(self._header._default_size)
        stretch = [c for c in range(n) if self._header._modes.get(c, self._header._default_mode) == 1]
        if not stretch and self._header._stretch_last and n:
            stretch = [n - 1]
        if stretch:
            fixed = sum(s for c, s in enumerate(sizes) if c not in stretch)
            left = max(0, vw - fixed)
            for c in stretch:
                sizes[c] = max(self._header._min_size, left // len(stretch))
        return sizes

    def _content_width(self, c):
        fm = QFontMetrics(self.font())
        w = fm.horizontalAdvance(self._header._labels.get(c, "")) + 16
        for it in self._walk(only_visible=True):
            depth = 0
            p = it._parent
            while p is not None and p is not self._root:
                depth += 1
                p = p._parent
            extra = (depth + (1 if self._root_deco else 0)) * self._indent if c == 0 else 0
            ic = 0 if it.icon(c).isNull() else self._isz.width() + 4
            ck = 18 if it._cols.get(c, {}).get(10) is not None else 0
            w = max(w, fm.horizontalAdvance(it.text(c)) + extra + ic + ck + 14)
        return w

    def _build_rows(self):
        rows = []
        y = 0
        vw = self._viewport_size()[0]

        def go(par, depth):
            nonlocal y
            for it in par._kids:
                if it._hidden:
                    continue
                opt = self._option(it, QRect(0, 0, vw, 20))
                h = max(self._row_height(it, opt, c) for c in range(self._ncols))
                rows.append({"item": it, "y": y, "h": h, "depth": depth, "w": sum(self._section_sizes())})
                y += h
                if it._expanded:
                    go(it, depth + 1)
        go(self._root, 0)
        return rows

    def _row_height(self, item, opt, col=0):
        if not item._cols.get(col) and col > 0:
            return 1
        return super()._row_height(item, opt, col)

    def _content_size(self, rows):
        w = sum(self._section_sizes())
        h = (rows[-1]["y"] + rows[-1]["h"]) if rows else 0
        return w, h

    def _content_rect(self, item, col=0, text_only=False, widget=False):
        for r in self._rows():
            if r["item"] is item:
                sizes = self._section_sizes()
                x = sum(sizes[:col])
                w = sizes[col] if col < len(sizes) else 100
                if col == 0:
                    ind = (r["depth"] + (1 if self._root_deco else 0)) * self._indent
                    x += ind
                    w -= ind
                if item._span and col == 0:
                    w = sum(sizes) - x
                return QRect(x, r["y"], max(0, w), r["h"])
        return None

    def _col_at(self, cx):
        acc = 0
        for c, s in enumerate(self._section_sizes()):
            if acc <= cx < acc + s:
                return c
            acc += s
        return 0

    def visualItemRect(self, item):
        for r in self._rows():
            if r["item"] is item:
                return QRect(-self._scroll[0], r["y"] - self._scroll[1], sum(self._section_sizes()), r["h"])
        return QRect()

    def _paint_row(self, p, r, i, y, sx):
        item = r["item"]
        sizes = self._section_sizes()
        full = QRect(-sx, y, max(sum(sizes), self._viewport_size()[0]), r["h"])
        # the row's background (selection across the row, as Qt's trees do with stylesheets)
        opt0 = self._option(item, full, 0, i)
        if int(opt0.state) & (QStyle.State_Selected | QStyle.State_MouseOver) or self._alt_rows:
            self.style().drawPrimitive(QStyle.PE_PanelItemViewItem, opt0, p, self)
        ind = (r["depth"] + (1 if self._root_deco else 0)) * self._indent
        if (item._kids or item._indicator == 0) and (self._root_deco or r["depth"] > 0):
            bx = ind - self._indent - sx
            from .style import _draw_branch
            _draw_branch(p, QRect(bx, y, self._indent, r["h"]), item._expanded)
        x = -sx
        for c in range(self._ncols):
            w = sizes[c] if c < len(sizes) else 0
            if w <= 0:
                continue
            cx = x + (ind if c == 0 else 0)
            cw = w - (ind if c == 0 else 0)
            if item._span and c == 0:
                cw = sum(sizes) - ind
            if id(item) in self._item_widgets and c == getattr(self, "_iw_col", 0):
                x += w
                continue
            rect = QRect(cx, y, max(0, cw), r["h"])
            opt = self._option(item, rect, c, i)
            # the row background is drawn already: the cell draws only its content
            opt.state = Flag(int(opt.state) & ~(QStyle.State_MouseOver | QStyle.State_Selected)) if not self._delegate_custom(c) else opt.state
            if int(opt0.state) & QStyle.State_Selected:
                opt._textcol = None
            self._delegate_for(c).paint(p, opt, self.indexFromItem(item, c))
            if item._span and c == 0:
                break
            x += w

    def _delegate_custom(self, c):
        d = self._delegate_for(c)
        return type(d).paint is not QAbstractItemDelegate.paint

    def _paint_header(self):
        if self._header_h() <= 0:
            return None
        ops = []
        p = QPainter(ops)
        _paint_header_row(p, self, self._section_sizes(), [self._header._labels.get(c, "") for c in range(self._ncols)],
                          self._header_h(), self._scroll[0], self._header)
        p.end()
        return ops

    def _branch_click(self, item, pos):
        for r in self._rows():
            if r["item"] is item:
                ind = (r["depth"] + (1 if self._root_deco else 0)) * self._indent
                x = pos.x() + self._scroll[0]
                if item._kids and ind - self._indent <= x < ind and self._items_expandable:
                    item.setExpanded(not item._expanded)
                    return True
        return False

    def mouseDoubleClickEvent(self, e):
        pos = e.position()
        item, col = self._hit(pos.x(), pos.y())
        if item is not None and item._kids and self._expand_dbl and not (item._flags & int(Qt.ItemIsEditable) and self._edit_triggers & 2):
            self.itemDoubleClicked.emit(item, col)
            self.doubleClicked.emit(self.indexFromItem(item, col))
            item.setExpanded(not item._expanded)
            e.accept()
            return
        super().mouseDoubleClickEvent(e)

    def _tree_key(self, k):
        cur = self._current
        if cur is None:
            return False
        if k == int(Qt.Key_Right):
            if cur._kids and not cur._expanded:
                cur.setExpanded(True)
            elif cur._kids:
                self._set_current(cur._kids[0], select=True, clear=True)
            return True
        if k == int(Qt.Key_Left):
            if cur._expanded:
                cur.setExpanded(False)
            elif cur._parent is not None and cur._parent is not self._root:
                self._set_current(cur._parent, select=True, clear=True)
            return True
        return False

    def _item_pressed(self, item, col): self.itemPressed.emit(item, col)
    def _item_clicked(self, item, col): self.itemClicked.emit(item, col)
    def _item_double_clicked(self, item, col): self.itemDoubleClicked.emit(item, col)
    def _item_activated(self, item, col): self.itemActivated.emit(item, col)
    def _item_entered(self, item, col):
        if self._tracking:
            self.itemEntered.emit(item, col)

    def setItemWidget(self, item, col, w):
        self._iw_col = int(col)
        super().setItemWidget(item, w)


@native
class QTreeView(QTreeWidget):
    pass


# ============================================================================================ tables
@native
class QTableWidget(QAbstractItemView):
    itemClicked = Signal(object)
    itemDoubleClicked = Signal(object)
    itemActivated = Signal(object)
    itemChanged = Signal(object)
    itemPressed = Signal(object)
    itemEntered = Signal(object)
    itemSelectionChanged = Signal()
    currentItemChanged = Signal(object, object)
    currentCellChanged = Signal(int, int, int, int)
    cellClicked = Signal(int, int)
    cellDoubleClicked = Signal(int, int)
    cellChanged = Signal(int, int)
    cellActivated = Signal(int, int)
    cellPressed = Signal(int, int)
    cellEntered = Signal(int, int)
    _NATIVE_PAINT = False

    def __init__(self, *a, **k):
        nums = [x for x in a if isinstance(x, int) and not isinstance(x, bool)]
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        self._nrows = nums[0] if nums else 0
        self._ncols = nums[1] if len(nums) > 1 else 0
        self._cells = {}             # (r, c) -> item
        self._cell_widgets = {}      # (r, c) -> widget
        self._hlabels = {}
        self._vlabels = {}
        self._row_h = {}
        self._spans = {}
        self._cur_cell = (-1, -1)
        self._grid_style = 1
        self._sorting = False
        super().__init__(parent, **k)
        self._hheader = QHeaderView(Qt.Horizontal, self)
        self._vheader = QHeaderView(Qt.Vertical, self)
        self._hheader._align = int(Qt.AlignCenter)        # Qt: a table's column titles are centred (a tree's are not)
        self._vheader._default_size = 30
        self._edit_triggers = 2 | 8 | 4

    def horizontalHeader(self): return self._hheader
    def verticalHeader(self): return self._vheader
    def setRowCount(self, n):
        n = int(n)
        for (r, c) in [k for k in self._cells if k[0] >= n]:
            self._drop_cell(r, c)
        for (r, c) in [k for k in self._cell_widgets if k[0] >= n]:
            self.removeCellWidget(r, c)
        self._nrows = n
        self._relayout_soon()
    def setColumnCount(self, n):
        n = int(n)
        for (r, c) in [k for k in self._cells if k[1] >= n]:
            self._drop_cell(r, c)
        for (r, c) in [k for k in self._cell_widgets if k[1] >= n]:
            self.removeCellWidget(r, c)
        self._ncols = n
        self._relayout_soon()
    def rowCount(self): return self._nrows
    def columnCount(self): return self._ncols
    def _col_count(self): return self._ncols
    def _top_count(self): return self._nrows
    def _top_item(self, row, col=0): return self._cells.get((row, col))

    def _drop_cell(self, r, c):
        it = self._cells.pop((r, c), None)
        if it is not None:
            self._forget_item(it)
            it._view = None

    def setItem(self, r, c, it):
        old = self._cells.get((r, c))
        if old is not None and old is not it:
            self._forget_item(old)
            old._view = None
        it._view = self
        self._cells[(int(r), int(c))] = it
        self._relayout_soon()

    def item(self, r, c): return self._cells.get((int(r), int(c)))

    def takeItem(self, r, c):
        it = self._cells.pop((int(r), int(c)), None)
        if it is not None:
            self._forget_item(it)
            it._view = None
            self._relayout_soon()
        return it

    def row(self, it):
        for (r, c), x in self._cells.items():
            if x is it:
                return r
        return -1

    def column(self, it):
        for (r, c), x in self._cells.items():
            if x is it:
                return c
        return -1

    def _all_items(self): return list(self._cells.values())

    def indexFromItem(self, it, col=None):
        for (r, c), x in self._cells.items():
            if x is it:
                return QModelIndex(r, c, it, self.model())
        return QModelIndex()

    def itemFromIndex(self, idx): return self._cells.get((idx.row(), idx.column()))

    def setHorizontalHeaderLabels(self, labels):
        self._hlabels = {i: str(t) for i, t in enumerate(labels)}
        if len(labels) > self._ncols:
            self._ncols = len(labels)
        self._relayout_soon()

    def setVerticalHeaderLabels(self, labels):
        self._vlabels = {i: str(t) for i, t in enumerate(labels)}
        self._relayout_soon()

    def setHorizontalHeaderItem(self, c, it): self._hlabels[int(c)] = it.text(); self._relayout_soon()
    def horizontalHeaderItem(self, c):
        return QTableWidgetItem(self._hlabels[c]) if c in self._hlabels else None
    def setVerticalHeaderItem(self, r, it): self._vlabels[int(r)] = it.text(); self._relayout_soon()
    def verticalHeaderItem(self, r):
        return QTableWidgetItem(self._vlabels[r]) if r in self._vlabels else None

    def setCellWidget(self, r, c, w):
        old = self._cell_widgets.get((int(r), int(c)))
        if old is not None and old is not w:
            old.deleteLater()
        self._cell_widgets[(int(r), int(c))] = w
        from .core import QObject as _QO
        if w._container is not None:
            w._container._forget(w)
        _QO.setParent(w, self)
        w._container = None
        w._hidden = None
        w._auto_hidden = False
        bridge.set_prop(w._nid, "free", True)
        bridge.set_prop(w._nid, "inview", True)
        bridge.set_prop(w._nid, "win", None)
        bridge.place(w._nid, self._nid)
        w._apply_visibility()
        self._relayout_soon()

    def cellWidget(self, r, c): return self._cell_widgets.get((int(r), int(c)))

    def removeCellWidget(self, r, c):
        w = self._cell_widgets.pop((int(r), int(c)), None)
        if w is not None:
            w.deleteLater()
            self._relayout_soon()

    def insertRow(self, r):
        r = int(r)
        self._cells = {((rr + 1 if rr >= r else rr), cc): it for (rr, cc), it in self._cells.items()}
        self._cell_widgets = {((rr + 1 if rr >= r else rr), cc): w for (rr, cc), w in self._cell_widgets.items()}
        self._nrows += 1
        self._relayout_soon()

    def removeRow(self, r):
        r = int(r)
        for c in range(self._ncols):
            self._drop_cell(r, c)
            self.removeCellWidget(r, c)
        self._cells = {((rr - 1 if rr > r else rr), cc): it for (rr, cc), it in self._cells.items()}
        self._cell_widgets = {((rr - 1 if rr > r else rr), cc): w for (rr, cc), w in self._cell_widgets.items()}
        self._nrows = max(0, self._nrows - 1)
        self._relayout_soon()

    def insertColumn(self, c):
        c = int(c)
        self._cells = {(rr, (cc + 1 if cc >= c else cc)): it for (rr, cc), it in self._cells.items()}
        self._ncols += 1
        self._relayout_soon()

    def removeColumn(self, c):
        c = int(c)
        for r in range(self._nrows):
            self._drop_cell(r, c)
            self.removeCellWidget(r, c)
        self._cells = {(rr, (cc - 1 if cc > c else cc)): it for (rr, cc), it in self._cells.items()}
        self._ncols = max(0, self._ncols - 1)
        self._relayout_soon()

    def clear(self):
        for k in list(self._cells):
            self._drop_cell(*k)
        for k in list(self._cell_widgets):
            self.removeCellWidget(*k)
        self._hlabels = {}
        self._vlabels = {}
        self._relayout_soon()

    def clearContents(self):
        for k in list(self._cells):
            self._drop_cell(*k)
        for k in list(self._cell_widgets):
            self.removeCellWidget(*k)
        self._relayout_soon()

    def currentRow(self): return self._cur_cell[0]
    def currentColumn(self): return self._cur_cell[1]
    def currentItem(self): return self._current

    def setCurrentCell(self, r, c, *a):
        prev = self._cur_cell
        self._cur_cell = (int(r), int(c))
        it = self._cells.get(self._cur_cell)
        self._set_current(it, select=True, clear=True)
        if prev != self._cur_cell:
            self.currentCellChanged.emit(int(r), int(c), prev[0], prev[1])

    def setCurrentItem(self, it, *a):
        r, c = self.row(it), self.column(it)
        if r >= 0:
            self.setCurrentCell(r, c)

    def _current_changed(self, item, prev):
        self.currentItemChanged.emit(item, prev)

    def selectedRanges(self):
        return [QTableWidgetSelectionRange(self.row(it), self.column(it), self.row(it), self.column(it))
                for it in self._selected_items()]

    def selectRow(self, r):
        for c in range(self._ncols):
            it = self._cells.get((int(r), c))
            if it is not None:
                it._selected = True
        self.setCurrentCell(r, 0)

    def setRangeSelected(self, rng, on):
        for r in range(rng.topRow(), rng.bottomRow() + 1):
            for c in range(rng.leftColumn(), rng.rightColumn() + 1):
                it = self._cells.get((r, c))
                if it is not None:
                    it._selected = bool(on)
        self.update()
        self._selection_changed()

    def setSpan(self, r, c, rs, cs): self._spans[(int(r), int(c))] = (int(rs), int(cs)); self._relayout_soon()
    def setShowGrid(self, b): self._show_grid = bool(b); self.update()
    def showGrid(self): return self._show_grid
    def setGridStyle(self, s): self._grid_style = int(s)
    def setCornerButtonEnabled(self, b): pass
    def setSortingEnabled(self, b): self._sorting = bool(b)
    def isSortingEnabled(self): return self._sorting
    def setColumnWidth(self, c, w): self._hheader.resizeSection(c, w)
    def columnWidth(self, c): return self._hheader.sectionSize(c)
    def setRowHeight(self, r, h): self._row_h[int(r)] = int(h); self._relayout_soon()
    def rowHeight(self, r): return self._row_h.get(int(r), self._vheader._default_size)
    def resizeColumnsToContents(self):
        for c in range(self._ncols):
            self._hheader._sizes[c] = self._content_width(c)
        self._relayout_soon()
    def resizeColumnToContents(self, c):
        self._hheader._sizes[int(c)] = self._content_width(int(c))
        self._relayout_soon()
    def resizeRowsToContents(self): self._relayout_soon()
    def resizeRowToContents(self, r): self._relayout_soon()
    def setColumnHidden(self, c, b): self._hheader.setSectionHidden(c, b)
    def setRowHidden(self, r, b): self._vheader.setSectionHidden(r, b); self._relayout_soon()
    def isRowHidden(self, r): return self._vheader.isSectionHidden(r)
    def isColumnHidden(self, c): return self._hheader.isSectionHidden(c)
    def setWordWrap(self, b): self._wrap = bool(b)
    def visualColumn(self, c): return c
    def visualRow(self, r): return r
    def columnAt(self, x): return self._col_at(x + self._scroll[0])
    def rowAt(self, y):
        it_r = self._row_at(y + self._scroll[1])
        return it_r

    def sortItems(self, col, order=0):
        rows = list(range(self._nrows))
        key = lambda r: (self._cells.get((r, col)).text() if self._cells.get((r, col)) else "")   # noqa: E731
        rows.sort(key=key, reverse=int(order) == 1)
        self._cells = {(rows.index(r), c): it for (r, c), it in self._cells.items()}
        self._relayout_soon()

    def _content_width(self, c):
        fm = QFontMetrics(self.font())
        w = fm.horizontalAdvance(self._hlabels.get(c, str(c + 1))) + 20
        for (r, cc), it in self._cells.items():
            if cc == c:
                w = max(w, fm.horizontalAdvance(it.text()) + 16 + (0 if it.icon().isNull() else self._isz.width() + 4)
                        + (18 if it._data.get(10) is not None else 0))
        for (r, cc), wd in self._cell_widgets.items():
            if cc == c:
                s = wd.sizeHint()
                w = max(w, s.width() if s.isValid() else 60)
        return w

    def _header_h(self):
        if self._hheader._hidden:
            return 0
        return getattr(self._hheader, "_fixed_h", None) or QFontMetrics(self.font()).height() + 10

    def _vheader_w(self):
        if self._vheader._hidden:
            return 0
        fm = QFontMetrics(self.font())
        return getattr(self._vheader, "_fixed_w", None) or max(fm.horizontalAdvance(self._vlabels.get(r, str(r + 1))) for r in range(max(1, self._nrows))) + 12

    def _section_sizes(self, orient=1):
        if orient == 2:
            return [0 if r in self._vheader._hidden_sections else self._row_h.get(r, self._vheader._default_size)
                    for r in range(self._nrows)]
        hd = self._hheader
        vw = max(0, self.width() - self._vheader_w() - 2)
        sizes = []
        for c in range(self._ncols):
            if c in hd._hidden_sections:
                sizes.append(0)
                continue
            mode = hd._modes.get(c, hd._default_mode)
            if mode == 3:
                sizes.append(self._content_width(c))
            else:
                sizes.append(hd._sizes.get(c, hd._default_size))
        stretch = [c for c in range(self._ncols) if hd._modes.get(c, hd._default_mode) == 1]
        if not stretch and hd._stretch_last and self._ncols:
            stretch = [self._ncols - 1]
        if stretch:
            fixed = sum(s for c, s in enumerate(sizes) if c not in stretch)
            left = max(0, vw - fixed)
            for c in stretch:
                sizes[c] = max(hd._min_size, left // len(stretch))
        return sizes

    def _build_rows(self):
        rows = []
        y = 0
        heights = self._section_sizes(2)
        cols = self._section_sizes(1)
        for r in range(self._nrows):
            h = heights[r]
            if h <= 0:
                continue
            for c in range(self._ncols):
                it = self._cells.get((r, c))
                if it is not None:
                    rows.append({"item": it, "y": y, "h": h, "r": r, "c": c, "x": sum(cols[:c]), "rw": cols[c]})
            rows.append({"item": None, "y": y, "h": h, "r": r, "c": -1, "x": 0, "rw": 0})
            y += h
        return rows

    def _content_size(self, rows):
        return sum(self._section_sizes(1)), sum(self._section_sizes(2))

    def _row_y(self, r):
        hs = self._section_sizes(2)
        return sum(hs[:r]), hs[r] if 0 <= r < len(hs) else 0

    def _row_at(self, cy):
        acc = 0
        for r, h in enumerate(self._section_sizes(2)):
            if acc <= cy < acc + h:
                return r
            acc += h
        return -1

    def _col_at(self, cx):
        acc = 0
        for c, s in enumerate(self._section_sizes(1)):
            if acc <= cx < acc + s:
                return c
            acc += s
        return -1

    def _hit(self, x, y):
        r, c = self._row_at(y + self._scroll[1]), self._col_at(x + self._scroll[0])
        if r < 0 or c < 0:
            return None, 0
        it = self._cells.get((r, c))
        if it is None and (r, c) not in self._cell_widgets:
            it = QTableWidgetItem("")
            self.setItem(r, c, it)
        return it, c

    def _content_rect(self, item, col=0, text_only=False, widget=False):
        r, c = self.row(item), self.column(item)
        if r < 0:
            return None
        y, h = self._row_y(r)
        cols = self._section_sizes(1)
        return QRect(sum(cols[:c]), y, cols[c] if c < len(cols) else 0, h)

    def visualItemRect(self, item):
        r = self._content_rect(item)
        return r.translated(-self._scroll[0], -self._scroll[1]) if r is not None else QRect()

    def _sync(self):
        super()._sync()
        cols = self._section_sizes(1)
        for (r, c), w in list(self._cell_widgets.items()):
            if w._deleted:
                continue
            y, h = self._row_y(r)
            if h <= 0 or c >= len(cols):
                bridge.set_prop(w._nid, "vis", False)
                continue
            x = sum(cols[:c])
            bridge.set_prop(w._nid, "geom", [x, y, cols[c], h])
            w._geom = QRect(0, 0, cols[c], h)
            w._geom_known = True
            w._apply_visibility()

    def paintEvent(self, e):
        p = QPainter(self)
        vw, vh = self._viewport_size()
        sx, sy = self._scroll
        bg = qss.color(qss.compute(self), "background")
        if bg and bg != "transparent":
            p.fillRect(QRectF(0, 0, vw, vh), QColor(bg))
        cols = self._section_sizes(1)
        heights = self._section_sizes(2)
        # setSpan: a cell drawn over the ones it covers (which are not drawn)
        covered = set()
        for (r0, c0), (rs, cs) in self._spans.items():
            for rr in range(r0, r0 + max(1, rs)):
                for cc in range(c0, c0 + max(1, cs)):
                    if (rr, cc) != (r0, c0):
                        covered.add((rr, cc))
        y = -sy
        for r in range(self._nrows):
            h = heights[r]
            if h <= 0:
                continue
            if y + h >= 0 and y <= vh:
                x = -sx
                for c in range(self._ncols):
                    w = cols[c]
                    if w > 0 and (r, c) not in self._cell_widgets and (r, c) not in covered:
                        it = self._cells.get((r, c))
                        span = self._spans.get((r, c))
                        if span:
                            rs, cs = span
                            rect = QRect(x, y, sum(cols[c:c + max(1, cs)]), sum(heights[r:r + max(1, rs)]))
                        else:
                            rect = QRect(x, y, w, h)
                        if it is not None:
                            opt = self._option(it, rect, c, r)
                            self._delegate_for(c).paint(p, opt, QModelIndex(r, c, it, self.model()))
                    x += w
            y += h
        if self._show_grid:
            p.setPen(QPen(QColor("#d5d9de"), 1))
            x = -sx
            for w in cols:
                x += w
                p.drawLine(QPointF(x - 0.5, 0), QPointF(x - 0.5, min(vh, y)))
            yy = -sy
            for h in heights:
                yy += h
                if h > 0:
                    p.drawLine(QPointF(0, yy - 0.5), QPointF(min(vw, sum(cols) - sx), yy - 0.5))
        p.end()

    def _paint_header(self):
        hh = self._header_h()
        vhw = self._vheader_w()
        if hh <= 0 and vhw <= 0:
            return None
        ops = []
        p = QPainter(ops)
        if hh > 0:
            p.save()
            p.translate(vhw, 0)
            _paint_header_row(p, self, self._section_sizes(1),
                              [self._hlabels.get(c, str(c + 1)) for c in range(self._ncols)], hh, self._scroll[0],
                              self._hheader)
            p.restore()
        if vhw > 0:
            p.save()
            p.translate(0, hh)
            _paint_vheader(p, self, self._section_sizes(2), [self._vlabels.get(r, str(r + 1)) for r in range(self._nrows)],
                           vhw, self._scroll[1])
            p.restore()
        p.end()
        return ops

    def _item_pressed(self, item, col):
        r = self.row(item)
        prev = self._cur_cell
        self._cur_cell = (r, col)
        self.itemPressed.emit(item)
        self.cellPressed.emit(r, col)
        if prev != self._cur_cell:
            self.currentCellChanged.emit(r, col, prev[0], prev[1])

    def _item_clicked(self, item, col):
        self.itemClicked.emit(item)
        self.cellClicked.emit(self.row(item), col)

    def _item_double_clicked(self, item, col):
        self.itemDoubleClicked.emit(item)
        self.cellDoubleClicked.emit(self.row(item), col)

    def _item_activated(self, item, col):
        self.itemActivated.emit(item)
        self.cellActivated.emit(self.row(item), col)

    def _item_entered(self, item, col):
        if self._tracking:
            self.itemEntered.emit(item)
            self.cellEntered.emit(self.row(item), col)

    def _cell_changed(self, item):
        r, c = self.row(item), self.column(item)
        if r >= 0:
            self.itemChanged.emit(item)
            self.cellChanged.emit(r, c)

    def _select_range(self, a, b, keep=False):
        r0, c0, r1, c1 = self.row(a), self.column(a), self.row(b), self.column(b)
        for (r, c), it in self._cells.items():
            inside = min(r0, r1) <= r <= max(r0, r1) and (self._sel_behavior == 1 or min(c0, c1) <= c <= max(c0, c1))
            if inside:
                it._selected = True
            elif not keep:
                it._selected = False
        self.update()
        self._selection_changed()

    def _set_selected(self, item, on, emit=True):
        if self._sel_behavior == 1 and item is not None:
            r = self.row(item)
            if on and self._sel_mode == 1:
                for it in self._cells.values():
                    it._selected = False
            for c in range(self._ncols):
                it = self._cells.get((r, c))
                if it is not None:
                    it._selected = on
            self.update()
            if emit:
                self._selection_changed()
            return True
        return super()._set_selected(item, on, emit)

    def _set_current(self, item, select=False, clear=False):
        if self._sel_behavior == 1 and item is not None and select:
            if clear:
                for it in self._cells.values():
                    it._selected = False
            r = self.row(item)
            for c in range(self._ncols):
                it = self._cells.get((r, c))
                if it is not None:
                    it._selected = True
            super()._set_current(item, select=False, clear=False)
            self._selection_changed()
            return
        super()._set_current(item, select, clear)


class QTableWidgetSelectionRange:
    def __init__(self, top=0, left=0, bottom=0, right=0):
        self._t, self._l, self._b, self._r = top, left, bottom, right

    def topRow(self): return self._t
    def bottomRow(self): return self._b
    def leftColumn(self): return self._l
    def rightColumn(self): return self._r
    def rowCount(self): return self._b - self._t + 1
    def columnCount(self): return self._r - self._l + 1


@native
class QTableView(QTableWidget):
    pass


def _paint_header_row(p, view, sizes, labels, h, sx, header):
    d = qss.compute(view, None)
    sec = qss.compute(view, "section") if True else {}
    bg = qss.color(sec, "background") or "#f5f6f8"
    col = qss.color(sec, "color") or None
    try:
        import freeshape.ui.theme as th
        bg = qss.color(sec, "background") or th.PANEL_ALT
        border = th.BORDER
        col = col or th.TEXT
    except Exception:
        border = "#d5d9de"
        col = col or "#1f2328"
    total = max(sum(sizes), view.width())
    p.fillRect(QRectF(0, 0, total, h), QColor(bg))
    f = QFont(view.font())
    if sec.get("font-weight"):
        f.setBold(sec["font-weight"] in ("bold", "600", "700"))
    p.setFont(f)
    t, r, b, l = qss.box(sec, "padding")
    x = -sx
    for c, w in enumerate(sizes):
        if w <= 0:
            continue
        p.setPen(QColor(col))
        p.drawText(QRectF(x + max(l, 6), 0, w - max(l, 6) - max(r, 4), h), int(header._align), labels[c] if c < len(labels) else "")
        p.setPen(QPen(QColor(border), 1))
        p.drawLine(QPointF(x + w - 0.5, 4), QPointF(x + w - 0.5, h - 4))
        x += w
    p.setPen(QPen(QColor(border), 1))
    p.drawLine(QPointF(0, h - 0.5), QPointF(total, h - 0.5))


def _paint_vheader(p, view, heights, labels, w, sy):
    try:
        import freeshape.ui.theme as th
        bg, border, col = th.PANEL_ALT, th.BORDER, th.TEXT_MUTED
    except Exception:
        bg, border, col = "#f5f6f8", "#d5d9de", "#6a737d"
    total = sum(heights)
    p.fillRect(QRectF(0, 0, w, max(total, view.height())), QColor(bg))
    y = -sy
    for r, h in enumerate(heights):
        if h <= 0:
            continue
        p.setPen(QColor(col))
        p.drawText(QRectF(0, y, w - 4, h), int(Qt.AlignCenter), labels[r] if r < len(labels) else "")
        p.setPen(QPen(QColor(border), 1))
        p.drawLine(QPointF(0, y + h - 0.5), QPointF(w, y + h - 0.5))
        y += h
    p.drawLine(QPointF(w - 0.5, 0), QPointF(w - 0.5, y))
