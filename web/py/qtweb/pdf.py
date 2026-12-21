"""PDF files from what was painted on a QPdfWriter (FreeShape's drawing export), without Qt.

The painter's ops (gui.QPainter) become PDF drawing operators: lines, paths, fills and text (Helvetica). Device
units are the writer's resolution (dots per inch); the page is flipped so y runs down as in Qt.
"""
from __future__ import annotations

import math
import re
import zlib

_CSS = re.compile(r"#([0-9a-fA-F]{6})|rgba?\(([^)]*)\)")


def _rgb(c):
    if not isinstance(c, str):
        return (0.0, 0.0, 0.0), 1.0
    m = _CSS.search(c)
    if not m:
        return (0.0, 0.0, 0.0), 1.0
    if m.group(1):
        h = m.group(1)
        return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255), 1.0
    parts = [float(x) for x in m.group(2).split(",")]
    a = parts[3] if len(parts) > 3 else 1.0
    return (parts[0] / 255, parts[1] / 255, parts[2] / 255), a


def _n(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _esc(text):
    b = []
    for ch in str(text):
        o = ord(ch)
        if ch in "()\\":
            b.append("\\" + ch)
        elif 32 <= o < 127:
            b.append(ch)
        else:
            try:
                code = ch.encode("cp1252")[0]
                b.append(f"\\{code:03o}")
            except (UnicodeEncodeError, IndexError):
                b.append("?")
    return "".join(b)


class _Page:
    def __init__(self):
        self.out = []
        self.pen = {"c": (0, 0, 0), "w": 1.0, "style": 1, "dash": None, "cap": 0, "join": 2}
        self.brush = None
        self.font_px = 13.0
        self.font_css = "400 13px Helvetica"
        self.stack = []

    def w(self, s):
        self.out.append(s)

    def set_pen(self, op):
        if len(op) == 1:
            self.pen = None
            return
        (r, g, b), _a = _rgb(op[1])
        cap = {"butt": 0, "round": 1, "square": 2}.get(op[4], 2)
        join = {"miter": 0, "round": 1, "bevel": 2}.get(op[5], 2)
        self.pen = {"c": (r, g, b), "w": float(op[2]), "style": op[3], "dash": op[6] if len(op) > 6 else None,
                    "cap": cap, "join": join}
        self.w(f"{_n(r)} {_n(g)} {_n(b)} RG {_n(self.pen['w'])} w {cap} J {join} j")
        wd = max(self.pen["w"], 1.0)
        dash = {2: [4, 2], 3: [1, 2], 4: [4, 2, 1, 2], 5: [4, 2, 1, 2, 1, 2]}.get(op[3])
        if op[3] == 6 and self.pen["dash"]:
            dash = self.pen["dash"]
        self.w(f"[{' '.join(_n(d * wd) for d in dash)}] 0 d" if dash else "[] 0 d")

    def set_brush(self, op):
        if len(op) == 1 or not isinstance(op[1], str):
            self.brush = op[1] if len(op) > 1 else None
            if isinstance(self.brush, list) and self.brush and self.brush[-1]:
                stops = self.brush[-1]
                self.brush = stops[-1][1] if stops else None
            if self.brush is None:
                return
        else:
            self.brush = op[1]
        (r, g, b), _a = _rgb(self.brush)
        self.w(f"{_n(r)} {_n(g)} {_n(b)} rg")

    def paint(self, fill, even_odd=False):
        f = fill and self.brush is not None
        s = self.pen is not None
        if f and s:
            self.w("B*" if even_odd else "B")
        elif f:
            self.w("f*" if even_odd else "f")
        elif s:
            self.w("S")
        else:
            self.w("n")


def _ellipse(p, cx, cy, rx, ry):
    k = 0.5522847498
    p.w(f"{_n(cx + rx)} {_n(cy)} m")
    p.w(f"{_n(cx + rx)} {_n(cy + k * ry)} {_n(cx + k * rx)} {_n(cy + ry)} {_n(cx)} {_n(cy + ry)} c")
    p.w(f"{_n(cx - k * rx)} {_n(cy + ry)} {_n(cx - rx)} {_n(cy + k * ry)} {_n(cx - rx)} {_n(cy)} c")
    p.w(f"{_n(cx - rx)} {_n(cy - k * ry)} {_n(cx - k * rx)} {_n(cy - ry)} {_n(cx)} {_n(cy - ry)} c")
    p.w(f"{_n(cx + k * rx)} {_n(cy - ry)} {_n(cx + rx)} {_n(cy - k * ry)} {_n(cx + rx)} {_n(cy)} c h")


def _arc(p, cx, cy, rx, ry, start, sweep, move=True, line=False):
    """Qt's arc (degrees, anticlockwise, y down) as Bézier pieces."""
    n = max(1, int(math.ceil(abs(sweep) / 90.0)))
    a0 = math.radians(start)
    da = math.radians(sweep) / n
    x0, y0 = cx + rx * math.cos(a0), cy - ry * math.sin(a0)
    p.w(f"{_n(x0)} {_n(y0)} {'l' if line else 'm'}") if (move or line) else None
    for i in range(n):
        a1 = a0 + da
        k = 4 / 3 * math.tan((a1 - a0) / 4)
        c1x, c1y = cx + rx * (math.cos(a0) - k * math.sin(a0)), cy - ry * (math.sin(a0) + k * math.cos(a0))
        c2x, c2y = cx + rx * (math.cos(a1) + k * math.sin(a1)), cy - ry * (math.sin(a1) - k * math.cos(a1))
        x1, y1 = cx + rx * math.cos(a1), cy - ry * math.sin(a1)
        p.w(f"{_n(c1x)} {_n(c1y)} {_n(c2x)} {_n(c2y)} {_n(x1)} {_n(y1)} c")
        a0 = a1


def _path(p, cmds):
    cur = (0.0, 0.0)
    for c in cmds:
        k = c[0]
        if k == "M":
            p.w(f"{_n(c[1])} {_n(c[2])} m")
            cur = (c[1], c[2])
        elif k == "L":
            p.w(f"{_n(c[1])} {_n(c[2])} l")
            cur = (c[1], c[2])
        elif k == "C":
            p.w(" ".join(_n(v) for v in c[1:7]) + " c")
            cur = (c[5], c[6])
        elif k == "Q":
            (x0, y0), (qx, qy), (x1, y1) = cur, (c[1], c[2]), (c[3], c[4])
            p.w(f"{_n(x0 + 2 / 3 * (qx - x0))} {_n(y0 + 2 / 3 * (qy - y0))} {_n(x1 + 2 / 3 * (qx - x1))} "
                f"{_n(y1 + 2 / 3 * (qy - y1))} {_n(x1)} {_n(y1)} c")
            cur = (x1, y1)
        elif k == "Z":
            p.w("h")
        elif k == "E":
            _ellipse(p, c[1], c[2], c[3], c[4])
        elif k == "RR":
            x, y, w, h = c[1:5]
            p.w(f"{_n(x)} {_n(y)} {_n(w)} {_n(h)} re")
        elif k == "A":
            _arc(p, c[1], c[2], c[3], c[4], c[5], c[6], move=False, line=True)


def _text(p, op):
    from . import bridge
    if p.pen is None:
        return
    _, x, y, w, h, flags, text = op
    size = p.font_px
    r, g, b = p.pen["c"]
    lines = str(text).split("\n")
    lh = size * 1.25
    for i, line in enumerate(lines):
        tw = bridge.measure(line, p.font_css) * (size / max(1e-6, _css_px(p.font_css)))
        if flags < 0:
            tx, ty = x, y + i * lh
        else:
            tx = x + (w - tw if flags & 2 else (w - tw) / 2 if flags & 4 else 0)
            top = y + (h - len(lines) * lh if flags & 0x40 else (h - len(lines) * lh) / 2 if flags & 0x80 else 0)
            ty = top + i * lh + size * 0.93
        p.w(f"BT {_n(r)} {_n(g)} {_n(b)} rg /F1 {_n(size)} Tf 1 0 0 -1 {_n(tx)} {_n(ty)} Tm ({_esc(line)}) Tj ET")
    if p.brush is not None:
        (br, bg, bb), _a = _rgb(p.brush)
        p.w(f"{_n(br)} {_n(bg)} {_n(bb)} rg")


def _css_px(css):
    m = re.search(r"([\d.]+)px", css)
    return float(m.group(1)) if m else 13.0


def _mul(a, b):
    """Affine matrices (a b c d e f) as Qt and PDF write them: a then b."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _inv(m):
    a, b, c, d, e, f = m
    det = a * d - b * c or 1e-12
    return (d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det)


def _content(ops, res, page_h_pt):
    p = _Page()
    k = 72.0 / res
    p.w(f"{_n(k)} 0 0 {_n(-k)} 0 {_n(page_h_pt)} cm")
    cur = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)      # the painter's transform (device units), as it stands

    def cm(m):
        nonlocal cur
        p.w(" ".join(_n(v) for v in m) + " cm")
        cur = _mul(m, cur)

    for op in ops:
        t = op[0]
        if t == "save":
            p.stack.append((dict(p.pen) if p.pen else None, p.brush, p.font_px, p.font_css, cur))
            p.w("q")
        elif t == "restore":
            if p.stack:
                p.pen, p.brush, p.font_px, p.font_css, cur = p.stack.pop()
                p.w("Q")
        elif t == "tr":
            cm((1.0, 0.0, 0.0, 1.0, op[1], op[2]))
        elif t == "sc":
            cm((op[1], 0.0, 0.0, op[2], 0.0, 0.0))
        elif t == "rot":
            a = math.radians(op[1])
            cm((math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0.0, 0.0))
        elif t == "tf":
            m = tuple(float(v) for v in op[2:8])
            cm(m if op[1] else _mul(m, _inv(cur)))        # replacing: only the change from where it stands
        elif t == "reset":
            cm(_inv(cur))
        elif t == "pen":
            p.set_pen(op)
        elif t == "brush":
            p.set_brush(op)
        elif t == "font":
            p.font_css = op[1]
            p.font_px = _css_px(op[1])
        elif t == "line":
            if p.pen is not None:
                p.w(f"{_n(op[1])} {_n(op[2])} m {_n(op[3])} {_n(op[4])} l S")
        elif t == "rect":
            p.w(f"{_n(op[1])} {_n(op[2])} {_n(op[3])} {_n(op[4])} re")
            p.paint(True)
        elif t == "rrect":
            x, y, w, h, rx = op[1:6]
            rx = min(rx, w / 2, h / 2)
            if rx <= 0:
                p.w(f"{_n(x)} {_n(y)} {_n(w)} {_n(h)} re")
            else:
                _arc(p, x + w - rx, y + rx, rx, rx, 0, 90)
                _arc(p, x + rx, y + rx, rx, rx, 90, 90, move=False, line=True)
                _arc(p, x + rx, y + h - rx, rx, rx, 180, 90, move=False, line=True)
                _arc(p, x + w - rx, y + h - rx, rx, rx, 270, 90, move=False, line=True)
                p.w("h")
            p.paint(True)
        elif t == "fill":
            (r, g, b), _a = _rgb(op[5] if isinstance(op[5], str) else "#ffffff")
            p.w(f"q {_n(r)} {_n(g)} {_n(b)} rg {_n(op[1])} {_n(op[2])} {_n(op[3])} {_n(op[4])} re f Q")
        elif t == "ell":
            _ellipse(p, op[1], op[2], op[3], op[4])
            p.paint(True)
        elif t in ("arc", "pie", "chord"):
            if t == "pie":
                p.w(f"{_n(op[1])} {_n(op[2])} m")
                _arc(p, *op[1:7], move=False, line=True)
            else:
                _arc(p, *op[1:7])
            if t != "arc":
                p.w("h")
            p.paint(t != "arc")
        elif t == "poly":
            pts = op[2]
            if len(pts) >= 4:
                p.w(f"{_n(pts[0])} {_n(pts[1])} m " + " ".join(f"{_n(pts[i])} {_n(pts[i + 1])} l" for i in range(2, len(pts) - 1, 2)))
                if op[1]:
                    p.w("h")
                p.paint(bool(op[1]), even_odd=not (len(op) > 3 and op[3]))
        elif t == "points":
            if p.pen is not None:
                pts = op[1]
                wd = max(p.pen["w"], 1.0)
                (r, g, b) = p.pen["c"]
                p.w(f"q {_n(r)} {_n(g)} {_n(b)} rg")
                for i in range(0, len(pts) - 1, 2):
                    _ellipse(p, pts[i], pts[i + 1], wd / 2, wd / 2)
                p.w("f Q")
        elif t == "path":
            cmds = [c for c in op[1] if c[0] not in ("X", "T", "TF")]
            _path(p, cmds)
            p.paint(True, even_odd=not op[2])
        elif t == "fillpath":
            (r, g, b), _a = _rgb(op[2] if isinstance(op[2], str) else "#000000")
            p.w(f"q {_n(r)} {_n(g)} {_n(b)} rg")
            _path(p, [c for c in op[1] if c[0] not in ("X", "T", "TF")])
            p.w("f Q")
        elif t == "strokepath":
            p.w("q")
            saved = p.pen
            p.set_pen(op[2])
            _path(p, [c for c in op[1] if c[0] not in ("X", "T", "TF")])
            p.w("S Q")
            p.pen = saved
        elif t == "text":
            _text(p, op)
        elif t == "clip":
            p.w(f"{_n(op[1])} {_n(op[2])} {_n(op[3])} {_n(op[4])} re W n")
    return "\n".join(p.out)


def write(writer):
    """Write the writer's pages as a PDF file at its path."""
    w_mm, h_mm = writer._mm()
    wpt, hpt = w_mm / 25.4 * 72, h_mm / 25.4 * 72
    objs = []

    def add(body):
        objs.append(body)
        return len(objs)

    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    pages_id = len(objs) + 2 * len(writer._pages) + 1         # after the content and page objects
    kids = []
    for ops in writer._pages:
        data = zlib.compress(_content(ops, writer._res, hpt).encode("latin-1", "replace"))
        cid = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
        pid = add(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {_n(wpt)} {_n(hpt)}] /Contents {cid} 0 R "
                  f"/Resources << /Font << /F1 {font} 0 R >> >> >>".encode())
        kids.append(pid)
    pages = add(f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode())
    assert pages == pages_id
    title = _esc(writer._title or "")
    info = add(f"<< /Title ({title}) /Producer (FreeShape) >>".encode("latin-1", "replace"))
    cat = add(f"<< /Type /Catalog /Pages {pages} 0 R >>".encode())
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root {cat} 0 R /Info {info} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    with open(writer._path, "wb") as fh:
        fh.write(bytes(out))
