"""Dialogs for FreeShape in a browser: QDialog (exec waits, as in Qt), QDialogButtonBox, QMessageBox,
QInputDialog, QColorDialog, QProgressDialog and QFileDialog.

The browser has no file dialogs to open or save anywhere: files live in the browser's storage (kept between
visits), you can bring files in from your computer, and what FreeShape saves or exports is also downloaded.
"""
from __future__ import annotations

import os
import time

from . import bridge
from .core import Qt, Flag, QObject, Signal, QPoint, QSize, QEvent, missing, QTimer
from .gui import QIcon, QPixmap, QColor, QFont, QKeySequence, QPainter, QPen, QBrush, QPainterPath
from .widgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QSizePolicy, QApplication,
                      QDialogBase)
from .controls import (QLabel, QPushButton, QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QCheckBox,
                       QProgressBar, QPlainTextEdit, QFrame, native)

DOCS = "/home/pyodide/Documents"


@native
class QDialog(QWidget, QDialogBase):
    Rejected, Accepted = 0, 1
    DialogCode = None
    finished = Signal(int)
    accepted = Signal()
    rejected = Signal()

    def __init__(self, parent=None, flags=None, **k):
        f = int(flags) if flags is not None else 0
        if (f & 0xFF) not in (1, 3, 5, 7, 9, 11, 13, 15):
            f |= int(Qt.Dialog)
        super().__init__(parent, f, **k)
        self._result = 0
        self._done_flag = False
        self._in_exec = False
        self._grip = False

    def exec(self):
        self._result = 0
        self._done_flag = False
        self._in_exec = True
        self.setWindowModality(Qt.ApplicationModal)
        bridge.set_prop(self._nid, "modal", True)
        from . import dispatch
        dispatch.push_modal(self)
        self.show()
        try:
            bridge.run_until(lambda: self._done_flag or not self.isVisible())
        finally:
            dispatch.pop_modal(self)
            self._in_exec = False
            bridge.set_prop(self._nid, "modal", False)
        if self.isVisible():
            self.hide()
        return self._result

    exec_ = exec

    def open(self):
        self.setWindowModality(Qt.WindowModal)
        bridge.set_prop(self._nid, "modal", True)
        from . import dispatch
        dispatch.push_modal(self)
        self.show()

    def done(self, r):
        self._result = int(r)
        self._done_flag = True
        from . import dispatch
        if not self._in_exec:
            dispatch.pop_modal(self)
            bridge.set_prop(self._nid, "modal", False)
        self.hide()
        self.finished.emit(int(r))
        if int(r) == 1:
            self.accepted.emit()
        else:
            self.rejected.emit()
        if Qt.WA_DeleteOnClose in self._attrs:
            self.deleteLater()

    def accept(self): self.done(1)
    def reject(self): self.done(0)
    def result(self): return self._result
    def setResult(self, r): self._result = int(r)
    def setModal(self, b): self.setWindowModality(Qt.ApplicationModal if b else Qt.NonModal)
    def setSizeGripEnabled(self, b): self._grip = bool(b); bridge.set_prop(self._nid, "grip", self._grip)
    def isSizeGripEnabled(self): return self._grip

    def closeEvent(self, e):
        if self.isVisible() and not self._done_flag:
            self.reject()
        e.accept()

    def keyPressEvent(self, e):
        k = int(e.key())
        if k == int(Qt.Key_Escape):
            self.reject()
            return
        if k in (int(Qt.Key_Return), int(Qt.Key_Enter)):
            btn = self._default_button()
            if btn is not None and btn.isVisible() and btn.isEnabled():
                btn.click()
                return
        e.ignore()

    def _default_button(self):
        from .controls import QPushButton as PB
        btns = [w for w in self.findChildren(PB) if w.isVisible()]
        for b in btns:
            if b.isDefault():
                return b
        from . import dispatch
        f = dispatch.focus_widget()
        if isinstance(f, PB) and f.autoDefault():
            return f
        for b in btns:
            if b.autoDefault() and getattr(b, "_bb_role", None) == 0:
                return b
        return None


QDialog.DialogCode = QDialog


# ============================================================================================ button boxes
def _std_text(text):
    """A standard button's text in the interface's language (Qt: QPlatformTheme::defaultStandardButtonText)."""
    from .core import QCoreApplication
    return QCoreApplication.translate("QPlatformTheme", text) if text else text


