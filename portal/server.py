#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""t2x-suite Portal: 唯讀跨管線總覽伺服器（NS / T2VN / Manga Studio；純 Python 標準函式庫，僅綁 127.0.0.1）。"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import wiki as wiki_builder  # noqa: E402
INDEX_HTML = HERE / "index.html"
THEMES_JSON = HERE / "themes.json"
LOCALES_DIR = HERE / "locales"
SUPPORTED_LANGS = ("zh-TW", "en", "ja")
DEFAULT_NS_URL = "http://127.0.0.1:8765"
DEFAULT_T2VN_URL = "http://127.0.0.1:7866"
DEFAULT_MS_URL = "http://127.0.0.1:8010"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SUITE_DIR = HERE.parent
SUITE_JSON = SUITE_DIR / "suite.json"
SUITE_LOCAL_JSON = SUITE_DIR / "suite.local.json"
WIKI_DIR = SUITE_DIR / "wiki"
# 路徑設定面板可以改的欄位（寫進 suite.local.json；args 與 portal 本身不開放改）
SERVICE_KEYS = ("novel_studio", "t2vn", "manga_studio")
SERVICE_FIELDS = ("dir", "python", "url")
SHARED_FIELDS = ("library_dir", "comic_library_dir", "comfyui_url", "tagcomplete_csv", "lang")


def _env_url(name: str, fallback: str) -> str:
    return (os.environ.get(name) or fallback).strip().rstrip("/")


