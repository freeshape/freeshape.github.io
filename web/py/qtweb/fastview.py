"""Smooth turning, moving and zooming of the 3D view in the browser.

Drawing the view means running all of FreeShape's drawing code in the browser's (slower) Python and sending the
page every line of it, which takes a long time on a model with many sketch curves. But while the view only turns,
moves or zooms, the scene is the same: only the camera changes. So then the page is sent just the new camera, the
few things whose size or place depends on it (the origin's axes, mate connectors, the edited sketch's grid) and the
2D overlay (the view cube, the labels), and it draws the scene it already has (ui.js: `glcam`).

A frame is one of those only when every update() since the last frame came from the view's own turning, moving and
zooming; anything else (a hover, a selection, a changed model) draws the whole view. When the view comes to rest, its
labels and view cube, drawn a little more roughly on the way, are drawn properly. FreeShape's own code is left as it is: this wraps the Viewport class's methods, before the window is made.
"""
from __future__ import annotations

import contextlib
import time

import numpy as np

from . import bridge, glshim

REST_MS = 180                 # the overlay is drawn properly this long after the view last moved
LIST_HOVER_MS = 40
CUBE_S = 0.04                 # the view cube turns at most this often while the view does: it takes longest to draw

# where the page cuts a frame's ops: camera from 0 to 1, camera-dependent drawing from 2 to 3
CAM, CAM_END, LIVE, LIVE_END = 0, 1, 2, 3

# what _draw_scene draws besides the origin's axes and the mate connectors, and how it looks when there is none
_NOTHING = {"section": None, "_batch": None, "preview": (), "replaced": (), "glass": (), "selection": (), "hover": None,
            "hover_xray": False, "feature_hl": None, "feature_sel": None, "sketches": (), "xray_sketches": (),
            "sim_view": None, "overlays": (), "overlay_focus": (), "outlines": (), "preview_tool": None,
            "show_planes": False, "measure_line": None, "ghosts": (), "sketcher": None}


class _Nothing:
    pass


class _With:
    """The view with some of its attributes changed for a moment."""

    def __init__(self, vp, values):
        self.vp, self.values = vp, values

    def __enter__(self):
        d = self.vp.__dict__
        self.old = {k: d[k] for k in self.values if k in d}
        d.update(self.values)

    def __exit__(self, *a):
        d = self.vp.__dict__
        for k in self.values:
            if k in self.old:
                d[k] = self.old[k]
            else:
                d.pop(k, None)


def _looks(vp):
    """What the view is set to draw, to tell when something changed without an update() (the plain drawing would
    have picked that up at the next frame): the settings' values, and which lists and meshes it holds."""
    out = [id(vp._batch)]
    for k, v in vp.__dict__.items():
        if k[0] == "_" or k in _OVERLAY_ONLY:
            continue
        if v is None or type(v) in _PLAIN:
            out.append(v)
        else:
            out.append(id(v))
            if type(v) in (list, dict, set):
                out.append(len(v))
    return out


_PLAIN = (bool, int, float, str)
_OVERLAY_ONLY = ("status_text", "last_click")


def _mark(n):
    glshim._op("mark", n)


_points = {}                  # a plane (its axes' bytes) -> {(u, v): the point in space}


@contextlib.contextmanager
def _remembered_points():
    """While the scene is drawn: a sketch curve's points in space, worked out the first time it's drawn and then
    remembered. (Only then: elsewhere a caller may change the array it's given.)"""
    from freeshape.kernel import Plane
    if sum(map(len, _points.values())) > 200_000:
        _points.clear()
    plain, here = Plane.to_world, {}

    def to_world(self, u, v):
        got = here.get(id(self))
        if got is None:
            key = b"".join(np.asarray(a, float).tobytes() for a in (self.origin, self.xdir, self.normal))
            got = here[id(self)] = (self, _points.setdefault(key, {}))
        p = got[1].get((u, v))
        if p is None:
            p = got[1][(u, v)] = plain(self, u, v)
        return p
    Plane.to_world = to_world
    try:
        yield
    finally:
        Plane.to_world = plain


class _Enough(Exception):
    """Stops the edited sketch's drawing after its grid."""


