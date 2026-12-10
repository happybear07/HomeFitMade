"""핏이 11단계 그림 생성기 (곰·고양이·강아지·토끼, 의찬 캐릭터 그림 기준).

의찬이 그린 표정 그림(static/img/mascot/<동물>/happy·base·sad·angry·fallen.webp)을 바탕으로 쓰고,
운동을 쉰 날짜(1·2·4·…·512일)에 맞는 소품만 얹는다. 그래서 캐릭터 생김새는 원래 그림과 같다.

  0 반짝 신남   1 두리번(?)   2 시무룩   3 눈물   4 엉엉   5 김 나게 화남
  6 쓰러져 졸기  7 먼지·거미줄(회색)   8 캐리어 + EXIT "나 진짜 간다?"   9 멀리 떠남   10 쪽지만 남은 빈자리

결과: static/img/mascot/<동물>/level0~10.webp (512x512), png/level0~10.png (알림용 720x360)
사용법: python3 design/scripts/make_mascot_levels.py   (저장소 맨 위에서, rsvg-convert 와 Pillow 필요)
"""
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageEnhance, ImageFilter

ROOT = Path(__file__).resolve().parents[2] / "static" / "img" / "mascot"
ANIMALS = ("bear", "cat", "puppy", "rabbit")
S = 512
TEAR = "#6FB7E9"
# 의찬 그림의 눈 위치(512px 기준)
EYES = {"bear": ((205, 262), (307, 262)), "cat": ((205, 268), (307, 268)),
        "puppy": ((205, 262), (307, 262)), "rabbit": ((205, 262), (307, 262))}