def _http_get_json(url: str, timeout: float = 2.0) -> tuple[bool, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False, None
            raw = resp.read().decode("utf-8", errors="replace")
            return True, json.loads(raw)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return False, None


def _http_ping(url: str, timeout: float = 1.2) -> bool:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 500
    except (urllib.error.URLError, TimeoutError, OSError):
        return False


def _ms_project_brief(p: dict[str, Any]) -> dict[str, Any]:
    stats = p.get("stats") or {}
    return {
        "id": str(p.get("id") or ""),
        "title": str(p.get("title") or p.get("id") or ""),
        "kind": str(p.get("kind") or ""),
        "chapters": int(stats.get("source_novels") or 0),
        "storyboards": int(stats.get("create_storyboards") or 0),
        "composed": int(stats.get("create_composed") or 0),
        "pages": int(stats.get("source_pages") or 0),
        "rendered": int(stats.get("translate_rendered") or 0),
    }


def _comic_block(projects: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "count": len(projects),
        "projects": projects,
        "storyboards": sum(p["storyboards"] for p in projects),
        "composed": sum(p["composed"] for p in projects),
    }


def build_overview(ns_url: str, t2vn_url: str, comfy_hint: str = "", ms_url: str = "") -> dict[str, Any]:
    """唯讀聚合 Novel Studio、T2VN 與 Manga Studio 的書本與服務狀態。

    漫畫欄（2026-12-03 起）讀 Manga Studio 的 /api/projects：專案摘要的 ns_dir 對 NS 的書；
    從 T2VN 搬來、沒有 ns_dir 的專案用 source.book_id 對 T2VN 的書；都對不上的只計數。
    """
    ms_url = (ms_url or "").strip().rstrip("/")
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        f_ns_cfg = pool.submit(_http_get_json, f"{ns_url}/api/config")
        f_ns_books = pool.submit(_http_get_json, f"{ns_url}/api/books")
        f_t2_cfg = pool.submit(_http_get_json, f"{t2vn_url}/api/settings")
        f_t2_books = pool.submit(_http_get_json, f"{t2vn_url}/api/books")
        f_ms = pool.submit(_http_get_json, f"{ms_url}/api/projects") if ms_url else None

        ns_cfg_ok, ns_cfg = f_ns_cfg.result()
        ns_books_ok, ns_books_data = f_ns_books.result()
        t2_cfg_ok, t2_cfg = f_t2_cfg.result()
        t2_books_ok, t2_books_data = f_t2_books.result()
        ms_ok, ms_data = f_ms.result() if f_ms is not None else (False, None)

        comfy_url = (comfy_hint or "").strip().rstrip("/")
        if not comfy_url and t2_cfg_ok and isinstance(t2_cfg, dict):
            comfy_url = str(((t2_cfg.get("comfyui") or {}).get("base_url")) or "").strip().rstrip("/")
        comfy_online = _http_ping(f"{comfy_url}/system_stats") if comfy_url else False

    t2_books = list((t2_books_data or {}).get("books") or []) if t2_books_ok and isinstance(t2_books_data, dict) else []
    t2_library = list((t2_books_data or {}).get("library") or []) if t2_books_ok and isinstance(t2_books_data, dict) else []
    ns_books = list((ns_books_data or {}).get("books") or []) if ns_books_ok and isinstance(ns_books_data, dict) else []
    ms_projects = list((ms_data or {}).get("projects") or []) if ms_ok and isinstance(ms_data, dict) else []
    ns_library = ""
    if ns_cfg_ok and isinstance(ns_cfg, dict):
        ns_library = str(((ns_cfg.get("config") or {}).get("library")) or "").strip()

    lib_by_dir = {str(item.get("dir_name") or ""): item for item in t2_library if item.get("dir_name")}
    t2_by_source: dict[str, dict[str, Any]] = {}
    t2_unmatched: list[dict[str, Any]] = []
    for b in t2_books:
        src = str(b.get("source_dir") or "").strip()
        if src:
            t2_by_source[src] = b
        else:
            t2_unmatched.append(b)

    def t2_block(tb: dict[str, Any] | None, default_kind: str) -> dict[str, Any]:
        return {
            "imported": tb is not None,
            "book_id": str(tb.get("book_id") or "") if tb else "",
            "chapters": int(tb.get("chapters") or 0) if tb else 0,
            "annotated": int(tb.get("annotated") or 0) if tb else 0,
            "reviewed": int(tb.get("reviewed") or 0) if tb else 0,
            "source_kind": str(tb.get("source_kind") or default_kind) if tb else "",
        }

    merged: list[dict[str, Any]] = []
    seen_sources: set[str] = set()

    for nb in ns_books:
        if not nb.get("is_book"):
            continue
        ns_id = str(nb.get("id") or "")
        seen_sources.add(ns_id)
        tb = t2_by_source.get(ns_id)
        lib_info = lib_by_dir.get(ns_id) or {}
        merged.append({
            "key": ns_id,
            "title": str(nb.get("name") or ns_id),
            "lang": str(nb.get("lang") or (tb or {}).get("lang") or "zh-TW"),
            "needs_migration": bool(nb.get("needs_migration")),
            "ns": {
                "id": ns_id,
                "chapters_written": int(nb.get("chapters_written") or 0),
                "chapters_planned": int(nb.get("chapters_planned") or 0),
                "pending_candidates": int(nb.get("pending_candidates") or 0),
                "chars": int(nb.get("chars") or 0),
                "unit": str(nb.get("unit") or "字"),
                "visual_cards": int(lib_info.get("visual_cards") or 0),
            },
            "t2vn": t2_block(tb, ""),
        })

    # T2VN 裡有、但 NS 未啟動或非書庫來源的書
    for src, tb in t2_by_source.items():
        if src in seen_sources:
            continue
        bid = str(tb.get("book_id") or "")
        merged.append({
            "key": bid or src,
            "title": str(tb.get("display_name") or bid or src),
            "lang": str(tb.get("lang") or "zh-TW"),
            "needs_migration": False,
            "ns": None,
            "t2vn": t2_block(tb, "library"),
        })

    for tb in t2_unmatched:
        bid = str(tb.get("book_id") or "")
        merged.append({
            "key": bid,
            "title": str(tb.get("display_name") or bid),
            "lang": str(tb.get("lang") or "zh-TW"),
            "needs_migration": False,
            "ns": None,
            "t2vn": t2_block(tb, "import"),
        })

    # Manga Studio 專案掛到對應的書
    by_ns = {b["ns"]["id"].lower(): b for b in merged if b.get("ns")}
    by_t2 = {b["t2vn"]["book_id"]: b for b in merged if b["t2vn"].get("book_id")}
    comics: dict[int, list[dict[str, Any]]] = {}
    unlinked = 0
    for p in ms_projects:
        if not isinstance(p, dict):
            continue
        src = p.get("source") if isinstance(p.get("source"), dict) else {}
        ns_dir = str(p.get("ns_dir") or "").strip().lower()
        row = by_ns.get(ns_dir) if ns_dir else None
        if row is None and src.get("kind") == "t2vn":
            row = by_t2.get(str(src.get("book_id") or ""))
        if row is None:
            unlinked += 1
            continue
        comics.setdefault(id(row), []).append(_ms_project_brief(p))
    for row in merged:
        row["comic"] = _comic_block(comics.get(id(row), []))

    return {
        "services": {
            "novel_studio": {
                "url": ns_url,
                "online": ns_cfg_ok or ns_books_ok,
                "version": str((ns_cfg or {}).get("version") or "") if isinstance(ns_cfg, dict) else "",
                "library": ns_library,
            },
            "t2vn": {
                "url": t2vn_url,
                "online": t2_cfg_ok or t2_books_ok,
            },
            "manga_studio": {
                "url": ms_url,
                "online": ms_ok,
                "projects": len(ms_projects),
                "unlinked": unlinked,
            },
            "comfyui": {
                "url": comfy_url,
                "online": bool(comfy_online),
            },
        },
        "books": merged,
    }


# ---------------------------------------------------------------- 路徑設定（suite.local.json）

def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _merged_suite(base: dict[str, Any], local: dict[str, Any]) -> dict[str, Any]:
    """跟 start.ps1 一樣的合併規則：物件只合併一層，其他直接覆蓋。"""
    out = json.loads(json.dumps(base))
    for key, val in local.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key].update(val)
        else:
            out[key] = val
    return out


