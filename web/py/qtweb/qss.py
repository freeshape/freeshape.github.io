"""Qt stylesheets (QSS) for FreeShape in a browser.

Two uses of one parser:
  * css(): a stylesheet turned into CSS for the page's HTML widgets (ui.js gives every element the classes of its
    Qt class and its parents, data-name for the object name and data-p-* for dynamic properties);
  * compute(): the declarations that apply to a widget (or a sub-control such as an item, in a given state), for
    what Python paints itself (item views), as Qt's style engine does.
Cascade layers keep Qt's rule that a widget's own stylesheet beats its parents' and the application's.
"""
from __future__ import annotations

import re

# ------------------------------------------------------------------ parsing
_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def parse(text):
    """-> [(selector_text, [(prop, value)])], in order."""
    text = _COMMENT.sub("", text or "")
    out = []
    i = 0
    n = len(text)
    while i < n:
        j = text.find("{", i)
        if j < 0:
            rest = text[i:].strip()
            if rest:
                out.append(("", _decls(rest)))      # declarations only: the widget itself
            break
        sel = text[i:j].strip()
        k = text.find("}", j)
        if k < 0:
            k = n
        body = text[j + 1:k]
        if sel or body.strip():
            out.append((sel, _decls(body)))
        i = k + 1
    return out


def _decls(body):
    out = []
    for part in _split_semis(body):
        if ":" not in part:
            continue
        p, v = part.split(":", 1)
        p, v = p.strip().lower(), v.strip()
        if p and v:
            out.append((p, v))
    return out


def _split_semis(s):
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == ";" and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def _split_commas(sel):
    parts, depth, cur = [], 0, ""
    for ch in sel:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


# a compound selector: type, #name, .Class, [attr="v"], :state, ::sub
_TOKEN = re.compile(r"""(?P<type>[A-Za-z_][\w-]*|\*)|(?P<id>\#[\w-]+)|(?P<cls>\.[A-Za-z_][\w-]*)|
                        (?P<attr>\[[^\]]*\])|(?P<sub>::[\w-]+)|(?P<pseudo>:!?[\w-]+)""", re.X)


def _compound(s):
    d = {"type": None, "exact": None, "id": None, "attrs": [], "pseudo": [], "sub": None, "subpseudo": []}
    for m in _TOKEN.finditer(s):
        if m.group("type"):
            d["type"] = m.group("type")
        elif m.group("id"):
            d["id"] = m.group("id")[1:]
        elif m.group("cls"):
            d["exact"] = m.group("cls")[1:]
        elif m.group("attr"):
            a = m.group("attr")[1:-1]
            if "=" in a:
                k, v = a.split("=", 1)
                d["attrs"].append((k.strip().rstrip("~|").strip(), v.strip().strip("\"'")))
            else:
                d["attrs"].append((a.strip(), None))
        elif m.group("sub"):
            d["sub"] = m.group("sub")[2:]
        elif m.group("pseudo"):
            (d["subpseudo"] if d["sub"] else d["pseudo"]).append(m.group("pseudo")[1:])
    return d


def _chain(sel):
    """'QFrame#a > QLabel:hover' -> [(compound, combinator_before)] from left to right."""
    parts = []
    comb = " "
    for tok in re.split(r"(\s*>\s*|\s+)", sel.strip()):
        if not tok:
            continue
        if tok.strip() == ">":
            comb = ">"
            continue
        if not tok.strip():
            if comb != ">":
                comb = " "
            continue
        parts.append((_compound(tok), comb))
        comb = " "
    return parts


def _specificity(chain):
    a = b = c = 0
    for comp, _ in chain:
        if comp["id"]:
            a += 1
        b += len(comp["attrs"]) + len(comp["pseudo"]) + len(comp["subpseudo"]) + (1 if comp["exact"] else 0)
        if comp["type"] and comp["type"] != "*":
            c += 1
        if comp["sub"]:
            c += 1
    return (a, b, c)


