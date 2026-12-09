"""Deterministic, non-punitive rewards. No payments or random loot."""
from datetime import date, timedelta
from collections import defaultdict
from .boss import raid_state

ITEMS = {
    'mint_band': {'name':'민트 헤드밴드','price':30,'slot':'head','color':'#4DFFCF','level':1,'icon':'🎽'},
    'sun_band': {'name':'햇살 헤드밴드','price':60,'slot':'head','color':'#F6C65B','level':2,'icon':'☀️'},
    'blue_shorts': {'name':'블루 운동복','price':45,'slot':'body','color':'#77A7E7','level':1,'icon':'🩳'},
    'mint_shorts': {'name':'민트 운동복','price':80,'slot':'body','color':'#43C8A2','level':2,'icon':'👕'},
    'star_medal': {'name':'별빛 메달','price':100,'slot':'medal','color':'#F6C65B','level':3,'icon':'🏅'},
    'rose_medal': {'name':'로즈 메달','price':160,'slot':'medal','color':'#ECA6AB','level':4,'icon':'🏅'},
    'forest_room': {'name':'숲속 운동실','price':120,'slot':'room','color':'#D3EEE0','level':3,'icon':'🌿'},
    'sunset_room': {'name':'노을 운동실','price':180,'slot':'room','color':'#F8DDC8','level':5,'icon':'🌅'},
}

def _date(record):
    try: return date.fromisoformat(record['date'])
    except (KeyError, TypeError, ValueError): return None

# 스스로 체크하는 생활 퀘스트(운동 기록으로는 알 수 없어서 사용자가 하루 한 번 눌러 완료한다).
# 오늘 날짜만 체크할 수 있고, 한 번 체크하면 되돌리지 않는다(이미 쓴 코인이 음수가 되지 않게).
HABITS = {
    'diet': dict(name='채소·단백질 챙긴 한 끼', icon='diet', coins=10),
    'run':  dict(name='20분 걷기·러닝', icon='run', coins=15),
}


def quest_state(records, today, parts_by_id, checks=()):
    """Reward once per period. 운동 퀘스트는 완료한 기록에서, 생활 퀘스트는 체크(checks)에서 계산한다.
    checks: (날짜, 퀘스트 id) 쌍 목록. 미래 날짜나 모르는 퀘스트는 무시한다."""
    days=defaultdict(lambda: {'minutes':0.0,'parts':set()})
    for r in records:
        d=_date(r)
        if not d or d>today or not r.get('completed'): continue
        # Completion can include skipped exercises. Count only performed sets.
        items=[i for i in r.get('items',[]) if i.get('sets_done',0)>0]
        if not items: continue
        days[d]['minutes']+=max(0,float(r.get('minutes',0)))
        days[d]['parts'].update(parts_by_id[i['id']] for i in items if i.get('id') in parts_by_id)
    weeks=defaultdict(set)
    for d in days: weeks[d-timedelta(days=d.weekday())].add(d)
    checked=defaultdict(set)
    for d,qid in checks:
        d=d if isinstance(d,date) else date.fromisoformat(str(d))
        if d<=today and qid in HABITS: checked[d].add(qid)
    def daily(d):
        return [dict(id='start',name='오늘 루틴 마무리하기',icon='routine',progress=int(d in days),target=1,coins=10,check=False)]+[
                dict(id=k,name=h['name'],icon=h['icon'],progress=int(k in checked.get(d,())),target=1,coins=h['coins'],check=True)
                for k,h in HABITS.items()]
    def weekly(d):
        return [dict(id='habit',name='이번 주 3일 운동하기',icon='streak',progress=min(3,len(weeks.get(d,set()))),target=3,coins=30)]
    def finished(q): return q['progress']>=q['target']
    earned=sum(q['coins'] for d in set(days)|set(checked) for q in daily(d) if finished(q))
    earned+=sum(q['coins'] for d in weeks for q in weekly(d) if finished(q))
    monday=today-timedelta(days=today.weekday())
    raid=raid_state(records,today,parts_by_id)
    return {'earned':earned+raid['earned'],'daily':[dict(q,done=finished(q)) for q in daily(today)],
            'weekly':[dict(q,done=finished(q)) for q in weekly(monday)],'xp':len(days)*50+raid['xp']}

def growth(level):
    """Visible fictional strength increases each level up to level 20."""
    level=max(1,int(level)); stage=min(level,20); n=stage-1
    title='새싹 핏이' if level<3 else '운동 초심자' if level<6 else '탄탄한 핏이' if level<10 else '강철 핏이' if level<20 else '마스터 핏이'
    from .mascot import body_stage   # 몸 그림: 기본 → 탄탄(Lv.6) → 근육(Lv.10)
    return dict(level=level,stage=stage,title=title,body=body_stage(level),shoulder=31+n*1.15,arm=10+n*.43,
                chest=24+n*.83,leg=12+n*.31,muscles=min(1,n/12),abs_lines=min(3,n//4))