class QDialogButtonBox(QWidget):
    NoButton = 0x0
    Ok, Save, SaveAll, Open, Yes, YesToAll, No, NoToAll, Abort, Retry, Ignore, Close, Cancel, Discard, Help, \
        Apply, Reset, RestoreDefaults = (0x400, 0x800, 0x1000, 0x2000, 0x4000, 0x8000, 0x10000, 0x20000, 0x40000,
                                         0x80000, 0x100000, 0x200000, 0x400000, 0x800000, 0x1000000, 0x2000000,
                                         0x4000000, 0x8000000)
    InvalidRole, AcceptRole, RejectRole, DestructiveRole, ActionRole, HelpRole, YesRole, NoRole, ResetRole, ApplyRole = (
        -1, 0, 1, 2, 3, 4, 5, 6, 7, 8)
    StandardButton = ButtonRole = StandardButtons = None
    accepted = Signal()
    rejected = Signal()
    clicked = Signal(object)
    helpRequested = Signal()
    _TEXT = {0x400: "OK", 0x800: "Save", 0x1000: "Save All", 0x2000: "Open", 0x4000: "&Yes", 0x8000: "Yes to &All",
             0x10000: "&No", 0x20000: "N&o to All", 0x40000: "Abort", 0x80000: "Retry", 0x100000: "Ignore",
             0x200000: "Close", 0x400000: "Cancel", 0x800000: "Discard", 0x1000000: "Help", 0x2000000: "Apply",
             0x4000000: "Reset", 0x8000000: "Restore Defaults"}
    _ROLE = {0x400: 0, 0x800: 0, 0x1000: 0, 0x2000: 0, 0x4000: 5, 0x8000: 5, 0x10000: 6, 0x20000: 6, 0x40000: 1,
             0x80000: 0, 0x100000: 0, 0x200000: 1, 0x400000: 1, 0x800000: 2, 0x1000000: 4, 0x2000000: 8,
             0x4000000: 7, 0x8000000: 7}
    # Windows button order: accept, yes, no, (destructive) … reject
    _ORDER = {7: 0, 3: 1, 4: 2, 0: 3, 5: 3, 2: 5, 6: 4, 1: 6, 8: 7, -1: 8}

    def __init__(self, *a, **k):
        buttons = next((x for x in a if isinstance(x, int) and not isinstance(x, bool) and int(x) > 2), 0)
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        orient = next((x for x in a if isinstance(x, Flag) and int(x) in (1, 2)), Qt.Horizontal)
        super().__init__(parent, **k)
        self._lay = QHBoxLayout(self) if int(orient) == 1 else QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._buttons = []            # (button, role, std)
        self._center = False
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        if buttons:
            self.setStandardButtons(buttons)

    def setStandardButtons(self, flags):
        for b, _r, std in list(self._buttons):
            if std:
                self._buttons.remove((b, _r, std))
                b.deleteLater()
        for std in sorted(self._TEXT):
            if int(flags) & std:
                self._add(QPushButton(_std_text(self._TEXT[std])), self._ROLE[std], std)
        self._relayout()

    def standardButtons(self):
        v = 0
        for _b, _r, std in self._buttons:
            v |= std
        return Flag(v)

    def _add(self, b, role, std=0):
        b._bb_role = role
        self._buttons.append((b, role, std))
        b.clicked.connect(lambda _=False, bb=b: self._clicked(bb))
        if role in (0, 5) and not any(x.isDefault() for x, _r, _s in self._buttons):
            b.setDefault(True)

    def addButton(self, b, role=None):
        if isinstance(b, int) and not isinstance(b, QWidget):
            std = int(b)
            btn = QPushButton(_std_text(self._TEXT.get(std, "")))
            self._add(btn, self._ROLE.get(std, 0), std)
            self._relayout()
            return btn
        if isinstance(b, str):
            btn = QPushButton(b)
            self._add(btn, int(role) if role is not None else 3)
            self._relayout()
            return btn
        self._add(b, int(role) if role is not None else 3)
        self._relayout()
        return b

    def removeButton(self, b):
        for e in list(self._buttons):
            if e[0] is b:
                self._buttons.remove(e)
                self._lay.removeWidget(b)
                b.hide()

    def button(self, std):
        for b, _r, s in self._buttons:
            if s == int(std):
                return b
        return None

    def buttons(self): return [b for b, _r, _s in self._buttons]
    def buttonRole(self, b): return Flag(next((r for x, r, _s in self._buttons if x is b), -1))
    def standardButton(self, b): return Flag(next((s for x, _r, s in self._buttons if x is b), 0))
    def setCenterButtons(self, c): self._center = bool(c); self._relayout()
    def setOrientation(self, o): pass
    def clear(self):
        for b, _r, _s in self._buttons:
            b.deleteLater()
        self._buttons = []

    def _relayout(self):
        while self._lay.count():
            self._lay.takeAt(0)
        bs = sorted(self._buttons, key=lambda e: self._ORDER.get(e[1], 5))
        helps = [e for e in bs if e[1] in (4, 7)]
        rest = [e for e in bs if e[1] not in (4, 7)]
        for b, _r, _s in helps:
            self._lay.addWidget(b)
        self._lay.addStretch(1)
        for b, _r, _s in rest:
            self._lay.addWidget(b)
        if self._center:
            self._lay.addStretch(1)

    def _clicked(self, b):
        role = next((r for x, r, _s in self._buttons if x is b), -1)
        self.clicked.emit(b)
        if role in (0, 5):
            self.accepted.emit()
        elif role in (1, 6):
            self.rejected.emit()
        elif role == 4:
            self.helpRequested.emit()


QDialogButtonBox.StandardButton = QDialogButtonBox.ButtonRole = QDialogButtonBox.StandardButtons = QDialogButtonBox


# ============================================================================================ message boxes
def _msg_icon(kind, size=32):
    """The message box icons, drawn (Information, Warning, Critical, Question)."""
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 32, size / 32)
    col = {1: "#1f6fd1", 2: "#e8a317", 3: "#d93025", 4: "#1f6fd1"}.get(int(kind), "#1f6fd1")
    if int(kind) == 2:
        path = QPainterPath()
        path.moveTo(16, 2)
        path.lineTo(31, 29)
        path.lineTo(1, 29)
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(col))
        p.drawPath(path)
        glyph, y = "!", 11
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(col))
        p.drawEllipse(1, 1, 30, 30)
        glyph, y = {1: "i", 3: "×", 4: "?"}.get(int(kind), "i"), 5
    f = QFont()
    f.setPixelSize(20)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("white"))
    from .core import QRectF
    p.drawText(QRectF(0, y, 32, 24), int(Qt.AlignCenter), glyph)
    p.end()
    return pm


