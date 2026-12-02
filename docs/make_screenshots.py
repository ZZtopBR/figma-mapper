"""Rebuild the README screenshots from sample data (no token, no network).

Run from the repo root: python docs/make_screenshots.py
A window opens for a few seconds; the PNGs land in docs/.
"""
import sys, os, json, tempfile
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["FIGMA_MAPPER_HOME"] = tempfile.mkdtemp(prefix="fm_demo_")  # keep your real config untouched
sys.path.insert(0, root)
sys.path.insert(0, os.path.join(root, "tests"))
import config  # APP_DIR from FIGMA_MAPPER_HOME, before the tests module changes it
from extractors import tree_walker as tw
import test_extract as te

out_root = os.path.join(config.APP_DIR, "Figma_Mapper_Output")
meta = {"key": "DEMO", "name": "Demo App (sample)", "version": "1", "lastModified": "2026-12-01"}

def extraction(folder, title, extra_screen, when):
    out = os.path.join(out_root, folder)
    os.makedirs(out, exist_ok=True)
    pg = te.page(title)
    if extra_screen:
        pg["children"].append(te.screen("1:3", "S.03 Error", [te.text("t9", "Try again", weight=600)]))
    res = tw.walk_page(pg)
    pj = tw.build_page_json(meta, pg, res, spec_mapping_table={})
    pj["extraction"]["timestamp"] = when
    path, size = tw.save_page_json(pj, out, pg["name"])
    s = pj["summary"]
    tw.save_manifest(meta, [{"name": pg["name"], "frames": s["total_frames"], "texts": s["total_texts"],
                             "connections": s["total_connections"], "components": s["total_components"],
                             "size_bytes": size}], out)
    mp = os.path.join(out, "_manifest.json")
    with open(mp, encoding="utf-8") as f:
        m = json.load(f)
    m["extraction_date"] = when
    with open(mp, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)

extraction("Demo_App_2026-11-28", "Sign up", False, "2026-11-28T14:05:00")
extraction("Demo_App_2026-12-01", "Create your account", True, "2026-12-01T10:40:00")

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer, Qt
app = QApplication(sys.argv)
from ui.main_window import MainWindow
w = MainWindow()
w.resize(1100, 700)
w.show()

def sec(n, c):
    return [{"id": f"{n}:{i}", "name": f"Section {i}", "child_count": c} for i in range(1, 3)]

demo = {
    "file_key": "DEMO", "name": "Demo App (sample)", "version": "1234567890",
    "lastModified": "2026-12-01T12:00:00Z", "url": "",
    "pages": [
        {"id": "0:1", "name": "DESIGN", "children": [], "child_count": 0},
        {"id": "1:1", "name": "Sign-up", "children": sec(1, 7), "child_count": 14},
        {"id": "1:2", "name": "Login", "children": sec(2, 3), "child_count": 6},
        {"id": "1:3", "name": "Checkout", "children": sec(3, 5), "child_count": 11},
        {"id": "1:4", "name": "Profile", "children": sec(4, 4), "child_count": 8},
        {"id": "0:2", "name": "HANDOFF", "children": [], "child_count": 0},
        {"id": "2:1", "name": "Components", "children": sec(5, 11), "child_count": 22},
    ],
}
docs = os.path.join(root, "docs")

def shot1():
    w.grab().save(os.path.join(docs, "screen_file.png"))
    w._on_file_loaded(demo)
    it = w.tree_panel.tree.topLevelItem(0)
    for i in range(2):
        it.child(i).setCheckState(0, Qt.CheckState.Checked)
    QTimer.singleShot(400, shot2)

def shot2():
    w.grab().save(os.path.join(docs, "screen_pages.png"))
    w._navigate("Historico")
    QTimer.singleShot(400, shot3)

def shot3():
    hp = w.history_panel
    hp.refresh()
    hp.tree.topLevelItem(0).setSelected(True)
    hp.tree.topLevelItem(1).setSelected(True)
    hp._run_diff()
    QTimer.singleShot(400, shot4)

def shot4():
    w.grab().save(os.path.join(docs, "screen_history.png"))
    print("saved")
    app.quit()

QTimer.singleShot(800, shot1)
app.exec()