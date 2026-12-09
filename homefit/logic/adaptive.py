"""Optional, conservative coaching heuristics; no medical or ML claims."""
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date, timedelta
import math

GOALS = ('건강 유지', '근력 향상', '체지방 관리')
PARTS = ('상체', '하체', '코어')
FEEDBACK = ('쉬웠어요', '적당해요', '힘들었어요')


def day(value):
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        return None


def number(value, low, high):
    if value is None or str(value).strip() == '':
        return None
    x = float(value)
    if not math.isfinite(x) or not low <= x <= high:
        raise ValueError(f'{low}~{high} 사이의 유한한 값을 입력하세요.')
    return round(x, 1)


def measurement(weight, muscle, fat, today):
    """Ranges are input validation, not healthy ranges. All inputs optional."""
    w = number(weight, 20, 350)
    m = number(muscle, 1, 150)
    f = number(fat, 1, 75)
    if m is not None and w is not None and (m >= w or (f is not None and m > w*(1-f/100))):
        raise ValueError('골격근량·체지방률·체중의 입력값이 서로 맞지 않아요.')
    if w is None and m is None and f is None:
        return None
    return {'date': today.isoformat(), 'weight': w, 'muscle': m, 'fat': f}


def save_measurement(history, entry):
    if entry is None:
        return list(history)
    # Same day replacement, no duplicate measurement; keep a bounded history.
    rows = {r['date']: r for r in history if isinstance(r, dict) and day(r.get('date'))}
    old = rows.get(entry['date'], {})
    rows[entry['date']] = {**old, **{k:v for k,v in entry.items() if v is not None}}
    merged = rows[entry['date']]
    measurement(merged.get('weight'), merged.get('muscle'), merged.get('fat'), day(merged['date']))
    return [rows[k] for k in sorted(rows)][-365:]


def trend(history, key):
    rows = [r for r in sorted(history, key=lambda r:r['date']) if r.get(key) is not None]
    if len(rows) < 2 or (day(rows[-1]['date'])-day(rows[-2]['date'])).days < 7:
        return None
    return round(rows[-1][key]-rows[-2][key], 1)


def focus(profile):
    goal = profile.get('goal', GOALS[0])
    if goal not in GOALS:
        goal = GOALS[0]
    h = profile.get('measurements', [])
    # Measurement trends only reinforce the user's chosen goal, never prescribe a goal or intensity.
    delta = trend(h, 'fat' if goal == GOALS[2] else 'muscle') if goal != GOALS[0] else None
    reinforce = delta is not None and ((goal == GOALS[2] and delta >= 1.0) or (goal == GOALS[1] and delta <= -0.5))
    reason = '선택한 운동 목표를 반영했어요.'
    if reinforce:
        reason += ' 최근 7일 이상 간격의 체성분 변화도 참고해 같은 목표의 운동 선택 점수를 소폭 높였어요. 측정 오차가 있을 수 있어요.'
    return goal, reinforce, reason


def goal_score(ex, profile):
    goal, reinforce, _ = focus(profile)
    if ex.is_high_load:
        return 0  # body composition must never favour impact-heavy exercise
    bonus = 5 if reinforce else 0
    if goal == GOALS[2]:
        return min(15.0, (2+bonus/5)*max(0, ex.met))
    if goal == GOALS[1]:
        return (8+bonus) if ex.unit == '회' else 0
    return 0


def attempts(records, exercise_id, today):
    cutoff = today-timedelta(days=28)
    out = []
    for r in sorted(records, key=lambda r:(r.get('date',''), r.get('started_at',''))):
        d = day(r.get('date'))
        if d is None or not cutoff <= d <= today:
            continue
        for item in r.get('items', []):
            if item.get('id') != exercise_id or not item.get('sets_planned',0):
                continue
            # Unvisited exercises from stopped sessions and explicit skips are not ability measurements.
            if item.get('skipped') or item.get('sets_done',0) <= 0:
                continue
            ratio = max(0, min(1, item['sets_done']/item['sets_planned']))
            out.append((d, ratio, item.get('effort'), item.get('reps',0)))
    # One observation per date; repeated sessions cannot accelerate progression.
    unique = {}
    for row in out:
        unique[row[0]] = row
    return list(unique.values())[-3:]


