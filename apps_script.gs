/**
 * 點歌後端 (Google Apps Script)
 *
 * 設定步驟:
 * 1. 開一份 Google Sheets (可用你放歌單的同一份) → 擴充功能 → Apps Script
 * 2. 貼上這整份程式碼，存檔
 * 3. 左側「專案設定」→ 指令碼屬性 → 新增 HOST_KEY，值設成你自己的密碼 (主持人用)
 * 4. 右上「部署」→ 新增部署作業 → 類型選「網頁應用程式」
 *      執行身分: 我
 *      誰可以存取: 所有人
 * 5. 複製「網頁應用程式網址」(結尾是 /exec)，貼到 index.html 的 CONFIG.API_URL
 *
 * 之後如果修改了這份程式碼，要「部署 → 管理部署作業 → 編輯 → 新版本」才會生效。
 */

const SHEET_NAME = 'Requests';
const MAX_PENDING_PER_GUEST = 5;

function sheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET_NAME);
  if (!sh) {
    sh = ss.insertSheet(SHEET_NAME);
    sh.appendRow(['id', 'time', 'song_id', 'title', 'artist', 'guest', 'status']);
    sh.getRange('A:A').setNumberFormat('@');
    sh.getRange('C:C').setNumberFormat('@'); // 保留 song_id 開頭的 0
    sh.setFrozenRows(1);
  }
  return sh;
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function pending_() {
  const rows = sheet_().getDataRange().getValues();
  rows.shift();
  return rows
    .filter(r => r[6] === 'pending')
    .map(r => ({
      id: String(r[0]),
      t: new Date(r[1]).getTime(),
      song_id: String(r[2]),
      title: r[3],
      artist: r[4],
      guest: r[5],
    }));
}

// 取得目前排隊清單
function doGet() {
  return json_({ ok: true, items: pending_() });
}

// 新增 / 完成 / 移除
function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    const b = JSON.parse(e.postData.contents);
    const sh = sheet_();

    if (b.action === 'add') {
      const song_id = String(b.song_id || '').slice(0, 20);
      const title = String(b.title || '').slice(0, 100);
      const artist = String(b.artist || '').slice(0, 100);
      const guest = String(b.guest || '').trim().slice(0, 20) || '匿名';
      if (!song_id || !title) return json_({ ok: false, error: '資料不完整' });

      const items = pending_();
      if (items.some(i => i.song_id === song_id))
        return json_({ ok: false, error: '這首歌已經在排隊了' });
      if (items.filter(i => i.guest === guest).length >= MAX_PENDING_PER_GUEST)
        return json_({ ok: false, error: '你排隊的歌太多了，等唱完再點吧' });

      const id = Utilities.getUuid().slice(0, 8);
      sh.appendRow([id, new Date(), song_id, title, artist, guest, 'pending']);
      return json_({ ok: true, id: id, items: pending_() });
    }

    if (b.action === 'done' || b.action === 'remove') {
      const key = PropertiesService.getScriptProperties().getProperty('HOST_KEY');
      if (!key || b.key !== key) return json_({ ok: false, error: '主持人密碼錯誤' });
      const rows = sh.getDataRange().getValues();
      for (let i = 1; i < rows.length; i++) {
        if (String(rows[i][0]) === String(b.id) && rows[i][6] === 'pending') {
          sh.getRange(i + 1, 7).setValue(b.action === 'done' ? 'done' : 'removed');
          break;
        }
      }
      return json_({ ok: true, items: pending_() });
    }

    return json_({ ok: false, error: '未知的動作' });
  } catch (err) {
    return json_({ ok: false, error: String(err) });
  } finally {
    lock.releaseLock();
  }
}
