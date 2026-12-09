from datetime import date
from homefit.logic.boss import raid_state
from homefit.logic.live_raid import preview, step_key, validate_set, virtual_record

DAY=date(2026,12,7)
PARTS={'bodyweight_squat':'하체','push_up':'상체','plank':'코어'}

def state():
    return dict(workout_id='raid-test',i=0,set=1,done=[0,0,0],skipped=[],items=[
        dict(id='bodyweight_squat',unit='회',reps=10,sets=3,rest_sec=60),
        dict(id='push_up',unit='회',reps=10,sets=3,rest_sec=60),
        dict(id='plank',unit='초',reps=20,sets=2,rest_sec=60)])

def test_rep_preview_matches_existing_boss_damage():
    s=state(); v=preview([],s,{},DAY,PARTS)
    assert v['raid']['remaining']==360 and v['delta']==15 and v['small_budget']==900
    assert v['pose']=='squat' and v['weak']
    s['done'][0]=1;s['set']=2
    assert preview([],s,{},DAY,PARTS)['raid']['remaining']==345

def test_combo_reconciles():
    s=state(); s['done']=[1,0,0];s['i']=1
    v=preview([],s,{},DAY,PARTS)
    assert v['delta']==20 # 10 set plus 10 two-part combo
    assert v['small_budget']==600
    s['done'][1]=1;s['i']=2
    assert preview([],s,{},DAY,PARTS)['delta']==20 # 10 set plus 10 additional three-part combo

def test_partial_saved_and_skipped_completed_sets_count():
    s=state();s['done'][0]=1;s['skipped']=[0]
    record=virtual_record(s,{},DAY);record['completed']=False
    assert raid_state([record,record],DAY,PARTS)['today_damage']==15
    assert raid_state([{**record,'boss_live':False}],DAY,PARTS)['today_damage']==0

def test_no_daily_cap_and_duplicate_record():
    s=state();s['done']=[3,3,2]
    rows=[{**virtual_record(s,{},DAY),'id':str(i)} for i in range(5)]
    assert raid_state(rows[:2],DAY,PARTS)['today_damage']==210
    v=preview(rows[:2],state(),{},DAY,PARTS)
    assert v['delta']==15 and v['small_budget']==900
    assert raid_state(rows,DAY,PARTS)['defeated']
    assert preview(rows,state(),{},DAY,PARTS)['delta']==0
    practice={**state(),'raid_practice':True}
    v=preview(rows,practice,{},DAY,PARTS)
    assert v['raid']['remaining']==360 and v['delta']==15
    r=virtual_record(s,{},DAY)
    assert preview([r],s,{},DAY,PARTS)['delta']==0

def test_set_validation_rejects_stale_and_bad_camera():
    s=state(); key=step_key(s)
    form=dict(raid_step=key,raid_mode='camera',exercise='squat',source='camera',reps='10',good_reps='10',partial_reps='0',form_score='100',duration_sec='30')
    assert validate_set(s,form) is None
    assert validate_set(s,{**form,'raid_step':'old'})
    assert validate_set(s,{**form,'good_reps':'9','form_score':'90'})
    assert validate_set(s,{**form,'exercise':'pushup'})
    assert validate_set(s,{**form,'source':'file'})
    assert validate_set(s,{**form,'duration_sec':'0'})
    assert validate_set(s,{**form,'duration_sec':'NaN'})
    assert validate_set(s,{**form,'raid_mode':'manual'}) is None