def _guess_python(folder: str) -> str:
    if not folder:
        return ""
    for venv in (".venv", "venv"):
        cand = Path(folder) / venv / "Scripts" / "python.exe"
        if cand.is_file():
            return str(cand)
    return ""


def _check_suite(cfg: dict[str, Any]) -> dict[str, Any]:
    """每個欄位的檢查結果：ok／warn＋訊息（只檢查存在與格式，不啟動任何東西）。"""
    checks: dict[str, Any] = {}
    for key in SERVICE_KEYS:
        svc = cfg.get(key) or {}
        row: dict[str, Any] = {}
        d = str(svc.get("dir") or "").strip()
        py = str(svc.get("python") or "").strip()
        url = str(svc.get("url") or "").strip()
        row["dir"] = ("ok", "") if d and Path(d).is_dir() else ("warn", "資料夾不存在" if d else "未填")
        row["python"] = ("ok", "") if py and Path(py).is_file() else ("warn", "找不到 python.exe" if py else "未填")
        row["url"] = ("ok", "") if url.startswith(("http://127.0.0.1:", "http://localhost:")) else ("warn", "要是 http://127.0.0.1:<埠>")
        checks[key] = {k: {"status": v[0], "message": v[1]} for k, v in row.items()}
    shared = cfg.get("shared") or {}
    srow = {}
    for f in ("library_dir", "comic_library_dir"):
        v = str(shared.get(f) or "").strip()
        srow[f] = ("ok", "") if not v or Path(v).is_dir() else ("warn", "資料夾不存在")
    v = str(shared.get("tagcomplete_csv") or "").strip()
    srow["tagcomplete_csv"] = ("ok", "") if not v or Path(v).is_file() else ("warn", "檔案不存在")
    v = str(shared.get("comfyui_url") or "").strip()
    srow["comfyui_url"] = ("ok", "") if not v or v.startswith(("http://", "https://")) else ("warn", "要是 http(s):// 網址")
    v = str(shared.get("lang") or "").strip()
    srow["lang"] = ("ok", "") if not v or v in SUPPORTED_LANGS else ("warn", "支援 zh-TW / en / ja")
    checks["shared"] = {k: {"status": s, "message": m} for k, (s, m) in srow.items()}
    return checks


def default_ui_lang() -> str:
    env_lang = (os.environ.get("T2X_LANG") or "").strip()
    if env_lang in SUPPORTED_LANGS:
        return env_lang
    eff = _merged_suite(_read_json(SUITE_JSON), _read_json(SUITE_LOCAL_JSON))
    cfg_lang = str(((eff.get("shared") or {}).get("lang")) or "").strip()
    if cfg_lang in SUPPORTED_LANGS:
        return cfg_lang
    return "zh-TW"


