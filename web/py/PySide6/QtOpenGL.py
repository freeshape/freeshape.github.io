from qtweb.core import QObject


class QOpenGLFramebufferObject(QObject):
    """An off-screen picture of the 3D view: what is drawn after bind() is drawn by the page at this size when the
    pixels are read (glReadPixels)."""
    CombinedDepthStencil, Depth, NoAttachment = 1, 2, 0
    Attachment = None

    def __init__(self, *a, **k):
        super().__init__()
        from qtweb.core import QSize
        s = a[0] if a and isinstance(a[0], QSize) else None
        self._w, self._h = (s.width(), s.height()) if s is not None else (int(a[0]) if a else 1, int(a[1]) if len(a) > 1 else 1)

    def bind(self):
        from qtweb import glshim
        if not glshim.CAPTURING[0]:      # what is drawn from the first bind until the pixels are read is the picture
            glshim.begin_frame()
            glshim.CAPTURING[0] = True
        return True

    def release(self): return True
    def isValid(self): return True
    def isBound(self): return False
    def width(self): return self._w
    def height(self): return self._h
    def size(self):
        from qtweb.core import QSize
        return QSize(self._w, self._h)

    @staticmethod
    def blitFramebuffer(*a, **k):
        pass                              # (the page's picture is already plain pixels)

    @staticmethod
    def bindDefault():
        return True

    def toImage(self, *a):
        from qtweb.gui import QImage
        return QImage()


QOpenGLFramebufferObject.Attachment = QOpenGLFramebufferObject


class QOpenGLFramebufferObjectFormat:
    def __init__(self, *a): pass
    def setSamples(self, n): pass
    def setAttachment(self, a): pass
    def setInternalTextureFormat(self, f): pass
    def setMipmap(self, b): pass
