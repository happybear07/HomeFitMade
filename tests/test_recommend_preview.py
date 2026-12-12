from homefit.logic.recommend_preview import preview_groups
from homefit.logic.recommend import build_routine
from homefit.models import LEVELS


def test_all_exercises_and_real_basic_routine(exercises):
    groups = preview_groups(exercises)
    for group, bmi in zip(groups, (24, 25)):
        assert [r["id"] for r in group["rows"]] == [e.id for e in exercises]
        for idx, lv in enumerate(LEVELS):
            chosen = {r["id"] for r in group["rows"] if r["cells"][idx]["state"] == "selected"}
            assert chosen == {it.id for it in build_routine(lv, bmi, exercises).items}
            assert group["counts"][idx] == len(chosen)
    high = {r["id"]: r for r in groups[1]["rows"]}
    assert high["jump_squat"]["cells"][1]["state"] == "replace"
    assert high["jump_squat"]["cells"][1]["label"] == "맨몸 스쿼트"
    assert high["clap_push_up"]["cells"][0]["state"] == "excluded"
    low = {r["id"]: r for r in groups[0]["rows"]}
    assert low["jump_squat"]["cells"][1]["dose"] == "6회 × 3세트 · 휴식 90초"


def test_preview_on_first_and_existing_setup(client, exercises, app):
    repo = app.extensions["homefit"].users
    assert repo.get() is None
    page = client.get("/setup").get_data(as_text=True)
    assert "추천운동종목 보기" in page
    assert "recommend-preview.js" in page
    for e in exercises:
        assert f'data-exercise="{e.id}"' in page
    assert repo.get() is None
    client.post("/setup", data={"height": "175", "weight": "95", "level": "고급"})
    before = repo.get().copy()
    page = client.get("/setup").get_data(as_text=True)
    assert "추천운동종목 보기" in page
    assert 'data-level="고급"' in page
    assert repo.get() == before