class QMessageBox(QDialog):
    NoIcon, Information, Warning, Critical, Question = 0, 1, 2, 3, 4
    Icon = StandardButton = ButtonRole = None
    Ok, Save, SaveAll, Open, Yes, YesToAll, No, NoToAll, Abort, Retry, Ignore, Close, Cancel, Discard, Help, \
        Apply, Reset, RestoreDefaults = (0x400, 0x800, 0x1000, 0x2000, 0x4000, 0x8000, 0x10000, 0x20000, 0x40000,
                                         0x80000, 0x100000, 0x200000, 0x400000, 0x800000, 0x1000000, 0x2000000,
                                         0x4000000, 0x8000000)
    NoButton = 0
    FirstButton, LastButton = 0x400, 0x8000000
    InvalidRole, AcceptRole, RejectRole, DestructiveRole, ActionRole, HelpRole, YesRole, NoRole, ResetRole, ApplyRole = (
        -1, 0, 1, 2, 3, 4, 5, 6, 7, 8)
    buttonClicked = Signal(object)

    def __init__(self, *a, **k):
        icon = next((x for x in a if isinstance(x, int) and not isinstance(x, (bool, Flag)) and 0 <= int(x) <= 4), None)
        if icon is None:
            icon = next((x for x in a if isinstance(x, Flag) and int(x) <= 4 and x._name in ("Information", "Warning", "Critical", "Question", "NoIcon")), 0)
        strs = [x for x in a if isinstance(x, str)]
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        buttons = next((x for x in a if isinstance(x, int) and int(x) >= 0x400), 0)
        super().__init__(parent)
        self._clicked = None
        self._escape = None
        self._default_btn = None
        self._check = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        lay.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(14)
        self._icon_label = QLabel()
        self._icon_label.setAlignment(Qt.AlignTop)
        self._icon_label.hide()
        top.addWidget(self._icon_label, 0, Qt.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(6)
        self._text = QLabel()
        self._text.setWordWrap(True)
        self._text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._text.setOpenExternalLinks(True)
        self._text.setMaximumWidth(420)          # Qt wraps message box text to a readable width
        self._info = QLabel()
        self._info.setWordWrap(True)
        self._info.setMaximumWidth(420)
        self._info.hide()
        self._detail = QPlainTextEdit()
        self._detail.setReadOnly(True)
        self._detail.hide()
        texts.addWidget(self._text)
        texts.addWidget(self._info)
        texts.addWidget(self._detail)
        top.addLayout(texts, 1)
        lay.addLayout(top, 1)
        self._check_row = QHBoxLayout()
        lay.addLayout(self._check_row)
        self._box = QDialogButtonBox()
        self._box.clicked.connect(self._on_click)
        lay.addWidget(self._box)
        bridge.set_prop(self._nid, "msgbox", True)
        if len(strs) >= 1:
            self.setWindowTitle(strs[0])
        if len(strs) >= 2:
            self.setText(strs[1])
        if icon:
            self.setIcon(icon)
        if buttons:
            self.setStandardButtons(buttons)

    def setText(self, t):
        self._text.setText(t)

    def text(self): return self._text.text()

    def setInformativeText(self, t):
        self._info.setText(t)
        self._info.setVisible(bool(t))

    def informativeText(self): return self._info.text()

    def setDetailedText(self, t):
        self._detail.setPlainText(t)
        self._detail.setVisible(bool(t))

    def detailedText(self): return self._detail.toPlainText()
    def setTextFormat(self, f): self._text.setTextFormat(f)
    def setTextInteractionFlags(self, f): self._text.setTextInteractionFlags(f)

    def setIcon(self, kind):
        self._icon_kind = int(kind)
        if int(kind):
            self._icon_label.setPixmap(_msg_icon(kind))
            self._icon_label.show()
        else:
            self._icon_label.hide()

    def icon(self): return Flag(getattr(self, "_icon_kind", 0))
    def setIconPixmap(self, pm): self._icon_label.setPixmap(pm); self._icon_label.show()

    def setStandardButtons(self, flags):
        self._box.setStandardButtons(flags)

    def standardButtons(self): return self._box.standardButtons()

    def addButton(self, b, role=None):
        btn = self._box.addButton(b, role)
        return btn

    def button(self, std): return self._box.button(std)
    def buttons(self): return self._box.buttons()
    def buttonRole(self, b): return self._box.buttonRole(b)
    def removeButton(self, b): self._box.removeButton(b)

    def setDefaultButton(self, b):
        if isinstance(b, int) and not isinstance(b, QWidget):
            b = self._box.button(b)
        if b is not None:
            for x in self._box.buttons():
                x.setDefault(x is b)
            self._default_btn = b

    def defaultButton(self): return self._default_btn

    def setEscapeButton(self, b):
        if isinstance(b, int) and not isinstance(b, QWidget):
            b = self._box.button(b)
        self._escape = b

    def escapeButton(self): return self._escape
    def clickedButton(self): return self._clicked

    def setCheckBox(self, cb):
        self._check = cb
        if cb is not None:
            self._check_row.addWidget(cb)

    def checkBox(self): return self._check

    def _on_click(self, b):
        self._clicked = b
        self.buttonClicked.emit(b)
        std = int(self._box.standardButton(b))
        self.done(std if std else self._box.buttons().index(b))

    def keyPressEvent(self, e):
        if int(e.key()) == int(Qt.Key_Escape):
            esc = self._escape or self._box.button(self.Cancel) or self._box.button(self.No) or \
                (self._box.buttons()[0] if len(self._box.buttons()) == 1 else None)
            if esc is not None:
                esc.click()
            return
        super().keyPressEvent(e)

    def exec(self):
        if not self._box.buttons():
            self._box.setStandardButtons(self.Ok)
        return super().exec()

    exec_ = exec

    @staticmethod
    def _static(kind, parent, title, text, buttons=None, default=0):
        if buttons is None or int(buttons) == 0:
            buttons = QMessageBox.Ok
        m = QMessageBox(parent)
        m.setIcon(kind)
        m.setWindowTitle(title)
        m.setText(text)
        m.setStandardButtons(buttons)
        if default:
            m.setDefaultButton(default)
        r = m.exec()
        cb = m.clickedButton()
        res = m._box.standardButton(cb) if cb is not None else QMessageBox.Cancel if int(buttons) & QMessageBox.Cancel else Flag(0)
        m.deleteLater()
        return Flag(int(res))

    @staticmethod
    def information(parent, title, text, buttons=None, default=0):
        return QMessageBox._static(1, parent, title, text, buttons, default)

    @staticmethod
    def warning(parent, title, text, buttons=None, default=0):
        return QMessageBox._static(2, parent, title, text, buttons, default)

    @staticmethod
    def critical(parent, title, text, buttons=None, default=0):
        return QMessageBox._static(3, parent, title, text, buttons, default)

    @staticmethod
    def question(parent, title, text, buttons=None, default=0):
        if buttons is None:
            buttons = QMessageBox.Yes | QMessageBox.No
        return QMessageBox._static(4, parent, title, text, buttons, default)

    @staticmethod
    def about(parent, title, text):
        """Qt's About box: the program's icon beside the text, one OK button."""
        m = QMessageBox(parent)
        m.setWindowTitle(title)
        m.setText(text)
        icon = QApplication.windowIcon()
        if icon is not None and not icon.isNull():
            m.setIconPixmap(icon.pixmap(64, 64))
        m.setStandardButtons(QMessageBox.Ok)
        m.exec()
        m.deleteLater()

    @staticmethod
    def aboutQt(parent, title=""):
        QMessageBox._static(1, parent, title or "About Qt", "This version runs in a web browser.")


QMessageBox.Icon = QMessageBox.StandardButton = QMessageBox.ButtonRole = QMessageBox


# ============================================================================================ input dialogs
class QInputDialog(QDialog):
    TextInput, IntInput, DoubleInput = 0, 1, 2
    NoButtons, UseListViewForComboBoxItems, UsePlainTextEditForTextInput = 1, 2, 4
    InputMode = InputDialogOption = None
    textValueChanged = Signal(str)
    textValueSelected = Signal(str)
    intValueChanged = Signal(int)
    doubleValueChanged = Signal(float)

    def __init__(self, parent=None, flags=None):
        super().__init__(parent, flags)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(12, 12, 12, 12)
        self._label = QLabel()
        self._label.setWordWrap(True)
        self._lay.addWidget(self._label)
        self._field = None
        self._mode = 0
        self._items = None
        self._text_val = ""
        self._box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self._box.accepted.connect(self.accept)
        self._box.rejected.connect(self.reject)
        self._field_slot = QVBoxLayout()
        self._lay.addLayout(self._field_slot)
        self._lay.addWidget(self._box)
        self._dmin, self._dmax, self._ddec, self._dval = -2147483647.0, 2147483647.0, 1, 0.0
        self._imin, self._imax, self._ival, self._istep = -2147483647, 2147483647, 0, 1
        self._editable = True
        self._multiline = False
        self._echo = 0

    def setLabelText(self, t): self._label.setText(t)
    def labelText(self): return self._label.text()
    def setOkButtonText(self, t): self._box.button(QDialogButtonBox.Ok).setText(t)
    def setCancelButtonText(self, t): self._box.button(QDialogButtonBox.Cancel).setText(t)
    def setInputMode(self, m): self._mode = int(m)
    def setTextValue(self, t): self._text_val = str(t)
    def textValue(self):
        f = self._field
        if isinstance(f, QLineEdit):
            return f.text()
        if isinstance(f, QComboBox):
            return f.currentText()
        if isinstance(f, QPlainTextEdit):
            return f.toPlainText()
        return self._text_val
    def setTextEchoMode(self, m): self._echo = int(m)
    def setComboBoxItems(self, items): self._items = list(items)
    def setComboBoxEditable(self, b): self._editable = bool(b)
    def setDoubleRange(self, lo, hi): self._dmin, self._dmax = float(lo), float(hi)
    def setDoubleDecimals(self, d): self._ddec = int(d)
    def setDoubleValue(self, v): self._dval = float(v)
    def doubleValue(self): return self._field.value() if isinstance(self._field, QDoubleSpinBox) else self._dval
    def setIntRange(self, lo, hi): self._imin, self._imax = int(lo), int(hi)
    def setIntValue(self, v): self._ival = int(v)
    def setIntStep(self, s): self._istep = int(s)
    def intValue(self): return self._field.value() if isinstance(self._field, QSpinBox) else self._ival
    def setOption(self, o, on=True):
        if int(o) == 4:
            self._multiline = on

    def _build(self):
        if self._field is not None:
            return
        if self._items is not None:
            f = QComboBox()
            f.addItems(self._items)
            f.setEditable(self._editable)
            i = f.findText(self._text_val)
            if i >= 0:
                f.setCurrentIndex(i)
        elif self._mode == 2:
            f = QDoubleSpinBox()
            f.setDecimals(self._ddec)
            f.setRange(self._dmin, self._dmax)
            f.setValue(self._dval)
        elif self._mode == 1:
            f = QSpinBox()
            f.setRange(self._imin, self._imax)
            f.setSingleStep(self._istep)
            f.setValue(self._ival)
        elif self._multiline:
            f = QPlainTextEdit()
            f.setPlainText(self._text_val)
        else:
            f = QLineEdit(self._text_val)
            f.setEchoMode(self._echo)
            f.setMinimumWidth(260)
        self._field = f
        self._field_slot.addWidget(f)

    def exec(self):
        self._build()
        self._field.setFocus()
        if isinstance(self._field, (QLineEdit, QDoubleSpinBox, QSpinBox)):
            bridge.post(self._field.selectAll)
        return super().exec()

    exec_ = exec

    @staticmethod
    def getText(parent, title, label, echo=0, text="", *a, **k):
        d = QInputDialog(parent)
        d.setWindowTitle(title)
        d.setLabelText(label)
        d.setTextEchoMode(echo)
        d.setTextValue(k.get("text", text))
        ok = d.exec() == 1
        v = d.textValue()
        d.deleteLater()
        return (v if ok else "", ok)

    @staticmethod
    def getMultiLineText(parent, title, label, text="", *a, **k):
        d = QInputDialog(parent)
        d.setWindowTitle(title)
        d.setLabelText(label)
        d._multiline = True
        d.setTextValue(text)
        ok = d.exec() == 1
        v = d.textValue()
        d.deleteLater()
        return (v if ok else "", ok)

    @staticmethod
    def getInt(parent, title, label, value=0, minValue=-2147483647, maxValue=2147483647, step=1, *a, **k):
        d = QInputDialog(parent)
        d.setWindowTitle(title)
        d.setLabelText(label)
        d.setInputMode(1)
        d.setIntRange(minValue, maxValue)
        d.setIntValue(value)
        d.setIntStep(step)
        ok = d.exec() == 1
        v = d.intValue()
        d.deleteLater()
        return (v, ok)

    @staticmethod
    def getDouble(parent, title, label, value=0.0, minValue=-2147483647.0, maxValue=2147483647.0, decimals=1, *a, **k):
        d = QInputDialog(parent)
        d.setWindowTitle(title)
        d.setLabelText(label)
        d.setInputMode(2)
        d.setDoubleRange(k.get("minValue", minValue), k.get("maxValue", maxValue))
        d.setDoubleDecimals(k.get("decimals", decimals))
        d.setDoubleValue(k.get("value", value))
        ok = d.exec() == 1
        v = d.doubleValue()
        d.deleteLater()
        return (v, ok)

    @staticmethod
    def getItem(parent, title, label, items, current=0, editable=True, *a, **k):
        d = QInputDialog(parent)
        d.setWindowTitle(title)
        d.setLabelText(label)
        items = list(items)
        d.setComboBoxItems(items)
        d.setComboBoxEditable(k.get("editable", editable))
        cur = k.get("current", current)
        if 0 <= cur < len(items):
            d.setTextValue(items[cur])
        ok = d.exec() == 1
        v = d.textValue()
        d.deleteLater()
        return (v if ok else (items[cur] if 0 <= cur < len(items) else ""), ok)


QInputDialog.InputMode = QInputDialog.InputDialogOption = QInputDialog


# ============================================================================================ colours
class QColorDialog(QDialog):
    ShowAlphaChannel, NoButtons, DontUseNativeDialog = 1, 2, 4
    ColorDialogOption = None
    colorSelected = Signal(object)
    currentColorChanged = Signal(object)
    _custom = []

    def __init__(self, *a):
        initial = next((x for x in a if isinstance(x, (QColor, str))), QColor("white"))
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        super().__init__(parent)
        self._color = QColor(initial)
        self._alpha = False
        self.setWindowTitle("Select Color")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        self._picker = _ColorPicker(self)
        lay.addWidget(self._picker)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)

    def setCurrentColor(self, c):
        self._color = QColor(c)
        self._picker._send()

    def currentColor(self): return QColor(self._color)
    def selectedColor(self): return QColor(self._color)
    def setOption(self, o, on=True):
        if int(o) == 1:
            self._alpha = on
    def setOptions(self, o): self._alpha = bool(int(o) & 1)

    def _picked(self, css):
        self._color = QColor(css)
        self.currentColorChanged.emit(QColor(self._color))

    def accept(self):
        self.colorSelected.emit(QColor(self._color))
        super().accept()

    @staticmethod
    def getColor(initial=None, parent=None, title="", options=0):
        d = QColorDialog(QColor(initial) if initial is not None else QColor("white"), parent)
        if title:
            d.setWindowTitle(title)
        ok = d.exec() == 1
        c = d.currentColor() if ok else QColor()
        d.deleteLater()
        return c

    @staticmethod
    def customCount(): return 16
    @staticmethod
    def setCustomColor(i, c): pass
    @staticmethod
    def customColor(i): return QColor("white")
    @staticmethod
    def setStandardColor(i, c): pass


