"""A stand-in for PyOpenGL's `OpenGL.GL`, for FreeShape's 3D view in a browser.

There is no OpenGL in the browser, only WebGL, which has none of the old fixed-function calls the desktop
viewport uses (glBegin/glEnd, glLightfv, glMatrixMode, client arrays). So this module doesn't draw anything:
it writes each frame's GL calls down as a list ("ops") and the page (viewer.js) replays them on WebGL2,
imitating the fixed-function pipeline. Buffer contents (the meshes) are handed over only when they change.

    from qtweb import glshim; glshim.install()      # before importing freeshape.ui.viewport
"""
from __future__ import annotations

import sys
import types

import numpy as np

# ---------------------------------------------------------------- the constants FreeShape uses (desktop GL values)
_CONST = dict(
    GL_FALSE=0, GL_TRUE=1,
    GL_POINTS=0x0000, GL_LINES=0x0001, GL_LINE_LOOP=0x0002, GL_LINE_STRIP=0x0003, GL_TRIANGLES=0x0004,
    GL_TRIANGLE_STRIP=0x0005, GL_TRIANGLE_FAN=0x0006, GL_QUADS=0x0007, GL_POLYGON=0x0009,
    GL_COLOR_BUFFER_BIT=0x4000, GL_DEPTH_BUFFER_BIT=0x0100,
    GL_BLEND=0x0BE2, GL_DEPTH_TEST=0x0B71, GL_LIGHTING=0x0B50, GL_LIGHT0=0x4000, GL_LIGHT1=0x4001,
    GL_COLOR_MATERIAL=0x0B57, GL_LINE_SMOOTH=0x0B20, GL_LINE_STIPPLE=0x0B24, GL_POLYGON_OFFSET_FILL=0x8037,
    GL_CLIP_PLANE0=0x3000, GL_MULTISAMPLE=0x809D, GL_CULL_FACE=0x0B44, GL_NORMALIZE=0x0BA1,
    GL_VERTEX_ARRAY=0x8074, GL_NORMAL_ARRAY=0x8075, GL_COLOR_ARRAY=0x8076,
    GL_ARRAY_BUFFER=0x8892, GL_ELEMENT_ARRAY_BUFFER=0x8893, GL_STATIC_DRAW=0x88E4, GL_DYNAMIC_DRAW=0x88E8,
    GL_FLOAT=0x1406, GL_DOUBLE=0x140A, GL_UNSIGNED_INT=0x1405, GL_UNSIGNED_BYTE=0x1401, GL_UNSIGNED_SHORT=0x1403,
    GL_MODELVIEW=0x1700, GL_PROJECTION=0x1701,
    GL_POSITION=0x1203, GL_DIFFUSE=0x1201, GL_SPECULAR=0x1202, GL_AMBIENT=0x1200, GL_AMBIENT_AND_DIFFUSE=0x1602,
    GL_SHININESS=0x1601, GL_FRONT=0x0404, GL_BACK=0x0405, GL_FRONT_AND_BACK=0x0408,
    GL_LIGHT_MODEL_AMBIENT=0x0B53, GL_LIGHT_MODEL_TWO_SIDE=0x0B52,
    GL_ZERO=0, GL_ONE=1, GL_SRC_ALPHA=0x0302, GL_ONE_MINUS_SRC_ALPHA=0x0303, GL_DST_ALPHA=0x0304,
    GL_CONSTANT_ALPHA=0x8003, GL_ONE_MINUS_CONSTANT_ALPHA=0x8004, GL_CONSTANT_COLOR=0x8001,
    GL_NEVER=0x0200, GL_LESS=0x0201, GL_EQUAL=0x0202, GL_LEQUAL=0x0203, GL_GREATER=0x0204, GL_NOTEQUAL=0x0205,
    GL_GEQUAL=0x0206, GL_ALWAYS=0x0207,
    GL_LINE_SMOOTH_HINT=0x0C52, GL_NICEST=0x1102, GL_FASTEST=0x1101, GL_NEAREST=0x2600,
    GL_MAX_RENDERBUFFER_SIZE=0x84E8, GL_PACK_ALIGNMENT=0x0D05, GL_UNPACK_ALIGNMENT=0x0CF5,
    GL_RGB=0x1907, GL_RGBA=0x1908, GL_VERTEX_SHADER=0x8B31, GL_FRAGMENT_SHADER=0x8B30,
)


