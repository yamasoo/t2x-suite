#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""t2x-suite 離線靜態 HTML Wiki 產生器（純 Python 標準函式庫、唯讀來源）。

將同一部作品分散在 Novel Studio（NS 設定集／視覺卡／追蹤表）、Manga Studio（MS 視覺聖經／角色與場景參考圖）
與 T2VN（選填）的設定資料彙整成單一離線資料夾（index.html + assets/），雙擊或透過 Portal 皆可瀏覽。
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}

CATEGORY_ORDER = ("overview", "characters", "world", "factions", "glossary", "tracking")

UI_STRINGS: dict[str, dict[str, str]] = {
    "zh-TW": {
        "wiki_suffix": "設定集 Wiki",
        "search_placeholder": "搜尋條目、別名或內文…",
        "all": "全部",
        "overview": "作品總覽",
        "characters": "角色",
        "world": "世界觀與場景",
        "factions": "勢力與組織",
        "glossary": "名詞表",
        "tracking": "時間線與追蹤",
        "theme_toggle": "切換深淺色",
        "entries_count": "共 {n} 筆條目",
        "images_count": "{n} 張參考圖",
        "generated_at": "產生時間",
        "sources": "資料來源",
        "aliases": "別名",
        "outfits": "服裝設定",
        "gallery": "參考圖集",
        "ns_section": "Novel Studio 設定",
        "ns_visual_card": "NS 視覺卡",
        "ns_state": "最新狀態追蹤",
        "ms_section": "Manga Studio 視覺聖經",
        "no_results": "沒有符合搜尋條件的條目。",
        "back_to_top": "回到頂端",
        "empty_wiki": "此作品目前尚無可彙整的設定集或視覺聖經檔案。",
        "metadata": "基本資訊",
    },
    "en": {
        "wiki_suffix": "Story & Visual Wiki",
        "search_placeholder": "Search entries, aliases, or content…",
        "all": "All",
        "overview": "Overview",
        "characters": "Characters",
        "world": "World & Locations",
        "factions": "Factions",
        "glossary": "Glossary",
        "tracking": "Timeline & Tracking",
        "theme_toggle": "Toggle Theme",
        "entries_count": "{n} entries",
        "images_count": "{n} images",
        "generated_at": "Generated",
        "sources": "Sources",
        "aliases": "Aliases",
        "outfits": "Outfits",
        "gallery": "Reference Gallery",
        "ns_section": "Novel Studio Bible",
        "ns_visual_card": "NS Visual Card",
        "ns_state": "Current State Tracking",
        "ms_section": "Manga Studio Visual Bible",
        "no_results": "No entries match your search.",
        "back_to_top": "Back to Top",
        "empty_wiki": "No story bible or visual bible files were found for this work.",
        "metadata": "Details",
    },
    "ja": {
        "wiki_suffix": "設定資料 Wiki",
        "search_placeholder": "項目・別名・本文を検索…",
        "all": "すべて",
        "overview": "作品概要",
        "characters": "キャラクター",
        "world": "世界観・背景",
        "factions": "勢力・組織",
        "glossary": "用語集",
        "tracking": "年表・トラッキング",
        "theme_toggle": "テーマ切替",
        "entries_count": "全 {n} 項目",
        "images_count": "参考画像 {n} 枚",
        "generated_at": "生成日時",
        "sources": "参照元",
        "aliases": "別名",
        "outfits": "衣装設定",
        "gallery": "参考ギャラリー",
        "ns_section": "Novel Studio 設定",
        "ns_visual_card": "NS ビジュアルカード",
        "ns_state": "最新状態トラッキング",
        "ms_section": "Manga Studio ビジュアルバイブル",
        "no_results": "検索条件に一致する項目がありません。",
        "back_to_top": "先頭へ戻る",
        "empty_wiki": "この作品には集約できる設定資料やビジュアルバイブルが見つかりませんでした。",
        "metadata": "基本情報",
    },
}


def safe_slug(raw: str) -> str:
    """把作品 ID 或標題轉成安全的資料夾名稱（保留英文數字與底線連字號，中文則附加短雜湊避免碰撞）。"""
    text = str(raw or "").strip()
    ascii_part = re.sub(r"[^a-zA-Z0-9_-]+", "-", text).strip("-_").lower()
    if ascii_part and ascii_part == re.sub(r"[^a-zA-Z0-9_-]+", "-", text).strip("-_").lower() and len(ascii_part) >= 2:
        # 若原字串含非 ASCII（如中文），附加短 hash 防止兩部中文書撞名
        if any(ord(ch) > 127 for ch in text):
            h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]
            return f"{ascii_part[:40]}-{h}"
        return ascii_part[:64]
    h = hashlib.sha1((text or "work").encode("utf-8")).hexdigest()[:10]
    return f"work-{h}"


def _norm_key(name: str) -> str:
    s = re.sub(r"[\s_\-·・/\\()（）【】\[\]]+", "", str(name or "").strip()).lower()
    return s


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------
# 輕量 YAML Frontmatter 解析器（純標準函式庫，支援 scalar / list / 1-level map）
# ---------------------------------------------------------------------------

