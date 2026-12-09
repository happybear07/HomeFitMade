from datetime import date, timedelta
from homefit.logic.boss import raid_state, boss_for, camera_bonus_ids, REWARD, XP_REWARD
from homefit.logic.game import quest_state

MON = date(2026,12,7)
PARTS = {'push_up':'상체','bodyweight_squat':'하체','plank':'코어'}


def rec(day, rid, ids=tuple(PARTS), sets=3, **extra):
    return {'id':rid,'date':day.isoformat(),'completed':True,'boss_eligible':True,'minutes':5,
            'items':[{'id':i,'sets_done':sets,'sets_planned':3,'skipped':False} for i in ids],**extra}


def test_weakness_and_combo():
    state=raid_state([rec(MON,'a',sets=1)],MON,PARTS)
    assert state['today_damage']==55 # 10+15+10+20
    assert state['daily'][0]['combo']==20
    assert state['remaining']==305


def test_unlimited_damage_and_duplicates():
    one=rec(MON,'a')
    state=raid_state([one,one],MON,PARTS)
    assert state['today_damage']==125
    state=raid_state([rec(MON,str(i)) for i in range(20)],MON,PARTS)
    assert state['today_damage']==2120
    assert state['daily'][0]['parts']=={'상체':600,'하체':900,'코어':600}
    assert state['defeated'] and state['earned']==REWARD


def test_rewards_stable_and_weekly_reset():
    rows=[rec(MON+timedelta(days=i),str(i)) for i in range(3)]
    day=MON+timedelta(days=2)
    s=raid_state(rows,day,PARTS)
    assert s['defeated'] and s['remaining']==0 and s['earned']==REWARD and s['xp']==XP_REWARD
    assert raid_state(rows+rows,day,PARTS)==s
    assert len(s['titles'])==1
    following=raid_state(rows,MON+timedelta(days=7),PARTS)
    assert not following['defeated'] and following['boss']['key']=='dragon'
    assert following['earned']==REWARD
    rows2=[rec(MON+timedelta(days=7+i),'next'+str(i)) for i in range(4)]
    assert raid_state(rows+rows2,MON+timedelta(days=10),PARTS)['earned']==2*REWARD


def test_quest_integration_preserves_baseline():
    rows=[rec(MON+timedelta(days=i),str(i)) for i in range(3)]
    day=MON+timedelta(days=2)
    old=quest_state([{**r,'boss_eligible':False} for r in rows],day,PARTS)
    new=quest_state(rows,day,PARTS)
    assert new['earned']==old['earned']+REWARD
    assert new['xp']==old['xp']+XP_REWARD
    assert new['daily']==old['daily'] and new['weekly']==old['weekly']


def test_only_eligible_finished_sets():
    rows=[rec(MON,'a',boss_eligible=False), rec(MON,'b',completed=False),
          rec(MON+timedelta(days=1),'c'), rec(MON,'d',sets=0)]
    r=rec(MON,'e'); r['items'][0]['skipped']=True; r['items'][1]['sets_done']=-2; r['items'][2]['sets_planned']=1
    assert raid_state(rows+[r],MON,PARTS)['today_damage']==10


def test_camera_opt_in_and_same_exercise():
    row={'exercise':'pushup','date':MON.isoformat(),'form_score':90,'good_reps':9,'duration_sec':30}
    r=rec(MON,'a',sets=1)
    profile={'camera_coach':{'enabled':True,'history':[row]}}
    assert camera_bonus_ids(profile,r['items'],MON)==['push_up']
    assert camera_bonus_ids(profile,r['items'],MON+timedelta(days=1))==[]
    assert camera_bonus_ids({'camera_coach':{'enabled':False,'history':[row]}},r['items'],MON)==[]
    assert camera_bonus_ids(profile,r['items'][1:],MON)==[]
    r['boss_camera_ids']=['push_up']
    assert raid_state([r],MON,PARTS)['today_damage']==70
    assert raid_state([r,rec(MON,'b',sets=1,boss_camera_ids=['push_up'])],MON,PARTS)['daily'][0]['critical']==15


def test_four_boss_rotation():
    assert [boss_for(MON+timedelta(days=i*7))['key'] for i in range(5)]==['golem','dragon','slime','fire','golem']