QColorDialog.ColorDialogOption = QColorDialog


@native
class _ColorPicker(QWidget):
    KIND = "colorpick"

    def __init__(self, dlg):
        self._dlg = dlg
        super().__init__(dlg)
        self._send()

    def _send(self):
        bridge.set_prop(self._nid, "color", self._dlg._color.name())


class QFontDialog(QDialog):
    @staticmethod
    def getFont(*a, **k):
        f = next((x for x in a if isinstance(x, QFont)), QFont())
        return (f, False)


class QErrorMessage(QDialog):
    def showMessage(self, msg, *a):
        QMessageBox.warning(self.parentWidget(), "Error", msg)


# ============================================================================================ progress
class QProgressDialog(QDialog):
    canceled = Signal()

    def __init__(self, *a, **k):
        strs = [x for x in a if isinstance(x, str)]
        nums = [x for x in a if isinstance(x, int) and not isinstance(x, bool)]
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        self._label = QLabel(strs[0] if strs else "")
        self._bar = QProgressBar()
        self._bar.setRange(nums[0] if nums else 0, nums[1] if len(nums) > 1 else 100)
        lay.addWidget(self._label)
        lay.addWidget(self._bar)
        self._cancel = QPushButton(strs[1] if len(strs) > 1 else _std_text("Cancel"))
        self._cancel.clicked.connect(self.cancel)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self._cancel)
        lay.addLayout(row)
        self._was_canceled = False
        self._min_dur = 4000
        self._t0 = time.monotonic()
        self._auto_close = True
        self._auto_reset = True
        self.setMinimumWidth(320)

    def setValue(self, v):
        self._bar.setValue(v)
        if not self.isVisible() and (time.monotonic() - self._t0) * 1000 >= self._min_dur and v < self._bar.maximum():
            self.show()
        if self.isVisible():
            bridge.process_events()
        if v >= self._bar.maximum() and self._auto_close:
            self.hide()

    def value(self): return self._bar.value()
    def setMaximum(self, m): self._bar.setMaximum(m)
    def setMinimum(self, m): self._bar.setMinimum(m)
    def maximum(self): return self._bar.maximum()
    def minimum(self): return self._bar.minimum()
    def setRange(self, a, b): self._bar.setRange(a, b)
    def setLabelText(self, t): self._label.setText(t); bridge.process_events() if self.isVisible() else None
    def labelText(self): return self._label.text()
    def setCancelButtonText(self, t):
        if t:
            self._cancel.setText(t)
            self._cancel.show()
        else:
            self._cancel.hide()
    def setCancelButton(self, b):
        if b is None:
            self._cancel.hide()
    def setLabel(self, l): pass
    def setBar(self, b): pass
    def setMinimumDuration(self, ms):
        self._min_dur = int(ms)
        if self._min_dur <= 0:
            self.show()
    def minimumDuration(self): return self._min_dur
    def setAutoClose(self, b): self._auto_close = bool(b)
    def setAutoReset(self, b): self._auto_reset = bool(b)
    def wasCanceled(self):
        bridge.process_events()
        return self._was_canceled
    def cancel(self):
        self._was_canceled = True
        self.canceled.emit()
        self.hide()
    def reset(self): self._was_canceled = False; self.hide()

    def show(self):
        if not self.isVisible():
            from . import dispatch
            super().show()
            bridge.flush()


