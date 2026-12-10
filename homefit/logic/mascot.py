"""마스코트 '핏이' 고르기 (v1.2.0).  담당 제안: 고의찬

- 핏이는 곰·토끼·강아지·고양이 중에서 고른다. 내 정보(/setup)에 저장하고, 안 고르면 곰이다.
- 표정은 운동을 쉰 날짜(logic.streak.MOOD)로 정하고, 몸은 성장 레벨로 정한다(body_stage).
- 그림 파일: static/img/mascot/<동물>/<표정 또는 몸>.webp, 탭 아이콘은 favicon-<표정>.png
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


def image(animal: str, pose: str) -> str:
    """static 폴더 기준 그림 경로. pose는 표정(MOODS) 또는 몸(BODIES)."""
    if pose not in MOODS + BODIES:
        pose = "happy"
    return f"img/mascot/{pick(animal)}/{pose}.webp"


def favicon(animal: str, mood: str) -> str:
    return f"img/mascot/{pick(animal)}/favicon-{mood if mood in MOODS else 'happy'}.png"


def level_image(animal: str, level: int) -> str:
    """핏이 11단계(운동을 쉰 날짜 1·2·4…512일) 그림. 곰은 처음 만든 img/bear/, 나머지는 동물 폴더."""
    level = min(max(int(level), 0), 10)
    animal = pick(animal)
    return f"img/bear/level{level}.svg" if animal == "bear" else f"img/mascot/{animal}/level{level}.svg"


def level_png(animal: str, level: int) -> str:
    """알림에 크게 붙는 11단계 그림(720x360 PNG)."""
    level = min(max(int(level), 0), 10)
    animal = pick(animal)
    return f"img/bear/png/level{level}.png" if animal == "bear" else f"img/mascot/{animal}/png/level{level}.png"
