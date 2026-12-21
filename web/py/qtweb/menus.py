"""QMenu for FreeShape in a browser: the page shows the menu (with its submenus) and says which action was
picked; exec() waits for that, as Qt's does."""
from __future__ import annotations

from . import bridge
from .core import Qt, Flag, QObject, Signal, QPoint, QPointF, QSize
from .gui import QAction, QIcon, QKeySequence, QFont
from .widgets import QWidget, QApplication


class QWidgetAction(QAction):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._default_widget = None

    def setDefaultWidget(self, w):
        self._default_widget = w
        w.setParent(None)

    def defaultWidget(self): return self._default_widget
    def requestWidget(self, parent): return self._default_widget
    def releaseWidget(self, w): pass
    def createWidget(self, parent): return None


class QMenu(QWidget):
    KIND = "menu"
    aboutToShow = Signal()
    aboutToHide = Signal()
    triggered = Signal(object)
    hovered = Signal(object)
    _open = []          # menus being shown (innermost last)

    def __init__(self, *a, **k):
        title = next((x for x in a if isinstance(x, str)), "")
        parent = next((x for x in a if isinstance(x, QWidget)), None)
        super().__init__(None, Qt.Popup)
        if parent is not None:
            QObject.setParent(self, parent)
        self._title = title
        self._icon = QIcon()
        self._menu_action = QAction(title, self)
        self._menu_action.setMenu(self)
        self._default = None
        self._tips = False
        self._result = None
        self._done = False
        self._separators_collapsible = True

    # building
    def title(self): return self._title

    def setTitle(self, t):
        self._title = str(t)
        self._menu_action.setText(self._title)

    def icon(self): return self._icon

    def setIcon(self, i):
        self._icon = QIcon(i)
        self._menu_action.setIcon(self._icon)

    def menuAction(self): return self._menu_action

    def addAction(self, *a, **k):
        if len(a) == 1 and isinstance(a[0], QAction):
            act = a[0]
            if act not in self._actions:
                self._actions.append(act)
            return act
        icon = next((x for x in a if isinstance(x, QIcon)), None)
        text = next((x for x in a if isinstance(x, str)), "")
        act = QAction(text, self)
        if icon is not None:
            act.setIcon(icon)
        rest = [x for x in a if not isinstance(x, (str, QIcon))]
        for x in rest:
            if isinstance(x, (QKeySequence,)) or isinstance(x, Flag) or (isinstance(x, int) and not isinstance(x, bool)):
                act.setShortcut(x)
            elif callable(x):
                act.triggered.connect(lambda *_a, f=x: f())     # addAction(text, fn): fn() with no arguments, as Qt
        if "shortcut" in k:
            act.setShortcut(k["shortcut"])
        self._actions.append(act)
        return act

    def addMenu(self, *a):
        if len(a) == 1 and isinstance(a[0], QMenu):
            m = a[0]
        else:
            icon = next((x for x in a if isinstance(x, QIcon)), None)
            title = next((x for x in a if isinstance(x, str)), "")
            m = QMenu(title, self)
            if icon is not None:
                m.setIcon(icon)
        self._actions.append(m.menuAction())
        return m

    def insertMenu(self, before, m):
        i = self._actions.index(before) if before in self._actions else len(self._actions)
        self._actions.insert(i, m.menuAction())
        return m.menuAction()

    def addSeparator(self):
        act = QAction(self)
        act.setSeparator(True)
        self._actions.append(act)
        return act

    def insertSeparator(self, before):
        act = QAction(self)
        act.setSeparator(True)
        i = self._actions.index(before) if before in self._actions else len(self._actions)
        self._actions.insert(i, act)
        return act

    def addSection(self, *a):
        text = next((x for x in a if isinstance(x, str)), "")
        act = QAction(text, self)
        act.setSeparator(True)
        act._section = True
        self._actions.append(act)
        return act

    def insertSection(self, before, *a):
        act = self.addSection(*a)
        self._actions.remove(act)
        i = self._actions.index(before) if before in self._actions else len(self._actions)
        self._actions.insert(i, act)
        return act

    def clear(self):
        self._actions = []

    def isEmpty(self): return not any(a.isVisible() and not a.isSeparator() for a in self._actions)
    def setDefaultAction(self, a): self._default = a
    def defaultAction(self): return self._default
    def setActiveAction(self, a): pass
    def activeAction(self): return None
    def setToolTipsVisible(self, b): self._tips = bool(b)
    def toolTipsVisible(self): return self._tips
    def setSeparatorsCollapsible(self, b): self._separators_collapsible = bool(b)
    def setTearOffEnabled(self, b): pass
    def actionAt(self, p): return None
    def actionGeometry(self, a): return self.rect()

    # showing
    def _snapshot(self, depth=0):
        """The menu as the page shows it: items, with submenus inside."""
        if depth > 8:
            return []
        items = []
        last_sep = True
        acts = [a for a in self._actions if a.isVisible()]
        for i, a in enumerate(acts):
            if a.isSeparator():
                if getattr(a, "_section", False) and a.text():
                    items.append({"sec": a.text()})
                    last_sep = True
                    continue
                if last_sep and self._separators_collapsible:
                    continue
                if i == len(acts) - 1:
                    continue
                items.append({"sep": True})
                last_sep = True
                continue
            last_sep = False
            d = {"id": id(a), "t": a.text().replace("&&", "\0").replace("&", "").replace("\0", "&"),
                 "en": a.isEnabled()}
            ic = a.icon()
            if ic is not None and not ic.isNull():
                d["icon"] = bridge.icon_ref(ic, int(getattr(self, "_icon_px", 16) * max(1.0, bridge.dpr())))
                d["isz"] = getattr(self, "_icon_px", 16)
            if a.isCheckable():
                d["check"] = a.isChecked()
                d["radio"] = a.actionGroup() is not None and a.actionGroup().isExclusive()
            if a._shortcuts:
                d["sc"] = a._shortcuts[0].toString(QKeySequence.NativeText)
            if a is self._default:
                d["bold"] = True
            if a._font is not None:
                d["font"] = a._font.cssDecl()
            if self._tips and a._tooltip:
                d["tip"] = a._tooltip
            sub = a.menu()
            if sub is not None:
                try:
                    sub.aboutToShow.emit()
                except Exception:
                    bridge.report_exception()          # (as in Qt: the menu still opens)
                d["sub"] = sub._snapshot(depth + 1)
                d["subsheet"] = sub._nid
            w = getattr(a, "_default_widget", None)
            if isinstance(a, QWidgetAction) and w is not None:
                d["widget"] = w._nid
                w._hidden = None
                w._apply_visibility()
            items.append(d)
        while items and items[-1].get("sep"):
            items.pop()
        return items

    def _find(self, aid):
        for a in self._actions:
            if id(a) == aid:
                return a
            if a.menu() is not None:
                f = a.menu()._find(aid)
                if f is not None:
                    return f
        return None

    def _send_own(self, seen=None):
        """The widgets this menu belongs to: their stylesheets reach it, as in Qt (a menu of the main window is
        styled by the main window's stylesheet). Submenus too."""
        from . import bridge as b
        seen = seen if seen is not None else set()
        if id(self) in seen or self._nid is None:
            return
        seen.add(id(self))
        chain, p = [], self.parent()
        while p is not None:
            if isinstance(p, QWidget) and p._nid is not None:
                chain.append(str(p._nid))
            p = p.parent() if hasattr(p, "parent") else None
        b.set_prop(self._nid, "own", " ".join(chain) or None)
        for a in self.actions():
            m = a.menu() if hasattr(a, "menu") else None
            if isinstance(m, QMenu):
                m._send_own(seen)

    def exec(self, *a, **k):
        self._send_own()
        pos = next((x for x in a if isinstance(x, (QPoint, QPointF))), None)
        acts = next((x for x in a if isinstance(x, (list, tuple))), None)
        if acts is not None:          # QMenu.exec(actions, pos)
            m = QMenu()
            for x in acts:
                m.addAction(x)
            return m.exec(pos)
        if pos is None:
            from .gui import QCursor
            pos = QCursor.pos()
        self.aboutToShow.emit()
        items = self._snapshot()
        if not items:
            return None
        self._done = False
        self._result = None
        QMenu._open.append(self)
        bridge.set_prop(self._nid, "cls", _menu_classes(self))
        bridge.send_command("menu", {"id": self._nid, "x": pos.x(), "y": pos.y(), "items": items,
                                     "name": self.objectName()})
        try:
            bridge.run_until(lambda: self._done)
        finally:
            if self in QMenu._open:
                QMenu._open.remove(self)
            bridge.send_command("menuClose", self._nid)
            self._restore_widgets()
        self.aboutToHide.emit()
        act = self._result
        if act is not None:
            self._fire(act)
        return act

    exec_ = exec

    def _restore_widgets(self):
        for a in self._actions:
            w = getattr(a, "_default_widget", None)
            if w is not None:
                bridge.place(w._nid, None)

    def _fire(self, act):
        act.trigger()
        m = self
        # the menus the action is in say triggered, innermost first
        owner = _owner_menu(self, act)
        chain = []
        while owner is not None:
            chain.append(owner)
            owner = _parent_menu(self, owner)
        for mm in chain or [self]:
            mm.triggered.emit(act)

    def popup(self, pos, *a):
        from . import bridge as b
        b.post(lambda: self.exec(pos))

    def _picked(self, aid):
        self._result = self._find(aid) if aid is not None else None
        self._done = True

    def hideTearOffMenu(self): pass

    def close(self):
        self._done = True
        return True

    def hide(self):
        self._done = True

    def setVisible(self, v):
        if not v:
            self._done = True

    def isVisible(self):
        return self in QMenu._open

    def sizeHint(self):
        return QSize(160, 24 * max(1, len(self._actions)))

    @staticmethod
    def exec_actions(actions, pos, parent=None):
        m = QMenu(parent)
        for a in actions:
            m.addAction(a)
        return m.exec(pos)


def _menu_classes(m):
    from .widgets import _classes
    return _classes(type(m))


def _owner_menu(root, act):
    if act in root._actions:
        return root
    for a in root._actions:
        if a.menu() is not None:
            r = _owner_menu(a.menu(), act)
            if r is not None:
                return r
    return None


def _parent_menu(root, menu):
    if menu is root:
        return None
    for a in root._actions:
        sub = a.menu()
        if sub is menu:
            return root
        if sub is not None:
            r = _parent_menu(sub, menu)
            if r is not None:
                return r
    return None
