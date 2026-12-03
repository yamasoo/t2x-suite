# t2x-suite

[繁體中文](README.md) · [English](README.en.md) · [日本語](README.ja.md)

**從長篇小說寫作，到視覺小說（VN）與日式頁漫改編的一站式本機創作套件。**

`t2x-suite` 是統合 **Novel Studio**、**T2VN** 與 **Manga Studio** 的極薄整合中樞：負責統一啟動服務、注入跨專案跳轉環境變數，並提供一個唯讀的 **Portal 總覽儀表板**，讓你在同一個畫面掌握每一部作品在「寫作 → 視覺小說 → 頁漫」三條管線上的即時進度。

> **設計原則**：各專案維持獨立開發、獨立虛擬環境與獨立啟動；不透過 `t2x-suite` 啟動時，跨工具入口會自動隱藏，對原專案零侵入。

---

```mermaid
flowchart LR
  Portal["t2x-suite Portal (:8700)\n唯讀跨管線總覽與快速入口"]
  NS["Novel Studio (:8765)\n長篇小說寫作 · 設定集 · 視覺卡（正本）"]
  T2VN["T2VN (:7866)\n視覺小說改編 · 立繪 · 語音 · Ren'Py"]
  MS["Manga Studio (:8010)\n小說轉漫畫 · 漫畫翻譯嵌字 · 分鏡萃取"]

  Portal -.->|"單鍵直達 / 狀態彙整"| NS
  Portal -.->|"單鍵直達 / 狀態彙整"| T2VN
  Portal -.->|"單鍵直達 / 狀態彙整"| MS
  NS -->|"唯讀書庫：正文 · 視覺卡 · 世界觀"| T2VN
  NS -->|"唯讀書庫：正文 · 視覺卡 · 角色設定"| MS
```

---

## 組成專案介紹

### 1. Novel Studio（小說工作台）
- **定位**：本機長篇連載小說 AI 輔助寫作工作台（預設 `http://127.0.0.1:8765`）。
- **核心特色**：
  - **純文字資料所有權**：採用 v3 英文目錄標準（`bible/`、`outline/`、`manuscript/`、`candidates/`、`tracking/` + `book.json`），所有稿件與設定皆為本機 Markdown + YAML / JSON。
  - **三層寫作流程**：開書層（六步起寫）→ 卷層循環（排綱／寫作／卷末體檢／正文反推補設定）→ 收尾層（EPUB 3／TXT 匯出）。
  - **安全隔離與防錯**：AI 草稿一律先落 `candidates/`，人工確認定稿才進 `manuscript/` 並更新追蹤表；內建繁中用語護欄與覆寫前自動備份。
  - **結構化角色視覺卡**：`bible/visual-cards/` 同時相容漫畫規格與 VN 頭像／立繪／7 種表情分層，可直接作為下游改編的設定正本。
  - **多後端支援**：Claude Code、Google Gemini API、DeepSeek、llama.cpp 與 OpenAI 相容介面；內建插圖生成與 TagComplete 標籤補全。

### 2. T2VN（`text_2_visual_novel`，視覺小說改編工作台）
- **定位**：把小說文字轉成可遊玩的 Ren'Py 視覺小說遊戲（預設 `http://127.0.0.1:7866`）。
- **核心特色**：
  - **人在迴路的劇本管線**：從書庫（唯讀）或 TXT／MD／DOCX／EPUB 匯入 → 抽取章綱與角色表 → AI 標註分場／旁白／說話者／表情 → 瀏覽器左原文右劇本逐句校對。
  - **美術與聲音管線**：集中管理 ComfyUI 出圖 profile（Anima／MOSS-Image 與多條 LoRA）、角色外觀卡與自動去背、YuE2 配樂與環境音、以及 **sherpa-onnx** 固定聲線逐句配音（CPU 可跑）。
  - **輸出與自動驗收**：可先建立免安裝的 HTML 可玩原型，或匯出正式 Ren'Py 專案、執行自動化驗收與 Windows 發行打包。

