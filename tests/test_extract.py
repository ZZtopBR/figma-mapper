"""Offline tests on a small hand-made Figma tree: no token, no network, no Qt.

Run: python -m unittest discover -s tests -v
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["FIGMA_MAPPER_HOME"] = tempfile.mkdtemp(prefix="fm_home_")

from extractors import tree_walker as tw  # noqa: E402
from extractors import diff_engine  # noqa: E402
from figma_api import FigmaAPI  # noqa: E402


def text(id_, value, size=14, weight=400, opacity=1.0, color=(0.1, 0.1, 0.1)):
    r, g, b = color
    return {"id": id_, "type": "TEXT", "name": value, "characters": value, "opacity": opacity,
            "style": {"fontFamily": "Inter", "fontSize": size, "fontWeight": weight},
            "fills": [{"type": "SOLID", "color": {"r": r, "g": g, "b": b, "a": 1}}],
            "absoluteBoundingBox": {"x": 10, "y": 20, "width": 100, "height": 20}}


def screen(id_, name, children, to=None):
    node = {"id": id_, "type": "FRAME", "name": name, "children": children,
            "absoluteBoundingBox": {"x": 0, "y": 0, "width": 375, "height": 812}}
    if to:
        node["interactions"] = [{"trigger": {"type": "ON_CLICK"},
                                 "actions": [{"type": "NODE", "navigation": "NAVIGATE", "destinationId": to}]}]
    return node


def page(extra_text="Sign up"):
    return {"id": "0:1", "type": "CANVAS", "name": "Onboarding flow", "children": [
        screen("1:1", "S.01 Welcome", [
            text("t1", extra_text, size=24, weight=700),
            {"id": "b1", "type": "INSTANCE", "name": "button/primary", "children": [text("t2", "Continue", weight=600)]},
            {"id": "f1", "type": "FRAME", "name": "input email", "children": [text("t3", "you@example.com", opacity=0.4)],
             "absoluteBoundingBox": {"x": 0, "y": 0, "width": 300, "height": 40}},
            text("t4", "This field is required", color=(0.9, 0.1, 0.1)),
        ], to="1:2"),
        screen("1:2", "S.02 Done", [text("t5", "All set", size=24, weight=700)]),
    ]}


class ExtractTest(unittest.TestCase):
    def test_is_screen(self):
        self.assertTrue(tw.is_screen(375, 812))
        self.assertTrue(tw.is_screen(390, 2400))  # long scrolling screen
        self.assertFalse(tw.is_screen(1440, 900))
        self.assertFalse(tw.is_screen(375, 300))

    def test_text_classes(self):
        result = tw.walk_page(page())
        by_value = {t["value"]: t["classification"] for t in result["texts"]}
        self.assertEqual(by_value["Sign up"], "LABEL")
        self.assertEqual(by_value["Continue"], "BUTTON")
        self.assertEqual(by_value["you@example.com"], "PLACEHOLDER")
        self.assertEqual(by_value["This field is required"], "VALIDATION")

    def test_screens_texts_and_connections(self):
        result = tw.walk_page(page())
        self.assertEqual(result["screen_count"], 2)
        self.assertEqual(len(result["texts_by_screen"]["1:1"]), 4)
        conn = result["connections"]["1:1"][0]
        self.assertEqual(conn["action"], "NAVIGATE")
        self.assertEqual(conn["destination"]["frameId"], "1:2")
        self.assertEqual([c["id"] for c in result["components"]], ["b1"])

    def test_page_json_and_spec_mapping(self):
        meta = {"key": "abc", "name": "Demo"}
        result = tw.walk_page(page())
        table = {"onboarding": {"primary": ["2.1"], "secondary": []}}
        pj = tw.build_page_json(meta, page(), result, spec_mapping_table=table)
        self.assertEqual(pj["rtm_context"]["spec_mapping"], {"primary": ["2.1"], "secondary": []})
        self.assertEqual([s["id"] for s in pj["rtm_context"]["screens"]], ["1:1", "1:2"])
        self.assertEqual(pj["summary"]["total_connections"], 1)
        fields = [t["value"] for t in pj["rtm_context"]["fields_inventory"]]
        self.assertEqual(sorted(fields), ["This field is required", "you@example.com"])

    def test_no_spec_mapping_by_default(self):
        pj = tw.build_page_json({}, page(), tw.walk_page(page()))
        self.assertEqual(pj["rtm_context"]["spec_mapping"], {})

    def test_diff_finds_changed_text(self):
        out = Path(tempfile.mkdtemp(prefix="fm_diff_"))
        try:
            old_path, _ = tw.save_page_json(tw.build_page_json({}, page(), tw.walk_page(page()), {}), str(out), "old")
            new_page = page("Create account")
            new_path, _ = tw.save_page_json(tw.build_page_json({}, new_page, tw.walk_page(new_page), {}), str(out), "new")
            diff = diff_engine.diff_extractions(old_path, new_path)
            self.assertTrue(diff["has_changes"])
            self.assertTrue(diff_engine.format_diff_report(diff))
        finally:
            shutil.rmtree(out, ignore_errors=True)

    def test_file_key_from_url(self):
        self.assertEqual(FigmaAPI.extract_file_key("https://www.figma.com/design/AbC123xyz/My-App?node-id=0-1"), "AbC123xyz")
        self.assertEqual(FigmaAPI.extract_file_key("AbC123xyz"), "AbC123xyz")


if __name__ == "__main__":
    unittest.main()