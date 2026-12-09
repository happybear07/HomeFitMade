"""Private, fixed-window camera benchmarks and conservative routine caps."""
from bisect import bisect_right
from datetime import date, timedelta
import json
from statistics import mean, pstdev
from .challenge import EXERCISES, plausible, MIN_REP_SEC

WINDOW = 30
MAX_HISTORY = 20  # per exercise
IDS = {'pushup':'push_up','knee_pushup':'knee_push_up','squat':'bodyweight_squat',
       'bridge':'glute_bridge','leg_raise':'lying_leg_raise'}


def clean_result(form, exercise):
    if exercise not in EXERCISES or form.get('exercise') != exercise or form.get('source') != 'camera':
        raise ValueError('선택한 종목의 실시간 카메라 결과만 저장할 수 있어요.')
    data = {k: form.get(k) for k in ('reps','good_reps','partial_reps','form_score','duration_sec','source')}
    error = plausible(data, WINDOW, exercise)
    if error: raise ValueError(error)
    if float(data['duration_sec']) != WINDOW or form.get('finish_reason') != 'timeout':
        raise ValueError('30초 측정을 완료한 결과만 비교할 수 있어요. 힘들면 중단해도 괜찮아요.')
    try:
        raw = form.get('trace_ms','')
        if len(raw)>2000: raise ValueError()
        trace = json.loads(raw)
        if not isinstance(trace,list) or len(trace)!=int(data['good_reps']): raise ValueError()
        if any(type(t) is not int or not 0<t<=WINDOW*1000 for t in trace): raise ValueError()
        if any(b-a < int(MIN_REP_SEC[exercise]*1000)-100 for a,b in zip(trace,trace[1:])): raise ValueError()
    except (TypeError,ValueError,OverflowError):
        raise ValueError('정자세 시간 기록이 올바르지 않아요.') from None
    gaps = [(b-a)/1000 for a,b in zip(trace,trace[1:])]
    return {**{k:int(data[k]) for k in ('reps','good_reps','partial_reps','form_score')},
            'exercise':exercise,'duration_sec':WINDOW,'trace_ms':trace,
            'avg_gap':round(mean(gaps),2) if gaps else None,
            'sd_gap':round(pstdev(gaps),2) if len(gaps)>=2 else None}


def past_at(trace, elapsed_ms):
    return bisect_right(trace, elapsed_ms)


def comparison(row, ghost=None):
    """Cumulative successful reps at the same elapsed time, not interpolated speed."""
    return [{'seconds':s,'current':past_at(row['trace_ms'],s*1000),
             'past':past_at(ghost['trace_ms'],s*1000) if ghost else None}
            for s in range(0,WINDOW+1,5)]


def history(profile, exercise):
    return [r for r in profile.get('history',[]) if r.get('exercise')==exercise]


def add_result(profile, row):
    rows = list(profile.get('history',[]))
    if any(r.get('id')==row['id'] for r in rows): return profile
    # Only retain the most recent 20 measurements per exercise.
    keep = history(profile,row['exercise'])[-(MAX_HISTORY-1):] + [row]
    return {**profile,'history':[r for r in rows if r.get('exercise')!=row['exercise']]+keep}


def dose_cap(item, profile, today):
    """Only reduce the same exercise's repeat target; never raise or infer a fitness grade."""
    if not profile.get('enabled') or item.unit!='회': return item.reps, None
    key = next((k for k,v in IDS.items() if v==item.id),None)
    if not key: return item.reps,None
    by_day = {}
    for r in history(profile,key):
        try: d = date.fromisoformat(r['date'])
        except (TypeError,ValueError,KeyError): continue
        if today-timedelta(days=28)<=d<=today and r['good_reps']>0:
            by_day[d]=r
    if len(by_day)<2: return item.reps,None
    rows = [by_day[d] for d in sorted(by_day)[-2:]]
    # A low observed count or low form score warrants a conservative target;
    # do not infer maximal capacity, and do not prescribe an increase.
    cap = max(1, int(min(r['good_reps'] for r in rows)*.8))
    if cap>=item.reps: return item.reps,None
    return cap, '최근 서로 다른 두 날의 카메라 측정에서 관찰된 정자세 횟수를 참고해 이 종목의 횟수를 줄였어요.'
