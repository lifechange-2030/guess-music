# 곡 후보 목록(seed.csv)마다 YouTube 공식 음원(Topic) 영상을 찾아 게임용 songs.json을 만드는 스크립트
"""
사용법: .venv/Scripts/python tools/build_catalog.py

YouTube Music 노래 검색은 로그인 없이는 결과가 비어서, 앨범 검색 → 앨범의 YouTube 재생목록
(OLAK5uy_...) → 재생목록 페이지에서 영상 ID를 읽는 순서로 찾는다.
네트워크 결과는 data/cache/에 저장해 다시 실행할 때 재사용한다.
"""
import csv
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from ytmusicapi import YTMusic

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"
CACHE.mkdir(exist_ok=True)

BAD_WORDS = ["live", "remix", "inst", "karaoke", "acoustic", "ver.", "version", "mr", "piano",
             "cover", "sped up", "sped-up", "slowed", "remake", "mix", "edit", "remode", "rem/x",
             "mash up", "mashup", "demo", "dome", "tour", "concert", "medley", "acapella", "a cappella",
             "orchestra", "dub", "versión", "japanese", "jp ver", "english ver", "chinese",
             "멜로디", "연주", "라이브", "리믹스", "리메이크", "콘서트"]

yt = YTMusic(language="ko", location="KR")

# 브라우저 플레이어에서 오류 101·150(외부 재생 금지)이 난 영상. 서버에서는 판별이 안 돼서 브라우저 검사 결과를 적어 둔다
BLOCKED_FILE = DATA / "blocked.txt"
BLOCKED = set(BLOCKED_FILE.read_text(encoding="utf-8").split()) if BLOCKED_FILE.exists() else set()


def norm(s):
    """비교용: 소문자, 글자·숫자·한글만 남김."""
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


def variants(s):
    """비교할 형태들: 전체, 괄호 뺀 것, 괄호 안, 한글만·영문만 ('Hug 포옹' → hug, 포옹)."""
    # 피처링·프로듀서 괄호는 곡마다 겹칠 수 있어 비교에서 뺀다 ('(Prod. GroovyRoom)'이 다른 곡과 맞던 문제)
    s = re.sub(r"\s*[\(\[](?:feat|ft|prod|with)\b[^\)\]]*[\)\]]", "", s, flags=re.I)
    out = {norm(s), norm(re.sub(r"\s*[\(\[].*?[\)\]]", "", s))}
    out |= {norm(x) for x in re.findall(r"[\(\[](.*?)[\)\]]", s)}
    ko = re.sub(r"[^가-힣]", "", s)
    en = re.sub(r"[^0-9a-z]", "", s.lower())
    if len(ko) >= 2 and len(en) >= 2:
        out |= {ko, en}
    return {v for v in out if v}


def cached(name, fn):
    # 한글이 '_'로 바뀌어 서로 다른 검색어가 같은 파일을 쓰지 않도록 해시를 붙인다
    digest = hashlib.md5(name.encode("utf-8")).hexdigest()[:12]
    path = CACHE / (re.sub(r"[^0-9A-Za-z_-]", "_", name)[:60] + "_" + digest + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    value = fn()
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.3)
    return value


def http_get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ko-KR,ko"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8")


def playlist_items(pid):
    """앨범 재생목록 페이지에서 (영상 ID, 제목) 목록을 읽는다."""
    def fetch():
        html = http_get(f"https://www.youtube.com/playlist?list={pid}")
        m = re.search(r"var ytInitialData = (\{.*?\});</script>", html)
        if not m:
            return []
        out = []

        def walk(o):
            if isinstance(o, dict):
                if "lockupViewModel" in o:
                    v = o["lockupViewModel"]
                    title = v.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title", {}).get("content", "")
                    if v.get("contentId"):
                        out.append([v["contentId"], title])
                elif "playlistVideoRenderer" in o:
                    v = o["playlistVideoRenderer"]
                    out.append([v["videoId"], "".join(r["text"] for r in v["title"].get("runs", []))])
                for x in o.values():
                    walk(x)
            elif isinstance(o, list):
                for x in o:
                    walk(x)
        walk(json.loads(m.group(1)))
        return out
    return cached(f"pl_{pid}", fetch)


