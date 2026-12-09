from homefit.logic.assessment import summarize, next_step, effective_level


def row(good, total, form):
    return dict(good_reps=good, reps=total, form_score=form, date='2026-12-09')


def draft():
    return {'id':'x','steps':{'pushup':row(7,8,88),'squat':row(16,18,89),'leg_raise':row(3,4,75)}}


def test_order_and_incomplete():
    assert next_step({})[0]=='pushup'
    assert summarize({}) is None
    assert next_step({'steps':{'pushup':row(7,8,88)}})[0]=='squat'
    assert summarize({'steps':{'pushup':row(7,8,88)}}) is None


def test_three_part_levels():
    r=summarize(draft())
    assert r['overall']=='초급'
    assert [r['parts'][p]['level'] for p in ('상체','하체','코어')]==['중급','고급','초급']
    assert next_step(draft()) is None


def test_zero_not_valid_and_quality_gate():
    d=draft(); d['steps']['pushup']=row(0,0,0)
    assert summarize(d) is None
    d['steps']['pushup']=row(10,20,50)
    assert summarize(d)['parts']['상체']['level']=='초급'


def test_consent_and_conservative_routine():
    a=summarize(draft());u={'level':'중급','camera_coach':{'assessment':a}}
    assert effective_level(u,'전신')=='중급'
    a['applied']=True
    assert effective_level(u,'전신')=='초급'
    assert effective_level(u,'상체')=='중급'
    assert effective_level(u,'하체')=='중급'
    assert effective_level(u,'코어')=='초급'
    u['level']='고급'
    assert effective_level(u,'하체')=='고급'
    a['applied']=False
    assert effective_level(u,'코어')=='고급'
