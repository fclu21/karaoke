#!/usr/bin/env python3
"""
把從 Google Sheets 匯出的歌單 (CSV 或 TSV) 轉成精簡的 songs.json。

用法:
    python3 build_songs.py songs.csv            # 輸出 songs.json
    python3 build_songs.py songs.csv -o web/songs.json

Sheets 匯出方式: 檔案 → 下載 → 逗號分隔值 (.csv)
必要欄位: song_id, title, artist, lang, media_type

安裝:  pip install pypinyin
"""
import argparse
import csv
import gzip
import json
import sys
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path

try:
    from pypinyin import Style, lazy_pinyin
except ImportError:
    sys.exit("請先安裝: pip install pypinyin")

FIELDS = ["song_id", "title", "artist", "lang", "media_type"]


def clean(s):
    return unicodedata.normalize("NFKC", s or "").strip()


def is_han(ch):
    return "一" <= ch <= "鿿" or "㐀" <= ch <= "䶿"


@lru_cache(maxsize=None)
def char_keys(ch):
    """回傳 (拼音首字母, 注音首符號)。非漢字則原字元小寫。"""
    if is_han(ch):
        py = lazy_pinyin(ch, style=Style.FIRST_LETTER)[0]
        zy = lazy_pinyin(ch, style=Style.BOPOMOFO)[0][:1]
        return py.lower(), zy
    if ch.isalnum():
        return ch.lower(), ""
    return "", ""


def initials(text):
    py, zy = [], []
    for ch in text:
        p, z = char_keys(ch)
        py.append(p)
        zy.append(z)
    return "".join(py), "".join(zy)


def read_rows(path):
    raw = Path(path).read_text(encoding="utf-8-sig")
    first = raw.splitlines()[0] if raw else ""
    delim = "\t" if "\t" in first else ","
    reader = csv.DictReader(raw.splitlines(), delimiter=delim)
    reader.fieldnames = [clean(h).lower() for h in (reader.fieldnames or [])]
    missing = [f for f in FIELDS if f not in reader.fieldnames]
    if missing:
        sys.exit(f"找不到欄位: {missing}；目前欄位: {reader.fieldnames}")
    return reader


def dump_json(songs, output):
    """songs: [[id, title, artist, lang, media, py, zy], ...] → songs.json"""
    data = {
        "v": datetime.now().strftime("%Y%m%d%H%M"),
        "n": len(songs),
        "f": ["id", "title", "artist", "lang", "media", "py", "zy"],
        "s": songs,
    }
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    out.write_bytes(blob)
    print(f"完成: {len(songs)} 首 → {out}")
    print(f"檔案大小 {len(blob)/1024:.0f} KB，gzip 後約 {len(gzip.compress(blob))/1024:.0f} KB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--output", default="songs.json")
    args = ap.parse_args()

    songs, seen, dup, skipped = [], set(), 0, 0
    for row in read_rows(args.input):
        sid = clean(row["song_id"])
        title = clean(row["title"])
        artist = clean(row["artist"])
        if not sid or not title:
            skipped += 1
            continue
        if sid in seen:
            dup += 1
            continue
        seen.add(sid)
        # 歌名 + 歌手一起產生縮寫，搜尋時可混打 (例: "zjl 晴天")
        py, zy = initials(title + " " + artist)
        songs.append([sid, title, artist, clean(row["lang"]), clean(row["media_type"]), py, zy])

    dump_json(songs, args.output)
    if dup:
        print(f"注意: 有 {dup} 筆 song_id 重複，已略過")
    if skipped:
        print(f"注意: 有 {skipped} 筆缺少 song_id 或 title，已略過")


if __name__ == "__main__":
    main()