def _unquote(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """解析 Markdown 頂部 YAML frontmatter，回傳 (meta_dict, body_markdown)。"""
    raw = text.lstrip("\ufeff")
    if not raw.startswith("---"):
        return {}, raw
    lines = raw.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, raw
    end_idx = -1
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            end_idx = i
            break
    if end_idx < 0:
        return {}, raw

    meta: dict[str, Any] = {}
    fm_lines = lines[1:end_idx]
    cur_key: str | None = None
    cur_subkey: str | None = None

    for line in fm_lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0:
            cur_subkey = None
            if ":" not in stripped:
                continue
            k, _, v = stripped.partition(":")
            k = k.strip()
            v = v.strip()
            cur_key = k
            if not v:
                meta[k] = []
            elif v.startswith("[") and v.endswith("]"):
                inner = v[1:-1].strip()
                meta[k] = [_unquote(x) for x in inner.split(",") if x.strip()] if inner else []
            elif v.startswith("{") and v.endswith("}"):
                meta[k] = {}
            else:
                meta[k] = _unquote(v)
        elif cur_key is not None:
            if stripped.startswith("- "):
                item = _unquote(stripped[2:].strip())
                if cur_subkey and isinstance(meta.get(cur_key), dict):
                    sub = meta[cur_key]
                    if not isinstance(sub.get(cur_subkey), list):
                        sub[cur_subkey] = []
                    sub[cur_subkey].append(item)
                else:
                    if not isinstance(meta.get(cur_key), list):
                        meta[cur_key] = []
                    meta[cur_key].append(item)
            elif ":" in stripped:
                sk, _, sv = stripped.partition(":")
                sk = sk.strip()
                sv = sv.strip()
                if not isinstance(meta.get(cur_key), dict):
                    meta[cur_key] = {}
                if not sv:
                    meta[cur_key][sk] = {}
                    cur_subkey = sk
                elif sv.startswith("[") and sv.endswith("]"):
                    inner = sv[1:-1].strip()
                    meta[cur_key][sk] = [_unquote(x) for x in inner.split(",") if x.strip()] if inner else []
                    cur_subkey = None
                else:
                    meta[cur_key][sk] = _unquote(sv)
                    cur_subkey = None

    body = "\n".join(lines[end_idx + 1:]).lstrip("\r\n")
    return meta, body


def _extract_heading_title(body: str, fallback: str) -> str:
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return fallback


# ---------------------------------------------------------------------------
# 輕量 Markdown → HTML 轉換器（純標準函式庫，XSS 安全）
# ---------------------------------------------------------------------------

def _inline_md(text: str) -> str:
    """把行內 Markdown 轉成安全 HTML（先 escape 再替換）。"""
    # 先保護 inline code
    code_slots: list[str] = []

    def _hold_code(m: re.Match[str]) -> str:
        code_slots.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00CODE{len(code_slots) - 1}\x00"

    s = re.sub(r"`([^`\n]+)`", _hold_code, text)
    s = html.escape(s)

    # 圖片 ![alt](src)（只允許相對路徑或 http(s)）
    def _rep_img(m: re.Match[str]) -> str:
        alt = m.group(1)
        url = m.group(2).strip()
        if url.startswith(("http://", "https://", "assets/", "./", "../")):
            return f'<img src="{url}" alt="{alt}" loading="lazy" />'
        return alt

    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", _rep_img, s)

    # 連結 [text](url)
    def _rep_link(m: re.Match[str]) -> str:
        label = m.group(1)
        url = m.group(2).strip()
        if url.startswith(("http://", "https://", "#")):
            ext = ' target="_blank" rel="noopener"' if url.startswith(("http://", "https://")) else ""
            return f'<a href="{url}"{ext}>{label}</a>'
        return label

    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _rep_link, s)

    # 粗體 / 斜體 / 刪除線
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"__(.+?)__", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"~~(.+?)~~", r"<del>\1</del>", s)

    for idx, slot in enumerate(code_slots):
        s = s.replace(f"\x00CODE{idx}\x00", slot)
    return s


def _is_table_sep(line: str) -> bool:
    s = line.strip().strip("|")
    if not s or "-" not in s:
        return False
    parts = [p.strip() for p in s.split("|")]
    return all(re.match(r"^:?-{2,}:?$", p) for p in parts if p)


def markdown_to_html(md: str) -> str:
    """純標準函式庫 Markdown 轉 HTML（標題、段落、清單、表格、引用、程式碼區塊、分隔線）。"""
    lines = md.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Fenced code block
        if stripped.startswith("```"):
            lang = html.escape(stripped[3:].strip())
            code_lines: list[str] = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            cls = f' class="lang-{lang}"' if lang else ""
            out.append(f"<pre><code{cls}>{html.escape(chr(10).join(code_lines))}</code></pre>")
            continue

        # Horizontal rule
        if re.match(r"^(?:-{3,}|\*{3,}|_{3,})$", stripped):
            out.append("<hr />")
            i += 1
            continue

        # Heading
        hm = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if hm:
            lvl = min(len(hm.group(1)) + 1, 6)  # 條目內部從 h2 開始
            out.append(f"<h{lvl}>{_inline_md(hm.group(2).strip())}</h{lvl}>")
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            bq: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                bq.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(f"<blockquote><p>{'<br />'.join(_inline_md(x) for x in bq)}</p></blockquote>")
            continue

        # Table
        if "|" in stripped and i + 1 < n and _is_table_sep(lines[i + 1]):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows: list[list[str]] = []
            while i < n and "|" in lines[i].strip() and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th_html = "".join(f"<th>{_inline_md(h)}</th>" for h in headers)
            body_html = "".join(
                "<tr>" + "".join(f"<td>{_inline_md(c)}</td>" for c in r) + "</tr>"
                for r in rows
            )
            out.append(f'<div class="table-wrap"><table><thead><tr>{th_html}</tr></thead><tbody>{body_html}</tbody></table></div>')
            continue

        # Unordered list
        if re.match(r"^[-*+]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^\s*[-*+]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*+]\s+", "", lines[i]))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline_md(it)}</li>" for it in items) + "</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\s*\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]))
                i += 1
            out.append("<ol>" + "".join(f"<li>{_inline_md(it)}</li>" for it in items) + "</ol>")
            continue

        # Paragraph
        para: list[str] = [stripped]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith(("```", "#", ">"))
                or re.match(r"^(?:-{3,}|\*{3,}|_{3,})$", nxt)
                or re.match(r"^[-*+]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
                or ("|" in nxt and i + 1 < n and _is_table_sep(lines[i + 1]))
            ):
                break
            para.append(nxt)
            i += 1
        out.append(f"<p>{'<br />'.join(_inline_md(x) for x in para)}</p>")

    return "\n".join(out)


# ---------------------------------------------------------------------------
# 自動交叉連結（在已轉出的 HTML 純文字節點中替換條目名稱／別名）
# ---------------------------------------------------------------------------

