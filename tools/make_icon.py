# 홈 화면 아이콘(초록 재생 버튼 + 늘어나는 클립 막대)을 PNG 여러 크기로 그리는 스크립트
"""
사용법: python tools/make_icon.py   (Pillow 필요)
게임 화면과 같은 색: 바탕 #121212, 초록 #1ed760, 막대 회색 #3a3a3a.
아이폰은 모서리를 스스로 둥글게 깎으므로 바탕은 꽉 찬 사각형으로 그린다.
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
BG, GREEN, DIM, BLACK = (18, 18, 18), (30, 215, 96), (58, 58, 58), (0, 0, 0)


def draw(size):
    S = 1024  # 크게 그린 뒤 줄여서 가장자리를 매끄럽게
    im = Image.new("RGB", (S, S), BG)
    d = ImageDraw.Draw(im)
    # 위쪽이 살짝 밝은 바탕
    for y in range(S):
        t = y / S
        c = tuple(int(a + (b - a) * t) for a, b in zip((34, 34, 34), BG))
        d.line([(0, y), (S, y)], fill=c)
    # 초록 재생 버튼
    cx, cy, r = S / 2, S * 0.43, S * 0.27
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GREEN)
    h = r * 0.95
    tri = [(cx - h * 0.38, cy - h * 0.5), (cx - h * 0.38, cy + h * 0.5), (cx + h * 0.5, cy)]
    d.polygon(tri, fill=BLACK)
    # 게임의 6칸 막대: 첫 칸만 초록 (2초부터 듣는다는 뜻)
    n, gap, top, bh = 6, S * 0.022, S * 0.80, S * 0.045
    left, right = S * 0.20, S * 0.80
    w = (right - left - gap * (n - 1)) / n
    for k in range(n):
        x = left + k * (w + gap)
        d.rounded_rectangle([x, top, x + w, top + bh], radius=bh / 2, fill=GREEN if k == 0 else DIM)
    return im.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    for size, name in [(180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png"), (32, "favicon.png")]:
        draw(size).save(ROOT / name)
        print(name, size)
