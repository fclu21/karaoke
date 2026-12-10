#!/usr/bin/env python
"""
歌單主資料庫 (SQLite) 管理工具。

流程:  Google Sheets → CSV → songs.db (你的主資料庫) → songs.json (給網頁)

用法:
    python songs_db.py import songs.csv            # 匯入/更新 (依 song_id 新增或覆蓋)
    python songs_db.py import songs.csv --sync     # 同上，且刪除 CSV 裡已不存在的歌
    python songs_db.py export -o songs.json        # 從資料庫輸出給網頁用的 JSON
    python songs_db.py from-json songs.json        # 反向：用 songs.json 還原/重建資料庫
    python songs_db.py search 周杰倫 晴天           # 命令列查詢 (支援拼音縮寫)
    python songs_db.py stats                       # 統計

資料庫預設是同資料夾的 songs.db，可用 --db 指定。
在你自己的 Python 程式裡直接用:
    import sqlite3; con = sqlite3.connect("songs.db")
    con.execute("SELECT * FROM songs WHERE artist LIKE ?", ("%周杰倫%",))
"""
import argparse
import json
import sqlite3
import sys
from datetime import datetime

from build_songs import clean, dump_json, initials, read_rows

SCHEMA = """
CREATE TABLE IF NOT EXISTS songs (
    song_id    TEXT PRIMARY KEY,
    title      TEXT NOT NULL,
    artist     TEXT NOT NULL DEFAULT '',
    lang       TEXT NOT NULL DEFAULT '',
    media_type TEXT NOT NULL DEFAULT '',
    py         TEXT NOT NULL DEFAULT '',   -- 歌名+歌手 拼音首字母
    zy         TEXT NOT NULL DEFAULT '',   -- 歌名+歌手 注音首符號
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_songs_artist ON songs(artist);
CREATE INDEX IF NOT EXISTS idx_songs_lang   ON songs(lang);
"""


def connect(path):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def cmd_import(a):
    con = connect(a.db)
    now = datetime.now().isoformat(timespec="seconds")
    existing = {r[0]: r[1:] for r in con.execute(
        "SELECT song_id, title, artist, lang, media_type FROM songs")}
    added = updated = same = skipped = 0
    seen = set()
    for row in read_rows(a.input):
        sid, title = clean(row["song_id"]), clean(row["title"])
        artist, lang, media = clean(row["artist"]), clean(row["lang"]), clean(row["media_type"])
        if not sid or not title or sid in seen:
            skipped += 1
            continue
        seen.add(sid)
        new = (title, artist, lang, media)
        if sid in existing:
            if existing[sid] == new:
                same += 1
                continue
            updated += 1
        else:
            added += 1
        py, zy = initials(title + " " + artist)
        con.execute(
            """INSERT INTO songs (song_id,title,artist,lang,media_type,py,zy,updated_at)
               VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(song_id) DO UPDATE SET title=excluded.title, artist=excluded.artist,
               lang=excluded.lang, media_type=excluded.media_type, py=excluded.py, zy=excluded.zy,
               updated_at=excluded.updated_at""",
            (sid, title, artist, lang, media, py, zy, now))
    removed = 0
    if a.sync:
        gone = [(s,) for s in existing if s not in seen]
        con.executemany("DELETE FROM songs WHERE song_id=?", gone)
        removed = len(gone)
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
    print(f"新增 {added}、更新 {updated}、未變 {same}、略過 {skipped}、刪除 {removed}；資料庫共 {total} 首")
    if not a.sync and existing:
        print("提示: 加 --sync 可刪除 CSV 中已不存在的歌")


def cmd_export(a):
    con = connect(a.db)
    rows = con.execute(
        "SELECT song_id,title,artist,lang,media_type,py,zy FROM songs ORDER BY song_id").fetchall()
    dump_json([list(r) for r in rows], a.output)


def cmd_from_json(a):
    """用 songs.json 重建資料庫 (資料庫遺失時使用)。"""
    d = json.load(open(a.input, encoding="utf-8"))
    if d.get("f") != ["id", "title", "artist", "lang", "media", "py", "zy"]:
        sys.exit(f"不認得的 JSON 欄位格式: {d.get('f')}")
    con = connect(a.db)
    now = datetime.now().isoformat(timespec="seconds")
    before = con.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
    con.executemany(
        """INSERT INTO songs (song_id,title,artist,lang,media_type,py,zy,updated_at)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(song_id) DO UPDATE SET title=excluded.title, artist=excluded.artist,
           lang=excluded.lang, media_type=excluded.media_type, py=excluded.py, zy=excluded.zy,
           updated_at=excluded.updated_at""",
        [(r[0], r[1], r[2], r[3], r[4], r[5], r[6], now) for r in d["s"]])
    con.commit()
    total = con.execute("SELECT COUNT(*) FROM songs").fetchone()[0]
    print(f"已從 {a.input} 還原 {len(d['s'])} 首 (資料庫原有 {before} 首，現共 {total} 首)")


def cmd_search(a):
    con = connect(a.db)
    where, args = [], []
    for kw in a.keywords:
        like = f"%{kw}%"
        where.append("(song_id=? OR title LIKE ? OR artist LIKE ? OR lower(py) LIKE ? OR zy LIKE ?)")
        args += [kw, like, like, f"%{kw.lower()}%", like]
    rows = con.execute(
        f"SELECT song_id,title,artist,lang,media_type FROM songs WHERE {' AND '.join(where)} "
        f"ORDER BY artist,title LIMIT ?", args + [a.limit]).fetchall()
    for r in rows:
        print("\t".join(r))
    print(f"-- {len(rows)} 筆 (最多顯示 {a.limit})")


def cmd_stats(a):
    con = connect(a.db)
    print("總數:", con.execute("SELECT COUNT(*) FROM songs").fetchone()[0])
    print("依 lang:", con.execute(
        "SELECT lang, COUNT(*) FROM songs GROUP BY lang ORDER BY 2 DESC").fetchall())
    print("依 media_type:", con.execute(
        "SELECT media_type, COUNT(*) FROM songs GROUP BY media_type ORDER BY 2 DESC").fetchall())
    print("歌曲最多的歌手:", con.execute(
        "SELECT artist, COUNT(*) FROM songs GROUP BY artist ORDER BY 2 DESC LIMIT 10").fetchall())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="songs.db")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("import"); p.add_argument("input"); p.add_argument("--sync", action="store_true")
    p.set_defaults(fn=cmd_import)
    p = sub.add_parser("export"); p.add_argument("-o", "--output", default="songs.json")
    p.set_defaults(fn=cmd_export)
    p = sub.add_parser("from-json"); p.add_argument("input", nargs="?", default="songs.json")
    p.set_defaults(fn=cmd_from_json)
    p = sub.add_parser("search"); p.add_argument("keywords", nargs="+"); p.add_argument("-n", "--limit", type=int, default=30)
    p.set_defaults(fn=cmd_search)
    p = sub.add_parser("stats"); p.set_defaults(fn=cmd_stats)

    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