# ============================================================================================ files
def _filters(filt):
    """'STEP (*.step *.stp);;All (*)' -> [('STEP (*.step *.stp)', ['.step', '.stp']), …]"""
    out = []
    for part in (filt or "").split(";;"):
        part = part.strip()
        if not part:
            continue
        exts = []
        if "(" in part and ")" in part:
            for pat in part[part.index("(") + 1:part.rindex(")")].split():
                pat = pat.strip()
                if pat.startswith("*.") and len(pat) > 2:
                    exts.append(pat[1:].lower())
        out.append((part, exts))
    return out


class QFileDialog(QDialog):
    AcceptOpen, AcceptSave = 0, 1
    AnyFile, ExistingFile, Directory, ExistingFiles = 0, 1, 2, 3
    ShowDirsOnly, DontResolveSymlinks, DontConfirmOverwrite, DontUseNativeDialog, ReadOnly = 1, 2, 4, 16, 32
    HideNameFilterDetails, DontUseCustomDirectoryIcons = 64, 128
    Detail, List = 0, 1
    Option = FileMode = AcceptMode = ViewMode = None
    fileSelected = Signal(str)
    filesSelected = Signal(list)

    def __init__(self, parent=None, caption="", directory="", filt=""):
        super().__init__(parent)
        self._caption = caption
        self._dir = directory
        self._filter = filt
        self._mode = 0
        self._accept = 0
        self._selected = []
        self._suffix = ""
        self.setWindowTitle(caption)

    def setFileMode(self, m): self._mode = int(m)
    def setAcceptMode(self, m): self._accept = int(m)
    def setNameFilter(self, f): self._filter = f
    def setNameFilters(self, fs): self._filter = ";;".join(fs)
    def setDirectory(self, d): self._dir = str(d)
    def setDefaultSuffix(self, s): self._suffix = str(s)
    def setOption(self, *a): pass
    def setOptions(self, *a): pass
    def setViewMode(self, *a): pass
    def setLabelText(self, *a): pass
    def setMimeTypeFilters(self, *a): pass
    def selectFile(self, f): self._dir = os.path.join(os.path.dirname(self._dir), f) if self._dir else f
    def selectNameFilter(self, f): pass
    def selectedFiles(self): return list(self._selected)
    def selectedNameFilter(self): return _filters(self._filter)[0][0] if _filters(self._filter) else ""

    def exec(self):
        if self._accept == 1:
            p, _ = QFileDialog.getSaveFileName(self.parentWidget(), self._caption, self._dir, self._filter)
            self._selected = [p] if p else []
        elif self._mode == 3:
            ps, _ = QFileDialog.getOpenFileNames(self.parentWidget(), self._caption, self._dir, self._filter)
            self._selected = list(ps)
        elif self._mode == 2:
            self._selected = [QFileDialog.getExistingDirectory(self.parentWidget(), self._caption, self._dir)]
        else:
            p, _ = QFileDialog.getOpenFileName(self.parentWidget(), self._caption, self._dir, self._filter)
            self._selected = [p] if p else []
        if self._selected and self._selected[0]:
            self.fileSelected.emit(self._selected[0])
            self.filesSelected.emit(self._selected)
            return 1
        return 0

    exec_ = exec

    @staticmethod
    def getOpenFileName(parent=None, caption="", directory="", filt="", selected="", *a, **k):
        flt = k.get("filter", filt)
        res = upload_files(_accept(flt), False, caption)          # the computer's own Open dialog
        return (res[0] if res else "", _filters(flt)[0][0] if res and _filters(flt) else "")

    @staticmethod
    def getOpenFileNames(parent=None, caption="", directory="", filt="", selected="", *a, **k):
        flt = k.get("filter", filt)
        res = upload_files(_accept(flt), True, caption)
        return (list(res or []), _filters(flt)[0][0] if res and _filters(flt) else "")

    @staticmethod
    def getSaveFileName(parent=None, caption="", directory="", filt="", selected="", *a, **k):
        flt = k.get("filter", filt)
        name = os.path.basename(directory or "") or "Untitled"
        chosen = selected or (_filters(flt)[0][0] if _filters(flt) else "")
        exts = next((e for lab, e in _filters(flt) if lab == chosen), None) or _exts_all(flt)
        if exts and os.path.splitext(name)[1].lower() not in exts:
            name = os.path.splitext(name)[0] + exts[0]
        r = save_picker(name, exts, caption)                       # the computer's own Save dialog
        if r is None:                                              # (a browser without one: FreeShape's own)
            res = _WebFileDialog.run(parent, caption or "Save", directory, flt, save=True, selected=selected)
            if not res:
                return ("", "")
            return (res[0], (res[1] if len(res) > 1 else "") or chosen)
        if not r:
            return ("", "")
        path = os.path.join(DOCS, r)
        watch_save(path)
        ext = os.path.splitext(r)[1].lower()
        for lab, e in _filters(flt):
            if ext in e:
                chosen = lab
                break
        return (path, chosen)

    @staticmethod
    def getExistingDirectory(parent=None, caption="", directory="", *a, **k):
        os.makedirs(DOCS, exist_ok=True)
        return DOCS

    @staticmethod
    def getOpenFileUrl(*a, **k):
        from .core import QUrl
        p, f = QFileDialog.getOpenFileName(*a, **k)
        return (QUrl.fromLocalFile(p) if p else QUrl(), f)


