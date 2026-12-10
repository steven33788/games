import json
import os
import re
from urllib.parse import urlparse, parse_qs
import yt_dlp

# 在這裡貼上你要新加入的「單曲網址」或「播放清單網址」
NEW_URLS = [
    "https://music.youtube.com/watch?v=pthz7n9uc-s&list=OLAK5uy_mQW8PwwKgdj7fb2Dn4JRbkReimzqahM0c",
]

SONGS_FILE = "songs.js"
FETCH_LIMIT_PER_RUN = 30  # 單次執行抓歌上限 80 首（不限制題庫總數）

def clean_youtube_url(url):
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    if "v" in qs and "list" not in qs:
        return f"https://www.youtube.com/watch?v={qs['v'][0]}"
    return url

def load_existing_songs(filepath):
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read().strip()
    json_str = re.sub(r"^export\s+const\s+SONGS\s*=\s*", "", content)
    json_str = re.sub(r";\s*$", "", json_str)
    # 自動移除物件或陣列結尾多餘的逗號 (Trailing Comma)，避免 json.loads 報錯
    json_str = re.sub(r",\s*([\]}])", r"\1", json_str)
    return json.loads(json_str)

# 1. 讀取所有現有題庫（不限總數）
existing_songs = load_existing_songs(SONGS_FILE)
seen_yt_ids = {s["ytId"] for s in existing_songs}
print(f"目前題庫已有 {len(existing_songs)} 首歌，本次最多抓取 {FETCH_LIMIT_PER_RUN} 首新歌…")

ydl_opts = {
    "extract_flat": False,
    "quiet": True,
    "ignoreerrors": True,
    "noplaylist": False,
}

added_count = 0

with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    for raw_url in NEW_URLS:
        if added_count >= FETCH_LIMIT_PER_RUN:
            break

        target_url = clean_youtube_url(raw_url)
        info = ydl.extract_info(target_url, download=False)
        if not info:
            continue

        entries = info["entries"] if "entries" in info else [info]

        for entry in entries:
            if added_count >= FETCH_LIMIT_PER_RUN:
                print(f"本次已抓滿 {FETCH_LIMIT_PER_RUN} 首新歌上限，自動停止抓取！")
                break

            if not entry:
                continue
            yt_id = entry.get("id")
            if not yt_id or yt_id in seen_yt_ids:
                print(f"  [略過-已存在] {entry.get('title')}")
                continue
            if not entry.get("playable_in_embed", True):
                print(f"  [略過-禁止嵌入] {entry.get('title')}")
                continue

            seen_yt_ids.add(yt_id)
            raw_title = entry.get("title", "")
            parts = re.split(r"\s*[-–—]\s*", raw_title, maxsplit=1)
            artist = parts[0].strip() if len(parts) == 2 else entry.get("uploader", "未知歌手").replace(" - Topic", "").strip()
            title = parts[1].strip() if len(parts) == 2 else raw_title.strip()
            title = re.sub(r"[\(\[【（].*?[\)\]】）]", "", title).strip()

            chorus_start = 60
            heatmap = entry.get("heatmap")
            if heatmap:
                valid = [b for b in heatmap if b.get("start_time", 0) >= 15]
                if valid:
                    chorus_start = int(max(valid, key=lambda x: x.get("value", 0)).get("start_time", 60))

            new_id = f"yt_{len(existing_songs) + 1:04d}"
            existing_songs.append({
                "id": new_id,
                "title": title,
                "artist": artist,
                "ytId": yt_id,
                "start": chorus_start
            })
            added_count += 1
            print(f"  [新增 {added_count}/{FETCH_LIMIT_PER_RUN}] {artist} - {title} (副歌 {chorus_start}s)")

# 2. 寫回 songs.js（保留全部舊歌 + 附加本次新抓到的歌）
with open(SONGS_FILE, "w", encoding="utf-8") as f:
    f.write("export const SONGS = " + json.dumps(existing_songs, ensure_ascii=False, indent=2) + ";\n")

print(f"\n更新完成！本次新增 {added_count} 首，題庫目前總計 {len(existing_songs)} 首歌。")