class Recorder:
    """One frame's GL calls, plus buffers whose data changed since the page last saw them."""

    def __init__(self):
        self.ops = []
        self.new_buffers = {}       # id -> (target, ndarray) not yet sent to the page
        self.deleted = []
        self._next_buf = 1
        self.bound = {_CONST["GL_ARRAY_BUFFER"]: 0, _CONST["GL_ELEMENT_ARRAY_BUFFER"]: 0}
        self.color = (1.0, 1.0, 1.0, 1.0)
        self.normal = (0.0, 0.0, 1.0)
        self._imm = None            # (mode, [floats]) inside glBegin/glEnd
        self.client_arrays = {}     # GL_VERTEX_ARRAY etc. -> ndarray given directly (no buffer)

    def take(self):
        ops, self.ops = self.ops, []
        bufs, self.new_buffers = self.new_buffers, {}
        dels, self.deleted = self.deleted, []
        return ops, bufs, dels


R = Recorder()
_overlay = []


def begin_frame():
    R.ops = []
    _overlay.clear()


def overlay_list():
    return _overlay


def end_frame():
    """This frame for the page: GL ops (arrays sent alongside), new / deleted buffers, the 2D overlay."""
    from . import bridge
    ops, bufs, dels = R.take()

    def enc(v):
        if isinstance(v, np.ndarray):
            return bridge.add_array(np.ascontiguousarray(v))
        return v
    return {"ops": [[enc(x) for x in o] for o in ops],
            "bufs": [[bid, tgt, enc(arr)] for bid, (tgt, arr) in bufs.items()],
            "dels": dels, "overlay": list(_overlay)}


def _op(*a):
    R.ops.append(a)


def _f(v):
    return float(v)


# ---------------------------------------------------------------- state
def glEnable(cap): _op("en", int(cap), 1)
def glDisable(cap): _op("en", int(cap), 0)
def glClearColor(r, g, b, a): _op("clearColor", _f(r), _f(g), _f(b), _f(a))
def glClear(bits): _op("clear", int(bits))
def glViewport(x, y, w, h): _op("viewport", int(x), int(y), int(w), int(h))
def glLineWidth(w): _op("lineWidth", _f(w))
def glPointSize(s): _op("pointSize", _f(s))
def glDepthRange(n, f): _op("depthRange", _f(n), _f(f))
def glDepthMask(on): _op("depthMask", int(bool(on)))
def glDepthFunc(fn): _op("depthFunc", int(fn))
def glColorMask(r, g, b, a): _op("colorMask", int(bool(r)), int(bool(g)), int(bool(b)), int(bool(a)))
def glPolygonOffset(f, u): _op("polygonOffset", _f(f), _f(u))
def glBlendFunc(s, d): _op("blendFunc", int(s), int(d), int(s), int(d))
def glBlendFuncSeparate(s, d, sa, da): _op("blendFunc", int(s), int(d), int(sa), int(da))
def glBlendColor(r, g, b, a): _op("blendColor", _f(r), _f(g), _f(b), _f(a))
def glLineStipple(factor, pattern): _op("stipple", int(factor), int(pattern) & 0xFFFF)
def glHint(*a): pass
def glPixelStorei(*a): pass
def glColorMaterial(*a): pass
def glLightModeli(*a): pass
def glLightModelfv(pname, v): _op("ambient", *map(_f, list(v)[:4]))


