# t2x-suite

[繁體中文](README.md) · [English](README.en.md) · [日本語](README.ja.md)

**An all-in-one local creative suite from long-form novel writing to visual novel (VN) and manga adaptation.**

`t2x-suite` is a thin integration hub connecting **Novel Studio**, **T2VN**, and **Manga Studio**: it launches all services together, injects cross-app navigation environment variables (and optional shared defaults like UI language), and serves a read-only **Portal Dashboard** where you can track every work across the "Writing → Visual Novel → Manga" pipelines in one place.

> **Design Principle**: Every project remains independently developed with its own virtual environment and standalone launcher. When launched outside `t2x-suite`, cross-app links stay hidden with zero intrusion.

---

```mermaid
flowchart LR
  Portal["t2x-suite Portal (:8700)\nRead-only cross-pipeline overview & quick links"]
  NS["Novel Studio (:8765)\nLong-form writing · Story bible · Visual cards (source of truth)"]
  T2VN["T2VN (:7866)\nVisual novel adaptation · Sprites · Voice · Ren'Py"]
  MS["Manga Studio (:8010)\nNovel-to-manga · Comic translation & lettering · Panel extraction"]

  Portal -.->|"One-click jump / status"| NS
  Portal -.->|"One-click jump / status"| T2VN
  Portal -.->|"One-click jump / status"| MS
  NS -->|"Read-only library: manuscript · visual cards · worldbuilding"| T2VN
  NS -->|"Read-only library: manuscript · visual cards · character sheets"| MS
```

---

## Included Projects

### 1. Novel Studio (NS)
- **Role**: Local AI-assisted workbench for long-form serialized fiction (default `http://127.0.0.1:8765`).
- **Highlights**:
  - **Plain-text ownership**: Standard v3 English directory layout (`bible/`, `outline/`, `manuscript/`, `candidates/`, `tracking/` + `book.json`), all stored locally as Markdown + YAML / JSON.
  - **Three-stage workflow**: Book setup → volume loop (outlining / drafting / volume audit / reverse-bible extraction) → finishing (EPUB 3 / TXT export).
  - **Safe isolation**: AI drafts always land in `candidates/` first and only enter `manuscript/` upon human approval, with automatic pre-overwrite backups.
  - **Structured visual cards**: `bible/visual-cards/` serves as the single source of truth compatible with both manga specs and VN portraits/sprites/expressions.
  - **Multiple backends**: Claude Code, Google Gemini API, DeepSeek, `llama.cpp`, and OpenAI-compatible endpoints, plus illustration generation and TagComplete.

### 2. T2VN (`text_2_visual_novel`)
- **Role**: Turns novel text into playable Ren'Py visual novels (default `http://127.0.0.1:7866`).
- **Highlights**:
  - **Human-in-the-loop script pipeline**: Read-only library import or TXT/MD/DOCX/EPUB → outline & cast extraction → AI scene/speaker/expression tagging → side-by-side browser review.
  - **Art & audio pipeline**: Centralized ComfyUI profiles (Anima / MOSS-Image / LoRAs), character sheets with auto background removal, YuE2 BGM/SFX, and CPU-friendly `sherpa-onnx` voice synthesis.
  - **Export & verification**: Build playable HTML prototypes or export full Ren'Py projects with automated checks and Windows packaging.

### 3. Manga Studio (`manga-studio`)
- **Role**: Unified local manga workbench (default `http://127.0.0.1:8010`), replacing the legacy embedded T2C manga line in T2VN.
- **Highlights**:
  - **Novel-to-Manga (`t2c`)**: Read-only import of manuscript, structured visual cards, and character sheets from Novel Studio → dialogue split / planning / script / storyboard → ComfyUI rendering → lettering & composition → RTL PDF / CBZ.
  - **Comic Translation & Lettering (`c2t`)** & **Panel Extraction (`comicframe`)**: Process existing comic pages and export extracted layouts back to `t2c`.
  - **Legacy migration**: `tools\import_t2vn_comics.py` copies legacy T2VN comic projects (including picks and lettering) into Manga Studio without touching T2VN.

### 4. t2x-suite (This Project: Unified Launcher & Portal)
- **Role**: Local suite entry point and read-only cross-pipeline dashboard (default `http://127.0.0.1:8700`).
- **Highlights**:
  - **One-click start & shutdown**: Launches Portal, Novel Studio, T2VN, and Manga Studio together, skips already-listening ports, and cleanly stops child processes on exit (`Ctrl+C`).
  - **Read-only Portal**: Pure Python standard library, bound only to `127.0.0.1`, showing live service status (including ComfyUI) and cross-pipeline progress per work with one-click deep links.

---

## Cross-Project Integration

When launched via `t2x-suite`, cross-app features activate automatically (and stay hidden in standalone mode):

1. **Two-way deep links & language sync**:
   - Novel Studio and T2VN topbars show cross-app links (`Portal ↗`, `T2VN ↗`, `Manga Studio ↗`, `Novel Studio ↗`) that pass the active book context.
   - Switching language in Portal (`zh-TW` / `en` / `ja`) appends `?lang=` to service links, and `shared.lang` in `suite.json` / `suite.local.json` sets the startup `T2X_LANG` default.
2. **One-way visual card sync**:
   - T2VN and Manga Studio both read `bible/visual-cards/*.md` from the Novel Studio library as read-only; NS visual cards remain the single source of truth.
3. **Incremental chapter sync**:
   - After writing new chapters in NS, T2VN can safely pull new chapters by `sha256` without overwriting reviewed VN scripts (`scenes/` / `gold/`).

---

## Usage

Double-click `start.bat` (or run `.\start.ps1` in PowerShell):
- Starts **Portal** (`http://127.0.0.1:8700`), **Novel Studio** (`http://127.0.0.1:8765`), **T2VN** (`http://127.0.0.1:7866`), and **Manga Studio** (`http://127.0.0.1:8010`).
- Opens the **Portal** tab by default so you can jump to each workbench on demand.

### Paths & Local Overrides

- Default settings live in `suite.json` (service directories, ports, `open_targets`, and optional `shared` defaults such as `lang`, `library_dir`, `comic_library_dir`, `comfyui_url`, `tagcomplete_csv`).
- To customize local paths or default UI language without polluting git, edit via the Portal **Paths** modal or create `suite.local.json` (gitignored) with only the fields you want to override.

---

## Related Documentation

- Cross-project integration contracts (env vars, deep links, read-only boundaries, field mappings): [docs/contracts.md](docs/contracts.md) (Traditional Chinese)
