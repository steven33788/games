import json
import os
import re
from urllib.parse import parse_qs, urlparse

try:
    import yt_dlp
    HAS_YTDLP = True
except ImportError:
    HAS_YTDLP = False

SONGS_FILE = "songs.js"


def extract_yt_id(text: str) -> str | None:
    """從各種 YouTube 網址或純 ID 中提取 11 碼影片 ID"""
    text = text.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", text):
        return text

    parsed = urlparse(text)
    if parsed.hostname in ("youtu.be", "www.youtu.be"):
        vid = parsed.path.lstrip("/").split("/")[0]
        return vid if len(vid) == 11 else None

    if parsed.hostname and "youtube.com" in parsed.hostname:
        if parsed.path == "/watch":
            vid = parse_qs(parsed.query).get("v", [None])[0]
            return vid if vid and len(vid) == 11 else None
        for prefix in ("/shorts/", "/embed/", "/v/"):
            if parsed.path.startswith(prefix):
                vid = parsed.path[len(prefix):].split("/")[0]
                return vid if len(vid) == 11 else None
    return None


def parse_start_seconds(val: str) -> int | None:
    """支援輸入純秒數（如 75）或 分:秒（如 1:15）"""
    val = val.strip()
    if not val:
        return None
    if ":" in val:
        parts = val.split(":")
        try:
            if len(parts) == 2:
                return int(parts[0]) * 60 + int(parts[1])
            if len(parts) == 3:
                return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        except ValueError:
            return None
    try:
        return max(0, int(val))
    except ValueError:
        return None


def fetch_video_info(query_or_url: str) -> tuple[str | None, int]:
    """透過 yt-dlp 取得 ytId 與重播熱度最高點（副歌秒數）"""
    if not HAS_YTDLP:
        return None, 60

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query_or_url, download=False)
            if "entries" in info:
                entries = [e for e in info["entries"] if e]
                if not entries:
                    return None, 60
                info = entries[0]

            yt_id = info.get("id")
            duration = info.get("duration") or 0
            heatmap = info.get("heatmap")

            # 優先取 YouTube 熱度圖峰值（排除前 15 秒片頭）
            best_start = 60
            if heatmap:
                valid_points = [
                    p for p in heatmap
                    if p.get("start_time", 0) >= 15
                    and (duration == 0 or p.get("start_time", 0) <= duration - 20)
                ]
                if valid_points:
                    peak = max(valid_points, key=lambda x: x.get("value", 0))
                    best_start = int(peak["start_time"])
            elif duration > 40:
                best_start = max(15, min(60, int(duration * 0.25)))

            return yt_id, best_start
    except Exception as e:
        print(f"⚠️  yt-dlp 擷取失敗：{e}")
        return None, 60


def load_songs(filepath: str) -> list[dict]:
    if not os.path.exists(filepath):
        return []
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read().strip()

    # 剝除 export const SONGS = 與結尾分號
    content = re.sub(r"^export\s+const\s+SONGS\s*=\s*", "", content)
    content = re.sub(r";\s*$", "", content)
    # 清除尾隨逗號避免 JSONDecodeError
    content = re.sub(r",\s*([\]}])", r"\1", content)

    if not content:
        return []
    return json.loads(content)


def save_songs(filepath: str, songs: list[dict]) -> None:
    # 重新連貫編號 yt_0001 ~ yt_XXXX
    cleaned = []
    for idx, item in enumerate(songs, start=1):
        cleaned.append({
            "id": f"yt_{idx:04d}",
            "title": item["title"],
            "artist": item["artist"],
            "ytId": item["ytId"],
            "start": int(item["start"]),
        })

    js_output = "export const SONGS = " + json.dumps(cleaned, ensure_ascii=False, indent=2) + ";\n"
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(js_output)


def main():
    songs = load_songs(SONGS_FILE)
    print(f"已載入 {SONGS_FILE}，目前共有 {len(songs)} 首歌。")
    if not HAS_YTDLP:
        print("提示：未偵測到 yt-dlp，將僅支援手動貼上 YouTube 網址與秒數（可執行 pip install yt-dlp 啟用自動搜尋）。")

    while True:
        print("\n" + "-" * 40)
        title = input("請輸入【歌名】（直接按 Enter 結束並存檔）：").strip()
        if not title:
            break

        artist = input("請輸入【歌手】（需與題庫分類一致，如 周杰倫）：").strip()
        if not artist:
            print("❌ 歌手不能為空，請重新輸入。")
            continue

        raw_yt = input("請貼上【YouTube 網址或 ID】（留空則自動搜尋）：").strip()
        raw_start = input("請輸入【開始秒數】（支援 75 或 1:15，留空自動抓副歌）：").strip()

        manual_start = parse_start_seconds(raw_start)
        yt_id = extract_yt_id(raw_yt) if raw_yt else None
        auto_start = 60

        if yt_id:
            if manual_start is None and HAS_YTDLP:
                print("🔍 正在讀取影片副歌熱度位置...")
                _, auto_start = fetch_video_info(f"https://www.youtube.com/watch?v={yt_id}")
        else:
            if not HAS_YTDLP:
                print("❌ 未安裝 yt-dlp，請直接貼上 YouTube 網址或 ID。")
                continue
            search_query = f"ytsearch1:{artist} {title} Official MV"
            print(f"🔍 正在搜尋：{artist} - {title} ...")
            yt_id, auto_start = fetch_video_info(search_query)

        if not yt_id:
            print("❌ 找不到有效的 YouTube 影片，請改用手動貼上網址再試一次。")
            continue

        final_start = manual_start if manual_start is not None else auto_start

        # 檢查重複（相同 ytId 或相同 歌手+歌名）
        dup = next(
            (s for s in songs if s["ytId"] == yt_id or (s["artist"] == artist and s["title"] == title)),
            None,
        )
        if dup:
            overwrite = input(
                f"⚠️  題庫已有相同歌曲：【{dup['artist']} - {dup['title']}】(ytId: {dup['ytId']}, start: {dup['start']}s)，要覆蓋更新嗎？(y/N)："
            ).strip().lower()
            if overwrite == "y":
                dup["title"] = title
                dup["artist"] = artist
                dup["ytId"] = yt_id
                dup["start"] = final_start
                save_songs(SONGS_FILE, songs)
                print(f"✅ 已更新：{artist} - {title}（ytId: {yt_id}，起始：{final_start} 秒）")
            else:
                print("⏭️  已跳過。")
            continue

        songs.append({
            "title": title,
            "artist": artist,
            "ytId": yt_id,
            "start": final_start,
        })
        save_songs(SONGS_FILE, songs)
        print(f"✅ 已新增：{artist} - {title}（ytId: {yt_id}，起始：{final_start} 秒，目前總數：{len(songs)} 首）")

    print(f"\n完成！{SONGS_FILE} 目前總計 {len(songs)} 首歌。")


if __name__ == "__main__":
    main()