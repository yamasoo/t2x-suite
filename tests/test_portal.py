# -*- coding: utf-8 -*-
"""t2x-suite Portal 單元測試（純標準函式庫）。"""
import sys
import unittest
from pathlib import Path
from unittest import mock

PORTAL_DIR = Path(__file__).resolve().parents[1] / "portal"
if str(PORTAL_DIR) not in sys.path:
    sys.path.insert(0, str(PORTAL_DIR))

import server as portal_server  # noqa: E402


class TestPortalOverview(unittest.TestCase):
    def test_build_overview_merges_ns_t2vn_and_comics(self):
        def fake_get_json(url: str, timeout: float = 2.0):
            if url.endswith(":8765/api/config"):
                return True, {"version": "3.2.0", "config": {"library": "E:\\books"}}
            if url.endswith(":8765/api/books"):
                return True, {
                    "books": [
                        {
                            "id": "book_alpha",
                            "name": "範例作品甲",
                            "is_book": True,
                            "lang": "zh-TW",
                            "chapters_written": 12,
                            "chapters_planned": 20,
                            "pending_candidates": 1,
                            "chars": 36000,
                            "unit": "字",
                        },
                        {
                            "id": "book_beta",
                            "name": "範例作品乙",
                            "is_book": True,
                            "lang": "zh-TW",
                            "chapters_written": 3,
                            "chapters_planned": 10,
                            "pending_candidates": 0,
                            "chars": 9000,
                            "unit": "字",
                        },
                    ]
                }
            if url.endswith(":7866/api/settings"):
                return True, {"comfyui": {"base_url": "http://127.0.0.1:8188"}}
            if url.endswith(":7866/api/books"):
                return True, {
                    "books": [
                        {
                            "book_id": "alpha",
                            "display_name": "範例作品甲",
                            "lang": "zh-TW",
                            "source_kind": "library",
                            "source_dir": "book_alpha",
                            "chapters": 10,
                            "annotated": 8,
                            "reviewed": 5,
                        },
                        {
                            "book_id": "ext_only",
                            "display_name": "外部匯入作品",
                            "lang": "zh-TW",
                            "source_kind": "import",
                            "source_dir": "",
                            "chapters": 4,
                            "annotated": 2,
                            "reviewed": 1,
                        },
                    ],
                    "library": [
                        {"dir_name": "book_beta", "visual_cards": 6},
                    ],
                }
            if url.endswith(":8010/api/projects"):
                return True, {
                    "projects": [
                        # 從 NS 匯入：ns_dir 對 NS 的書（大小寫不拘）
                        {"id": "alpha-main", "title": "主線漫畫", "kind": "novel", "ns_dir": "Book_Alpha",
                         "source": {"kind": "novel_studio", "dir": "Book_Alpha"},
                         "stats": {"source_novels": 3, "create_storyboards": 2, "create_composed": 14}},
                        # 從 T2VN 搬來、沒有 ns_dir：用 source.book_id 對 T2VN 的書
                        {"id": "ext_only-ch001", "title": "外部漫畫", "kind": "novel", "ns_dir": "",
                         "source": {"kind": "t2vn", "book_id": "ext_only", "project_id": "ch001"},
                         "stats": {"create_storyboards": 1, "create_composed": 5}},
                        # 漫畫翻譯專案：對不上任何書
                        {"id": "jp-manga", "title": "日漫翻譯", "kind": "comic", "ns_dir": "", "source": {}, "stats": {}},
                    ]
                }
            if "/comic" in url:
                raise AssertionError("Portal 不該再讀 T2VN 的漫畫 API：" + url)
            return False, None

        with mock.patch.object(portal_server, "_http_get_json", side_effect=fake_get_json), mock.patch.object(
            portal_server, "_http_ping", return_value=True
        ):
            res = portal_server.build_overview("http://127.0.0.1:8765", "http://127.0.0.1:7866", "", "http://127.0.0.1:8010")

        self.assertTrue(res["services"]["novel_studio"]["online"])
        self.assertEqual(res["services"]["novel_studio"]["library"], "E:\\books")
        ms = res["services"]["manga_studio"]
        self.assertTrue(ms["online"])
        self.assertEqual((ms["projects"], ms["unlinked"]), (3, 1))
        self.assertEqual(res["services"]["novel_studio"]["version"], "3.2.0")
        self.assertTrue(res["services"]["t2vn"]["online"])
        self.assertTrue(res["services"]["comfyui"]["online"])

        by_key = {b["key"]: b for b in res["books"]}
        self.assertEqual(set(by_key.keys()), {"book_alpha", "book_beta", "ext_only"})

        alpha = by_key["book_alpha"]
        self.assertTrue(alpha["t2vn"]["imported"])
        self.assertEqual(alpha["t2vn"]["book_id"], "alpha")
        self.assertEqual(alpha["t2vn"]["reviewed"], 5)
        self.assertEqual(alpha["comic"]["count"], 1)
        self.assertEqual(alpha["comic"]["projects"][0]["id"], "alpha-main")
        self.assertEqual((alpha["comic"]["storyboards"], alpha["comic"]["composed"]), (2, 14))

        beta = by_key["book_beta"]
        self.assertFalse(beta["t2vn"]["imported"])
        self.assertEqual(beta["comic"]["count"], 0)
        self.assertEqual(beta["ns"]["visual_cards"], 6)

        ext = by_key["ext_only"]
        self.assertIsNone(ext["ns"])
        self.assertTrue(ext["t2vn"]["imported"])
        self.assertEqual([p["id"] for p in ext["comic"]["projects"]], ["ext_only-ch001"])

    def test_build_overview_offline_graceful(self):
        with mock.patch.object(portal_server, "_http_get_json", return_value=(False, None)), mock.patch.object(
            portal_server, "_http_ping", return_value=False
        ):
            res = portal_server.build_overview("http://127.0.0.1:1", "http://127.0.0.1:2", "", "http://127.0.0.1:3")
        self.assertFalse(res["services"]["novel_studio"]["online"])
        self.assertFalse(res["services"]["manga_studio"]["online"])
        self.assertFalse(res["services"]["t2vn"]["online"])
        self.assertEqual(res["books"], [])

    def test_suite_local_save_only_writes_differences(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "suite.json").write_text(json.dumps({
                "novel_studio": {"dir": "E:\\ns", "python": "E:\\ns\\py.exe", "url": "http://127.0.0.1:8765", "args": ["app.py"]},
                "t2vn": {"dir": "E:\\vn", "python": "", "url": "http://127.0.0.1:7866"},
                "manga_studio": {"dir": "E:\\ms", "python": "", "url": "http://127.0.0.1:8010"},
                "shared": {"library_dir": ""},
            }), encoding="utf-8")
            (root / "suite.local.json").write_text(json.dumps({"open_browser": False}), encoding="utf-8")
            ms_dir = root / "manga"
            (ms_dir / ".venv" / "Scripts").mkdir(parents=True)
            (ms_dir / ".venv" / "Scripts" / "python.exe").write_text("", encoding="utf-8")
            with mock.patch.object(portal_server, "SUITE_JSON", root / "suite.json"), mock.patch.object(
                portal_server, "SUITE_LOCAL_JSON", root / "suite.local.json"
            ):
                view = portal_server.save_suite_local({
                    "services": {
                        "novel_studio": {"dir": "E:\\ns", "python": "", "url": ""},   # 跟預設一樣／留空：不寫
                        "manga_studio": {"dir": str(ms_dir), "python": "", "url": "http://127.0.0.1:8011/"},
                    },
                    "shared": {"library_dir": "D:\\books"},
                })
                saved = json.loads((root / "suite.local.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["open_browser"], False)          # 手寫的其他鍵保留
        self.assertNotIn("novel_studio", saved)
        self.assertEqual(saved["manga_studio"]["dir"], str(ms_dir))
        self.assertTrue(saved["manga_studio"]["python"].endswith("python.exe"))   # 自動找 .venv
        self.assertEqual(saved["manga_studio"]["url"], "http://127.0.0.1:8011")
        self.assertEqual(saved["shared"], {"library_dir": "D:\\books"})
        self.assertEqual(view["effective"]["manga_studio"]["url"], "http://127.0.0.1:8011")
        self.assertEqual(view["checks"]["manga_studio"]["dir"]["status"], "ok")

    def test_themes_catalog_valid(self):
        import json
        import re

        themes_path = PORTAL_DIR / "themes.json"
        self.assertTrue(themes_path.is_file())
        themes = json.loads(themes_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(themes), 10)
        required_tokens = {
            "bg", "bg-elev", "bg-sunken", "fg", "fg-muted", "fg-faint",
            "line", "line-strong", "accent", "accent-hover", "accent-soft", "on-accent",
            "info", "info-soft", "ok", "ok-soft", "warn", "warn-soft", "err", "err-soft",
        }
        ids = set()
        for t in themes:
            self.assertNotIn(t["id"], ids)
            ids.add(t["id"])
            self.assertIn(t["scheme"], ("light", "dark"))
            self.assertEqual(len(t["swatches"]), 4)
            self.assertTrue(required_tokens.issubset(set(t["tokens"].keys())))
            for val in t["tokens"].values():
                self.assertRegex(val, r"^#[0-9a-fA-F]{6}$")

    def test_locales_parity_and_shared_lang_check(self):
        import json

        locales = PORTAL_DIR / "locales"
        en = json.loads((locales / "en.json").read_text(encoding="utf-8"))
        ja = json.loads((locales / "ja.json").read_text(encoding="utf-8"))
        en_keys = {k for k in en if not k.startswith("_")}
        ja_keys = {k for k in ja if not k.startswith("_")}
        self.assertEqual(en_keys, ja_keys)
        self.assertGreater(len(en_keys), 50)

        checks_ok = portal_server._check_suite({"shared": {"lang": "en"}})
        self.assertEqual(checks_ok["shared"]["lang"]["status"], "ok")
        checks_bad = portal_server._check_suite({"shared": {"lang": "fr"}})
        self.assertEqual(checks_bad["shared"]["lang"]["status"], "warn")


if __name__ == "__main__":
    unittest.main()
