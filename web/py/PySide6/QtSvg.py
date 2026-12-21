from qtweb.core import QObject


class QSvgRenderer(QObject):
    def __init__(self, src=None, parent=None):
        super().__init__(parent)
        from qtweb.gui import QPixmap
        self._pm = QPixmap(src) if isinstance(src, str) else QPixmap()
        if isinstance(src, (bytes, bytearray)):
            self._pm.loadFromData(src)

    def isValid(self): return not self._pm.isNull()
    def render(self, p, *a):
        from qtweb.core import QRectF
        r = a[0] if a else QRectF(0, 0, self._pm.width(), self._pm.height())
        p.drawPixmap(r, self._pm)
    def defaultSize(self): return self._pm.size()
    def load(self, src):
        from qtweb.gui import QPixmap
        self._pm = QPixmap(src)
        return not self._pm.isNull()