QFileDialog.Option = QFileDialog.FileMode = QFileDialog.AcceptMode = QFileDialog.ViewMode = QFileDialog


class _WebFileDialog(QDialog):
    """Open / Save in the browser: the files kept in the browser, plus your computer's (upload / download)."""

    @staticmethod
    def run(parent, caption, directory, filt, save=False, many=False, selected=""):
        os.makedirs(DOCS, exist_ok=True)
        d = _WebFileDialog(parent, caption, directory, filt, save, many, selected)
        r = d.exec()
        out = d._result_paths if r == 1 else None
        d.deleteLater()
        return out

    def __init__(self, parent, caption, directory, filt, save, many, selected):
        super().__init__(parent)
        from .views import QListWidget, QListWidgetItem
        self._save, self._many = save, many
        self._flts = _filters(filt)
        self._result_paths = None
        self.setWindowTitle(caption)
        self.setObjectName("webFileDialog")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)
        where = QLabel("Files kept in this browser" + (" — what you save is also downloaded to your computer" if save else ""))
        where.setObjectName("muted")
        lay.addWidget(where)
        self._list = QListWidget()
        self._list.setMinimumSize(460, 260)
        lay.addWidget(self._list, 1)
        row = QHBoxLayout()
        self._name = None
        self._type = None
        if save:
            row.addWidget(QLabel("File name:"))
            base = os.path.basename(directory or "") or "Untitled"
            self._name = QLineEdit(base)
            row.addWidget(self._name, 1)
            if len(self._flts) > 1:
                self._type = QComboBox()
                for label, _e in self._flts:
                    self._type.addItem(label)
                if selected:
                    i = self._type.findText(selected)
                    if i >= 0:
                        self._type.setCurrentIndex(i)
                self._type.currentIndexChanged.connect(self._type_changed)
                row.addWidget(self._type)
        else:
            up = QPushButton("From your computer…")
            up.clicked.connect(self._upload)
            row.addWidget(up)
            row.addStretch(1)
            if len(self._flts) > 1:
                self._type = QComboBox()
                for label, _e in self._flts:
                    self._type.addItem(label)
                self._type.currentIndexChanged.connect(lambda _i: self._fill())
                row.addWidget(self._type)
        lay.addLayout(row)
        box = QDialogButtonBox()
        self._ok = box.addButton("Save" if save else "Open", QDialogButtonBox.AcceptRole)
        box.addButton(QDialogButtonBox.Cancel)
        self._del = box.addButton("Delete", QDialogButtonBox.ActionRole)
        self._del.clicked.connect(self._delete)
        box.accepted.connect(self._accept)
        box.rejected.connect(self.reject)
        lay.addWidget(box)
        self._list.itemDoubleClicked.connect(lambda _it: self._accept())
        self._list.currentRowChanged.connect(self._row_changed)
        self._fill()
        if self._name is not None:
            self._name.setFocus()
            bridge.post(self._name.selectAll)

    def _exts(self):
        if self._type is not None and 0 <= self._type.currentIndex() < len(self._flts):
            return self._flts[self._type.currentIndex()][1]
        exts = []
        for _l, e in self._flts:
            exts += e
        return exts

    def _fill(self):
        from .views import QListWidgetItem
        self._list.clear()
        exts = self._exts()
        names = sorted(os.listdir(DOCS), key=lambda n: -os.path.getmtime(os.path.join(DOCS, n)))
        for n in names:
            p = os.path.join(DOCS, n)
            if os.path.isdir(p):
                continue
            if exts and os.path.splitext(n)[1].lower() not in exts:
                continue
            kb = max(1, os.path.getsize(p) // 1024)
            it = QListWidgetItem(f"{n}")
            it.setData(Qt.UserRole, p)
            it.setToolTip(f"{kb} KB, {time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(p)))}")
            self._list.addItem(it)
        if self._list.count() == 0:
            it = QListWidgetItem("(nothing here yet" + ("" if self._save else " — use From your computer…") + ")")
            it.setFlags(Qt.NoItemFlags)
            self._list.addItem(it)
        self._del.setEnabled(False)

    def _row_changed(self, row):
        it = self._list.item(row)
        p = it.data(Qt.UserRole) if it is not None else None
        self._del.setEnabled(bool(p))
        if p and self._name is not None:
            self._name.setText(os.path.basename(p))

    def _type_changed(self, i):
        if self._name is None or not 0 <= i < len(self._flts):
            return
        exts = self._flts[i][1]
        if exts:
            base, ext = os.path.splitext(self._name.text())
            if ext.lower() not in exts:
                self._name.setText(base + exts[0])
        self._fill()

    def _delete(self):
        it = self._list.currentItem()
        p = it.data(Qt.UserRole) if it is not None else None
        if not p:
            return
        if QMessageBox.question(self, "Delete", f"Delete {os.path.basename(p)} from this browser?") != QMessageBox.Yes:
            return
        try:
            os.remove(p)
        except OSError:
            pass
        bridge.send_command("fileDeleted", p)
        self._fill()

    def _upload(self):
        accept = ",".join(self._exts())
        paths = upload_files(accept, self._many)
        if paths:
            self._result_paths = paths if self._many else [paths[0]]
            self.accept()

    def _accept(self):
        if self._save:
            name = self._name.text().strip().replace("/", "_").replace("\\", "_")
            if not name:
                return
            exts = self._exts()
            if exts and os.path.splitext(name)[1].lower() not in exts:
                name += exts[0]
            p = os.path.join(DOCS, name)
            if os.path.exists(p) and QMessageBox.question(
                    self, "Save", f"{name} already exists.\nDo you want to replace it?") != QMessageBox.Yes:
                return
            chosen = self._type.currentText() if self._type is not None else ""
            self._result_paths = [p, chosen]
            watch_save(p)
            self.accept()
            return
        sel = [it.data(Qt.UserRole) for it in self._list.selectedItems() if it.data(Qt.UserRole)]
        if not sel:
            it = self._list.currentItem()
            if it is not None and it.data(Qt.UserRole):
                sel = [it.data(Qt.UserRole)]
        if sel:
            self._result_paths = sel if self._many else sel[:1]
            self.accept()


# ---------------------------------------------------------------- uploads and saves
_upload_state = {}


def _exts_all(flt):
    out = []
    for _lab, e in _filters(flt):
        out += [x for x in e if x not in out]
    return out


def _accept(flt):
    return ",".join(_exts_all(flt))


def upload_files(accept="", many=False, title=""):
    """The computer's Open dialog (the page shows it); waits until the files arrive or it is cancelled."""
    os.makedirs(DOCS, exist_ok=True)
    key = time.monotonic()
    _upload_state.clear()
    _upload_state["key"] = key
    bridge.send_command("pickFiles", {"accept": accept, "many": bool(many), "key": key, "title": title})
    bridge.run_until(lambda: _upload_state.get("done"))
    return _upload_state.get("paths") or []


_save_state = {}


def save_picker(name, exts, title=""):
    """The computer's Save dialog: the chosen file name, "" if cancelled, None if this browser hasn't got one."""
    key = time.monotonic()
    _save_state.clear()
    _save_state["key"] = key
    bridge.send_command("saveDialog", {"name": name, "exts": list(exts or []), "key": key, "title": title})
    bridge.run_until(lambda: _save_state.get("done"))
    if _save_state.get("unsupported"):
        return None
    return _save_state.get("name") or ""


def save_picked(ev):
    _save_state["name"] = ev.get("name")
    _save_state["unsupported"] = bool(ev.get("unsupported"))
    _save_state["done"] = True


def files_arrived(key, files):
    """The page sent the chosen files: [(name, bytes)]."""
    paths = []
    for name, data in files:
        name = os.path.basename(name).replace("/", "_") or "file"
        p = os.path.join(DOCS, name)
        with open(p, "wb") as fh:
            fh.write(data)
        paths.append(p)
        bridge.send_command("fileStored", p)
    _upload_state["paths"] = paths
    _upload_state["done"] = True


_watched = {}


def watch_save(path):
    """When FreeShape has written this file, the page keeps it and downloads it."""
    _watched[path] = (os.path.getmtime(path) if os.path.exists(path) else None, time.monotonic())


def check_saved():
    if not _watched:
        return
    now = time.monotonic()
    for p, (old, t0) in list(_watched.items()):
        if os.path.exists(p):
            m = os.path.getmtime(p)
            if old is None or m != old:
                with open(p, "rb") as fh:
                    data = fh.read()
                bridge.send_file(p, data, download=True)
                del _watched[p]
                continue
        if now - t0 > 120:
            del _watched[p]
