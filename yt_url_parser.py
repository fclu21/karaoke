#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YouTube 歌單批量解析工具
功能：
1. 讀取包含 YouTube 網址或波浪號格式的文字檔（預設 yt_url_raw.txt）
   - 純網址 / 網址 + Key: https://www.youtube.com/watch?v=vYOfb3lScas 男A調
   - 波浪號格式: 至少還有你~林憶蓮~男A調~伴奏~導唱丙 https://www.youtube.com/watch?v=vYOfb3lScas
2. 若已提供「歌名~歌手~Key...」，可直接解析出 (歌名, 歌手, Key)，並依網址補齊完整連結；若未提供則透過 YouTube oEmbed API 抓取標題與頻道名稱拆解
3. 將「已成功解析」的列從原始輸入檔移除，只留下尚未解析或失敗的列，方便分批補抓
4. 匯出為可直接匯入點歌網頁的 JSON 檔案（預設 yt_url_parsed.json），並與既有結果合併去重
"""

import csv
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path


NOISE_PATTERNS = [
    r"【[^】]*】",
    r"\[[^\]]*\]",
    r"（[^）]*(?:MV|KTV|歌詞|伴奏|純音樂|HD|4K|Official|Lyric|Audio|Live|翻唱|Cover)[^）]*）",
    r"\([^)]*(?:MV|KTV|歌詞|伴奏|純音樂|HD|4K|Official|Lyric|Audio|Live|翻唱|Cover)[^)]*\)",
    r"\b(?:Official\s+Music\s+Video|Official\s+Video|Official\s+Audio|Lyric\s+Video|Music\s+Video|HD|4K|1080p|MV|KTV)\b",
    r"(?:動態歌詞|純享版|完整版|高清|無損|伴奏版|卡拉OK|原版伴奏|消音伴奏)",
]


def extract_video_id(text: str) -> str | None:
    s = text.strip()
    if re.fullmatch(r"[a-zA-Z0-9_-]{11}", s):
        return s
    try:
        u = urllib.parse.urlparse(s)
        if "youtu.be" in u.netloc:
            vid = u.path.lstrip("/").split("/")[0]
            return vid if re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid) else None
        qs = urllib.parse.parse_qs(u.query)
        if "v" in qs and re.fullmatch(r"[a-zA-Z0-9_-]{11}", qs["v"][0]):
            return qs["v"][0]
        m = re.search(r"/(?:embed|shorts|live|v)/([a-zA-Z0-9_-]{11})", u.path)
        if m:
            return m.group(1)
    except Exception:
        pass
    m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/|live/)([a-zA-Z0-9_-]{11})", s)
    return m.group(1) if m else None


def parse_tilde_metadata(meta_str: str) -> tuple[str, str, str]:
    """
    解析類似: 至少還有你~林憶蓮~男A調~伴奏~導唱丙
    回傳 (title, artist, key)
    """
    segs = [p.strip() for p in meta_str.strip().split("~")]
    title = segs[0] if len(segs) > 0 else ""
    artist = segs[1] if len(segs) > 1 else ""
    key = segs[2] if len(segs) > 2 else ""
    return title, artist, key


def fetch_oembed(watch_url: str, timeout: float = 10.0) -> dict | None:
    api = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(watch_url, safe="")
    req = urllib.request.Request(
        api,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"  [警告] 無法取得資訊 ({watch_url}): {e}", file=sys.stderr)
        return None


def clean_title_text(raw_title: str) -> str:
    t = raw_title.strip()
    for pat in NOISE_PATTERNS:
        t = re.sub(pat, " ", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip(" -－—–|｜/／·•　")
    return t


def parse_song_and_artist(raw_title: str, author_name: str = "") -> tuple[str, str]:
    cleaned = clean_title_text(raw_title)
    author_clean = re.sub(r"\s*-\s*Topic$", "", author_name or "", flags=re.IGNORECASE).strip()

    m_book = re.search(r"《([^》]+)》", cleaned)
    if m_book:
        title = m_book.group(1).strip()
        rest = (cleaned[:m_book.start()] + " " + cleaned[m_book.end():]).strip(" -－—–|｜/／")
        artist = rest if rest else author_clean
        return title, artist

    parts = re.split(r"\s*[-－—–|｜/／]\s*", cleaned)
    parts = [p.strip() for p in parts if p.strip()]

    if len(parts) >= 2:
        p0, p1 = parts[0], parts[1]
        if author_clean:
            if author_clean.lower() in p0.lower() or p0.lower() in author_clean.lower():
                return p1, p0
            if author_clean.lower() in p1.lower() or p1.lower() in author_clean.lower():
                return p0, p1
        return p1, p0

    return cleaned, author_clean


def parse_input_line(line: str) -> dict | None:
    """
    解析輸入行，支援：
      1. 至少還有你~林憶蓮~男A調~伴奏~導唱丙 https://www.youtube.com/watch?v=vYOfb3lScas
      2. https://www.youtube.com/watch?v=vYOfb3lScas 男A調
      3. https://www.youtube.com/watch?v=vYOfb3lScas
    """
    m = re.search(r"(https?://\S+|youtu\.be/\S+|[a-zA-Z0-9_-]{11})(?:\s|$)", line.strip())
    if not m:
        return None
    raw_url = m.group(1).strip()
    vid = extract_video_id(raw_url)
    if not vid:
        return None

    watch_url = raw_url if raw_url.startswith("http") else f"https://www.youtube.com/watch?v={vid}"
    prefix = line[:m.start()].strip()
    trailing = line[m.end():].strip()

    title, artist, key_val = "", "", ""
    if "~" in prefix:
        title, artist, key_val = parse_tilde_metadata(prefix)
        if not key_val and trailing:
            key_val = trailing
    else:
        key_val = trailing

    return {
        "url": watch_url,
        "vid": vid,
        "title": title,
        "artist": artist,
        "key": key_val,
    }


def process_lines_fixed(lines: list[str], delay: float = 0.2) -> tuple[list[dict], list[str]]:
    """
    回傳 (parsed_records, remaining_raw_lines)。
    只有成功解析出有效歌名的列會從原始輸入檔移除；
    空白行、註解行、無效行或 oEmbed 抓取失敗的列會保留在 remaining_raw_lines。
    """
    results = []
    remaining_lines = []
    seen = set()

    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            remaining_lines.append(line)
            continue

        parsed = parse_input_line(stripped)
        if not parsed:
            print(f"[{idx}] 略過無效行（保留原列）: {stripped}")
            remaining_lines.append(line)
            continue

        vid = parsed["vid"]
        if vid in seen:
            print(f"[{idx}] 重複 Video ID（移除重複列）: {vid}")
            continue
        seen.add(vid)

        title = parsed["title"]
        artist = parsed["artist"]
        key_val = parsed["key"]
        watch_url = parsed["url"]
        success = False

        if not title:
            info = fetch_oembed(watch_url)
            if info and info.get("title"):
                raw_title = info.get("title", "")
                author = info.get("author_name", "")
                auto_title, auto_artist = parse_song_and_artist(raw_title, author)
                if auto_title:
                    title = auto_title
                    if not artist:
                        artist = auto_artist
                    success = True
                    print(f"[{idx}] {title} | {artist} | Key={key_val or '-'}  (oEmbed: {raw_title})")
            if not success:
                print(f"[{idx}] 抓取失敗，保留原列: {stripped}")
                remaining_lines.append(line)
            if delay > 0:
                time.sleep(delay)
        else:
            success = True
            print(f"[{idx}] {title} | {artist} | Key={key_val or '-'}  (波浪號解析)")

        if success:
            results.append({
                "title": title,
                "artist": artist,
                "url": watch_url,
                "key": key_val,
            })

    return results, remaining_lines


def load_existing_json(json_path: Path) -> list[dict]:
    if not json_path.exists():
        return []
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def merge_records(existing: list[dict], new_records: list[dict]) -> list[dict]:
    merged = []
    index_by_key = {}

    for item in existing:
        if not isinstance(item, dict):
            continue
        rec = {
            "title": str(item.get("title", "")).strip(),
            "artist": str(item.get("artist", "")).strip(),
            "url": str(item.get("url", "")).strip(),
            "key": str(item.get("key", "")).strip(),
        }
        vid = extract_video_id(rec["url"])
        key_id = vid or rec["url"]
        if key_id in index_by_key:
            merged[index_by_key[key_id]] = rec
        else:
            index_by_key[key_id] = len(merged)
            merged.append(rec)

    for item in new_records:
        rec = {
            "title": str(item.get("title", "")).strip(),
            "artist": str(item.get("artist", "")).strip(),
            "url": str(item.get("url", "")).strip(),
            "key": str(item.get("key", "")).strip(),
        }
        vid = extract_video_id(rec["url"])
        key_id = vid or rec["url"]
        if key_id in index_by_key:
            merged[index_by_key[key_id]] = rec
        else:
            index_by_key[key_id] = len(merged)
            merged.append(rec)

    return merged


def write_remaining_raw_lines(input_path: Path, remaining_lines: list[str]) -> None:
    if remaining_lines:
        content = "\n".join(remaining_lines) + "\n"
    else:
        content = ""
    input_path.write_text(content, encoding="utf-8")


def export_files(records: list[dict], csv_path: Path, json_path: Path) -> None:
    # with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
    #     writer = csv.DictWriter(f, fieldnames=["title", "artist", "url", "key"])
    #     writer.writeheader()
    #     writer.writerows(records)

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


def main():
    input_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("yt_url_raw.txt")
    if not input_path.exists():
        print(f"找不到檔案: {input_path}", file=sys.stderr)
        sys.exit(1)

    lines = input_path.read_text(encoding="utf-8-sig").splitlines()
    new_records, remaining_lines = process_lines_fixed(lines)

    out_csv = input_path.with_name(input_path.stem + "_parsed.csv")
    out_json = input_path.with_name("yt_url_parsed.json")

    combined_records = merge_records(load_existing_json(out_json), new_records)
    export_files(combined_records, out_csv, out_json)
    write_remaining_raw_lines(input_path, remaining_lines)

    remaining_songs = sum(
        1 for l in remaining_lines if l.strip() and not l.strip().startswith("#")
    )
    print(
        f"\n完成！本次成功解析 {len(new_records)} 首（累計 {len(combined_records)} 首），"
        f"已從 {input_path.name} 移除成功列，剩餘 {remaining_songs} 列待處理。"
        f"\n已輸出：\n- {out_json}"
    )


if __name__ == "__main__":
    main()