def glLightfv(light, pname, v):
    _op("light", int(light) - 0x4000, int(pname), *map(_f, list(v)[:4]))


def glMaterialfv(face, pname, v):
    _op("material", int(pname), *map(_f, list(v)[:4]))


def glMaterialf(face, pname, v):
    _op("material", int(pname), _f(v), 0.0, 0.0, 0.0)


def glClipPlane(plane, eq):
    _op("clipPlane", *map(_f, list(eq)[:4]))


def glGetIntegerv(pname, *a):
    if int(pname) == _CONST["GL_MAX_RENDERBUFFER_SIZE"]:
        return 8192
    return 0


CURRENT = [None]          # the GL widget being drawn for (makeCurrent / paintGL)
CAPTURING = [False]       # an off-screen picture is being drawn (QOpenGLFramebufferObject bound)


def glReadPixels(x, y, w, h, fmt, typ, *a):
    """What has been drawn since the frame (or framebuffer) began, as pixels: the page draws it and sends it back.
    Rows bottom first, as OpenGL gives them."""
    from . import bridge
    n = 3 if int(fmt) == _CONST["GL_RGB"] else 4
    widget = CURRENT[0]
    im = None
    CAPTURING[0] = False
    if widget is not None:
        frame = end_frame()
        im = bridge.pil_from_data_url(bridge.gl_grab(widget, frame, int(w), int(h)))
    if im is None:
        return np.full((int(h), int(w), n), 255, np.uint8).tobytes()
    im = im.convert("RGB" if n == 3 else "RGBA").resize((int(w), int(h)))
    arr = np.asarray(im, np.uint8)[::-1]
    return np.ascontiguousarray(arr).tobytes()


# ---------------------------------------------------------------- matrices
def glMatrixMode(m): _op("matrixMode", int(m))
def glLoadIdentity(): _op("loadIdentity")
def glLoadMatrixd(m): _op("loadMatrix", *map(_f, np.asarray(m, float).ravel()))
glLoadMatrixf = glLoadMatrixd
def glMultMatrixd(m): _op("multMatrix", *map(_f, np.asarray(m, float).ravel()))
def glOrtho(l, r, b, t, n, f): _op("ortho", _f(l), _f(r), _f(b), _f(t), _f(n), _f(f))
def glFrustum(l, r, b, t, n, f): _op("frustum", _f(l), _f(r), _f(b), _f(t), _f(n), _f(f))
def glTranslated(x, y, z): _op("translate", _f(x), _f(y), _f(z))
glTranslatef = glTranslated
def glPushMatrix(): _op("push")
def glPopMatrix(): _op("pop")


# ---------------------------------------------------------------- immediate mode
def glColor3f(r, g, b):
    glColor4f(r, g, b, 1.0)


def glColor4f(r, g, b, a=1.0):
    R.color = (_f(r), _f(g), _f(b), _f(a))
    if R._imm is None:
        _op("color", *R.color)


def glColor3fv(v): glColor3f(*v)
def glColor4fv(v): glColor4f(*v)
def glNormal3f(x, y, z): R.__setattr__("normal", (_f(x), _f(y), _f(z)))


def glBegin(mode):
    R._imm = (int(mode), [])


def glVertex3f(x, y, z):
    R._imm[1].extend((_f(x), _f(y), _f(z), *R.color, *R.normal))


def glVertex2f(x, y):
    glVertex3f(x, y, 0.0)


glVertex3d, glVertex2d = glVertex3f, glVertex2f


def glVertex3fv(v):
    glVertex3f(*v)


