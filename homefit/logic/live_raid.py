"""Live raid preview uses exactly the existing weekly reward calculation."""
from math import isfinite
from .boss import raid_state, camera_bonus_ids, CAMERA_IDS
from .challenge import plausible

TECHNIQUES = {'상체': '파워 임팩트', '하체': '대지 강타', '코어': '에너지 버스트'}
POSE_KEYS = {v:k for k,v in CAMERA_IDS.items()}


def step_key(state):
    return f"{state['workout_id']}:{state['i']}:{state['set']}"


def virtual_record(state, user, day, extra=False):
    items=[]
    for i, item in enumerate(state['items']):
        done=min(item['sets'], state['done'][i]+int(extra and i==state['i']))
        items.append({**item,'sets_done':done,'sets_planned':item['sets'], 'skipped':i in state['skipped']})
    return dict(id=state['workout_id'],date=day.isoformat(),completed=True,boss_eligible=True,
                boss_live=True,items=items,boss_camera_ids=camera_bonus_ids(user,items,day))


def preview(records, state, user, day, parts):
    if state.get('raid_practice'):
        records=[]  # Rematch HP is independent of the saved weekly raid.
    base=raid_state(records,day,parts)
    before=raid_state([*records,virtual_record(state,user,day)],day,parts)
    after=raid_state([*records,virtual_record(state,user,day,True)],day,parts)
    delta=max(0,before['remaining']-after['remaining'])
    item=state['items'][state['i']]
    part=parts.get(item['id'])
    # At most 60% of the ordinary set value goes to repeated strikes.
    small_budget=min(delta, 9 if part==base['boss']['weak'] else 6)*100
    # Always reserve part of any nonzero damage for the final special.
    small_budget=min(small_budget,delta*(40 if item['reps']==1 else 60))
    return dict(raid=before, saved=base['remaining'],delta=delta,small_budget=small_budget,
                target=item['reps'],technique=TECHNIQUES.get(part,'피니시 공격'),
                weak=part==base['boss']['weak'],pose=POSE_KEYS.get(item['id']) if item['unit']=='회' else None,
                step=step_key(state))


def validate_set(state, form):
    """Reject stale steps and malformed camera claims. Manual sets remain self-reported."""
    if form.get('raid_step') != step_key(state):
        return '이미 처리했거나 만료된 세트예요.'
    item=state['items'][state['i']]
    if form.get('raid_mode')=='manual':
        return None
    if form.get('raid_mode')!='camera' or item['unit']!='회':
        return '운동 방식이 올바르지 않아요.'
    pose=POSE_KEYS.get(item['id'])
    if not pose or form.get('exercise')!=pose or form.get('source')!='camera':
        return '선택한 운동의 카메라 결과가 아니에요.'
    data={k:form.get(k) for k in ('reps','good_reps','partial_reps','form_score','duration_sec','source')}
    try:
        if not isfinite(float(data['duration_sec'])):
            return '운동 시간이 올바르지 않아요.'
        error=plausible(data,3600,pose)
        if error: return error
        if int(data['good_reps'])!=item['reps']:
            return '목표 정자세 횟수를 채워야 세트가 완료돼요.'
    except (ValueError,TypeError,OverflowError):
        return '카메라 결과를 확인할 수 없어요.'
    return None
