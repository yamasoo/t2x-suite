# -*- coding: utf-8 -*-
"""t2x-suite 離線靜態 HTML Wiki 產生器單元測試（純標準函式庫）。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PORTAL_DIR = Path(__file__).resolve().parents[1] / "portal"
if str(PORTAL_DIR) not in sys.path:
    sys.path.insert(0, str(PORTAL_DIR))

import server as portal_server  # noqa: E402
import wiki as wiki_builder  # noqa: E402

# 最小合法 1x1 PNG 位元組（供參考圖複製測試）
TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


class TestStaticWiki(unittest.TestCase):
    def _make_sample_work(self, root: Path) -> tuple[Path, Path]:
        ns_dir = root / "ns_lib" / "book_star"
        (ns_dir / "bible" / "characters").mkdir(parents=True)
        (ns_dir / "bible" / "world").mkdir(parents=True)
        (ns_dir / "bible" / "factions").mkdir(parents=True)
        (ns_dir / "tracking").mkdir(parents=True)
        (ns_dir / "illust" / "cover").mkdir(parents=True)

        (ns_dir / "book.json").write_text(
            json.dumps({"title": "星塵學院錄", "lang": "zh-TW", "schema_version": 3}, ensure_ascii=False),
            encoding="utf-8",
        )
        (ns_dir / "illust" / "cover" / "cover.png").write_bytes(TINY_PNG)
        (ns_dir / "bible" / "story-core.md").write_text(
            "# 故事核心\n\n主角林晚在星塵學院遇見銀羽商會的陰謀。\n",
            encoding="utf-8",
        )
        (ns_dir / "bible" / "characters" / "lin.md").write_text(
            "---\nname: 林晚\naliases: [阿晚]\nrole: 主角\n---\n\n# 林晚\n\n就讀於星塵學院，曾與銀羽商會交手。<script>alert(1)</script>\n",
            encoding="utf-8",
        )
        (ns_dir / "bible" / "world" / "academy.md").write_text(
            "# 星塵學院\n\n位於浮空島上的魔法學府。\n",
            encoding="utf-8",
        )
        (ns_dir / "bible" / "factions" / "guild.md").write_text(
            "# 銀羽商會\n\n掌控航路的地下商團。\n",
            encoding="utf-8",
        )
        (ns_dir / "bible" / "glossary.md").write_text(
            "# 名詞表\n\n- **星晶**：魔力結晶。\n",
            encoding="utf-8",
        )
        (ns_dir / "tracking" / "timeline.md").write_text(
            "# 時間線\n\n| 年份 | 事件 |\n|---|---|\n| 301 | 林晚入學星塵學院 |\n",
            encoding="utf-8",
        )

        ms_dir = root / "ms_lib" / "star_manga"
        (ms_dir / "create" / "bible" / "characters").mkdir(parents=True)
        (ms_dir / "create" / "bible" / "locations").mkdir(parents=True)
        (ms_dir / "create" / "renders" / "bible").mkdir(parents=True)

        (ms_dir / "comic.json").write_text(
            json.dumps({"id": "star_manga", "title": "星塵學院錄 漫畫版"}, ensure_ascii=False),
            encoding="utf-8",
        )
        (ms_dir / "create" / "bible" / "characters" / "lin.md").write_text(
            "---\nname: 林晚\noutfits:\n  default: 深藍學院制服\n  casual: 米色針織外套\n---\n\n黑長直髮，琥珀色瞳孔。\n",
            encoding="utf-8",
        )
        (ms_dir / "create" / "bible" / "locations" / "academy.md").write_text(
            "---\nname: 星塵學院\n---\n\n哥德式白石尖塔與空中廊橋。\n",
            encoding="utf-8",
        )
        (ms_dir / "create" / "renders" / "bible" / "lin_sheet.png").write_bytes(TINY_PNG)
        (ms_dir / "create" / "bible" / "picks.json").write_text(
            json.dumps({"characters": {"lin": "lin_sheet.png"}, "locations": {}}, ensure_ascii=False),
            encoding="utf-8",
        )
        return ns_dir, ms_dir

    def test_build_wiki_merges_ns_ms_images_and_cross_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ns_dir, ms_dir = self._make_sample_work(root)
            out_dir = root / "wiki_out"

            stats = wiki_builder.build_wiki(out_dir=out_dir, ns_dir=ns_dir, ms_dirs=[ms_dir], lang="zh-TW")

            self.assertEqual(stats["title"], "星塵學院錄")
            self.assertEqual(set(stats["sources"]), {"NS", "MS"})
            self.assertGreaterEqual(stats["entries"], 5)
            self.assertEqual(stats["images"], 2)  # 封面 + MS 角色設定圖

            html_text = (out_dir / "index.html").read_text(encoding="utf-8")
            # NS 與 MS 同名角色已合併，含服裝設定與兩邊來源標籤
            self.assertIn("深藍學院制服", html_text)
            self.assertIn("黑長直髮", html_text)
            self.assertIn("就讀於", html_text)
            # 自動交叉連結生效
            self.assertIn('class="wiki-link"', html_text)
            self.assertIn(">星塵學院</a>", html_text)
            self.assertIn(">銀羽商會</a>", html_text)
            # XSS 已被轉義
            self.assertNotIn("<script>alert(1)</script>", html_text)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_text)
            # 圖片已複製至相對路徑 assets/
            copied = list((out_dir / "assets").glob("*.png"))
            self.assertEqual(len(copied), 2)

    def test_portal_build_work_wiki_and_traversal_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_sample_work(root)
            (root / "suite.json").write_text(
                json.dumps({
                    "novel_studio": {"dir": str(root / "ns_app")},
                    "manga_studio": {"dir": str(root / "ms_app")},
                    "t2vn": {"dir": str(root / "t2vn_app")},
                    "shared": {
                        "library_dir": str(root / "ns_lib"),
                        "comic_library_dir": str(root / "ms_lib"),
                    },
                }),
                encoding="utf-8",
            )
            (root / "suite.local.json").write_text("{}", encoding="utf-8")

            with mock.patch.object(portal_server, "SUITE_JSON", root / "suite.json"), mock.patch.object(
                portal_server, "SUITE_LOCAL_JSON", root / "suite.local.json"
            ), mock.patch.object(portal_server, "WIKI_DIR", root / "wiki"):
                res = portal_server.build_work_wiki({
                    "key": "book_star",
                    "title": "星塵學院錄",
                    "ns_id": "book_star",
                    "ms_ids": ["star_manga"],
                    "lang": "en",
                })
                self.assertTrue(res["ok"])
                self.assertEqual(res["url"], "/wiki/book_star/")
                self.assertTrue((root / "wiki" / "book_star" / "index.html").is_file())
                self.assertIn("Story &amp; Visual Wiki", (root / "wiki" / "book_star" / "index.html").read_text(encoding="utf-8"))

                # 路徑穿越應被拒絕（找不到任何合法來源）
                with self.assertRaises(ValueError):
                    portal_server.build_work_wiki({
                        "key": "evil",
                        "ns_id": "../ns_lib",
                        "ms_ids": ["..\\ms_lib"],
                    })


if __name__ == "__main__":
    unittest.main()
