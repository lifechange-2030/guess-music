# 노래 맞히기 (GuessMusic)

아이폰에서 쓰는 개인용 노래 맞히기 게임. 단일 `index.html`이 숨긴 YouTube 플레이어로 2~15초 클립을 들려준다.
배포는 GitHub Pages(https://lifechange-2030.github.io/guess-music/, 저장소 lifechange-2030/guess-music, `main` 브랜치 루트). push하면 1~2분 뒤 반영된다.
결정과 그 이유는 `context-notes.md`, 진행 상황은 `checklist.md`에 있다.

## 곡 추가 요청 처리 순서

사용자는 휴대폰 Claude 앱에서 "2027년 K-pop 30곡 추가해줘", "트로트 넣어줘", "아이유 노래 더 넣어줘"처럼 말로 요청한다. 아래 순서로 처리하고 push까지 끝낸다.

1. **후보 넣기** — `data/seed.csv` 줄 형식: `장르들|발매연도|가수|제목|별칭...` (장르는 쉼표로, 별칭은 `|` 또는 `/`로 여러 개)
   - 한국 곡을 해마다 N곡: `python tools/import_melon.py 시작연도 끝연도 N`
     (멜론 연간차트, 올해처럼 연간차트가 없는 해는 월간차트 합산. 연도는 차트 연도가 아니라 **발매 연도**. 이미 있는 곡은 건너뜀)
   - 그 밖의 곡은 seed.csv 끝에 직접 적는다. 가수 이름은 한국 곡이면 한글로.
   - 새 장르를 만들면 `index.html`의 `GENRES`에 `[키, '표시 이름']`을 더한다.
     연도가 의미 없는 곡(동요처럼)은 연도를 `0`으로 적는다. 연도 칩에 안 나오고 연도 조건과 상관없이 나온다.
2. **가수 별칭** — 새 가수는 `data/artists.csv`(`가수|별칭1/별칭2`)에 YouTube에서 쓰는 영문 이름을 꼭 적는다
   (YouTube Topic 채널은 영문 이름이 많아서 별칭이 없으면 못 찾는다. 예: `임영웅|Lim Young Woong`).
3. **빌드** — `PYTHONIOENCODING=utf-8 .venv/Scripts/python tools/build_catalog.py` (곡 수에 따라 몇 분, 백그라운드로 실행)
   → `data/songs.json`, 못 찾은 곡 `data/missing.txt`. `data/cache/`가 있어서 이미 찾은 곡은 빠르다.
4. **확인** — 새 곡마다 로그의 `→ 영상ID (YouTube 제목 / 채널)`를 보고 잘못 잡힌 곡을 고친다.
   - 다른 가수 채널, 커버, 리믹스, 라이브, 다른 언어판이면 잘못 잡힌 것.
   - 틀린 영상은 `data/blocked.txt`에 ID를 적고 다시 빌드하거나, 맞는 영상을 `data/videos.csv`(`가수|제목|영상ID`)에 직접 적는다.
   - 못 찾은 곡은 YouTube Music에서 공식 음원이 있으면 `videos.csv`로 넣고, 없으면 빼도 된다.
5. **커밋·push** — 한 요청을 한 커밋으로. 커밋 작성자는 저장소 설정(noreply 주소) 그대로 쓴다.
6. **알리기** — 추가한 곡 수, 장르·연도별 수, 못 찾아서 뺀 곡을 짧게 알린다. `context-notes.md`에 결정을 한두 줄 남긴다.

## 주의

- 재생 가능 여부(오류 150)는 사이트 주소마다 다르다. localhost에서 막혀도 GitHub Pages에서는 재생되는 곡이 많으니 실제 주소에서 확인한다.
- 사용자는 한국어로 대화하고, 한국어 문장을 콜론(:)으로 끝내지 않는다.
