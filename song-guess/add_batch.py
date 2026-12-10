import json
import os
import re
from urllib.parse import parse_qs, urlparse
import yt_dlp

SONGS_FILE = "songs.js"

# 格式：("歌手", "歌名") 或 ("歌手", "歌名", "指定YouTube網址")
BATCH_SONGS = [
    ("八三夭", "翻白眼"),
    ("五月天", "終結孤單"),
    ("五月天", "孫悟空"),
    ("王心凌", "從未到過的地方"),
]


def extract_yt_id(url: str) -> str | None:
    url = url.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    parsed = urlparse(url)
    if parsed.hostname in ("youtu.be", "www.youtu.be"):
        return parsed.path.lstrip("/").split("/")[0]
    if parsed.hostname and "youtube.com" in parsed.hostname:
        if parsed.path == "/watch":
            return parse_qs(parsed.query).get("v", [None])[0]
        for prefix in ("/shorts/", "/embed/", "/v/"):
            if parsed.path.startswith(prefix):
                return parsed.path[len(prefix):].split("/")[0]
    return None


def load_songs(filepath: str) -> list[dict]:
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read().strip()
    content = re.sub(r"^export\s+const\s+SONGS\s*=\s*", "", content)
    content = re.sub(r";\s*$", "", content)
    content = re.sub(r",\s*([\]}])", r"\1", content)
    return json.loads(content) if content else []


def save_songs(filepath: str, songs: list[dict]) -> None:
    cleaned = [
        {
            "id": f"yt_{idx:04d}",
            "title": item["title"],
            "artist": item["artist"],
            "ytId": item["ytId"],
            "start": int(item["start"]),
        }
        for idx, item in enumerate(songs, start=1)
    ]
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("export const SONGS = " + json.dumps(cleaned, ensure_ascii=False, indent=2) + ";\n")


def fetch_yt(artist: str, title: str, url: str | None = None) -> tuple[str | None, int, str]:
    ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    target = f"https://www.youtube.com/watch?v={extract_yt_id(url)}" if url else f"ytsearch1:{artist} {title} Official MV"
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target, download=False)
            if "entries" in info:
                entries = [e for e in info["entries"] if e]
                if not entries:
                    return None, 60, ""
                info = entries[0]

            yt_id = info.get("id")
            yt_title = info.get("title", "")
            duration = info.get("duration") or 0
            heatmap = info.get("heatmap")

            best_start = 60
            if heatmap:
                valid = [
                    p for p in heatmap
                    if p.get("start_time", 0) >= 15
                    and (duration == 0 or p.get("start_time", 0) <= duration - 20)
                ]
                if valid:
                    best_start = int(max(valid, key=lambda x: x.get("value", 0))["start_time"])
            elif duration > 40:
                best_start = max(15, min(60, int(duration * 0.25)))

            return yt_id, best_start, yt_title
    except Exception as e:
        print(f"⚠️  擷取失敗 ({artist} - {title})：{e}")
        return None, 60, ""


def insert_by_artist(songs: list[dict], new_item: dict) -> None:
    last_idx = max((i for i, s in enumerate(songs) if s["artist"] == new_item["artist"]), default=-1)
    if last_idx != -1:
        songs.insert(last_idx + 1, new_item)
    else:
        songs.append(new_item)


def main():
    songs = load_songs(SONGS_FILE)
    for entry in BATCH_SONGS:
        artist, title = entry[0], entry[1]
        custom_url = entry[2] if len(entry) > 2 else None

        existing = next((s for s in songs if s["artist"] == artist and s["title"] == title), None)
        if existing and not custom_url:
            print(f"⏭️  已存在，跳過：{artist} - {title}")
            continue

        yt_id, start, yt_title = fetch_yt(artist, title, custom_url)
        if not yt_id:
            continue

        if existing:
            existing["ytId"] = yt_id
            existing["start"] = start
            print(f"🔄 已覆蓋：{artist} - {title} -> [{yt_title}] (https://youtu.be/{yt_id} | {start}s)")
        else:
            insert_by_artist(songs, {"title": title, "artist": artist, "ytId": yt_id, "start": start})
            print(f"✅ 已新增：{artist} - {title} -> [{yt_title}] (https://youtu.be/{yt_id} | {start}s)")

    save_songs(SONGS_FILE, songs)
    print(f"\n完成！目前總計 {len(songs)} 首歌。")


if __name__ == "__main__":
    main()