def _draw_sketch(sketcher, vp, after_grid):
    """The sketch being edited, with after_grid() run once its grid is drawn: the only part of it that depends on
    the camera, unless it has crosses for virtual points (a fixed size on screen): then all of it does."""
    if any(e.get("virtual") for e in sketcher.sk.entities.values()):
        sketcher.draw_gl(vp)
        after_grid(False)
        return
    images = sketcher._draw_images_gl              # what it draws next

    def then():
        after_grid(True)
        images()
    try:
        with _With(sketcher, {"_draw_images_gl": then}):
            sketcher.draw_gl(vp)
    except _Enough:
        pass


def install():
    from PySide6.QtCore import QTimer
    from freeshape.ui.viewport import Viewport as V
    if getattr(V, "_fastview", False):
        return
    V._fastview = True
    moving = [0]                   # inside the view's own turning / moving / zooming

    plain_update = V.update

    def update(self, *a):
        if moving[0]:
            self._cam_wanted = True
        else:
            self._whole_wanted = True
        plain_update(self, *a)
    V.update = V.repaint = update

    def while_moving(name, when=lambda self: True):
        plain = getattr(V, name)

        def run(self, *a):
            if not when(self):
                return plain(self, *a)
            moving[0] += 1
            try:
                return plain(self, *a)
            finally:
                moving[0] -= 1
        run.__name__ = name
        setattr(V, name, run)

    def dragging_view(self):
        return self._press is not None and self._nav is not None and not self.zoom_window_mode
    while_moving("mouseMoveEvent", dragging_view)
    # letting go after turning or moving the view does nothing else (a click without moving picks, though)
    while_moving("mouseReleaseEvent", lambda self: dragging_view(self) and self._moved and self._plane_drag is None
                 and self._manip_drag is None)
    while_moving("wheelEvent")
    while_moving("_step_zoom")
    while_moving("_step_anim")

    # ------------------------------------------------------------ drawing
    plain_camera, plain_scene, plain_do_gl = V._setup_camera, V._draw_scene, V._do_gl

    def setup_camera(self):
        _mark(CAM)
        plain_camera(self)
        _mark(CAM_END)
    V._setup_camera = setup_camera

    def draw_overlay(self, p):
        """Which plane labels are behind a part is worked out again only when the camera or the parts have changed."""
        c = self.cam
        seen = (c.R.tobytes(), tuple(c.target), c.scale, c.w, c.h, c.perspective, id(self._batch), id(self.section),
                tuple((id(pl), label, half) for _k, pl, label, half in self.planes))
        if self._anim is None and self.__dict__.get("_labels_for") == seen:
            with _With(self, {"_anim": True}):
                plain_overlay(self, p)
            return
        plain_overlay(self, p)
        # (while the view moves it only tests labels it hasn't met yet)
        self._labels_for = seen if self._anim is None and not self._orbiting else None
    plain_overlay = V._draw_overlay
    V._draw_overlay = draw_overlay

    def draw_live(self, whole=False):
        """What has to be drawn again when the camera moves, over the rest of the scene. For a whole frame, the
        edited sketch's own lines too, which come after it."""
        with _With(self, _NOTHING):
            plain_scene(self)

        def after_grid(more):
            if whole:
                _mark(LIVE_END)
            elif more:
                raise _Enough
        if self.sketcher:
            _draw_sketch(self.sketcher, self, after_grid)
        elif whole:
            _mark(LIVE_END)

    def draw_scene(self):
        if self._thumb:
            plain_scene(self)
            return
        with _With(self, {"triads": [], "hide_origin": True}), \
                _With(self.sketcher or _Nothing(), {"draw_gl": lambda vp: None}):
            with _remembered_points():
                plain_scene(self)
        _mark(LIVE)
        draw_live(self, whole=True)
    V._draw_scene = draw_scene

    def do_gl(self):
        cam, whole = self.__dict__.pop("_cam_wanted", False), self.__dict__.pop("_whole_wanted", False)
        cam_only = cam and not whole
        size = (self.width(), self.height(), self.devicePixelRatioF())
        resting = self.__dict__.get("_resting", False)
        looks = _looks(self) if cam_only else None
        if (cam_only and looks == self.__dict__.get("_whole_looks") and self._gl_ready and self.__dict__.get("_whole_size") == size
                and not glshim.R.new_buffers and not glshim.R.deleted):
            _camera_frame(self)
        else:
            plain_do_gl(self)
            self._whole_size, self._whole_looks = size, looks or _looks(self)
            self.__dict__.pop("_resting", None)
            resting = not cam_only
        if resting:
            self._rest_timer().stop()
        else:
            self._rest_timer().start(REST_MS)
    V._do_gl = do_gl

    def _camera_frame(self):
        from PySide6.QtGui import QPainter
        glshim.CURRENT[0] = self
        glshim.begin_frame()
        plain_camera(self)
        cam = glshim.R.take()[0]
        draw_live(self)
        live = glshim.end_frame()["ops"]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        if self.__dict__.pop("_resting", False):
            self._draw_overlay(p)
        else:
            # (the overlay skips testing which plane labels are behind a part while a view change is under way)
            with _With(self, {"_anim": self._anim or True}), _With(self.cube, {"draw": lambda *a: draw_cube(self, *a)}):
                self._draw_overlay(p)
        p.end()
        bridge.add_op(["set", self._nid, "glcam", {"cam": cam, "live": live, "overlay": list(glshim.overlay_list())}])
        self.frameSwapped.emit()

    def draw_cube(self, p, cam, width):
        cube, now = self.cube, time.monotonic()
        img = getattr(cube, "_cache_img", None)
        if img is None or now - self.__dict__.get("_cube_at", 0) > CUBE_S or self.__dict__.get("_cube_w") != width:
            type(cube).draw(cube, p, cam, width)
            self._cube_at, self._cube_w = time.monotonic(), width
        else:
            p.drawImage(cube.area(width).adjusted(-2, -2, 2, 12).topLeft(), img)      # as ViewCube.draw places it

    def rest_timer(self):
        t = self.__dict__.get("_rest")
        if t is None:
            t = self._rest = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(lambda: at_rest(self))
        return t
    V._rest_timer = rest_timer

    def at_rest(self):
        if dragging_view(self):             # held still in the middle of a drag: it may well go on
            rest_timer(self).start(REST_MS)
        else:
            self._resting = True
            moving[0] += 1
            try:
                self.update()
            finally:
                moving[0] -= 1

    # ------------------------------------------------------------ hovering
    from freeshape.ui.mainwindow import MainWindow
    plain_listed = MainWindow._feature_hovered

    def feature_hovered(self, fid):
        """A feature under the mouse in the list lights up in the view once the mouse stays on it for a moment, so
        moving down the list doesn't wait for the view to be drawn for every row on the way."""
        t = self.__dict__.get("_listed_timer")
        if t is None:
            t = self._listed_timer = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(lambda: plain_listed(self, self._listed))
        self._listed = fid
        t.start(LIST_HOVER_MS)
    MainWindow._feature_hovered = feature_hovered

    plain_hover = V._do_hover

    def do_hover(self):
        """What's under the mouse is looked for once a zoom has settled, not at every step of it."""
        if self._zoom_timer.isActive():
            QTimer.singleShot(40, self._do_hover)
        else:
            plain_hover(self)
    V._do_hover = do_hover

    plain_move, plain_press = V.mouseMoveEvent, V.mousePressEvent

    def move_event(self, e):
        # (the same for the edited sketch and the view cube: the newest move is kept till then)
        if self._zoom_timer.isActive() and self._press is None:
            if self.__dict__.get("_move_kept") is None:
                QTimer.singleShot(40, lambda: kept_move(self))
            self._move_kept = e
        else:
            self._move_kept = None
            plain_move(self, e)
    V.mouseMoveEvent = move_event

    def kept_move(self, now=False):
        e = self.__dict__.get("_move_kept")
        if e is None:
            return
        if self._zoom_timer.isActive() and not now:
            QTimer.singleShot(40, lambda: kept_move(self))
            return
        self._move_kept = None
        plain_move(self, e)

    def press_event(self, e):
        kept_move(self, now=True)
        plain_press(self, e)
    V.mousePressEvent = press_event

    def draw_polyline(self, pts, closed=False):
        """The same lines as FreeShape's own, recorded in one go rather than point by point."""
        if len(pts) >= 2:
            glshim.polyline(pts, closed)
    V._draw_polyline = draw_polyline
