from datetime import date
import json
import pytest
from homefit.logic.camera_coach import clean_result, add_result, dose_cap, past_at, comparison
from homefit.models import RoutineItem

def form(**kw):
    return dict({'exercise':'pushup','source':'camera','reps':'5','good_reps':'4','partial_reps':'0','form_score':'80','duration_sec':'30','finish_reason':'timeout','trace_ms':'[3000,7000,12000,22000]'},**kw)

def test_valid_and_replay():
    row=clean_result(form(),'pushup')
    assert past_at(row['trace_ms'],7000)==2
    assert past_at(row['trace_ms'],0)==0
    assert past_at(row['trace_ms'],30000)==4
    assert row['avg_gap']==6.33
    assert comparison(row,row)[2]=={'seconds':10,'current':2,'past':2}

@pytest.mark.parametrize('kw',[{'source':'file'},{'duration_sec':'20'},{'finish_reason':'user'},{'trace_ms':'[3000,7000]'},{'trace_ms':'[3000,3001,12000,22000]'},{'trace_ms':'[3000,7000,12000,31000]'}])
def test_bad(kw):
    with pytest.raises(ValueError): clean_result(form(**kw),'pushup')

def test_history_cap_and_dose():
    p={'enabled':True}
    for i in range(30):
        p=add_result(p,dict(clean_result(form(),'pushup'),id=str(i),date='2026-12-08' if i%2 else '2026-12-07'))
    assert len(p['history'])==20
    item=RoutineItem('push_up','회',10,2,60)
    assert dose_cap(item,p,date(2026,12,9))[0]==3
    assert dose_cap(item,{},date(2026,12,9))[0]==10
    assert dose_cap(item,p,date(2027,2,1))[0]==10
    assert dose_cap(RoutineItem('bodyweight_squat','회',10,2,60),p,date(2026,12,9))[0]==10
    assert add_result(p,p['history'][-1])==p
