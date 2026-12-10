"""Optional three-part onboarding benchmark; project heuristics, not clinical norms."""
from ..models import LEVEL_RANK, LEVELS

# (exercise, part, counts for middle/advanced, display label)
STEPS = (
    ('pushup', '상체', 5, 10, '푸시업'),
    ('squat', '하체', 8, 15, '스쿼트'),
    ('leg_raise', '코어', 4, 8, '레그 레이즈'),
)


def next_step(draft):
    done = draft.get('steps', {})
    return next((s for s in STEPS if s[0] not in done), None)


def summarize(draft):
    """All three valid camera observations required; no missing results treated as zero."""
    results = draft.get('steps', {})
    if next_step(draft): return None
    parts = {}
    for key, part, middle, high, label in STEPS:
        row = results[key]
        good, total, form = row['good_reps'], row['reps'], row['form_score']
        if total <= 0 or good <= 0: return None
        grade = '고급' if good >= high and form >= 80 else '중급' if good >= middle and form >= 60 else '초급'
        parts[part] = dict(level=grade, good=good, total=total, form=form, label=label,
                           score=min(100, round(100 * good / high)), date=row['date'])
    overall = min((v['level'] for v in parts.values()), key=LEVEL_RANK.__getitem__)
    return {'parts':parts, 'overall':overall}


def effective_level(user, part):
    """Never automatically recommend above self-reported experience; full-body uses weakest part."""
    saved = user.get('level', LEVELS[0])
    assessment = user.get('camera_coach', {}).get('assessment', {})
    if not assessment.get('applied'): return saved
    measured = assessment.get('parts', {}).get(part, {}).get('level', assessment.get('overall'))
    if measured not in LEVEL_RANK or saved not in LEVEL_RANK: return saved
    return min(saved, measured, key=LEVEL_RANK.__getitem__)
