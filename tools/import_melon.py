# 멜론 연간차트(K-pop)에서 발매 연도별 상위 곡을 골라 seed.csv와 artists.csv에 더하는 스크립트
"""
사용법: python tools/import_melon.py 2020 2025 30
  - 차트 연도 2020~2025의 연간차트 100위까지 모은 뒤, 발매 연도가 2020~2025인 곡만
    발매 연도별로 차트 순위가 높은 순서로 30곡씩 고른다 (이미 seed에 있는 곡은 건너뛴다).
  - 오래된 곡이 몇 년씩 차트에 남아 있어서, 차트 연도가 아니라 멜론 곡 정보의 발매일로 연도를 정한다.
"""
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache" / "melon"
CACHE.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"}


def get(url, key):
    f = CACHE / f"{key}.html"
    if f.exists():
        return f.read_text(encoding="utf-8")
    time.sleep(0.3)
    text = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read().decode("utf-8")
    f.write_text(text, encoding="utf-8")
    return text


def unesc(s):
    """HTML 엔티티를 풀고, 멜론이 쓰는 줄바꿈 없는 공백(\xa0)을 보통 공백으로 바꾼다."""
    return html.unescape(s).replace("\xa0", " ")


def norm(s):
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


def has_korean(s):
    return bool(re.search(r"[가-힣]", s))


def clean_title(t):
    """검색·표시용 제목: 피처링·프로듀서·연도·드라마 협업 괄호와 'Clean Ver.'를 뺀다."""
    t = re.sub(r"\s*\((?:feat|prod|with)\b[^)]*\)", "", t, flags=re.I)
    t = re.sub(r"\s*\(\d{4}\)", "", t)
    t = re.sub(r"\s*\([^)]* X [^)]*\)", "", t)
    t = re.sub(r"\s*-\s*clean ver\.?", "", t, flags=re.I)
    return t.strip()


def split_name(a):
    """'지코 (ZICO)' → ['지코', 'ZICO'], 'IVE (아이브)' → ['IVE', '아이브']"""
    m = re.match(r"^(.*?)\s*\(([^()]*)\)$", a.strip())
    return [m.group(1).strip(), m.group(2).strip()] if m else [a.strip()]


def main(y1, y2, per_year):
    # 이미 있는 가수 이름·별칭 → 대표 이름
    canon, artist_lines = {}, (DATA / "artists.csv").read_text(encoding="utf-8").splitlines()
    for line in artist_lines[1:]:
        name, _, al = line.partition("|")
        for form in [name] + [x for x in al.split("/") if x]:
            canon[norm(form)] = name
    seed_lines = (DATA / "seed.csv").read_text(encoding="utf-8").splitlines()
    for line in seed_lines[1:]:
        art = line.split("|")[2]
        for a in re.split(r"\s*&\s*", art):
            canon.setdefault(norm(a), a)
    seen = {(norm(l.split("|")[2]), norm(clean_title(l.split("|")[3]))) for l in seed_lines[1:]}
    seen_titles = {norm(clean_title(l.split("|")[3])) for l in seed_lines[1:]}

    # 차트에서 곡 모으기 (가장 높은 순위만 기억)
    best = {}
    for cy in range(y1, y2 + 1):
        h = get(f"https://www.melon.com/chart/age/list.htm?idx=1&chartType=YE&chartGenre=KPOP&chartDate={cy}&moved=Y", f"chart_{cy}")
        songs = re.findall(r"playSong\('\d+','(\d+)'\);\" title=\"([^\"]*)\"", h)
        arts = re.findall(r'class="ellipsis rank02">(.*?)<span class="checkEllipsis"', h, re.S)
        arts = [[unesc(x) for x in re.findall(r">([^<]+)</a>", a)] for a in arts]
        for rank, ((sid, title), artists) in enumerate(zip(songs, arts), 1):
            if sid not in best or rank < best[sid]["rank"]:
                best[sid] = {"id": sid, "title": unesc(title), "artists": artists, "rank": rank}

    # 발매일·장르
    for s in best.values():
        d = get(f"https://www.melon.com/song/detail.htm?songId={s['id']}", f"song_{s['id']}")
        m = re.search(r"<dt>발매일</dt>\s*<dd>(\d{4})", d)
        g = re.search(r"<dt>장르</dt>\s*<dd>([^<]*)", d)
        s["year"] = int(m.group(1)) if m else 0
        s["genre"] = g.group(1).strip() if g else ""

    new_rows, new_artists = [], {}
    for y in range(y1, y2 + 1):
        picked = 0
        for s in sorted((s for s in best.values() if s["year"] == y), key=lambda s: s["rank"]):
            if picked >= per_year:
                break
            names = []
            for a in s["artists"]:
                parts = split_name(a)
                name = next((canon[norm(p)] for p in parts if norm(p) in canon), None)
                if not name:  # 새 가수: 한글 이름을 대표로, 나머지는 별칭
                    name = next((p for p in parts if has_korean(p)), parts[0])
                    others = [p for p in parts if p != name]
                    new_artists[name] = others
                    for p in parts:
                        canon[norm(p)] = name
                names.append(name)
            title = clean_title(s["title"])
            key = (norm(names[0]), norm(title))
            picked += 1  # 이미 있는 곡도 그해 30곡에 포함한다
            if key in seen or (norm(title) in seen_titles and any(norm(n) in {k[0] for k in seen} for n in names)):
                continue
            seen.add(key)
            genres = "kpop,ballad" if "발라드" in s["genre"] else "kpop"
            aliases = [s["title"]] if s["title"] != title else []
            new_rows.append("|".join([genres, str(y), " & ".join(names), title] + aliases))
        print(y, "골라낸 곡", picked)

    with open(DATA / "seed.csv", "a", encoding="utf-8") as f:
        for r in new_rows:
            f.write(r + "\n")
    with open(DATA / "artists.csv", "a", encoding="utf-8") as f:
        for name, al in new_artists.items():
            f.write(f"{name}|{'/'.join(al)}\n")
    print("새 곡", len(new_rows), "새 가수", len(new_artists))
    for r in new_rows:
        print("  ", r)
    print("새 가수:", ", ".join(f"{n}({'/'.join(a)})" for n, a in new_artists.items()))


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
