"""Weekly personal raid, derived from recorded workouts, not reward button clicks."""
from datetime import date, timedelta
from collections import defaultdict

PARTS = ('상체', '하체', '코어')
BOSSES = (
    ('golem', '게으름 골렘', '하체', 360, '대지의 수호자'),
    ('dragon', '나태의 얼음용', '상체', 380, '서리 파괴자'),
    ('slime', '어둠의 슬라임 킹', '코어', 400, '심연의 탐험가'),
    ('fire', '불꽃의 마왕', '전신', 420, '불꽃의 용사'),
)
EPOCH = date(2026, 12, 7)
REWARD = 60
XP_REWARD = 100
CAMERA_IDS = {'pushup':'push_up','knee_pushup':'knee_push_up','squat':'bodyweight_squat',
              'bridge':'glute_bridge','leg_raise':'lying_leg_raise'}


def monday(day):
    return day - timedelta(days=day.weekday())


def boss_for(day):
    week = monday(day)
    idx = ((week-EPOCH).days//7) % len(BOSSES)
    key, name, weak, hp, title = BOSSES[idx]
    return dict(key=key,name=name,weak=weak,hp=hp,title=title,week=week.isoformat(),
                end=(week+timedelta(days=6)).isoformat())


def camera_bonus_ids(user, items, day):
    """Opt-in; snapshot eligibility only, not camera history or images. No standalone damage."""
    profile = user.get('camera_coach', {})
    if not profile.get('enabled'):
        return []
    done = {i.get('id') for i in items if i.get('sets_done',0)>0 and not i.get('skipped')}
    eligible = {CAMERA_IDS.get(r.get('exercise')) for r in profile.get('history',[])
                if r.get('date')==day.isoformat() and r.get('form_score',0)>=80
                and r.get('good_reps',0)>=3 and r.get('duration_sec')==30}
    return sorted(done & eligible - {None})


def _daily(records, today, parts):
    days = defaultdict(lambda: {'sets':defaultdict(int),'camera':False})
    seen = set()
    for r in records:
        if not r.get('boss_eligible') or not (r.get('completed') or r.get('boss_live')):
            continue
        try: day = date.fromisoformat(r['date'])
        except (ValueError,TypeError,KeyError): continue
        if not EPOCH<=day<=today: continue
        rid = r.get('id')
        if not rid or rid in seen: continue
        seen.add(rid)
        for item in r.get('items',[]):
            part = parts.get(item.get('id'))
            n = item.get('sets_done',0)
            planned = item.get('sets_planned',0)
            if part not in PARTS or type(n) is not int or type(planned) is not int or n<=0 or planned<=0:
                continue
            if item.get('skipped') and not r.get('boss_live'): continue
            days[day]['sets'][part] += min(n,planned,3)
            if item.get('id') in r.get('boss_camera_ids',[]): days[day]['camera']=True
    return days


def _damage(day, data):
    weak = boss_for(day)['weak']
    per = {p:n*(15 if p==weak else 10) for p,n in data['sets'].items() if n>0}
    combo = (30 if weak=='전신' else 20) if len(per)==3 else 10 if len(per)==2 else 0
    critical = 15 if data['camera'] and per else 0
    return dict(damage=sum(per.values())+combo+critical,parts=per,combo=combo,critical=critical)


def raid_state(records, today, parts):
    days = _daily(records,today,parts)
    weeks = defaultdict(int)
    for day,data in days.items(): weeks[monday(day)] += _damage(day,data)['damage']
    current = monday(today)
    boss = boss_for(today)
    raw = weeks.get(current,0)
    defeated = sorted(w for w,total in weeks.items() if total>=boss_for(w)['hp'])
    daily = []
    for i in range(7):
        day = current + timedelta(days=i)
        dmg = _damage(day,days.get(day,{'sets':{},'camera':False}))
        daily.append(dict(date=day.isoformat(),**dmg))
    return dict(boss=boss,remaining=max(0,boss['hp']-raw),damage=min(raw,boss['hp']),
                defeated=raw>=boss['hp'],daily=daily,today_damage=daily[today.weekday()]['damage'],
                wins=len(defeated),earned=len(defeated)*REWARD,xp=len(defeated)*XP_REWARD,
                reward=REWARD,xp_reward=XP_REWARD,chart_max=max([boss['hp'], *[d['damage'] for d in daily]]),
                titles=sorted({boss_for(w)['title'] for w in defeated}),
                defeated_keys=sorted({boss_for(w)['key'] for w in defeated}))