def suite_config_view() -> dict[str, Any]:
    base = _read_json(SUITE_JSON)
    local = _read_json(SUITE_LOCAL_JSON)
    eff = _merged_suite(base, local)
    return {
        "base": {k: base.get(k) for k in (*SERVICE_KEYS, "shared")},
        "local": {k: local.get(k) for k in (*SERVICE_KEYS, "shared") if k in local},
        "effective": {k: eff.get(k) for k in (*SERVICE_KEYS, "shared")},
        "checks": _check_suite(eff),
        "local_path": str(SUITE_LOCAL_JSON),
    }


def save_suite_local(payload: dict[str, Any]) -> dict[str, Any]:
    """把面板送來的值寫進 suite.local.json：跟 suite.json 一樣的值不寫（留空＝用預設）。

    只動 SERVICE_KEYS 與 shared 這幾個欄位；suite.local.json 裡其他手寫的鍵原樣保留。
    """
    base = _read_json(SUITE_JSON)
    local = _read_json(SUITE_LOCAL_JSON)
    services = payload.get("services") if isinstance(payload.get("services"), dict) else {}
    for key in SERVICE_KEYS:
        given = services.get(key) if isinstance(services.get(key), dict) else {}
        base_svc = base.get(key) or {}
        over = {k: v for k, v in (local.get(key) or {}).items() if k not in SERVICE_FIELDS}
        for f in SERVICE_FIELDS:
            val = str(given.get(f) or "").strip()
            if f == "python" and not val:
                d = str(given.get("dir") or "").strip()
                if d and d != str(base_svc.get("dir") or ""):
                    val = _guess_python(d)
            if f == "url":
                val = val.rstrip("/")
            if val and val != str(base_svc.get(f) or ""):
                over[f] = val
        if over:
            local[key] = over
        else:
            local.pop(key, None)
    shared_in = payload.get("shared") if isinstance(payload.get("shared"), dict) else {}
    base_shared = base.get("shared") or {}
    shared_over = {k: v for k, v in (local.get("shared") or {}).items() if k not in SHARED_FIELDS}
    for f in SHARED_FIELDS:
        val = str(shared_in.get(f) or "").strip()
        if val and val != str(base_shared.get(f) or ""):
            shared_over[f] = val
    if shared_over:
        local["shared"] = shared_over
    else:
        local.pop("shared", None)
    if SUITE_LOCAL_JSON.is_file():
        SUITE_LOCAL_JSON.with_name("suite.local.json.bak").write_bytes(SUITE_LOCAL_JSON.read_bytes())
    tmp = SUITE_LOCAL_JSON.with_name("suite.local.json.tmp")
    tmp.write_text(json.dumps(local, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(SUITE_LOCAL_JSON)
    return suite_config_view()


def _is_safe_segment(seg: str) -> bool:
    s = str(seg or "").strip()
    return bool(s) and "/" not in s and "\\" not in s and ".." not in s and s not in (".", "..")


def _resolve_work_dirs(payload: dict[str, Any]) -> tuple[Path | None, list[Path], Path | None]:
    """依 suite.json / suite.local.json 與各套件 config.json 唯讀解析作品的實際磁碟資料夾。"""
    eff = _merged_suite(_read_json(SUITE_JSON), _read_json(SUITE_LOCAL_JSON))
    shared = eff.get("shared") or {}

    ns_id = str(payload.get("ns_id") or "").strip()
    ns_dir: Path | None = None
    if _is_safe_segment(ns_id):
        ns_svc_dir = str(((eff.get("novel_studio") or {}).get("dir")) or "").strip()
        ns_cfg_lib = ""
        if ns_svc_dir:
            ns_cfg_lib = str(_read_json(Path(ns_svc_dir) / "config.json").get("library") or "").strip()
        candidates = [
            str(payload.get("ns_library") or "").strip(),
            str(shared.get("library_dir") or "").strip(),
            ns_cfg_lib,
            str(Path(ns_svc_dir) / "books") if ns_svc_dir else "",
        ]
        for root_str in candidates:
            if not root_str:
                continue
            cand = Path(root_str) / ns_id
            if cand.is_dir():
                ns_dir = cand
                break

    raw_ms_ids = payload.get("ms_ids")
    ms_ids = [str(x).strip() for x in raw_ms_ids if _is_safe_segment(str(x))] if isinstance(raw_ms_ids, list) else []
    ms_dirs: list[Path] = []
    if ms_ids:
        ms_svc_dir = str(((eff.get("manga_studio") or {}).get("dir")) or "").strip()
        ms_cfg_lib = ""
        if ms_svc_dir:
            ms_cfg_lib = str(_read_json(Path(ms_svc_dir) / "config.json").get("library") or "").strip()
        ms_roots = [
            str(shared.get("comic_library_dir") or "").strip(),
            ms_cfg_lib,
            str(Path(ms_svc_dir) / "projects") if ms_svc_dir else "",
        ]
        for mid in ms_ids:
            for root_str in ms_roots:
                if not root_str:
                    continue
                cand = Path(root_str) / mid
                if cand.is_dir():
                    ms_dirs.append(cand)
                    break

    t2vn_id = str(payload.get("t2vn_id") or "").strip()
    t2vn_dir: Path | None = None
    if _is_safe_segment(t2vn_id):
        t2_svc_dir = str(((eff.get("t2vn") or {}).get("dir")) or "").strip()
        if t2_svc_dir:
            for sub in ("projects", "books", "data"):
                cand = Path(t2_svc_dir) / sub / t2vn_id
                if cand.is_dir():
                    t2vn_dir = cand
                    break

    return ns_dir, ms_dirs, t2vn_dir


def build_work_wiki(payload: dict[str, Any]) -> dict[str, Any]:
    """建置指定作品的離線靜態 HTML Wiki 到 WIKI_DIR/<slug>/。"""
    key = str(payload.get("key") or payload.get("ns_id") or payload.get("title") or "").strip()
    title = str(payload.get("title") or key).strip()
    lang = str(payload.get("lang") or default_ui_lang()).strip()
    if lang not in SUPPORTED_LANGS:
        lang = "zh-TW"

    ns_dir, ms_dirs, t2vn_dir = _resolve_work_dirs(payload)
    if ns_dir is None and not ms_dirs and t2vn_dir is None:
        raise ValueError("找不到此作品的本機設定資料夾（請確認 NS 書庫或 MS 作品櫃路徑）")

    slug = wiki_builder.safe_slug(key or title or "work")
    wiki_root = WIKI_DIR.resolve()
    out_dir = (wiki_root / slug).resolve()
    if out_dir.parent != wiki_root:
        raise ValueError("invalid wiki slug")

    stats = wiki_builder.build_wiki(
        out_dir=out_dir,
        ns_dir=ns_dir,
        ms_dirs=ms_dirs,
        t2vn_dir=t2vn_dir,
        title=title,
        lang=lang,
    )
    return {
        "ok": True,
        "slug": slug,
        "url": f"/wiki/{slug}/",
        "path": stats["index_path"],
        "stats": stats,
    }


def make_handler(ns_url: str, t2vn_url: str, comfy_hint: str, ms_url: str = "") -> type[BaseHTTPRequestHandler]:
    class PortalHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _is_local_host(self) -> bool:
            host = (self.headers.get("Host") or "").split(":")[0].strip("[]").lower()
            return not host or host in LOCAL_HOSTS

        def _send_bytes(self, code: int, content_type: str, data: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _same_origin_write(self) -> bool:
            """寫入要求：自訂標頭（跨站表單送不出來）＋ Origin（有的話）必須是 Portal 自己。"""
            if self.headers.get("X-Portal") != "1":
                return False
            site = (self.headers.get("Sec-Fetch-Site") or "").lower()
            if site and site not in ("same-origin", "none"):
                return False
            origin = self.headers.get("Origin")
            if origin:
                netloc = urllib.parse.urlsplit(origin).netloc.lower()
                if netloc != (self.headers.get("Host") or "").lower():
                    return False
            return True

        def do_POST(self) -> None:  # noqa: N802
            if not self._is_local_host() or not self._same_origin_write():
                self._send_bytes(403, "application/json; charset=utf-8", b'{"error":"forbidden"}')
                return
            path = urllib.parse.urlsplit(self.path).path
            if path not in ("/api/suite-config", "/api/wiki/build"):
                self._send_bytes(404, "application/json; charset=utf-8", b'{"error":"not_found"}')
                return
            try:
                length = min(int(self.headers.get("Content-Length") or 0), 65536)
                payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    raise ValueError("payload must be an object")
                result = save_suite_local(payload) if path == "/api/suite-config" else build_work_wiki(payload)
            except (ValueError, OSError) as exc:
                body = json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8")
                self._send_bytes(400, "application/json; charset=utf-8", body)
                return
            self._send_bytes(200, "application/json; charset=utf-8", json.dumps(result, ensure_ascii=False).encode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802
            if not self._is_local_host():
                self._send_bytes(403, "text/plain; charset=utf-8", b"Forbidden: localhost only")
                return
            path = urllib.parse.urlsplit(self.path).path
            if path in ("/", "/index.html"):
                if not INDEX_HTML.is_file():
                    self._send_bytes(404, "text/plain; charset=utf-8", b"index.html not found")
                    return
                html_text = INDEX_HTML.read_text(encoding="utf-8")
                meta = f'<meta name="t2x-default-lang" content="{default_ui_lang()}" />'
                html_text = html_text.replace("<head>", "<head>\n  " + meta, 1)
                self._send_bytes(200, "text/html; charset=utf-8", html_text.encode("utf-8"))
                return
            if path.startswith("/locales/") and path.endswith(".json"):
                code = path[len("/locales/"):-len(".json")]
                if code in SUPPORTED_LANGS and code != "zh-TW":
                    loc_path = LOCALES_DIR / f"{code}.json"
                    if loc_path.is_file():
                        self._send_bytes(200, "application/json; charset=utf-8", loc_path.read_bytes())
                        return
                self._send_bytes(404, "application/json; charset=utf-8", b'{"error":"not_found"}')
                return
            if path == "/api/overview":
                payload = build_overview(ns_url, t2vn_url, comfy_hint, ms_url)
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self._send_bytes(200, "application/json; charset=utf-8", body)
                return
            if path == "/api/suite-config":
                body = json.dumps(suite_config_view(), ensure_ascii=False).encode("utf-8")
                self._send_bytes(200, "application/json; charset=utf-8", body)
                return
            if path == "/api/themes":
                if not THEMES_JSON.is_file():
                    self._send_bytes(200, "application/json; charset=utf-8", b"[]")
                    return
                self._send_bytes(200, "application/json; charset=utf-8", THEMES_JSON.read_bytes())
                return
            if path.startswith("/wiki/"):
                rel = urllib.parse.unquote(path[len("/wiki/"):])
                parts = [p for p in rel.split("/") if p]
                if len(parts) == 1 and not path.endswith("/"):
                    self.send_response(302)
                    self.send_header("Location", path + "/")
                    self.end_headers()
                    return
                if not parts:
                    self._send_bytes(404, "text/plain; charset=utf-8", b"Wiki not found")
                    return
                wiki_root = WIKI_DIR.resolve()
                target = (wiki_root / Path(*parts)).resolve()
                if target.is_dir():
                    target = (target / "index.html").resolve()
                try:
                    target.relative_to(wiki_root)
                except ValueError:
                    self._send_bytes(403, "text/plain; charset=utf-8", b"Forbidden")
                    return
                if not target.is_file():
                    self._send_bytes(404, "text/plain; charset=utf-8", b"Wiki file not found")
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                if not ctype:
                    ctype = "application/octet-stream"
                if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                    ctype += "; charset=utf-8"
                self._send_bytes(200, ctype, target.read_bytes())
                return
            self._send_bytes(404, "application/json; charset=utf-8", b'{"error":"not_found"}')

    return PortalHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="t2x-suite read-only Portal")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8700)
    args = parser.parse_args()

    if args.host not in LOCAL_HOSTS:
        raise SystemExit(f"Portal only binds to localhost ({', '.join(sorted(LOCAL_HOSTS))})")

    ns_url = _env_url("NS_URL", DEFAULT_NS_URL)
    t2vn_url = _env_url("T2VN_URL", DEFAULT_T2VN_URL)
    ms_url = _env_url("MS_URL", DEFAULT_MS_URL)
    comfy_hint = (os.environ.get("T2X_COMFYUI_URL") or "").strip().rstrip("/")

    server = ThreadingHTTPServer((args.host, args.port), make_handler(ns_url, t2vn_url, comfy_hint, ms_url))
    print(f"[portal] listening on http://{args.host}:{args.port} (NS={ns_url}, T2VN={t2vn_url}, MS={ms_url})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
