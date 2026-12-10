from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
import json
import pytest
from homefit.logic.game import quest_state, growth
from homefit.logic.preferences import preference_inputs, rank_score
from homefit.storage.accounts import AccountStore

TODAY=date(2026,12,7)
PARTS={'a':'상체','b':'하체'}
PW='Strong-demo-password!'

def record(day=TODAY,rid='r1',completed=True,minutes=4):
    return dict(id=rid,date=day.isoformat(),completed=completed,minutes=minutes,items=[{'id':'a','sets_done':1},{'id':'b','sets_done':1}])

def test_quest_unique_periods_and_future():
    result=quest_state([record(),record(rid='r2'),record(day=TODAY+timedelta(days=1)),record(day=TODAY-timedelta(days=1),completed=False)],TODAY,PARTS)
    assert result['xp']==50 and result['earned']==10          # 루틴 마무리만 기록으로 자동 완료
    assert [q['id'] for q in result['daily'] if q['done']]==['start']
    assert not result['weekly'][0]['done']

def test_quest_uses_performed_sets():
    r=record();r['items']=[{'id':'a','sets_done':0}]
    assert quest_state([r],TODAY,PARTS)['earned']==0

def test_quest_weekly_reward_once():
    sun=date(2026,12,13)
    r=[record(TODAY+timedelta(days=i),str(i)) for i in range(3)]
    assert quest_state(r,sun,PARTS)['earned']==60                # 3일 × 10 + 주간 30
    assert quest_state(r,sun+timedelta(days=1),PARTS)['earned']==60
    assert not quest_state(r,sun+timedelta(days=1),PARTS)['weekly'][0]['done']

def test_habit_checks_diet_and_run():
    # 식단·러닝은 직접 체크: 하루 한 번만, 미래 날짜·모르는 퀘스트는 무시
    checks=[(TODAY,'diet'),(TODAY.isoformat(),'run'),(TODAY,'diet'),(TODAY+timedelta(days=1),'run'),(TODAY,'move')]
    result=quest_state([record()],TODAY,PARTS,checks)
    assert all(q['done'] for q in result['daily']) and result['earned']==35
    assert quest_state([],TODAY,PARTS,[(TODAY,'run')])['earned']==15 and quest_state([],TODAY,PARTS,[(TODAY,'run')])['xp']==0

def test_store_habit_check_once(tmp_path):
    s=AccountStore(tmp_path); a=s.register('alpha',PW,True)
    assert s.game(a,TODAY,PARTS)['coins']==0
    assert s.check_habit(a,TODAY,'run') and s.check_habit(a,TODAY,'run')    # 두 번 눌러도 한 번
    assert not s.check_habit(a,TODAY,'balance')                             # 모르는 퀘스트
    assert s.game(a,TODAY,PARTS)['coins']==15 and s.export(a)['habit_checks']==[(TODAY.isoformat(),'run')]

def test_growth_changes_each_level_then_caps():
    for n in range(1,20):
        assert growth(n+1)['arm']>growth(n)['arm']
        assert growth(n+1)['shoulder']>growth(n)['shoulder']
    assert growth(21)['arm']==growth(20)['arm']
    assert growth(21)['level']==21

def test_preference_recent_window_and_scores():
    from types import SimpleNamespace
    user={'favorites':['a'],'avoided':['b']}
    r=[record(TODAY),record(TODAY-timedelta(days=14),'old')]
    p=preference_inputs(user,r,TODAY)
    assert p['recent']['a']==1 and p['avoided']==('b',)
    ex=SimpleNamespace(id='a',level='중급')
    assert rank_score(ex,'중급','a',p['preferred'],p['recent'],'다양하게')==60

def test_account_and_profile_isolation(tmp_path):
    s=AccountStore(tmp_path); a=s.register('alpha',PW,True); b=s.register('beta',PW,True)
    assert s.account(a)['admin']==1 and s.account(b)['admin']==0
    assert s.authenticate('ALPHA',PW)==a and s.authenticate('beta','incorrect-pass') is None
    with pytest.raises(ValueError):s.register('Alpha',PW)
    s.user_repo(a).save({'height_cm':177.123,'weight_kg':68.912,'private':'profile-only-alpha'})
    s.record_repo(a).append(record())
    assert s.user_repo(b).get() is None and s.record_repo(b).all()==[]
    assert s.record_repo(b).get('r1') is None
    s.record_repo(b).update('r1',feedback='wrong-account')
    assert 'feedback' not in s.record_repo(a).get('r1')
    with s.db() as c:
        hash_value=c.execute('SELECT password FROM accounts WHERE id=?',(a,)).fetchone()[0]
        assert PW not in hash_value and hash_value.startswith('scrypt:')
        blob=c.execute('SELECT payload FROM profiles WHERE owner=?',(a,)).fetchone()[0]
        assert b'profile-only-alpha' not in blob
        assert b'177.123' not in blob
    s2=AccountStore(tmp_path)
    assert s2.user_repo(a).get()['height_cm']==177.123

def test_record_idempotence(tmp_path):
    s=AccountStore(tmp_path); a=s.register('alpha',PW)
    r=s.record_repo(a)
    r.append(record());r.append(record(minutes=99))
    assert len(r.all())==1 and r.all()[0]['minutes']==4

def test_shop_purchase_atomic_equip_delete(tmp_path):
    s=AccountStore(tmp_path);a=s.register('alpha',PW);b=s.register('beta',PW)
    s.record_repo(a).append(record()); s.check_habit(a,TODAY,'diet'); s.check_habit(a,TODAY,'run')
    assert s.game(a,TODAY,PARTS)['coins']==35
    assert s.buy(b,'mint_band',TODAY,PARTS) is not None
    assert s.equip(b,'mint_band') is not None
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(lambda _:s.buy(a,'mint_band',TODAY,PARTS),range(2)))
    assert outcomes.count(None)==1 and s.game(a,TODAY,PARTS)['coins']==5
    assert s.equip(a,'mint_band') is None
    assert s.game(a,TODAY,PARTS)['equipped']=={'head':'mint_band'}
    assert s.equip(a,'mint_band') is None
    assert not s.game(a,TODAY,PARTS)['equipped']
    s.user_repo(a).save({'height_cm':170});s.delete(a)
    assert s.account(a) is None and s.record_repo(a).all()==[] and s.user_repo(a).get() is None
    assert s.game(a,TODAY,PARTS)['owned']==set()
    assert s.account(b) is not None

def test_missing_key_fails_closed(tmp_path):
    s=AccountStore(tmp_path);s.register('alpha',PW)
    (tmp_path/'account_data.key').unlink()
    with pytest.raises(RuntimeError):AccountStore(tmp_path)


def test_server_session_revoked(tmp_path):
    s=AccountStore(tmp_path); a=s.register('alpha',PW); b=s.register('beta',PW)
    token=s.new_session(a)
    assert s.session_account(a,token)['username']=='alpha'
    assert s.session_account(b,token) is None
    s.end_session(a,token)
    assert s.session_account(a,token) is None
