"""Qt's own texts in FreeShape's languages, for the page: OK / Cancel, key names (Ctrl is "Strg" in German), the
message box's and colour dialog's words. The desktop app reads them from Qt's qtbase_*.qm files; the page carries
only the parts FreeShape shows, as small .json files in web/py/qtweb/translations (the stand-in's QTranslator reads
them in place of the .qm).

    .venv/Scripts/python web/tools/qt_translations.py      # after adding a language, or a Qt update
"""
import json
import os
import sys

import PySide6                            # the real one (before the page's stand-in is on the path)

QT_TRANSLATIONS = os.path.join(os.path.dirname(PySide6.__file__), "translations")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "web", "py"))
from qtweb.core import _read_qm          # noqa: E402

CONTEXTS = ("QPlatformTheme", "QShortcut", "QMessageBox", "QColorDialog", "QLineEdit", "QWidgetTextControl",
            "QAbstractSpinBox", "QDialogButtonBox", "QInputDialog")


def main():
    src = QT_TRANSLATIONS
    out_dir = os.path.join(ROOT, "web", "py", "qtweb", "translations")
    os.makedirs(out_dir, exist_ok=True)
    codes = sorted(f[:-3] for f in os.listdir(os.path.join(ROOT, "freeshape", "locale")) if f.endswith(".qm"))
    for code in codes:
        path = os.path.join(src, f"qtbase_{code}.qm")
        if not os.path.exists(path):
            print("no Qt translation for", code)
            continue
        with open(path, "rb") as fh:
            msgs = _read_qm(fh.read())
        keep = {}
        for (ctx, s, cmt), t in sorted(msgs.items()):
            if ctx in CONTEXTS and not cmt and t:
                keep.setdefault(ctx, {})[s] = t
        dest = os.path.join(out_dir, f"qtbase_{code}.json")
        with open(dest, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(keep, fh, ensure_ascii=False, indent=0, sort_keys=True)
        print(code, sum(len(v) for v in keep.values()), "texts,", os.path.getsize(dest), "bytes")


if __name__ == "__main__":
    main()
