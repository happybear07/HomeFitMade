"""Optional ranking after the original BMI/level filter. Default rule stays unchanged."""
from collections import Counter
from datetime import date, timedelta

MODES=('기본','다양하게')

def preference_inputs(user, records, today):
    recent=Counter()
    cutoff=(today-timedelta(days=13)).isoformat()
    for record in records:
        if cutoff<=record.get('date','')<=today.isoformat():
            for it in record.get('items',[]):
                if it.get('sets_done',0)>0:
                    recent[it['id']]+=it['sets_done']
    return dict(preferred=tuple(user.get('favorites',[])),avoided=tuple(user.get('avoided',[])),recent=recent)

def rank_score(ex, level, base_id, preferred, recent, mode):
    # Project policy scores, not a clinical model.
    return (20*(ex.level==level)+8*(ex.id==base_id)+35*(ex.id in preferred)
            - (min(30,3*recent.get(ex.id,0)) if mode=='다양하게' else 0))