def overlay(svg_body: str) -> Image.Image:
    """512x512 투명 SVG 조각을 그림으로."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">{svg_body}</svg>'
    with tempfile.TemporaryDirectory() as d:
        src, out = Path(d) / "o.svg", Path(d) / "o.png"
        src.write_text(svg, encoding="utf-8")
        subprocess.run(["rsvg-convert", str(src), "-o", str(out)], check=True)
        return Image.open(out).convert("RGBA")


def spark(x, y, s=1.0, color="#F5B83D"):
    return (f'<path transform="translate({x} {y}) scale({s * 2.4})" d="M0 -9 L2.5 -2.5 L9 0 L2.5 2.5 L0 9 '
            f'L-2.5 2.5 L-9 0 L-2.5 -2.5 Z" fill="{color}"/>')


def bubble(x, y, text, w=150, h=62, color="#1C7460", size=40):
    return (f'<g><rect x="{x - w / 2}" y="{y - h / 2}" width="{w}" height="{h}" rx="{h / 2}" fill="#FFF"/>'
            f'<circle cx="{x - w / 2 + 14}" cy="{y + h / 2 + 12}" r="9" fill="#FFF"/>'
            f'<circle cx="{x - w / 2 - 2}" cy="{y + h / 2 + 30}" r="5" fill="#FFF"/>'
            f'<text x="{x}" y="{y + size * 0.36}" font-size="{size}" font-weight="800" text-anchor="middle" '
            f'font-family="Noto Sans CJK KR, sans-serif" fill="{color}">{text}</text></g>')


def drop(x, y, s=1.0):
    return (f'<path transform="translate({x} {y}) scale({s})" d="M0 -16 C0 -16 -10 -2 -10 5 C-10 11 -5 15 0 15 '
            f'C5 15 10 11 10 5 C10 -2 0 -16 0 -16 Z" fill="{TEAR}"/>')


def base(animal, pose):
    return Image.open(ROOT / animal / f"{pose}.webp").convert("RGBA")


def bg_color(img):
    return img.getpixel((4, 4))


def gray(img, keep=0.15, dark=0.85):
    return ImageEnhance.Brightness(ImageEnhance.Color(img).enhance(keep)).enhance(dark)


def silhouette_mask(img):
    """배경(진한 남색)과 다른 곳 = 캐릭터."""
    bg = Image.new("RGBA", img.size, bg_color(img))
    diff = ImageChops.difference(img.convert("RGB"), bg.convert("RGB")).convert("L")
    return diff.point(lambda v: 255 if v > 38 else 0).filter(ImageFilter.MedianFilter(5))


def paste_scaled(canvas, img, scale, center, alpha=1.0):
    """배경을 빼고 캐릭터만 줄여서 붙인다."""
    m = silhouette_mask(img)
    if alpha < 1:
        m = m.point(lambda v: int(v * alpha))
    w = int(S * scale)
    canvas.paste(img.resize((w, w), Image.LANCZOS), (center[0] - w // 2, center[1] - w // 2),
                 m.resize((w, w), Image.LANCZOS))


def level(animal, n):
    (lx, ly), (rx, ry) = EYES[animal]
    if n == 0:
        im = base(animal, "happy")
        im.alpha_composite(overlay(spark(60, 80) + spark(455, 70, 1.3) + spark(470, 300, .8) + spark(45, 300, .7)
                                   + spark(420, 170, .5, "#FFE9A8") + spark(95, 190, .5, "#FFE9A8")))
    elif n == 1:
        im = base(animal, "base")
        im.alpha_composite(overlay(bubble(420, 80, "?", w=80, h=80, size=54)))
    elif n == 2:
        im = base(animal, "sad")
    elif n == 3:
        im = base(animal, "sad")
        im.alpha_composite(overlay(drop(lx - 6, ly + 52, 1.2) + drop(rx + 4, ry + 70, 1.5)))
    elif n == 4:
        im = base(animal, "sad")
        streams = ''.join(f'<path d="M{x} {y + 18} C{x + dx * .3} {y + 70} {x + dx * .7} {y + 150} {x + dx} {S}" '
                          f'fill="none" stroke="{TEAR}" stroke-width="16" stroke-linecap="round" opacity=".9"/>'
                          for x, y, dx in ((lx, ly, -40), (rx, ry, 40)))
        drops = ''.join(drop(x, y, .9) for x, y in ((90, 170), (430, 160), (70, 260), (450, 250)))
        puddle = f'<ellipse cx="256" cy="500" rx="240" ry="26" fill="{TEAR}" opacity=".6"/>'
        im.alpha_composite(overlay(streams + drops + puddle))
    elif n == 5:
        im = ImageEnhance.Color(base(animal, "angry")).enhance(1.15)
        steam = ''.join(f'<path d="M{x} 150 q-16 -20 0 -36 q16 -16 0 -36" fill="none" stroke="#D9D2C7" '
                        f'stroke-width="10" stroke-linecap="round" opacity=".85"/>' for x in (70, 442))
        im.alpha_composite(overlay(steam + '<rect width="512" height="512" fill="#C0392B" opacity=".10"/>'))
    elif n == 6:
        im = base(animal, "fallen")
        z = ('<g font-family="sans-serif" font-weight="800" fill="#B9C3D6">'
             '<text x="330" y="190" font-size="42">z</text><text x="370" y="150" font-size="54">z</text>'
             '<text x="414" y="104" font-size="68">Z</text></g>')
        crumbs = ''.join(f'<circle cx="{x}" cy="{y}" r="6" fill="#D9A55B"/>' for x, y in ((150, 430), (300, 445), (340, 420), (210, 455)))
        im.alpha_composite(overlay(z + crumbs))
    elif n == 7:
        im = gray(base(animal, "fallen"), .1, .8)
        web = ('<g stroke="#C9CDD6" stroke-width="3" fill="none" opacity=".8">'
               '<path d="M0 0 L120 120"/><path d="M0 0 L150 46"/><path d="M0 0 L46 150"/>'
               '<path d="M36 10 Q31 31 10 36"/><path d="M72 22 Q57 57 22 72"/><path d="M108 34 Q82 82 34 108"/></g>')
        dust = ''.join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#B8B4AC" opacity=".55"/>'
                       for x, y, r in ((180, 300, 7), (300, 280, 6), (250, 340, 5), (150, 380, 7), (360, 360, 6), (280, 390, 5), (120, 330, 4)))
        im.alpha_composite(overlay(web + f'<g transform="translate(512 0) scale(-1 1)">{web}</g>' + dust))
    elif n == 8:
        src = ImageEnhance.Color(base(animal, "sad")).enhance(.45)
        im = Image.new("RGBA", (S, S), bg_color(src))
        door = ('<rect x="372" y="170" width="132" height="342" fill="#5B4636"/>'
                '<rect x="382" y="180" width="112" height="332" fill="#141B29"/>'
                '<path d="M382 180 L448 204 L448 512 L382 512 Z" fill="#8C6B52"/>'
                '<circle cx="436" cy="360" r="6" fill="#E8C35A"/>'
                '<rect x="384" y="134" width="108" height="32" rx="4" fill="#2E8B57"/>'
                '<text x="438" y="159" font-size="25" font-weight="800" text-anchor="middle" font-family="sans-serif" fill="#FFF">EXIT</text>')
        im.alpha_composite(overlay(door))
        paste_scaled(im, src, .66, (210, 340))
        suitcase = ('<rect x="24" y="384" width="118" height="102" rx="14" fill="#C0392B"/>'
                    '<rect x="60" y="360" width="46" height="28" rx="7" fill="none" stroke="#7E261C" stroke-width="10"/>'
                    '<path d="M24 426 L142 426" stroke="#7E261C" stroke-width="7"/>'
                    '<rect x="96" y="398" width="30" height="18" rx="3" fill="#F4E7C5"/>')
        talk = ('<g><path d="M20 46 Q20 14 52 14 L302 14 Q334 14 334 46 L334 102 Q334 134 302 134 L166 134 L134 170 L140 134 '
                'L52 134 Q20 134 20 102 Z" fill="#FFF" stroke="#C0392B" stroke-width="7"/>'
                '<text x="177" y="94" font-size="46" font-weight="800" text-anchor="middle" '
                'font-family="Noto Sans CJK KR, sans-serif" fill="#C0392B">나 진짜 간다?</text></g>')
        im.alpha_composite(overlay(suitcase + talk))
    elif n == 9:
        src = base(animal, "base")
        im = Image.new("RGBA", (S, S), bg_color(src))
        scene = ('<circle cx="256" cy="250" r="110" fill="#E8C9A0" opacity=".25"/>'
                 '<path d="M0 280 Q128 214 256 256 Q384 214 512 280 L512 512 L0 512 Z" fill="#2B3A57"/>'
                 '<path d="M150 512 L238 252 L274 252 L362 512 Z" fill="#46567A"/>'
                 '<path d="M256 506 L256 262" stroke="#C9D2E3" stroke-width="7" stroke-dasharray="26 22"/>')
        im.alpha_composite(overlay(scene))
        paste_scaled(im, gray(src, .35, .9), .3, (256, 262), alpha=.85)
        im.alpha_composite(overlay(bubble(256, 70, "…안녕", w=170, h=62, color="#57504A", size=34)))
    else:
        src = base(animal, "base")
        im = Image.new("RGBA", (S, S), bg_color(src))
        m = silhouette_mask(src)
        edge = ImageChops.subtract(m.filter(ImageFilter.MaxFilter(7)), m)
        im.paste(Image.new("RGBA", (S, S), (150, 160, 182, 255)), (0, 0), edge.point(lambda v: int(v * .55)))
        note = ('<g transform="translate(150 360) rotate(-6)">'
                '<rect x="-10" y="0" width="230" height="104" rx="8" fill="#FFFDF7"/>'
                '<text x="105" y="44" font-size="30" font-weight="700" text-anchor="middle" font-family="Noto Sans CJK KR, sans-serif" fill="#57504A">기다리고 있어</text>'
                '<text x="105" y="84" font-size="28" text-anchor="middle" font-family="Noto Sans CJK KR, sans-serif" fill="#57504A">- 핏이</text></g>')
        paw = lambda x, y, r=0: (f'<g transform="translate({x} {y}) rotate({r})" fill="#8E97AB">'
                                 '<ellipse cx="0" cy="0" rx="12" ry="14"/><circle cx="-12" cy="-17" r="5"/>'
                                 '<circle cx="0" cy="-22" r="5"/><circle cx="12" cy="-17" r="5"/></g>')
        im.alpha_composite(overlay(note + paw(400, 470, 70) + paw(440, 440, 70) + paw(478, 474, 70)))
    return im.convert("RGB")


if __name__ == "__main__":
    for animal in ANIMALS:
        (ROOT / animal / "png").mkdir(parents=True, exist_ok=True)
        for n in range(11):
            im = level(animal, n)
            im.save(ROOT / animal / f"level{n}.webp", quality=88, method=6)
            wide = Image.new("RGB", (720, 360), im.getpixel((4, 4)))
            wide.paste(im.resize((360, 360), Image.LANCZOS), (180, 0))
            wide.save(ROOT / animal / "png" / f"level{n}.png")
        print("wrote", animal)
