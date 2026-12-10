# 卡拉OK 點歌系統

## 檔案
| 檔案 | 用途 |
|---|---|
| `index.html` | 客人用的搜尋＋點歌頁（放 GitHub Pages） |
| `songs.json` | 歌單（由 build_songs.py 產生，目前是 9 首範例） |
| `songs_db.py` | **主資料庫管理**：CSV → songs.db (SQLite) → songs.json，也能查詢、統計 |
| `songs.db` | SQLite 主資料庫（目前是 9 首範例） |
| `build_songs.py` | 轉檔核心（songs_db.py 會用到；也可單獨把 CSV 直接轉成 JSON） |
| `apps_script.gs` | 點歌後端，貼進 Google Apps Script |
| `make_qr.py` | 產生 QR code |
| `songs.csv` | 範例輸入檔 |

## 一、更新歌單（每次改完 Sheets 做一次）
1. Sheets → 檔案 → 下載 → CSV，存成 `songs.csv`
2. `pip install pypinyin`（只需第一次）
3. 匯入資料庫：`python3 songs_db.py import songs.csv --sync`
   （依 song_id 新增或更新；`--sync` 會刪除 CSV 裡已不存在的歌；會顯示新增/更新/刪除幾首）
4. 輸出網頁用 JSON：`python3 songs_db.py export -o songs.json`
5. 把新的 `songs.json` commit / push 到 GitHub

其他指令：
- 查詢：`python3 songs_db.py search 周杰倫 晴天`（也能打拼音縮寫 `zjl`）
- 統計：`python3 songs_db.py stats`
- 自己的 Python 程式：`sqlite3.connect("songs.db")`，資料表 `songs`
  欄位：song_id, title, artist, lang, media_type, py, zy, updated_at

`songs.db` 可以留在自己電腦，也可以 commit 到 repo 當備份。網頁只讀 `songs.json`，不讀資料庫。

## 二、放上 GitHub Pages
1. 新增 repo，上傳 `index.html` 和 `songs.json`
2. Settings → Pages → Source 選 `main` branch / root
3. 網址是 `https://你的帳號.github.io/repo名稱/`

## 三、設定點歌後端
1. 開一份 Google Sheets → 擴充功能 → Apps Script，貼上 `apps_script.gs`
2. 專案設定 → 指令碼屬性 → 新增 `HOST_KEY`（你自己的主持人密碼）
3. 部署 → 新增部署作業 → 網頁應用程式（執行身分：我；存取：所有人）
4. 複製 `/exec` 結尾的網址，貼到 `index.html` 的 `CONFIG.API_URL`，重新上傳
5. 點過的歌會記在該 Sheets 的 `Requests` 分頁

## 四、主持人模式
手機開一次 `https://.../?host=你的密碼`，之後這支手機的排隊清單就會出現「唱完」「移除」按鈕。

## 五、QR code
`pip install "qrcode[pil]"` 後執行
`python3 make_qr.py https://你的帳號.github.io/repo名稱/`
產生 `qr.png`，印出來或投影即可。

## 六、顯示語言／媒體類型名稱
`index.html` 裡的 `CONFIG.LANG_LABELS`、`CONFIG.MEDIA_LABELS` 填上代碼對照，例如
`LANG_LABELS: { "1": "國語", "A": "英語" }`；沒填的會直接顯示代碼。