def glEnd():
    mode, data = R._imm
    R._imm = None
    if not data:
        return
    a = np.asarray(data, np.float32).reshape(-1, 10)        # xyz rgba nxnynz
    if mode == _CONST["GL_QUADS"]:
        q = a[: len(a) // 4 * 4].reshape(-1, 4, 10)
        a = q[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 10)
        mode = _CONST["GL_TRIANGLES"]
    elif mode == _CONST["GL_POLYGON"]:
        mode = _CONST["GL_TRIANGLE_FAN"]
    _op("imm", mode, a)
    _op("color", *R.color)


def polyline(pts, closed=False):
    """A line through the points, in the colour set: glBegin(GL_LINE_STRIP or _LOOP) … glEnd in one go."""
    a = np.empty((len(pts), 10), np.float32)
    a[:, :3] = pts
    a[:, 3:7] = R.color
    a[:, 7:] = R.normal
    _op("imm", _CONST["GL_LINE_LOOP" if closed else "GL_LINE_STRIP"], a)


# ---------------------------------------------------------------- buffers and client arrays
def glGenBuffers(n):
    ids = list(range(R._next_buf, R._next_buf + int(n)))
    R._next_buf += int(n)
    return ids[0] if n == 1 else ids


def glDeleteBuffers(n, ids):
    for i in (ids if hasattr(ids, "__iter__") else [ids]):
        R.deleted.append(int(i))
        R.new_buffers.pop(int(i), None)


def glBindBuffer(target, buf):
    R.bound[int(target)] = int(buf)
    _op("bindBuffer", int(target), int(buf))


def glBufferData(target, nbytes, data, usage):
    buf = R.bound[int(target)]
    arr = np.zeros(0, np.uint8) if data is None else np.ascontiguousarray(data)
    R.new_buffers[buf] = (int(target), arr)


def glEnableClientState(a): _op("client", int(a), 1)
def glDisableClientState(a): _op("client", int(a), 0)


def _ptr_value(p):
    if p is None:
        return 0
    v = getattr(p, "value", p)
    return int(v or 0)


def _pointer(kind, size, ptr):
    if isinstance(ptr, np.ndarray):              # a plain array, not a GPU buffer: send it with the op
        _op("arrayData", kind, int(size), np.ascontiguousarray(ptr, np.float32))
    else:
        _op("pointer", kind, int(size), R.bound[_CONST["GL_ARRAY_BUFFER"]], _ptr_value(ptr))


def glVertexPointer(size, typ, stride, ptr): _pointer("v", size, ptr)
def glNormalPointer(typ, stride, ptr): _pointer("n", 3, ptr)
def glColorPointer(size, typ, stride, ptr): _pointer("c", size, ptr)


def glDrawArrays(mode, first, count):
    _op("drawArrays", int(mode), int(first), int(count))


def glDrawElements(mode, count, typ, ptr):
    if isinstance(ptr, np.ndarray):
        _op("drawElementsData", int(mode), int(count), np.ascontiguousarray(ptr, np.uint32).ravel()[:int(count)])
    else:
        _op("drawElements", int(mode), int(count), _ptr_value(ptr))


# ---------------------------------------------------------------- the shiny shader (built into viewer.js)
def glUseProgram(p): _op("useProgram", int(p or 0))
def glGetUniformLocation(prog, name): return 0
def glUniform1f(loc, v): _op("shine", _f(v))


def _compileShader(src, kind):
    return (kind, src)


def _compileProgram(*shaders, **k):
    return 1                                    # viewer.js has FreeShape's shiny shader as program 1


def install():
    gl = types.ModuleType("OpenGL.GL")
    for k, v in _CONST.items():
        setattr(gl, k, v)
    for k, v in list(globals().items()):
        if k.startswith("gl") and callable(v):
            setattr(gl, k, v)
    sh = types.ModuleType("OpenGL.GL.shaders")
    sh.compileShader, sh.compileProgram = _compileShader, _compileProgram
    gl.shaders = sh
    gl.__path__ = []
    pkg = types.ModuleType("OpenGL")
    pkg.__path__ = []
    pkg.GL = gl
    sys.modules.update({"OpenGL": pkg, "OpenGL.GL": gl, "OpenGL.GL.shaders": sh})
