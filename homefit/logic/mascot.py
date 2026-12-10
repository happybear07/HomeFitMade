"""마스코트 '핏이' 고르기 (v1.2.0).  담당 제안: 고의찬

- 핏이는 곰·토끼·강아지·고양이 중에서 고른다. 내 정보(/setup)에 저장하고, 안 고르면 곰이다.
- 표정은 운동을 쉰 날짜(logic.streak.MOOD)로 정하고, 몸은 성장 레벨로 정한다(body_stage).
- 그림체는 군호의 납작한 SVG 곰에 맞춘다(design/scripts/make_mascot_levels.py 로 네 동물을 만든다).
- 그림 파일: static/img/mascot/<동물>/<표정>.svg, 11단계 level0~10.svg, 성장 그림 얼굴 head.svg, 탭 아이콘 favicon-<표정>.png
"""
from __future__ import annotations

MASCOTS = {"bear": "곰", "rabbit": "토끼", "puppy": "강아지", "cat": "고양이"}
DEFAULT = "bear"
MOODS = ("happy", "cheer", "angry", "sad", "fallen")   # 표정 그림
BODIES = ("base", "toned", "buff")                     # 성장 단계 그림


def pick(value) -> str:
    """저장된 값이 이상하거나 없으면 기본 곰."""
    return value if value in MASCOTS else DEFAULT


def body_stage(level: int) -> str:
    """성장 레벨 → 몸 그림. 칭호(logic.game.growth)와 같은 경계를 쓴다.
    Lv.1~5 기본(새싹·초심자), Lv.6~9 탄탄(탄탄한 핏이), Lv.10 이상 근육(강철·마스터 핏이)."""
    level = int(level)
    if level < 6:
        return "base"
    if level < 10:
        return "toned"
    return "buff"


# 성장 그림(templates/fit_growth.html)의 몸 색: 털, 테두리, 가슴 무늬, 근육 선
BODY_COLORS = {
    "bear": dict(fur="#26221F", edge="#1A1715", chest="#EFEAE0", line="#77706A"),
    "cat": dict(fur="#8F8D99", edge="#6E6C78", chest="#F7F4F2", line="#5E5C68"),
    "puppy": dict(fur="#E3A955", edge="#B9772E", chest="#F8E6C2", line="#A86A28"),
    "rabbit": dict(fur="#F4EEE8", edge="#D8CBBF", chest="#FFFFFF", line="#CDBFB3"),
}
# 얼굴(head.svg)을 성장 그림에 놓을 자리: 곰 얼굴 기준(x46 y14 w108 h101)에 귀 크기만큼 넓힌다
_HEAD_BOX = {"bear": (25, 20, 150, 135), "cat": (25, 8, 150, 147), "puppy": (18, 20, 164, 135), "rabbit": (25, -10, 150, 165)}


def head_place(animal: str) -> dict:
    x0, y0, w, h = _HEAD_BOX[pick(animal)]
    k = 108 / 150                       # 곰 얼굴과 같은 크기 비율
    return dict(x=round(100 - (100 - x0) * k, 1), y=round(109.8 - (148 - y0) * k, 1), w=round(w * k, 1), h=round(h * k, 1))


def body_colors(animal: str) -> dict:
    return BODY_COLORS[pick(animal)]


def image(animal: str, pose: str) -> str:
    """static 폴더 기준 그림 경로. 표정(MOODS)은 SVG, 몸(BODIES)은 얼굴 그림(성장 그림은 fit_growth.html이 몸을 그린다)."""
    if pose in BODIES:
        return f"img/mascot/{pick(animal)}/head.svg"
    if pose not in MOODS:
        pose = "happy"
    return f"img/mascot/{pick(animal)}/{pose}.svg"


def favicon(animal: str, mood: str) -> str:
    return f"img/mascot/{pick(animal)}/favicon-{mood if mood in MOODS and mood != 'cheer' else 'happy'}.png"


def level_image(animal: str, level: int) -> str:
    """핏이 11단계(운동을 쉰 날짜 1·2·4…512일) 그림."""
    level = min(max(int(level), 0), 10)
    return f"img/mascot/{pick(animal)}/level{level}.svg"


def level_png(animal: str, level: int) -> str:
    """알림에 크게 붙는 11단계 그림(720x360 PNG)."""
    level = min(max(int(level), 0), 10)
    return f"img/mascot/{pick(animal)}/png/level{level}.png"
