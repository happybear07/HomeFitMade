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
    # 보스 전리품(v1.8.0): 그 주간 보스를 한 번이라도 쓰러뜨려야 상점에 열린다. 레벨 조건은 없다.
    'frost_band': {'name':'얼음뿔 머리띠','price':90,'slot':'head','color':'#BFE8FA','level':1,'icon':'❄️','boss':'dragon','boss_name':'나태의 얼음용'},
    'flame_suit': {'name':'불꽃 마왕 운동복','price':150,'slot':'body','color':'#FF8A3D','level':1,'icon':'🔥','boss':'fire','boss_name':'불꽃의 마왕'},
    'slime_crown': {'name':'슬라임 왕관 메달','price':130,'slot':'medal','color':'#C9B6FF','level':1,'icon':'👑','boss':'slime','boss_name':'어둠의 슬라임 킹'},
    'moss_room': {'name':'이끼 동굴 운동실','price':120,'slot':'room','color':'#DDEFD9','level':1,'icon':'🪨','boss':'golem','boss_name':'게으름 골렘'},
}

# 연속 기록 보호권(v1.8.0): 코인으로 쉬는 날 하루를 지킨다. 연속 일수는 늘지 않고 끊기지만 않는다.
# 오늘(아직 운동 안 한 날) 또는 어제(운동을 못 한 날)에만 쓸 수 있고, 한 주(월~일)에 한 번까지.
SHIELD_PRICE = 50


def shield_error(day, today, shields, done):
    """보호권을 쓸 수 없으면 이유, 쓸 수 있으면 None. shields·done: date 집합."""
    if day not in (today, today - timedelta(days=1)):
        return '보호권은 오늘이나 어제에만 쓸 수 있어요.'
    if day in done:
        return '이미 운동한 날이라 보호권이 필요 없어요.'
    if day in shields:
        return '이미 보호권을 쓴 날이에요.'
    week = day - timedelta(days=day.weekday())
    if any(week <= s <= week + timedelta(days=6) for s in shields):
        return '보호권은 한 주에 한 번만 쓸 수 있어요.'
    return None


def shield_offer(today, shields, done):
    """홈에 보여 줄 보호권 제안: 끊긴 어제를 이어 붙이거나, 아직 운동 안 한 오늘을 지킨다. 해당 없으면 None."""
    yesterday = today - timedelta(days=1)
    before = yesterday - timedelta(days=1)
    if today in done or today in shields:
        return None
    # 그제까지 이어지던 연속이 어제 끊겼다면 어제를 메우는 게 먼저
    if (before in done or before in shields) and shield_error(yesterday, today, shields, done) is None:
        return {'day': yesterday, 'kind': 'yesterday'}
    if (yesterday in done or yesterday in shields) and shield_error(today, today, shields, done) is None:
        return {'day': today, 'kind': 'today'}
    return None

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
            'weekly':[dict(q,done=finished(q)) for q in weekly(monday)],'xp':len(days)*50+raid['xp'],
            'bosses':raid['defeated_keys']}

XP_PER_LEVEL = 200


def level_of(xp):
    """경험치 → 핏이 레벨(200 XP마다 1레벨, Lv.1부터)."""
    return int(xp) // XP_PER_LEVEL + 1


def buy_error(sku, owned, level, coins, bosses):
    """상점 구매 규칙. 살 수 없으면 이유, 살 수 있으면 None (SQLite·MongoDB 저장소가 같이 쓴다)."""
    item = ITEMS.get(sku)
    if not item:
        return '존재하지 않는 아이템이에요.'
    if sku in owned:
        return '이미 구매한 아이템이에요.'
    if level < item['level']:
        return '레벨 조건을 먼저 달성해 주세요.'
    if item.get('boss') and item['boss'] not in bosses:
        return f"{item['boss_name']}을 먼저 쓰러뜨려 주세요."
    if coins < item['price']:
        return '코인이 부족해요.'
    return None


def game_view(quests, owned, spent, bet, equipped, shields):
    """홈·상점·완료 화면에 넘기는 게임 정보 한 묶음. 코인 = 번 코인 − 쓴 코인 + 내기 결과."""
    return dict(quests, owned=owned, spent=spent, bet=bet, coins=quests['earned'] - spent + bet,
                equipped=equipped, growth=growth(level_of(quests['xp'])), shields=sorted(shields))


def growth(level):
    """Visible fictional strength increases each level up to level 20."""
    level=max(1,int(level)); stage=min(level,20); n=stage-1
    title='새싹 핏이' if level<3 else '운동 초심자' if level<6 else '탄탄한 핏이' if level<10 else '강철 핏이' if level<20 else '마스터 핏이'
    from .mascot import body_stage   # 몸 그림: 기본 → 탄탄(Lv.6) → 근육(Lv.10)
    return dict(level=level,stage=stage,title=title,body=body_stage(level),shoulder=31+n*1.15,arm=10+n*.43,
                chest=24+n*.83,leg=12+n*.31,muscles=min(1,n/12),abs_lines=min(3,n//4))