# ------------------------------------------------------------------ QSS -> CSS (for the page)
_STATE_CSS = {
    "hover": ":hover:not(.disabled)", "pressed": ".qpressed", "checked": ".checked", "!checked": ":not(.checked)",
    "unchecked": ":not(.checked)", "disabled": ".disabled", "!disabled": ":not(.disabled)",
    "enabled": ":not(.disabled)", "!enabled": ".disabled", "focus": ":focus-within", "!focus": ":not(:focus-within)",
    "selected": ".selected", "!selected": ":not(.selected)", "default": ".default", "on": ".checked",
    "off": ":not(.checked)", "open": ".open", "!open": ":not(.open)", "flat": ".flat", "horizontal": ".horizontal",
    "vertical": ".vertical", "first": ":first-child", "last": ":last-child", "only-one": ":only-child",
    "read-only": ".readonly", "editable": ".editable", "!editable": ":not(.editable)", "indeterminate": ".partial",
    "active": "", "!active": ".never", "window": "", "alternate": ".alt", "middle": "", "previous-selected": "",
    "next-selected": "", "has-children": ".haschildren", "closed": ":not(.open)", "has-siblings": "",
    "adjoins-item": "", "exclusive": "", "non-exclusive": "", "item": "", "minimized": ".never",
    "maximized": ".never", "no-frame": ".noframe", "frameless": ".noframe", "left": ".left", "right": ".right",
    "top": ".top", "bottom": ".bottom", "!hover": ":not(:hover)", "!pressed": ":not(.qpressed)",
    "!default": ":not(.default)", "!flat": ":not(.flat)", "!read-only": ":not(.readonly)",
}
# sub-controls: the CSS of the element the page draws for them
_SUB_CSS = {
    "item": " .qitem", "indicator": " .qind", "menu-indicator": " .qmenuind", "menu-button": " .qmenubtn",
    "menu-arrow": " .qmenuarrow", "drop-down": " .qdrop", "down-arrow": " .qdroparrow", "up-button": " .qup",
    "down-button": " .qdown", "up-arrow": " .qup", "handle": " .qhandle", "groove": " .qgroove",
    "sub-page": " .qsubpage", "add-page": " .qaddpage", "tab": " .qtab", "tab-bar": " .qtabbar",
    "close-button": " .qclose", "section": " .qsection", "chunk": " .qchunk", "title": " .qtitle",
    "separator": " .qsep", "pane": " .qpane", "scroller": " .qscroller", "tear": " .never", "right-arrow": " .qarrow",
    "icon": " .qicon", "text": " .qtext", "branch": " .qbranch", "corner": " .never",
}
_DROP_PROPS = {"subcontrol-origin", "subcontrol-position", "combobox-popup", "selection-background-color",
               "selection-color", "alternate-background-color", "show-decoration-selected", "titlebar-show-tooltips-on-buttons",
               "messagebox-text-interaction-flags", "lineedit-password-character", "button-layout", "dialogbuttonbox-buttons-have-icons",
               "gridline-color", "paint-alternating-row-colors-for-empty-area", "icon-size", "spacing", "image-position",
               "outline-radius"}


def _type_css(t):
    if t is None:
        return ""
    if t == "*":
        return ".q"            # Qt's * means every widget, not the parts the page builds inside them
    return f".c-{t}"


def _compound_css(comp):
    s = _type_css(comp["type"])
    if comp["exact"]:
        s += f".x-{comp['exact']}"
    if comp["id"]:
        s += f'[data-name="{comp["id"]}"]'
    for k, v in comp["attrs"]:
        s += f'[data-p-{_attr_name(k)}="{v}"]' if v is not None else f"[data-p-{_attr_name(k)}]"
    sub = comp["sub"]
    for p in comp["pseudo"]:
        s += _STATE_CSS.get(p, "")
    if sub:
        # states written after a sub-control: for items, of the item; otherwise of the widget
        if sub == "indicator" and comp["type"] == "QMenu":
            # a menu's check mark: its states are the item's (checked, selected), as Qt's QMenu::indicator
            sub_s = " .qitem" + "".join(_STATE_CSS.get(p, "") for p in comp["subpseudo"]) + " .qind"
        elif sub in ("item", "tab", "section", "separator", "branch"):
            sub_s = _SUB_CSS.get(sub, " .never") + "".join(_STATE_CSS.get(p, "") for p in comp["subpseudo"])
        else:
            s += "".join(_STATE_CSS.get(p, "") for p in comp["subpseudo"])
            sub_s = _SUB_CSS.get(sub, " .never")
        if not s:
            s = "*"
        s += sub_s
    return s or "*"


def _attr_name(k):
    return re.sub(r"[^\w-]", "_", k).lower()


def _selector_css(sel, scope):
    chain = _chain(sel)
    if not chain:
        return None
    out = ""
    for comp, comb in chain:
        piece = _compound_css(comp)
        if out:
            out += " > " if comb == ">" else " "
        out += piece
    special = _special(chain)
    if special is not None:
        return special(scope)
    return f"{scope} {out}".strip() if scope else out


