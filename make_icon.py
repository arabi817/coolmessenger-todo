"""귀여운 앱 아이콘(icon.ico) 그리기: 웃는 메모지 + 체크 배지."""
import os
from PIL import Image, ImageDraw

S = 1024  # 크게 그린 뒤 줄여서 부드럽게
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 바탕: 버터색 둥근 사각형
d.rounded_rectangle([40, 40, S - 40, S - 40], radius=230, fill="#FFD66E")
d.rounded_rectangle([40, 40, S - 40, S - 120], radius=230, fill="#FFE08A")

# 메모지 (그림자 + 종이)
d.rounded_rectangle([210, 225, 830, 870], radius=90, fill=(214, 160, 60, 120))
d.rounded_rectangle([190, 190, 810, 840], radius=90, fill="#FFFDF7")
# 마스킹테이프
d.rounded_rectangle([395, 140, 605, 245], radius=30, fill=(255, 157, 170, 230))

# 얼굴
eye = "#3A3226"
d.ellipse([340, 440, 410, 525], fill=eye)
d.ellipse([590, 440, 660, 525], fill=eye)
d.ellipse([358, 455, 382, 480], fill="white")
d.ellipse([608, 455, 632, 480], fill="white")
d.arc([430, 500, 570, 610], start=20, end=160, fill=eye, width=26)
# 볼터치
d.ellipse([270, 545, 360, 600], fill=(255, 150, 160, 170))
d.ellipse([640, 545, 730, 600], fill=(255, 150, 160, 170))
# 메모 줄
d.rounded_rectangle([300, 690, 620, 718], radius=14, fill="#EFE6D2")
d.rounded_rectangle([300, 750, 520, 778], radius=14, fill="#EFE6D2")

# 체크 배지
cx, cy, r = 770, 770, 175
d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="white")
d.ellipse([cx - r + 22, cy - r + 22, cx + r - 22, cy + r - 22], fill="#4CC38A")
d.line([(cx - 72, cy + 5), (cx - 18, cy + 60), (cx + 80, cy - 50)], fill="white", width=48, joint="curve")
for p in [(cx - 72, cy + 5), (cx - 18, cy + 60), (cx + 80, cy - 50)]:
    d.ellipse([p[0] - 24, p[1] - 24, p[0] + 24, p[1] + 24], fill="white")

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
img.resize((256, 256), Image.LANCZOS).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.resize((256, 256), Image.LANCZOS).save(out.replace(".ico", ".png"))
print(out)
