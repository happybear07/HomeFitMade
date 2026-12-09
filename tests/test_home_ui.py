"""홈 화면 진행 막대와 퀘스트 체크 표시 (v1.3.1)."""
from flask import render_template_string

from .test_deploy_render import make
from .test_v2_web import profile, signup

CHECK = '{% from "macros.html" import quest_check, bar %}'


def test_home_uses_clean_bars_and_checks(tmp_path):
    c = make(tmp_path).test_client()
    signup(c, "echo"); profile(c)
    page = c.get("/").get_data(as_text=True)
    assert "<progress" not in page and 'role="progressbar"' in page
    assert 'aria-label="주간 목표 달성률"' in page and "hf-goal-pct" in page
    assert page.count('class="qx-ico"') == 4 and "○" not in page            # 퀘스트 4개(이모지 아이콘)
    assert page.count('class="qx-btn"') == 2 and "🥗" in page and "🏃" in page  # 식단·러닝은 직접 체크
    assert "재생 버튼을 누르면" not in page


def test_check_fills_with_progress(tmp_path):
    app = make(tmp_path)
    with app.test_request_context():
        def check(p, t, done=False):
            return render_template_string(CHECK + "{{ quest_check(p, t, done) }}", p=p, t=t, done=done)
        assert check(1, 3).count('stroke-dasharray="33.3 100"') == 2        # 원과 체크가 같이 1/3
        assert check(0, 3).count('stroke-dasharray="0.0 100"') == 2
        assert check(5, 3).count('stroke-dasharray="100 100"') == 2         # 넘쳐도 100%
        done = check(3, 3, True)
        assert "is-done" in done and done.count('stroke-dasharray="100 100"') == 2
        bar = render_template_string(CHECK + "{{ bar(7, 5, 'x') }}")
        assert 'width: 100' in bar and 'aria-valuenow="5"' in bar


def test_routine_page_layout(tmp_path):
    c = make(tmp_path).test_client()
    signup(c, "foxtrot"); profile(c)
    page = c.get("/routine").get_data(as_text=True)
    assert "운동 순서" in page and "조건 바꾸기" in page
    assert "<select" not in page and 'type="radio" name="minutes" value="0" checked' in page
    assert "img/mascot/bear/cheer.webp" in page
    every = "&".join(f"excluded={r}" for r in ("팔·어깨·손목", "다리·무릎·발목", "허리·몸통"))
    empty = c.get("/routine?" + every).get_data(as_text=True)
    assert "운동 없음" in empty and "<details class=\"card rt-options\" open" in empty   # 운동이 없으면 조건을 펼쳐 둔다


def test_every_exercise_has_a_picture(tmp_path):
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    data = json.loads((root / "data" / "exercises.json").read_text(encoding="utf-8"))
    items = data["exercises"] if isinstance(data, dict) else data
    for e in items:
        assert (root / "static" / "img" / "exercise" / f"{e['id']}.webp").exists(), e["id"]
    c = make(tmp_path).test_client()
    signup(c, "golf"); profile(c)
    page = c.get("/routine").get_data(as_text=True)
    assert 'src="/static/img/exercise/' in page and 'class="card rt-card"' in page