def _special(chain):
    """Scroll bars: Qt's QScrollBar rules become the browser's scroll bar pseudo-elements."""
    last = chain[-1][0]
    if last["type"] == "QScrollBar" or (last["type"] in (None, "*") and last["sub"] in ("handle", "add-line", "sub-line", "add-page", "sub-page")
                                         and any(c["type"] == "QScrollBar" for c, _ in chain)):
        orient = "vertical" if "vertical" in last["pseudo"] + last["subpseudo"] else \
            "horizontal" if "horizontal" in last["pseudo"] + last["subpseudo"] else None
        sub = last["sub"]
        if sub in ("add-line", "sub-line"):
            pe = "::-webkit-scrollbar-button"
        elif sub == "handle":
            pe = "::-webkit-scrollbar-thumb"
        elif sub in ("add-page", "sub-page"):
            pe = "::-webkit-scrollbar-track-piece"
        else:
            pe = "::-webkit-scrollbar"
        o = f":{orient}" if orient and pe != "::-webkit-scrollbar" else ""
        return lambda scope: f"{scope} *{pe}{o}, {scope}{pe}{o}" if scope else f"*{pe}{o}"
    return None


def _value_css(prop, v):
    """Qt property values that CSS reads differently."""
    if prop in ("image", "border-image") and "url(" in v:
        m = re.search(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", v)
        if m:
            path = m.group(1)
            data = _data_url(path)
            if data:
                return prop if prop != "image" else "background-image", f'url("{data}")'
        return None, None
    if prop == "image":
        return ("display", "none") if v.strip() == "none" and _HIDE_ON_NO_IMAGE[0] else (None, None)
    if prop.startswith("qproperty-") or prop in _DROP_PROPS:
        return None, None
    if prop in ("min-width", "max-width", "min-height", "max-height", "width", "height", "margin", "padding",
                "border-radius", "font-size", "border-width", "spacing", "left", "right", "top", "bottom") \
            and re.fullmatch(r"-?\d+(\.\d+)?", v.strip()):
        v = v.strip() + "px"
    v = re.sub(r"rgba\(([^)]*)\)", _rgba_css, v)
    v = v.replace("qlineargradient", "qlg")
    if "qlg(" in v:
        v = _gradient_css(v)
    if prop == "font-weight" and v.strip() in ("demibold", "semibold"):
        v = "600"
    if prop in ("font-family", "font"):
        v = windows_fallbacks(v)
    if prop == "font" and re.search(r"\d+pt", v):
        pass
    return prop, v


# Windows fills in characters Segoe UI lacks from these, in this order (its font linking), and so does Qt there
_SEGOE_LINKS = '"Segoe UI", Tahoma, "Meiryo UI", "MS UI Gothic"'


def windows_fallbacks(v):
    if "Tahoma" in v:
        return v
    return re.sub(r'"Segoe UI"|\bSegoe UI\b', _SEGOE_LINKS, v, count=1)


def _rgba_css(m):
    nums = [x.strip() for x in m.group(1).split(",")]
    if len(nums) == 4:
        a = nums[3]
        try:
            af = float(a.rstrip("%"))
            if a.endswith("%"):
                af /= 100
            elif af > 1 or ("." not in a and af == 1 and nums[3] == "1" and False):
                af = af / 255
            elif "." not in a and af > 1:
                af /= 255
            nums[3] = f"{af:.3g}"
        except ValueError:
            pass
    return "rgba(" + ",".join(nums) + ")"


def _gradient_css(v):
    m = re.search(r"qlg\(([^;]*?)\)\s*$", v.strip()) or re.search(r"qlg\((.*)\)", v)
    if not m:
        return v
    inner = m.group(1)
    coords = dict(re.findall(r"(x1|y1|x2|y2)\s*:\s*([-\d.]+)", inner))
    stops = re.findall(r"stop\s*:?\s*([\d.]+)\s+((?:rgba?\([^)]*\)|#[0-9a-fA-F]+|\w+))", inner)
    try:
        x1, y1, x2, y2 = (float(coords.get(k, d)) for k, d in (("x1", 0), ("y1", 0), ("x2", 0), ("y2", 1)))
    except ValueError:
        x1, y1, x2, y2 = 0, 0, 0, 1
    import math
    ang = math.degrees(math.atan2(x2 - x1, -(y2 - y1))) % 360
    css_stops = ", ".join(f"{c} {float(t) * 100:.1f}%" for t, c in stops)
    return f"linear-gradient({ang:.0f}deg, {css_stops})"


_DATA_URLS = {}
_HIDE_ON_NO_IMAGE = [False]       # set while translating rules for arrows / indicators (image: none hides them)


def _data_url(path):
    hit = _DATA_URLS.get(path)
    if hit is not None:
        return hit
    import base64
    import os
    if not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    mime = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg"}.get(ext, "image/png")
    with open(path, "rb") as fh:
        data = f"data:{mime};base64," + base64.b64encode(fh.read()).decode()
    _DATA_URLS[path] = data
    return data


def css(text, scope="", self_scope=None):
    """QSS -> CSS. scope: the selector of the widget the sheet is set on (its descendants are matched below it);
    declarations with no selector apply to the widget itself."""
    out = []
    for sel, decls in parse(text):
        body = []
        _HIDE_ON_NO_IMAGE[0] = any(x in sel for x in ("menu-indicator", "down-arrow", "up-arrow", "menu-arrow", "right-arrow", "left-arrow"))
        for p, v in decls:
            pp, vv = _value_css(p, v)
            if pp:
                body.append(f"{pp}: {vv}")
        if not body:
            continue
        body_s = "; ".join(body)
        if not sel:
            # Qt applies a selector-less sheet to the widget and, as "*", to everything inside it
            target = self_scope or scope or "#qt-root"
            out.append(f"{target}, {target} .q {{ {body_s} }}")
            continue
        sels = []
        for one in _split_commas(sel):
            s = _selector_css(one, scope)
            if s is None:
                continue
            sels.append(s)
            # the widget the sheet is set on is matched by its own type selectors too
            if self_scope and scope:
                own = _selector_css(one, "")
                if own and not own.startswith("*"):
                    sels.append(self_scope + own if own.startswith((".", "[", ":")) else f"{self_scope}{own}")
        if sels:
            out.append(f"{', '.join(sels)} {{ {body_s} }}")
            if "QMenu::indicator" in sel:          # styled by the sheet: Qt draws that box, not its own tick
                out.append(f"{', '.join(x + '::before' for x in sels)} {{ content: none }}")
    return "\n".join(out)


def app_css(text):
    return f"@layer app {{\n{css(text, '#qt-root')}\n}}\n@layer app {{\n{css(text, '#qt-popups')}\n}}"


def scoped_css(text, nid, depth):
    # the widget, and windows it owns (dialogs, popups: they sit apart on the page but take its stylesheet, as in Qt)
    scope = f':is([data-w="{nid}"], [data-own~="{nid}"])'
    layer = f"w{min(depth, 40)}"
    return f"@layer {layer} {{\n{css(text, scope, self_scope=scope)}\n}}"


# ------------------------------------------------------------------ the style engine (for what Python paints)
_CACHE = {}


def _rules(text):
    hit = _CACHE.get(text)
    if hit is None:
        hit = []
        for order, (sel, decls) in enumerate(parse(text)):
            for one in (_split_commas(sel) if sel else [""]):
                chain = _chain(one) if one else []
                hit.append((chain, decls, _specificity(chain), order))
        _CACHE[text] = hit
    return hit


def _matches_compound(comp, w, states, sub=None, at_subject=False):
    if comp["type"] and comp["type"] != "*":
        names = [c.__name__ for c in type(w).__mro__]
        if comp["type"] not in names:
            return False
    if comp["exact"] and type(w).__name__ != comp["exact"]:
        return False
    if comp["id"] and w.objectName() != comp["id"]:
        return False
    for k, v in comp["attrs"]:
        pv = w.property(k)
        if v is None:
            if pv is None:
                return False
        else:
            s = "true" if pv is True else "false" if pv is False else str(pv) if pv is not None else None
            if s != v:
                return False
    if at_subject:
        if (comp["sub"] or None) != (sub or None):
            return False
        need = comp["pseudo"] + comp["subpseudo"]
    else:
        if comp["sub"]:
            return False
        need = comp["pseudo"]
    for p in need:
        neg = p.startswith("!")
        name = p[1:] if neg else p
        if name in ("horizontal", "vertical", "active", "window", "enabled", "item"):
            have = name in states or name in ("active", "window", "item") or (name == "enabled" and "disabled" not in states)
        else:
            have = name in states
        if have == neg:
            return False
    return True


def _matches(chain, w, states, sub):
    if not chain:
        return False
    comp, comb = chain[-1]
    if not _matches_compound(comp, w, states, sub, at_subject=True):
        return False
    anc = w.parentWidget() if hasattr(w, "parentWidget") else None
    for i in range(len(chain) - 2, -1, -1):
        comp_i, _ = chain[i]
        comb_after = chain[i + 1][1]
        if comb_after == ">":
            if anc is None or not _matches_compound(comp_i, anc, _widget_states(anc)):
                return False
            anc = anc.parentWidget()
        else:
            while anc is not None and not _matches_compound(comp_i, anc, _widget_states(anc)):
                anc = anc.parentWidget()
            if anc is None:
                return False
            anc = anc.parentWidget()
    return True


def _widget_states(w):
    s = set()
    if hasattr(w, "isEnabled") and not w.isEnabled():
        s.add("disabled")
    return s


def compute(w, sub=None, states=()):
    """The declarations Qt would use for w (or its sub-control) in these states: {prop: value}."""
    from .widgets import QApplication
    states = set(states)
    sheets = []
    app = QApplication._sheet
    if app:
        sheets.append((0, app, None))
    chain = []
    x = w
    while x is not None:
        chain.append(x)
        x = x.parentWidget() if hasattr(x, "parentWidget") else None
    for depth, anc in enumerate(reversed(chain)):
        sh = getattr(anc, "_sheet", "")
        if sh:
            sheets.append((depth + 1, sh, anc))
    found = []
    for level, text, owner in sheets:
        for ch, decls, spec, order in _rules(text):
            if not ch:
                if owner is w and sub is None:
                    found.append(((level, (0, 0, 0), order), decls))
                elif owner is not None and owner is not w and sub is None:
                    found.append(((level, (0, 0, 0), order), decls))
                continue
            if _matches(ch, w, states, sub):
                found.append(((level, spec, order), decls))
    found.sort(key=lambda e: e[0])
    out = {}
    for _k, decls in found:
        for p, v in decls:
            out[p] = v
    return out


def px(v, default=0.0):
    if v is None:
        return default
    m = re.match(r"\s*(-?[\d.]+)", str(v))
    return float(m.group(1)) if m else default


def box(d, prop):
    """'padding: 3px 6px' -> (top, right, bottom, left) in px, with padding-left etc. applied."""
    t = r = b = l = 0.0
    v = d.get(prop)
    if v:
        nums = [px(x) for x in v.split()]
        if len(nums) == 1:
            t = r = b = l = nums[0]
        elif len(nums) == 2:
            t = b = nums[0]
            r = l = nums[1]
        elif len(nums) == 3:
            t, r, b = nums
            l = r
        elif len(nums) >= 4:
            t, r, b, l = nums[:4]
    t = px(d.get(prop + "-top"), t)
    r = px(d.get(prop + "-right"), r)
    b = px(d.get(prop + "-bottom"), b)
    l = px(d.get(prop + "-left"), l)
    return t, r, b, l


def color(d, prop):
    v = d.get(prop)
    if prop == "background" and v is None:
        v = d.get("background-color")
    if v is None:
        return None
    v = v.strip()
    if v in ("none", "transparent"):
        return "transparent"
    if v.startswith("qlineargradient") or v.startswith("qlg"):
        m = re.findall(r"stop\s*:?\s*[\d.]+\s+((?:rgba?\([^)]*\)|#[0-9a-fA-F]+|\w+))", v)
        return m[-1] if m else None
    if v.startswith("rgba"):
        return re.sub(r"rgba\(([^)]*)\)", _rgba_css, v)
    if v.startswith("palette("):
        return None
    return v.split()[0] if not v.startswith("rgb") else v


def border(d):
    """(width, css colour) of the border, or (0, None)."""
    v = d.get("border")
    w, c = 0.0, None
    if v:
        if v.strip() in ("none", "0", "0px"):
            return 0.0, None
        for tok in re.findall(r"rgba?\([^)]*\)|\S+", v):
            if re.match(r"-?[\d.]+(px)?$", tok):
                w = px(tok)
            elif tok in ("solid", "dashed", "dotted", "none", "inset", "outset"):
                continue
            else:
                c = tok
    if d.get("border-width"):
        w = px(d["border-width"])
    if d.get("border-color"):
        c = d["border-color"]
    return w, c