def ability(records, exercise_id, today):
    rows = attempts(records, exercise_id, today)
    if not rows:
        return {'count':0, 'score':None, 'factor':1.0, 'reason':'아직 수행 기록이 없어요.'}
    completion = sum(r[1] for r in rows)/len(rows)
    feedback = [dict(zip(FEEDBACK,(1.0,0.7,0.2)))[r[2]] for r in rows if r[2] in FEEDBACK]
    success = sum(r[1]>=1 for r in rows)/len(rows)
    # Unknown effort does not count as easy. Renormalize weights when feedback is unavailable.
    score = (.5*completion + .2*success + .3*sum(feedback)/len(feedback)) if feedback else (.5*completion+.2*success)/.7
    factor, reason = 1.0, '현재 운동량 유지'
    if len(rows)>=2:
        last2 = rows[-2:]
        if sum(r[1]<.8 or r[2]=='힘들었어요' for r in last2)>=2:
            factor, reason = .9, '최근 두 운동일에 수행량이 부족하거나 힘들었어요.'
        elif all(r[1]>=1 and r[2]=='쉬웠어요' for r in last2):
            factor, reason = 1.05, '최근 두 운동일에 모든 세트를 쉽게 완료했어요.'
    return {'count':len(rows), 'score':round(100*score), 'factor':factor, 'reason':reason}


def adapt_item(item, ex, records, today, light=False):
    result = ability(records, item.id, today)
    factor = result['factor']
    if ex.is_high_load or light or factor == 1:
        return item, None
    if factor > 1:
        # Small bounded change from the baseline, not an unbounded compounding increase.
        reps = item.reps + max(1, math.floor(item.reps*.05))
    else:
        reps = max(1, math.floor(item.reps*.9))
    return replace(item, reps=reps), f'{ex.name}: {result["reason"]} ({item.reps} → {reps}{item.unit})'


def weekly_plan(records, by_id, today, goal_days, minutes=15):
    """Recompute remaining week from completed/attempted days and recent part volume."""
    goal_days = max(1, min(7, int(goal_days)))
    monday = today-timedelta(days=today.weekday())
    dates = [monday+timedelta(days=i) for i in range(7)]
    done = defaultdict(Counter)
    complete = set()
    recent = Counter()
    last = {}
    for r in records:
        d = day(r.get('date'))
        if d is None or d > today or d < today-timedelta(days=13):
            continue
        valid = False
        for it in r.get('items', []):
            ex = by_id.get(it.get('id'))
            n = max(0, it.get('sets_done',0))
            if ex is not None and n:
                valid = True
                recent[ex.part] += n
                done[d][ex.part] += n
                last[ex.part] = max(last.get(ex.part,d),d)
        if valid and r.get('completed'):
            complete.add(d)
    remaining = max(0, goal_days-sum(d in complete for d in dates))
    available = [d for d in dates if d >= today and d not in done]
    # Prefer days spaced across remaining dates; no doubling sessions to catch up.
    count = min(remaining, len(available))
    selected = set()
    previous = set(d for d in done if d in dates)
    while len(selected)<count:
        def priority(d):
            gap = min((abs((d-p).days) for p in previous|selected), default=7)
            return (gap, -d.toordinal())
        selected.add(max((d for d in available if d not in selected), key=priority))
    rows = []
    for d in dates:
        if d in done:
            label = '완료' if d in complete else '수행 기록'
            rows.append(dict(date=d, status=label, part=' · '.join(done[d]), minutes=0)); continue
        if d < today:
            rows.append(dict(date=d,status='지난 날',part='—',minutes=0)); continue
        if d not in selected:
            rows.append(dict(date=d,status='휴식',part='—',minutes=0)); continue
        # If no region has a day's rest, propose a rest day rather than forcing the goal.
        safe = [p for p in PARTS if p not in last or (d-last[p]).days>=2]
        if not safe:
            rows.append(dict(date=d,status='휴식',part='—',minutes=0)); continue
        part = min(safe, key=lambda p:(recent[p], last.get(p,date.min), PARTS.index(p)))
        last[part] = d
        recent[part] += 2  # planning proxy, not real volume
        rows.append(dict(date=d,status='추천',part=part,minutes=minutes))
    return rows


def report(records, by_id, today, history):
    monday = today-timedelta(days=today.weekday())
    weeks = [dict(start=monday-timedelta(weeks=i),minutes=0.0,sets=0) for i in range(5,-1,-1)]
    parts = Counter({p:0 for p in PARTS})
    for r in records:
        d = day(r.get('date'))
        if d is None or not weeks[0]['start']<=d<=today:
            continue
        w = (d-weeks[0]['start']).days//7
        weeks[w]['minutes'] += max(0, float(r.get('minutes',0)))
        for it in r.get('items',[]):
            n = max(0,it.get('sets_done',0))
            ex = by_id.get(it.get('id'))
            weeks[w]['sets'] += n
            if ex:
                parts[ex.part] += n
    for w in weeks:
        w['minutes'] = round(w['minutes'],1)
    series = {key:[{'date':r['date'],'value':r[key]} for r in history if r.get(key) is not None][-30:] for key in ('weight','muscle','fat')}
    return {'weeks':weeks,'parts':dict(parts),'series':series}