def apply_cross_links(html_str: str, link_map: dict[str, str], self_id: str) -> str:
    """替換 HTML 中不在標籤/<a>/<code>/<pre>/<h*> 內的詞彙為內部錨點連結。"""
    if not link_map or not html_str:
        return html_str
    # 過濾掉指向自己的與過短詞
    terms = sorted(
        (term for term, tid in link_map.items() if tid != self_id and len(term) >= 2),
        key=len,
        reverse=True,
    )
    if not terms:
        return html_str
    pattern = re.compile("|".join(re.escape(t) for t in terms))

    # 以 HTML tag 切分，只處理純文字片段，並追蹤是否位於禁止嵌套的標籤內
    tokens = re.split(r"(<[^>]+>)", html_str)
    skip_tags = {"a", "code", "pre", "h1", "h2", "h3", "h4", "h5", "h6"}
    depth = 0
    out: list[str] = []

    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("<") and tok.endswith(">"):
            tm = re.match(r"^</?\s*([a-zA-Z0-9]+)", tok)
            if tm:
                tag = tm.group(1).lower()
                if tag in skip_tags:
                    if tok.startswith("</"):
                        depth = max(0, depth - 1)
                    elif not tok.endswith("/>"):
                        depth += 1
            out.append(tok)
        elif depth > 0:
            out.append(tok)
        else:
            def _sub(m: re.Match[str]) -> str:
                word = m.group(0)
                tid = link_map.get(word)
                if not tid:
                    return word
                return f'<a class="wiki-link" href="#entry-{tid}">{word}</a>'

            out.append(pattern.sub(_sub, tok))

    return "".join(out)


# ---------------------------------------------------------------------------
# 來源資料收集（NS / MS / T2VN 唯讀彙整）
# ---------------------------------------------------------------------------

def _copy_asset(src: Path, assets_dir: Path, prefix: str) -> str:
    """把參考圖複製到 <out_dir>/assets/，回傳相對路徑 assets/<filename>。"""
    if not src.is_file() or src.suffix.lower() not in IMAGE_EXTS:
        return ""
    assets_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(str(src.resolve()).encode("utf-8")).hexdigest()[:8]
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", src.stem).strip("_")[:32] or "img"
    dest_name = f"{prefix}_{stem}_{digest}{src.suffix.lower()}"
    dest = assets_dir / dest_name
    if not dest.exists():
        shutil.copy2(src, dest)
    return f"assets/{dest_name}"


def _collect_md_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    files = [
        p for p in sorted(folder.iterdir(), key=lambda x: x.name.lower())
        if p.is_file() and p.suffix.lower() == ".md" and not p.name.startswith("_")
    ]
    return files


def _list_ms_bible_roots(ms_dir: Path) -> list[tuple[Path, Path]]:
    """找出 MS 專案裡的 (bible_dir, renders_bible_dir) 組合（相容統一專案 create/ 或根目錄）。"""
    roots: list[tuple[Path, Path]] = []
    for base in (ms_dir, ms_dir / "create"):
        bdir = base / "bible"
        rdir = base / "renders" / "bible"
        if bdir.is_dir():
            roots.append((bdir, rdir))
    return roots


def _make_entry(
    entry_id: str,
    category: str,
    title: str,
    sources: list[str],
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "category": category,
        "title": title,
        "aliases": [],
        "sources": list(sources),
        "meta": {},
        "outfits": {},
        "images": [],       # list of {"src": "assets/...", "caption": "..."}
        "sections": [],     # list of {"label": "...", "badge": "NS"|"MS", "md": "..."}
    }


def _merge_aliases(entry: dict[str, Any], raw: Any) -> None:
    if isinstance(raw, str) and raw.strip():
        items = [x.strip() for x in re.split(r"[,、，/]", raw) if x.strip()]
    elif isinstance(raw, list):
        items = [str(x).strip() for x in raw if str(x).strip()]
    else:
        return
    for it in items:
        if it and it != entry["title"] and it not in entry["aliases"]:
            entry["aliases"].append(it)