### 3. Manga Studio（`manga-studio`，漫畫工作台）
- **定位**：本機漫畫整合工作台（預設 `http://127.0.0.1:8010`），2026-12-03 起取代原本內嵌在 T2VN 的 T2C 漫畫線。
- **核心特色**：
  - **小說轉漫畫（t2c）**：從 Novel Studio 書庫唯讀匯入正文、結構化視覺卡與角色設定 → 切對話／改編規劃／劇本／分鏡 → ComfyUI 出圖 → 嵌字與組版 → 右翻 PDF／CBZ。
  - **漫畫翻譯與嵌字（c2t）**、**分鏡切格與版型萃取（comicframe）**：處理現成漫畫頁，萃取的版型可回饋給小說轉漫。
  - **舊專案搬移**：`tools\import_t2vn_comics.py` 把 T2VN 裡的舊漫畫專案整份複製進作品櫃（含選圖與嵌字），T2VN 原資料夾不動。

### 4. t2x-suite（本專案：統一啟動器與 Portal）
- **定位**：本機套件入口與唯讀跨管線儀表板（預設 `http://127.0.0.1:8700`）。
- **核心特色**：
  - **一鍵啟動與收尾**：自動拉起 Portal、Novel Studio、T2VN 與 Manga Studio，偵測到埠號已在執行時自動略過；關閉視窗或按 `Ctrl+C` 一併結束所啟動的服務。
  - **唯讀總覽 Portal**：純 Python 標準函式庫實作、僅綁 `127.0.0.1`，即時顯示各服務（含 ComfyUI）在線狀態與全書跨管線進度，提供單鍵直達寫作／視覺卡／VN／外觀／漫畫／匯入。

---

## 跨專案連動功能

透過 `t2x-suite` 啟動時，各專案會自動開啟以下連動（單獨啟動各自專案時自動隱藏）：

1. **雙向快速跳轉與深連結**：
   - Novel Studio 頂列顯示 `Portal ↗`、`T2VN ↗` 與 `Manga Studio ↗`；在特定書頁點擊會自動帶入來源書，已匯入直接開啟、未匯入帶到匯入頁並預填。
   - T2VN 頂列顯示 `Portal ↗`、`Novel Studio ↗` 與 `Manga Studio ↗`；T2VN 的「漫畫」只剩指路頁。
   - Portal 每部作品一列，提供 NS／T2VN／MS 的單鍵直達與匯入。
2. **視覺卡與世界觀單向同步**：
   - T2VN 與 Manga Studio 各自從 Novel Studio 書庫唯讀讀取 `bible/visual-cards/*.md`；NS 視覺卡是唯一正本，兩邊的外觀卡／角色卡都是衍生物，彼此不同步。
3. **新章節增量同步**：
   - 小說續寫新章後，可在 T2VN 章節頁點擊「同步書庫新章」，依原文 `sha256` 比對並安全補進新章節，**絕不改動已校對的 VN 劇本（`scenes/`／`gold/`）**。

---

## 使用方式

雙擊 `start.bat`（或在 PowerShell 執行 `.\start.ps1`）：
- 同時啟動 **Portal**（`http://127.0.0.1:8700`）、**Novel Studio**（`http://127.0.0.1:8765`）、**T2VN**（`http://127.0.0.1:7866`）與 **Manga Studio**（`http://127.0.0.1:8010`）。
- 預設只自動開啟 **Portal** 分頁，再從總覽按需進入各工作台。

### 路徑與本機覆寫

- 預設設定位於 `suite.json`（服務路徑、埠號、`open_targets` 與選填 `shared` 預設值）。
- 若需自訂本機路徑（例如 `shared.library_dir`、`shared.comfyui_url`、`shared.tagcomplete_csv` 或修改埠號），建議建立 `suite.local.json`（已列入 `.gitignore`），只寫想覆寫的欄位即可，不會污染版控。

---

## 相關文件

- 跨專案整合契約（環境變數、深連結、唯讀邊界與欄位映射）：[docs/contracts.md](docs/contracts.md)
