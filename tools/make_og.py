#!/usr/bin/env python3
"""og-image.png (1200x630) — 현실 밸런스 테스트 공유 대표 이미지."""
import pathlib
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "og-image.png"
FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"

W, H = 1200, 630
C1 = (74, 43, 138)     # #4a2b8a
C2 = (124, 92, 214)    # #7c5cd6
WHITE = (255, 255, 255)
INK = (28, 23, 64)


def f(size):
    return ImageFont.truetype(FONT, size)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


img = Image.new("RGB", (W, H), C1)
px = img.load()
for y in range(H):
    for x in range(0, W, 2):
        t = (x / W * 0.65 + y / H * 0.35)
        c = lerp(C1, C2, min(1.0, t))
        px[x, y] = c
        if x + 1 < W:
            px[x + 1, y] = c
d = ImageDraw.Draw(img, "RGBA")

# 배경 장식 원
d.ellipse([880, -160, 1380, 340], fill=(255, 255, 255, 22))
d.ellipse([-160, 420, 320, 900], fill=(255, 255, 255, 18))

# 상단 브랜드
d.rounded_rectangle([48, 42, 98, 92], radius=16, fill=(255, 255, 255, 255))
d.text((73, 67), "⚖", font=f(30), fill=INK, anchor="mm")
d.text((112, 47), "현실 밸런스 테스트", font=f(30), fill=WHITE, stroke_width=1, stroke_fill=WHITE)
d.text((366, 55), "type.1yeol.com", font=f(20), fill=(225, 218, 255))

# 헤드라인
d.text((48, 140), "수당 vs 휴가,", font=f(64), fill=WHITE, stroke_width=2, stroke_fill=WHITE)
d.text((48, 224), "적금 vs 플렉스?", font=f(64), fill=(255, 214, 120), stroke_width=2, stroke_fill=(255, 214, 120))
d.text((48, 308), "10문항으로 보는", font=f(64), fill=WHITE, stroke_width=2, stroke_fill=WHITE)
d.text((48, 392), "내 현실 캐릭터", font=f(64), fill=WHITE, stroke_width=2, stroke_fill=WHITE)

d.text((50, 486), "한국 직장인·소비·연애 현실 밸런스 10문항 · 실시간 선택 비율 · 결과 카드 PNG", font=f(21), fill=(232, 226, 255))

# 배지
x = 50
for label in ["무료", "로그인 없음", "3분 완성", "8가지 유형"]:
    tw = d.textlength(label, font=f(18))
    d.rounded_rectangle([x, 534, x + tw + 30, 574], radius=20, fill=(255, 255, 255, 38), outline=(255, 255, 255, 110), width=2)
    d.text((x + 15, 543), label, font=f(18), fill=WHITE)
    x += int(tw) + 42

# 오른쪽 A/B 미리보기 카드
card = [700, 150, 1150, 520]
d.rounded_rectangle(card, radius=30, fill=(255, 255, 255, 245))
d.text((728, 176), "Q5 · 남은 연차 5일", font=f(19), fill=(91, 61, 245))
d.text((728, 208), "월급 300이면 세전 57만 원 차이!", font=f(23), fill=INK, stroke_width=1, stroke_fill=INK)

# A 선택지
d.rounded_rectangle([728, 262, 1122, 330], radius=18, fill=(241, 237, 255), outline=(91, 61, 245), width=3)
d.text((748, 280), "A  연차수당으로 받는다", font=f(21), fill=INK)
d.text((1104, 284), "58%", font=f(22), fill=(67, 39, 212), anchor="ra")

# A 바
d.rounded_rectangle([728, 342, 1122, 356], radius=7, fill=(232, 228, 248))
d.rounded_rectangle([728, 342, 728 + int(394 * 0.58), 356], radius=7, fill=(91, 61, 245))

# B 선택지
d.rounded_rectangle([728, 378, 1122, 446], radius=18, fill=(255, 244, 232), outline=(255, 122, 26), width=3)
d.text((748, 396), "B  연말에 몰아서 푹 쉰다", font=f(21), fill=INK)
d.text((1104, 400), "42%", font=f(22), fill=(194, 90, 0), anchor="ra")

# B 바
d.rounded_rectangle([728, 458, 1122, 472], radius=7, fill=(232, 228, 248))
d.rounded_rectangle([728, 458, 728 + int(394 * 0.42), 472], radius=7, fill=(255, 122, 26))

img.save(OUT, optimize=True)
print("wrote", OUT, img.size)