def collect_work_data(
    ns_dir: Path | None,
    ms_dirs: list[Path],
    t2vn_dir: Path | None,
    assets_dir: Path,
    title_override: str = "",
    lang: str = "zh-TW",
) -> dict[str, Any]:
    """唯讀收集 NS / MS / T2VN 資料，合併成結構化 Wiki 模型。"""
    t = UI_STRINGS.get(lang, UI_STRINGS["zh-TW"])
    entries: list[dict[str, Any]] = []
    by_cat_key: dict[tuple[str, str], dict[str, Any]] = {}
    used_ids: set[str] = set()
    active_sources: list[str] = []
    cover_rel = ""
    work_title = title_override.strip()
    work_meta: dict[str, Any] = {}

    def _alloc_id(cat: str, name: str) -> str:
        base = f"{cat}-{safe_slug(name)}"
        eid = base
        idx = 2
        while eid in used_ids:
            eid = f"{base}-{idx}"
            idx += 1
        used_ids.add(eid)
        return eid

    def _find_or_create(cat: str, name: str, aliases: list[str], source: str) -> dict[str, Any]:
        keys = [_norm_key(name)] + [_norm_key(a) for a in aliases]
        for k in keys:
            if k and (cat, k) in by_cat_key:
                e = by_cat_key[(cat, k)]
                if source not in e["sources"]:
                    e["sources"].append(source)
                for a in aliases:
                    _merge_aliases(e, a)
                return e
        eid = _alloc_id(cat, name)
        e = _make_entry(eid, cat, name, [source])
        _merge_aliases(e, aliases)
        entries.append(e)
        for k in keys:
            if k:
                by_cat_key[(cat, k)] = e
        return e

    # ------------------------------------------------------------------ 1. Novel Studio
    if ns_dir and ns_dir.is_dir():
        active_sources.append("NS")
        bmeta = _read_json(ns_dir / "book.json")
        if bmeta:
            work_meta.update({k: v for k, v in bmeta.items() if k in ("title", "author", "genre", "lang", "schema_version") and v})
            if not work_title:
                work_title = str(bmeta.get("title") or ns_dir.name).strip()
        elif not work_title:
            work_title = ns_dir.name

        # Cover image
        cover_dir = ns_dir / "illust" / "cover"
        if cover_dir.is_dir():
            for img in sorted(cover_dir.iterdir()):
                if img.is_file() and img.suffix.lower() in IMAGE_EXTS:
                    cover_rel = _copy_asset(img, assets_dir, "cover")
                    break

        # Overview docs
        overview_files = [
            (ns_dir / "bible" / "story-core.md", "故事核心"),
            (ns_dir / "bible" / "style.md", "文風設定"),
            (ns_dir / "outline" / "book.md", "全書大綱"),
        ]
        for fpath, fallback_title in overview_files:
            if fpath.is_file():
                meta, body = parse_frontmatter(_read_text(fpath))
                if body.strip():
                    et = str(meta.get("title") or _extract_heading_title(body, fallback_title))
                    e = _find_or_create("overview", et, [], "NS")
                    e["sections"].append({"label": t["ns_section"], "badge": "NS", "md": body})

        # Characters
        for fpath in _collect_md_files(ns_dir / "bible" / "characters"):
            meta, body = parse_frontmatter(_read_text(fpath))
            name = str(meta.get("name") or meta.get("title") or _extract_heading_title(body, fpath.stem)).strip()
            aliases = meta.get("aliases") if isinstance(meta.get("aliases"), list) else []
            e = _find_or_create("characters", name, [str(a) for a in aliases], "NS")
            for k, v in meta.items():
                if k not in ("name", "title", "aliases") and isinstance(v, (str, int, float)) and str(v).strip():
                    e["meta"][k] = str(v).strip()
            if body.strip():
                e["sections"].append({"label": t["ns_section"], "badge": "NS", "md": body})

        # Visual cards (merge into characters if matching, else add to characters/world)
        for fpath in _collect_md_files(ns_dir / "bible" / "visual-cards"):
            meta, body = parse_frontmatter(_read_text(fpath))
            name = str(meta.get("name") or meta.get("title") or _extract_heading_title(body, fpath.stem)).strip()
            aliases = meta.get("aliases") if isinstance(meta.get("aliases"), list) else []
            kind = str(meta.get("kind") or meta.get("type") or "").lower()
            cat = "world" if kind in ("location", "scene", "place", "world") else "characters"
            e = _find_or_create(cat, name, [str(a) for a in aliases], "NS")
            if body.strip():
                e["sections"].append({"label": t["ns_visual_card"], "badge": "NS", "md": body})

        # Character tracking states
        for fpath in _collect_md_files(ns_dir / "tracking" / "characters"):
            meta, body = parse_frontmatter(_read_text(fpath))
            name = str(meta.get("name") or _extract_heading_title(body, fpath.stem)).strip()
            if body.strip() and ("characters", _norm_key(name)) in by_cat_key:
                e = by_cat_key[("characters", _norm_key(name))]
                e["sections"].append({"label": t["ns_state"], "badge": "NS", "md": body})

        # World
        for fpath in _collect_md_files(ns_dir / "bible" / "world"):
            meta, body = parse_frontmatter(_read_text(fpath))
            name = str(meta.get("name") or meta.get("title") or _extract_heading_title(body, fpath.stem)).strip()
            aliases = meta.get("aliases") if isinstance(meta.get("aliases"), list) else []
            e = _find_or_create("world", name, [str(a) for a in aliases], "NS")
            if body.strip():
                e["sections"].append({"label": t["ns_section"], "badge": "NS", "md": body})

        # Factions
        for fpath in _collect_md_files(ns_dir / "bible" / "factions"):
            meta, body = parse_frontmatter(_read_text(fpath))
            name = str(meta.get("name") or meta.get("title") or _extract_heading_title(body, fpath.stem)).strip()
            aliases = meta.get("aliases") if isinstance(meta.get("aliases"), list) else []
            e = _find_or_create("factions", name, [str(a) for a in aliases], "NS")
            if body.strip():
                e["sections"].append({"label": t["ns_section"], "badge": "NS", "md": body})

        # Glossary
        gloss_path = ns_dir / "bible" / "glossary.md"
        if gloss_path.is_file():
            meta, body = parse_frontmatter(_read_text(gloss_path))
            if body.strip():
                et = str(meta.get("title") or _extract_heading_title(body, t["glossary"]))
                e = _find_or_create("glossary", et, [], "NS")
                e["sections"].append({"label": t["ns_section"], "badge": "NS", "md": body})

        # Tracking docs
        tracking_files = [
            (ns_dir / "tracking" / "timeline.md", "時間線"),
            (ns_dir / "tracking" / "relations.md", "人物關係"),
            (ns_dir / "tracking" / "foreshadowing.md", "伏筆追蹤"),
            (ns_dir / "tracking" / "state-card.md", "狀態總卡"),
        ]
        for fpath, fallback_title in tracking_files:
            if fpath.is_file():
                meta, body = parse_frontmatter(_read_text(fpath))
                if body.strip():
                    et = str(meta.get("title") or _extract_heading_title(body, fallback_title))
                    e = _find_or_create("tracking", et, [], "NS")
                    e["sections"].append({"label": t["ns_section"], "badge": "NS", "md": body})

    # ------------------------------------------------------------------ 2. Manga Studio
    for ms_dir in ms_dirs:
        if not ms_dir or not ms_dir.is_dir():
            continue
        if "MS" not in active_sources:
            active_sources.append("MS")
        cmeta = _read_json(ms_dir / "comic.json")
        if not work_title:
            work_title = str(cmeta.get("title") or ms_dir.name).strip()

        for bdir, rdir in _list_ms_bible_roots(ms_dir):
            picks = _read_json(bdir / "picks.json")
            char_picks = picks.get("characters") if isinstance(picks.get("characters"), dict) else {}
            loc_picks = picks.get("locations") if isinstance(picks.get("locations"), dict) else {}

            for kind_dir, cat, pick_map in (
                ("characters", "characters", char_picks),
                ("locations", "world", loc_picks),
            ):
                for fpath in _collect_md_files(bdir / kind_dir):
                    meta, body = parse_frontmatter(_read_text(fpath))
                    cid = fpath.stem
                    name = str(meta.get("name") or meta.get("title") or _extract_heading_title(body, cid)).strip()
                    aliases = meta.get("aliases") if isinstance(meta.get("aliases"), list) else []
                    # 同時把檔名 stem 當作比對鍵（方便對齊 NS 英文 ID）
                    e = _find_or_create(cat, name, [str(a) for a in aliases], "MS")
                    if cid != name:
                        by_cat_key.setdefault((cat, _norm_key(cid)), e)

                    for k, v in meta.items():
                        if k in ("name", "title", "aliases", "outfits", "sections"):
                            continue
                        if isinstance(v, (str, int, float)) and str(v).strip():
                            e["meta"].setdefault(k, str(v).strip())

                    if isinstance(meta.get("outfits"), dict):
                        for ok, ov in meta["outfits"].items():
                            if isinstance(ov, str) and ov.strip():
                                e["outfits"][ok] = ov.strip()

                    if body.strip():
                        e["sections"].append({"label": t["ms_section"], "badge": "MS", "md": body})

                    # Picked reference sheet from picks.json
                    picked_file = pick_map.get(cid) or pick_map.get(name)
                    if isinstance(picked_file, str) and picked_file.strip():
                        cand = rdir / picked_file.strip()
                        if not cand.is_file():
                            cand = bdir / picked_file.strip()
                        rel = _copy_asset(cand, assets_dir, f"ms_{kind_dir}_{cid}")
                        if rel and not any(im["src"] == rel for im in e["images"]):
                            e["images"].append({"src": rel, "caption": f"MS · {name}"})
                    elif rdir.is_dir():
                        # Fallback: look for renders/bible/<cid>*.png
                        for img in sorted(rdir.iterdir()):
                            if img.is_file() and img.suffix.lower() in IMAGE_EXTS and img.stem.lower().startswith(cid.lower()):
                                rel = _copy_asset(img, assets_dir, f"ms_{kind_dir}_{cid}")
                                if rel and not any(im["src"] == rel for im in e["images"]):
                                    e["images"].append({"src": rel, "caption": f"MS · {img.stem}"})
                                break

    # ------------------------------------------------------------------ 3. T2VN (optional sprites)
    if t2vn_dir and t2vn_dir.is_dir():
        if "T2VN" not in active_sources:
            active_sources.append("T2VN")
        for sub in ("assets/characters", "characters", "sprites"):
            sdir = t2vn_dir / sub
            if not sdir.is_dir():
                continue
            for img in sorted(sdir.iterdir()):
                if img.is_file() and img.suffix.lower() in IMAGE_EXTS:
                    k = _norm_key(img.stem.split("_")[0])
                    if ("characters", k) in by_cat_key:
                        e = by_cat_key[("characters", k)]
                        rel = _copy_asset(img, assets_dir, "t2vn")
                        if rel and not any(im["src"] == rel for im in e["images"]):
                            e["images"].append({"src": rel, "caption": f"T2VN · {img.stem}"})

    # 依分類順序排序
    cat_rank = {c: idx for idx, c in enumerate(CATEGORY_ORDER)}
    entries.sort(key=lambda e: (cat_rank.get(e["category"], 99), e["title"].lower()))

    return {
        "title": work_title or "Untitled Work",
        "lang": lang if lang in UI_STRINGS else "zh-TW",
        "sources": active_sources,
        "cover": cover_rel,
        "meta": work_meta,
        "entries": entries,
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


# ---------------------------------------------------------------------------
# 靜態單檔離線 HTML 渲染
# ---------------------------------------------------------------------------

def _render_html(model: dict[str, Any]) -> str:
    lang = model["lang"]
    t = UI_STRINGS.get(lang, UI_STRINGS["zh-TW"])
    entries: list[dict[str, Any]] = model["entries"]

    # 建立自動交叉連結對照表（條目名稱與別名）
    link_map: dict[str, str] = {}
    for e in entries:
        if e["category"] in ("characters", "world", "factions"):
            if len(e["title"]) >= 2:
                link_map.setdefault(e["title"], e["id"])
            for al in e["aliases"]:
                if len(al) >= 2:
                    link_map.setdefault(al, e["id"])

    # 統計各分類數量與圖片數
    cat_counts: dict[str, int] = {c: 0 for c in CATEGORY_ORDER}
    total_images = 1 if model["cover"] else 0
    for e in entries:
        cat_counts[e["category"]] = cat_counts.get(e["category"], 0) + 1
        total_images += len(e["images"])

    # 側邊欄導覽
    sidebar_groups: list[str] = []
    for cat in CATEGORY_ORDER:
        cat_items = [e for e in entries if e["category"] == cat]
        if not cat_items:
            continue
        links_html = "".join(
            f'<a class="nav-item" href="#entry-{e["id"]}" data-entry="{e["id"]}" data-cat="{cat}">'
            f'<span class="nav-title">{html.escape(e["title"])}</span>'
            f'<span class="nav-badges">{"".join(f"<i class=src-{s.lower()}>{s}</i>" for s in e["sources"])}</span>'
            f"</a>"
            for e in cat_items
        )
        sidebar_groups.append(
            f'<div class="nav-group" data-group="{cat}">'
            f'<div class="nav-group-title">{html.escape(t[cat])} <span class="cnt">{len(cat_items)}</span></div>'
            f"{links_html}</div>"
        )

    # 分類篩選膠囊
    cat_pills = [f'<button class="pill active" type="button" data-filter="all">{html.escape(t["all"])} ({len(entries)})</button>']
    for cat in CATEGORY_ORDER:
        if cat_counts.get(cat, 0) > 0:
            cat_pills.append(
                f'<button class="pill" type="button" data-filter="{cat}">{html.escape(t[cat])} ({cat_counts[cat]})</button>'
            )

    # 條目卡片 HTML
    cards_html: list[str] = []
    for e in entries:
        badges = "".join(f'<span class="src-badge src-{s.lower()}">{s}</span>' for s in e["sources"])
        alias_html = ""
        if e["aliases"]:
            alias_html = f'<div class="aliases"><span>{html.escape(t["aliases"])}：</span>{html.escape(" / ".join(e["aliases"]))}</div>'

        meta_html = ""
        if e["meta"]:
            rows = "".join(
                f"<dt>{html.escape(str(k))}</dt><dd>{html.escape(str(v))}</dd>"
                for k, v in e["meta"].items()
            )
            meta_html = f'<dl class="meta-grid">{rows}</dl>'

        outfits_html = ""
        if e["outfits"]:
            orows = "".join(
                f"<li><strong>{html.escape(str(ok))}</strong>：{html.escape(str(ov))}</li>"
                for ok, ov in e["outfits"].items()
            )
            outfits_html = f'<div class="sub-box"><h3>{html.escape(t["outfits"])}</h3><ul class="outfit-list">{orows}</ul></div>'

        gallery_html = ""
        if e["images"]:
            figs = "".join(
                f'<figure class="ref-fig"><img src="{html.escape(im["src"])}" alt="{html.escape(im["caption"])}" loading="lazy" onclick="openLightbox(this.src, this.alt)" /><figcaption>{html.escape(im["caption"])}</figcaption></figure>'
                for im in e["images"]
            )
            gallery_html = f'<div class="gallery">{figs}</div>'

        sec_blocks: list[str] = []
        for sec in e["sections"]:
            rendered = apply_cross_links(markdown_to_html(sec["md"]), link_map, e["id"])
            sec_header = ""
            if len(e["sections"]) > 1:
                sec_header = f'<div class="sec-head"><span class="src-badge src-{sec["badge"].lower()}">{sec["badge"]}</span> {html.escape(sec["label"])}</div>'
            sec_blocks.append(f'<div class="sec-body">{sec_header}<div class="prose">{rendered}</div></div>')

        search_blob = " ".join([
            e["title"],
            " ".join(e["aliases"]),
            " ".join(str(v) for v in e["meta"].values()),
            " ".join(sec["md"][:600] for sec in e["sections"]),
        ]).lower()

        cards_html.append(
            f'<article class="entry-card" id="entry-{e["id"]}" data-cat="{e["category"]}" data-search="{html.escape(search_blob)}">'
            f'<header class="entry-head">'
            f'<div><span class="cat-tag">{html.escape(t[e["category"]])}</span><h2>{html.escape(e["title"])}</h2>{alias_html}</div>'
            f'<div class="entry-badges">{badges}</div>'
            f"</header>"
            f"{gallery_html}{meta_html}{outfits_html}"
            f'{"".join(sec_blocks)}'
            f"</article>"
        )

    cover_html = f'<img class="hero-cover" src="{html.escape(model["cover"])}" alt="{html.escape(model["title"])}" onclick="openLightbox(this.src, this.alt)" />' if model["cover"] else ""
    src_badges = "".join(f'<span class="src-badge src-{s.lower()}">{s}</span>' for s in model["sources"])
    empty_html = f'<div class="empty-box">{html.escape(t["empty_wiki"])}</div>' if not entries else ""
    page_title = f'{model["title"]} · {t["wiki_suffix"]}'

    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang)}" data-theme="light">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(page_title)}</title>
  <style>
    :root {{
      --bg: #f6f2e9;
      --bg-elev: #fffdf8;
      --bg-sunken: #ede7da;
      --fg: #26211c;
      --fg-muted: #655b50;
      --line: #ded5c5;
      --accent: #8e354a;
      --accent-soft: #f3e4e7;
      --ns: #8e354a;
      --ms: #3b6e52;
      --t2vn: #336e7b;
      --radius: 10px;
      --shadow: 0 2px 10px rgba(38, 33, 28, 0.06);
    }}
    [data-theme="dark"] {{
      --bg: #171a1f;
      --bg-elev: #20252d;
      --bg-sunken: #12151a;
      --fg: #ece7df;
      --fg-muted: #a29a8e;
      --line: #323946;
      --accent: #e07b8f;
      --accent-soft: #362229;
      --ns: #e07b8f;
      --ms: #6eb88d;
      --t2vn: #6bb5c4;
      --shadow: 0 2px 14px rgba(0, 0, 0, 0.35);
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--fg);
      font-family: "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", system-ui, -apple-system, sans-serif;
      line-height: 1.65;
    }}
    a {{ color: var(--accent); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    .layout {{ display: grid; grid-template-columns: 270px minmax(0, 1fr); min-height: 100vh; }}
    .sidebar {{
      position: sticky; top: 0; height: 100vh; overflow-y: auto;
      background: var(--bg-elev); border-right: 1px solid var(--line);
      padding: 18px 14px 32px; display: flex; flex-direction: column; gap: 12px;
    }}
    .brand {{ font-size: 1.05rem; font-weight: 700; line-height: 1.3; }}
    .brand small {{ display: block; font-size: 0.78rem; color: var(--fg-muted); font-weight: 500; margin-top: 2px; }}
    .search-box input {{
      width: 100%; padding: 8px 10px; border-radius: 8px;
      border: 1px solid var(--line); background: var(--bg); color: var(--fg); font-size: 0.9rem;
    }}
    .theme-btn {{
      width: 100%; padding: 6px 10px; border-radius: 8px; cursor: pointer;
      border: 1px solid var(--line); background: var(--bg-sunken); color: var(--fg); font-size: 0.82rem;
    }}
    .nav-group {{ margin-top: 6px; }}
    .nav-group-title {{
      font-size: 0.76rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em;
      color: var(--fg-muted); padding: 4px 6px; display: flex; justify-content: space-between;
    }}
    .nav-item {{
      display: flex; align-items: center; justify-content: space-between; gap: 6px;
      padding: 5px 8px; border-radius: 6px; color: var(--fg); font-size: 0.88rem;
    }}
    .nav-item:hover {{ background: var(--bg-sunken); text-decoration: none; }}
    .nav-item.hidden {{ display: none; }}
    .nav-badges {{ display: inline-flex; gap: 3px; flex-shrink: 0; }}
    .nav-badges i {{
      font-style: normal; font-size: 0.65rem; font-weight: 700; padding: 1px 4px;
      border-radius: 4px; color: #fff;
    }}
    .main {{ padding: 26px 34px 72px; max-width: 1040px; width: 100%; margin: 0 auto; }}
    .hero {{
      display: flex; gap: 20px; align-items: flex-start;
      background: var(--bg-elev); border: 1px solid var(--line); border-radius: var(--radius);
      padding: 20px 22px; box-shadow: var(--shadow); margin-bottom: 18px;
    }}
    .hero-cover {{
      width: 112px; height: 158px; object-fit: cover; border-radius: 8px;
      border: 1px solid var(--line); cursor: zoom-in; flex-shrink: 0;
    }}
    .hero h1 {{ margin: 0 0 6px; font-size: 1.65rem; line-height: 1.25; }}
    .hero-meta {{ display: flex; flex-wrap: wrap; gap: 10px 14px; font-size: 0.85rem; color: var(--fg-muted); align-items: center; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }}
    .pill {{
      border: 1px solid var(--line); background: var(--bg-elev); color: var(--fg);
      border-radius: 999px; padding: 5px 12px; font-size: 0.84rem; cursor: pointer;
    }}
    .pill.active {{ background: var(--accent); border-color: var(--accent); color: #fff; }}
    .entry-card {{
      background: var(--bg-elev); border: 1px solid var(--line); border-radius: var(--radius);
      padding: 20px 24px; margin-bottom: 18px; box-shadow: var(--shadow); scroll-margin-top: 16px;
    }}
    .entry-card.hidden {{ display: none; }}
    .entry-card.flash {{ outline: 2px solid var(--accent); }}
    .entry-head {{
      display: flex; justify-content: space-between; align-items: flex-start; gap: 12px;
      border-bottom: 1px solid var(--line); padding-bottom: 10px; margin-bottom: 14px;
    }}
    .entry-head h2 {{ margin: 4px 0 0; font-size: 1.3rem; }}
    .cat-tag {{
      display: inline-block; font-size: 0.74rem; font-weight: 700; padding: 2px 8px;
      border-radius: 999px; background: var(--accent-soft); color: var(--accent);
    }}
    .aliases {{ font-size: 0.84rem; color: var(--fg-muted); margin-top: 4px; }}
    .entry-badges {{ display: flex; gap: 6px; flex-shrink: 0; }}
    .src-badge {{
      display: inline-block; font-size: 0.72rem; font-weight: 700; padding: 2px 7px;
      border-radius: 5px; color: #fff;
    }}
    .src-ns {{ background: var(--ns); }}
    .src-ms {{ background: var(--ms); }}
    .src-t2vn {{ background: var(--t2vn); }}
    .gallery {{ display: flex; flex-wrap: wrap; gap: 12px; margin-bottom: 14px; }}
    .ref-fig {{ margin: 0; background: var(--bg-sunken); border: 1px solid var(--line); border-radius: 8px; padding: 6px; max-width: 240px; }}
    .ref-fig img {{ display: block; max-width: 100%; max-height: 240px; border-radius: 5px; cursor: zoom-in; object-fit: contain; }}
    .ref-fig figcaption {{ font-size: 0.76rem; color: var(--fg-muted); margin-top: 4px; text-align: center; }}
    .meta-grid {{
      display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 6px 14px;
      background: var(--bg-sunken); border-radius: 8px; padding: 10px 14px; margin: 0 0 14px; font-size: 0.86rem;
    }}
    .meta-grid dt {{ color: var(--fg-muted); font-weight: 600; font-size: 0.78rem; }}
    .meta-grid dd {{ margin: 0 0 4px; }}
    .sub-box {{ background: var(--bg-sunken); border-radius: 8px; padding: 10px 14px; margin-bottom: 14px; }}
    .sub-box h3 {{ margin: 0 0 6px; font-size: 0.92rem; }}
    .outfit-list {{ margin: 0; padding-left: 18px; font-size: 0.88rem; }}
    .sec-head {{
      font-size: 0.84rem; font-weight: 700; color: var(--fg-muted);
      margin: 14px 0 6px; display: flex; align-items: center; gap: 6px;
    }}
    .prose h2, .prose h3, .prose h4 {{ margin: 14px 0 6px; line-height: 1.35; }}
    .prose p {{ margin: 0 0 10px; }}
    .prose ul, .prose ol {{ margin: 0 0 10px; padding-left: 22px; }}
    .prose blockquote {{
      margin: 8px 0 12px; padding: 6px 12px; border-left: 3px solid var(--accent);
      background: var(--bg-sunken); border-radius: 0 6px 6px 0;
    }}
    .prose pre {{
      overflow-x: auto; padding: 10px 12px; border-radius: 8px;
      background: var(--bg-sunken); border: 1px solid var(--line); font-size: 0.85rem;
    }}
    .prose code {{ background: var(--bg-sunken); padding: 1px 5px; border-radius: 4px; font-size: 0.88em; }}
    .prose pre code {{ background: transparent; padding: 0; }}
    .table-wrap {{ overflow-x: auto; margin: 8px 0 12px; }}
    .prose table {{ border-collapse: collapse; width: 100%; font-size: 0.88rem; }}
    .prose th, .prose td {{ border: 1px solid var(--line); padding: 6px 10px; text-align: left; }}
    .prose th {{ background: var(--bg-sunken); }}
    .wiki-link {{ border-bottom: 1px dashed var(--accent); font-weight: 500; }}
    .empty-box {{
      text-align: center; padding: 36px 20px; color: var(--fg-muted);
      background: var(--bg-elev); border: 1px dashed var(--line); border-radius: var(--radius);
    }}
    .lightbox {{
      position: fixed; inset: 0; background: rgba(0, 0, 0, 0.82); z-index: 999;
      display: flex; flex-direction: column; align-items: center; justify-content: center;
      padding: 24px; cursor: zoom-out;
    }}
    .lightbox[hidden] {{ display: none; }}
    .lightbox img {{ max-width: 92vw; max-height: 84vh; border-radius: 8px; box-shadow: 0 8px 32px rgba(0,0,0,0.5); }}
    .lightbox span {{ color: #eee; margin-top: 10px; font-size: 0.9rem; }}
    @media (max-width: 820px) {{
      .layout {{ grid-template-columns: 1fr; }}
      .sidebar {{ position: static; height: auto; border-right: none; border-bottom: 1px solid var(--line); }}
      .main {{ padding: 18px 16px 48px; }}
      .hero {{ flex-direction: column; }}
    }}
  </style>
</head>
<body>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">{html.escape(model["title"])}<small>{html.escape(t["wiki_suffix"])}</small></div>
      <div class="search-box"><input id="q" type="search" placeholder="{html.escape(t["search_placeholder"])}" /></div>
      <button id="theme-toggle" class="theme-btn" type="button">{html.escape(t["theme_toggle"])}</button>
      <nav id="toc">{"".join(sidebar_groups)}</nav>
    </aside>
    <main class="main">
      <section class="hero">
        {cover_html}
        <div>
          <h1>{html.escape(model["title"])}</h1>
          <div class="hero-meta">
            <span>{html.escape(t["entries_count"].replace("{n}", str(len(entries))))}</span>
            <span>·</span>
            <span>{html.escape(t["images_count"].replace("{n}", str(total_images)))}</span>
            <span>·</span>
            <span>{html.escape(t["sources"])}：{src_badges or "—"}</span>
            <span>·</span>
            <span>{html.escape(t["generated_at"])}：{html.escape(model["generated_at"])}</span>
          </div>
        </div>
      </section>
      <div class="pills" id="cat-pills">{"".join(cat_pills)}</div>
      <div id="entries">{"".join(cards_html)}{empty_html}</div>
      <div id="no-results" class="empty-box" hidden>{html.escape(t["no_results"])}</div>
    </main>
  </div>
  <div id="lightbox" class="lightbox" hidden onclick="this.hidden=true">
    <img id="lb-img" src="" alt="" />
    <span id="lb-cap"></span>
  </div>
  <script>
    "use strict";
    (function () {{
      const root = document.documentElement;
      const saved = localStorage.getItem("t2x.wiki.theme");
      if (saved === "dark" || saved === "light") root.setAttribute("data-theme", saved);
      else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) root.setAttribute("data-theme", "dark");
      document.getElementById("theme-toggle").onclick = function () {{
        const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
        root.setAttribute("data-theme", next);
        localStorage.setItem("t2x.wiki.theme", next);
      }};
      window.openLightbox = function (src, cap) {{
        document.getElementById("lb-img").src = src;
        document.getElementById("lb-cap").textContent = cap || "";
        document.getElementById("lightbox").hidden = false;
      }};
      document.addEventListener("keydown", function (ev) {{
        if (ev.key === "Escape") document.getElementById("lightbox").hidden = true;
      }});
      let activeCat = "all";
      let query = "";
      const cards = Array.from(document.querySelectorAll(".entry-card"));
      const navItems = Array.from(document.querySelectorAll(".nav-item"));
      const noRes = document.getElementById("no-results");
      function applyFilter() {{
        let shown = 0;
        const visibleIds = new Set();
        cards.forEach(function (c) {{
          const okCat = activeCat === "all" || c.dataset.cat === activeCat;
          const okQ = !query || (c.dataset.search || "").indexOf(query) !== -1;
          const vis = okCat && okQ;
          c.classList.toggle("hidden", !vis);
          if (vis) {{ shown += 1; visibleIds.add(c.id.replace(/^entry-/, "")); }}
        }});
        navItems.forEach(function (a) {{
          a.classList.toggle("hidden", !visibleIds.has(a.dataset.entry));
        }});
        noRes.hidden = !(cards.length > 0 && shown === 0);
      }}
      document.getElementById("q").oninput = function (e) {{
        query = (e.target.value || "").trim().toLowerCase();
        applyFilter();
      }};
      document.querySelectorAll("#cat-pills .pill").forEach(function (btn) {{
        btn.onclick = function () {{
          activeCat = btn.dataset.filter || "all";
          document.querySelectorAll("#cat-pills .pill").forEach(function (b) {{ b.classList.toggle("active", b === btn); }});
          applyFilter();
        }};
      }});
      function focusHash() {{
        if (!location.hash.startsWith("#entry-")) return;
        const el = document.querySelector(location.hash);
        if (!el) return;
        if (el.classList.contains("hidden")) {{
          activeCat = "all"; query = "";
          document.getElementById("q").value = "";
          document.querySelectorAll("#cat-pills .pill").forEach(function (b) {{ b.classList.toggle("active", b.dataset.filter === "all"); }});
          applyFilter();
        }}
        el.scrollIntoView({{ behavior: "smooth", block: "start" }});
        el.classList.add("flash");
        setTimeout(function () {{ el.classList.remove("flash"); }}, 1400);
      }}
      window.addEventListener("hashchange", focusHash);
      focusHash();
    }})();
  </script>
</body>
</html>
"""


def build_wiki(
    out_dir: str | Path,
    ns_dir: str | Path | None = None,
    ms_dirs: list[str | Path] | None = None,
    t2vn_dir: str | Path | None = None,
    title: str = "",
    lang: str = "zh-TW",
) -> dict[str, Any]:
    """建置離線靜態 HTML Wiki 到 out_dir（覆寫 index.html 與 assets/），回傳摘要統計。"""
    out = Path(out_dir)
    assets_dir = out / "assets"
    out.mkdir(parents=True, exist_ok=True)
    if assets_dir.exists():
        shutil.rmtree(assets_dir, ignore_errors=True)

    ns_p = Path(ns_dir) if ns_dir else None
    ms_ps = [Path(p) for p in (ms_dirs or []) if p]
    t2_p = Path(t2vn_dir) if t2vn_dir else None

    model = collect_work_data(
        ns_dir=ns_p,
        ms_dirs=ms_ps,
        t2vn_dir=t2_p,
        assets_dir=assets_dir,
        title_override=title,
        lang=lang,
    )
    html_text = _render_html(model)
    index_path = out / "index.html"
    index_path.write_text(html_text, encoding="utf-8")

    return {
        "title": model["title"],
        "out_dir": str(out),
        "index_path": str(index_path),
        "entries": len(model["entries"]),
        "sources": model["sources"],
        "images": sum(len(e["images"]) for e in model["entries"]) + (1 if model["cover"] else 0),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="t2x-suite 離線靜態 HTML Wiki 產生器")
    parser.add_argument("--ns", default="", help="Novel Studio 書籍資料夾路徑")
    parser.add_argument("--ms", action="append", default=[], help="Manga Studio 專案資料夾路徑（可重複指定）")
    parser.add_argument("--t2vn", default="", help="T2VN 書籍資料夾路徑（選填）")
    parser.add_argument("--title", default="", help="作品顯示名稱（留空則自動讀取）")
    parser.add_argument("--lang", default="zh-TW", choices=("zh-TW", "en", "ja"), help="Wiki 介面語言")
    parser.add_argument("--out", required=True, help="輸出資料夾路徑")
    args = parser.parse_args(argv)

    result = build_wiki(
        out_dir=args.out,
        ns_dir=args.ns or None,
        ms_dirs=args.ms,
        t2vn_dir=args.t2vn or None,
        title=args.title,
        lang=args.lang,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
