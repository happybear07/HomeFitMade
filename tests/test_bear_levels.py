"""핏이 11단계: 쉰 날짜가 1·2·4·8·…·512일을 넘을 때마다 한 단계씩 바뀐다."""
from pathlib import Path

import pytest

from homefit.logic.streak import BEAR_LEVELS, BEAR_TEXT, bear_level, days_to_next_level

BEAR_DIR = Path(__file__).resolve().parents[1] / "static" / "img" / "bear"


@pytest.mark.parametrize("gap, level", [
    (0, 0), (1, 1), (2, 2), (3, 2), (4, 3), (7, 3), (8, 4), (15, 4), (16, 5), (31, 5),
    (32, 6), (63, 6), (64, 7), (127, 7), (128, 8), (255, 8), (256, 9), (511, 9), (512, 10), (2000, 10),
])
def test_level_boundaries(gap, level):
    assert bear_level(gap) == level


@pytest.mark.parametrize("gap, days", [(0, 1), (1, 1), (2, 2), (5, 3), (100, 28), (511, 1), (512, None)])
def test_days_to_next_level(gap, days):
    assert days_to_next_level(gap) == days


def test_every_level_has_text_and_picture():
    assert BEAR_LEVELS == 11 == len(BEAR_TEXT)
    for level in range(BEAR_LEVELS):
        assert (BEAR_DIR / f"level{level}.svg").is_file()


def test_demo_param_shows_each_level(user_client):
    for level in range(BEAR_LEVELS):
        page = user_client.get(f"/?bear={level}").get_data(as_text=True)
        assert f"img/mascot/bear/level{level}.webp" in page
        assert BEAR_TEXT[level][2].replace('"', "&#34;") in page


def test_bad_demo_param_is_ignored(user_client):
    page = user_client.get("/?bear=99").get_data(as_text=True)
    assert "img/mascot/bear/level0.webp" in page
