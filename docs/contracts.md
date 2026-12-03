# t2x-suite 跨專案整合契約

> 本文件定義 `t2x-suite`、`Novel Studio`、`T2VN` 與 `Manga Studio` 之間的鬆耦合介面契約。
> **最高原則**：各專案不互 `import`、不依賴 `t2x-suite`，單獨啟動時自動隱藏跨工具入口。

---

## 1. 服務與埠號預設

| 服務 | 預設網址 | 職責 |
|---|---|---|
| **t2x-suite Portal** | `http://127.0.0.1:8700` | 唯讀跨管線總覽儀表板與單鍵入口 |
| **Novel Studio** | `http://127.0.0.1:8765` | 小說寫作、大綱、設定集、結構化視覺卡（正本） |
| **T2VN** | `http://127.0.0.1:7866` | 視覺小說改編（Ren'Py / 語音 / 美術）。漫畫已移出（2026-12-03 凍結） |
| **Manga Studio** | `http://127.0.0.1:8010` | 漫畫翻譯嵌字、分鏡萃取、小說轉漫畫（直接從 Novel Studio 唯讀匯入）；以 `--strict-port` 啟動，不自動換埠 |

---

## 2. 環境變數契約（皆為選填）

由 `start.ps1` 依 `suite.json`（及可選的 `suite.local.json`）自動注入：

| 變數 | 說明 | 讀取端 |
|---|---|---|
| `SUITE_URL` | Portal 網址（不含尾端 `/`） | Novel Studio、T2VN |
| `NS_URL` | Novel Studio 網址（不含尾端 `/`） | T2VN、Portal |
| `T2VN_URL` | T2VN 網址（不含尾端 `/`） | Novel Studio、Portal |
| `MS_URL` | Manga Studio 網址（不含尾端 `/`） | Novel Studio、T2VN（漫畫指路頁與頂列）、Portal |
| `T2X_COMIC_LIBRARY_DIR` | Manga Studio 作品櫃路徑（選填，只在 MS 的 `config.json` 沒設 `library` 時採用） | Manga Studio |
| `T2X_LIBRARY_DIR` | 共用書庫路徑（選填預設提示，不覆蓋已存設定） | Novel Studio、T2VN |
| `T2X_COMFYUI_URL` | 共用 ComfyUI 位址（選填預設提示） | Novel Studio、T2VN |
| `T2X_TAGCOMPLETE_CSV` | 共用 TagComplete CSV 路徑（選填預設提示） | Novel Studio、T2VN |

**降級規則**：未設定上述變數時，各專案頂列不顯示對應跳轉鍵，設定值完全沿用各自設定檔。

---

## 3. 深連結（Deep Link）契約

- **T2VN → Novel Studio**：
  - 總入口：`${NS_URL}/`
  - 指定書頁：`${NS_URL}/#/b/<encoded_book_folder>`
- **Novel Studio → T2VN**：
  - 總入口：`${T2VN_URL}/`
  - 帶來源書識別：`${T2VN_URL}/#/?source=<encoded_book_folder>`（T2VN 前端比對已匯入作品的 `source_dir`，已匯入者顯示快速開啟或直接導向，未匯入者可預填來源資料夾）
- **Novel Studio／Portal → Manga Studio**：
  - 總入口：`${MS_URL}/`
  - 指定專案：`${MS_URL}/#/open?pid=<encoded_project_id>`
  - 帶來源書：`${MS_URL}/#/open?ns=<encoded 書資料夾名或完整路徑>`（後端 `GET /api/projects/find?ns=` 比對 `comic.json` 的 `source`；找到一個直接開、多個列出來選、沒有就帶到「匯入小說」並預填路徑。只給資料夾名時用 `T2X_LIBRARY_DIR` 補完整路徑）
- **各專案 → Portal**：
  - `${SUITE_URL}/`

---

## 4. 資料所有權與單向橋接契約

### 4.1 唯讀邊界
- Novel Studio 書庫（`<library>/<book>/`）是**唯讀上游**；T2VN、Manga Studio 與 Portal 嚴禁寫入、改名或刪除書庫內的任何檔案（含 `.studio/`）。
- T2VN 的改編、標註、外觀卡只寫入 `works_dir`；Manga Studio 的漫畫產出只寫入自己的作品櫃（`config.json` 的 `library`）。
- **設定正本**：角色外觀以 NS 視覺卡為唯一正本。T2VN 外觀卡與 Manga Studio 角色卡各自從 NS 衍生、各自可微調，兩者之間不互相同步。

### 4.1a Manga Studio 的來源書記錄（`comic.json` 的 `source`）

| 來源 | `source` 內容 | Portal 對應方式 |
|---|---|---|
| 從 NS 匯入 | `{kind: "novel_studio", dir: <書資料夾名>, path: <完整路徑>}` | 專案摘要的 `ns_dir` 對 NS 書 `id` |
| 從 T2VN 舊漫畫專案搬來 | `{kind: "t2vn", book_id, project_id, path, ns_dir, migrated_at}` | 有 `ns_dir` 對 NS 書；沒有就用 `book_id` 對 T2VN 書 |
| 其他（漫畫翻譯、手動建立） | 無 | 不對應到書，Portal 只計數 |

### 4.2 視覺卡 → 外觀卡／漫畫卡映射

來源：`<book>/bible/visual-cards/<id>.md`（YAML frontmatter + Markdown）
目標：`works/<book_id>/art/appearance/<char_id>.json`（含 `t2c` 子物件）

| Novel Studio 欄位 | T2VN 目標欄位 | 轉換規則 |
|---|---|---|
| `id` / `name` / `aliases` | 比對 `cast.json` 既有 `char_id` | 依序比對 `id` → `names` → `aliases`（正規化）；對不到的人不自動建假角色 |
| `sections.head` + `sections.accessory` + `vn.headshot_extra` | `headshot_prompt` | 過濾表情詞，保留頭頸固定特徵 |
| `sections.body` + `outfits.default.{set,top,bottom}` + `vn.sprite_pose` | `sprite_prompt` | 組合立繪外觀與站姿 |
| `sections`（5 段）+ `outfits` | `t2c.sections` + `t2c.outfits` | 直接對齊 `docs/37_資源共用規格.md`（D26）。2026-12-03 起不再同步到 T2VN 內的舊漫畫專案；漫畫角色卡改由 Manga Studio 直接從 NS 匯入 |
| `vn.expressions`（非空項） | `expressions` | 對應 7 種基礎表情，至少含 `neutral` |

- 預設保護已標記 `confirmed: true` 的外觀卡，需使用者明確勾選覆蓋才寫入。

### 4.3 新章節增量同步
- 來源：`<book>/manuscript/ch-*.md`（相容 v2 `正文/`）
- 目標：`works/<book_id>/chapters/chNNN.json` 與 `book.json`
- **保護規則**：只新增未匯入章節或更新指定章節的 `chapters/chNNN.json`，**絕不刪除或覆蓋已校對的 `scenes/chNNN.json` 與 `gold/`**。