def oembed(video_id):
    def fetch():
        try:
            d = json.loads(http_get(f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"))
            return {"ok": True, "author": d.get("author_name", ""), "title": d.get("title", "")}
        except Exception as e:  # 401/403: 외부 재생 금지, 404: 없음
            return {"ok": False, "error": str(e)}
    return cached(f"oe_{video_id}", fetch)


def name_forms(name):
    """'김건모 (Kim Gun Mo)' → {김건모kimgunmo, 김건모, kimgunmo}, '쿨 Cool' → {쿨cool, 쿨, cool}."""
    forms = {norm(name), norm(re.sub(r"\(.*?\)", "", name))}
    forms |= {norm(x) for x in re.findall(r"\((.*?)\)", name)}
    # '쿨 Cool'처럼 한글 이름과 영어 이름이 나란히 있을 때만 나눈다 ('Hot Candy Idols'의 Hot은 나누지 않음)
    parts = name.split()
    if len(parts) == 2 and bool(re.search(r"[가-힣]", parts[0])) != bool(re.search(r"[가-힣]", parts[1])):
        forms |= {norm(x) for x in parts}
    return {f for f in forms if f}


def artist_matches(names, artist, aliases):
    """앨범 가수 이름이 우리 가수 이름·별칭과 정확히 같아야 한다 (H.O.T. ≠ Hot Candy Idols)."""
    keys = {norm(a) for a in [artist, *aliases] if norm(a)}
    return any(name_forms(n) & keys for n in names)


def has_bad_word(s, allowed):
    """영어 단어는 단어 단위로 본다 ('deliver'의 live, 'Hammer'의 mr 같은 오탐 방지)."""
    low = s.lower()
    for w in BAD_WORDS:
        if w in allowed:
            continue
        pat = re.escape(w) if re.search(r"[가-힣]", w) else r"(?<![a-z])" + re.escape(w) + r"(?![a-z])"
        if re.search(pat, low):
            return True
    return False


def title_tier(track_title, targets):
    """제목이 얼마나 잘 맞는지. 1: 전체가 같음, 2: 변형 중 하나가 같음, 3: 앞이나 뒤가 겹침, None: 안 맞음."""
    if norm(track_title) in targets:
        return 1
    tv = variants(track_title)
    if tv & targets:
        return 2
    for g in targets:
        for v in tv:
            short, long_ = sorted((g, v), key=len)
            if len(short) >= 4 and short != long_ and (long_.startswith(short) or long_.endswith(short)):
                return 3
    return None


def find_track(tracks, targets, allowed, tier, artist=None, aliases=()):
    """앨범 트랙 중 제목이 정확히 이 등급으로 맞는 것의 번호.
    트랙에 가수 정보가 있으면 우리 가수와도 맞아야 한다 (다른 가수의 커버·콜라보 방지)."""
    for i, t in enumerate(tracks):
        if has_bad_word(t["title"], allowed):
            continue
        t_artists = [a["name"] for a in t.get("artists") or []]
        if artist and t_artists and not artist_matches(t_artists, artist, aliases):
            continue
        if title_tier(t["title"], targets) == tier:
            return i
    return None


def artist_albums(artist, aliases):
    """가수 페이지의 앨범·싱글 전체 목록 (browseId, title)."""
    def fetch():
        found = yt.search(artist, filter="artists", limit=5)
        keys = {norm(a) for a in [artist, *aliases] if norm(a)}
        hit = next((a for a in found if name_forms(a.get("artist", "")) & keys), None)
        if not hit:
            return []
        page = yt.get_artist(hit["browseId"])
        out = []
        for kind in ("albums", "singles"):
            sec = page.get(kind) or {}
            items = sec.get("results") or []
            if sec.get("browseId") and sec.get("params"):
                try:
                    items = yt.get_artist_albums(sec["browseId"], sec["params"])
                except Exception:
                    pass
            out += [{"browseId": x["browseId"], "title": x.get("title", "")} for x in items if x.get("browseId")]
        return out
    return cached(f"artist_{artist}", fetch)


def find_song(song, artist_aliases):
    artist = re.split(r"\s*&\s*", song["artist"])[0]
    base_title = re.sub(r"\s*\((feat|with|prod)[^)]*\)", "", song["title"], flags=re.I)
    targets = set()
    for t in [song["title"], base_title, *song["title_aliases"]]:
        targets |= variants(t)
    allowed = {w for w in BAD_WORDS if w in song["title"].lower()}

    query = f"{artist} {base_title}"
    albums = cached(f"search_{query}", lambda: yt.search(query, filter="albums", limit=10))
    candidates = [al for al in albums[:8]
                  if artist_matches([a["name"] for a in al.get("artists") or []], artist, artist_aliases)]
    # 검색에 안 걸리면 가수의 전체 앨범·싱글 목록에서 찾는다 (제목이 비슷한 앨범 먼저)
    seen = {al["browseId"] for al in candidates}
    extra = [al for al in artist_albums(artist, artist_aliases) if al["browseId"] not in seen]
    extra.sort(key=lambda al: not any(g in norm(al.get("title", "")) for g in targets if len(g) >= 2))
    candidates += extra[:40]

    # 모든 후보 앨범에서 잘 맞는 등급부터 찾는다. 같은 등급이면 가수 본인 Topic 채널을 우선한다
    for tier in (1, 2, 3):
        fallback = None
        for al in candidates:
            names = [a["name"] for a in al.get("artists") or []] or [artist]
            if has_bad_word(al.get("title", ""), allowed):
                continue
            album = cached(f"album_{al['browseId']}", lambda: yt.get_album(al["browseId"]))
            tracks = album.get("tracks") or []
            idx = find_track(tracks, targets, allowed, tier, artist, artist_aliases)
            if idx is None or not album.get("audioPlaylistId"):
                continue
            items = playlist_items(album["audioPlaylistId"])
            vid = None
            if len(items) == len(tracks):
                vid = items[idx][0]
            else:  # 개수가 다르면 재생목록 제목으로 다시 맞춘다
                j = find_track([{"title": t} for _, t in items], targets, allowed, tier)
                vid = items[j][0] if j is not None else None
            if not vid or vid in BLOCKED:
                continue
            oe = oembed(vid)
            if not oe["ok"]:
                continue
            hit = {"id": vid, "yt_title": tracks[idx]["title"], "yt_artist": ", ".join(names),
                   "album": album.get("title"), "author": oe["author"]}
            channel = re.sub(r"\s*-\s*Topic$", "", oe["author"])
            if artist_matches([channel], artist, artist_aliases):
                return hit
            fallback = fallback or hit
        if fallback:
            return fallback
    return None


def main():
    artists = {}
    with open(DATA / "artists.csv", encoding="utf-8") as f:
        for row in list(csv.reader(f, delimiter="|"))[1:]:
            artists[row[0]] = [a for a in row[1].split("/") if a] if len(row) > 1 else []

    songs = []
    with open(DATA / "seed.csv", encoding="utf-8") as f:
        for row in list(csv.reader(f, delimiter="|"))[1:]:
            if not row or not row[0].strip():
                continue
            aliases = [a for part in row[4:] for a in part.split("/") if a.strip()]
            songs.append({"genres": row[0].split(","), "year": int(row[1]), "artist": row[2],
                          "title": row[3], "title_aliases": aliases})

    # 자동 검색이 못 찾거나 틀리는 곡은 data/videos.csv(가수|제목|영상 ID)에 영상을 직접 적어 둔다
    fixed = {}
    if (DATA / "videos.csv").exists():
        with open(DATA / "videos.csv", encoding="utf-8") as f:
            for row in list(csv.reader(f, delimiter="|"))[1:]:
                if len(row) >= 3:
                    fixed[(row[0], row[1])] = row[2].strip()

    out, missing = [], []
    for i, s in enumerate(songs, 1):
        a_aliases = artists.get(re.split(r"\s*&\s*", s["artist"])[0], [])
        try:
            vid = fixed.get((s["artist"], s["title"]))
            if vid:
                oe = oembed(vid)
                hit = {"id": vid, "yt_title": oe.get("title", ""), "author": oe.get("author", ""), "album": ""} if oe["ok"] else None
            else:
                hit = find_song(s, a_aliases)
        except Exception as e:
            hit, err = None, repr(e)
        else:
            err = ""
        label = f"[{i}/{len(songs)}] {s['artist']} - {s['title']}"
        if hit:
            print(f"{label} → {hit['id']} ({hit['yt_title']} / {hit['author']})", flush=True)
            extra = [hit["yt_title"]] if norm(hit["yt_title"]) not in variants(s["title"]) else []
            out.append({"id": hit["id"], "title": s["title"], "artist": s["artist"], "year": s["year"],
                        "genres": s["genres"], "aliases": s["title_aliases"] + extra,
                        "src": {"album": hit["album"], "channel": hit["author"]}})
        else:
            print(f"{label} → 못 찾음 {err}", flush=True)
            missing.append(f"{s['artist']}|{s['title']}|{s['year']}|{err}")

    catalog = {"artists": {k: v for k, v in artists.items()}, "songs": out}
    (DATA / "songs.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "missing.txt").write_text("\n".join(missing) + "\n", encoding="utf-8")
    print(f"\n찾음 {len(out)} / {len(songs)}, 못 찾음 {len(missing)} → data/missing.txt")


if __name__ == "__main__":
    sys.exit(main())
