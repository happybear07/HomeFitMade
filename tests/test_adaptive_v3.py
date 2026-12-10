from datetime import date, timedelta
from types import SimpleNamespace
from dataclasses import dataclass
import unittest
from homefit.logic.adaptive import (measurement, save_measurement, focus, goal_score, ability, adapt_item, weekly_plan, report)

TODAY=date(2026,12,9)

def rec(days, done=2, effort='쉬웠어요', eid='squat', skip=False, completed=True):
    return {'date':(TODAY-timedelta(days=days)).isoformat(),'completed':completed,'minutes':5,'items':[{'id':eid,'sets_done':done,'sets_planned':2,'reps':10,'effort':effort,'skipped':skip}]}

@dataclass(frozen=True)
class Item:
    id: str='squat'
    unit: str='회'
    reps: int=20
    sets: int=2
    rest_sec: int=60

class CoachLogicTests(unittest.TestCase):
    def test_measurements(self):
        self.assertIsNone(measurement('', '', '', TODAY))
        with self.assertRaises(ValueError): measurement('70','80','10',TODAY)
        with self.assertRaises(ValueError): measurement('nan','','',TODAY)
        rows=save_measurement([],measurement('70','30','20',TODAY))
        rows=save_measurement(rows,measurement('71','','',TODAY))
        self.assertEqual(len(rows),1); self.assertEqual(rows[0]['muscle'],30)

    def test_goal_only_conservative(self):
        h=[measurement('70','30','20',TODAY-timedelta(days=8)), measurement('70','30','22',TODAY)]
        p={'goal':'체지방 관리','measurements':h}
        self.assertTrue(focus(p)[1])
        self.assertEqual(goal_score(SimpleNamespace(is_high_load=True,met=9,unit='회'),p),0)
        self.assertGreater(goal_score(SimpleNamespace(is_high_load=False,met=5,unit='회'),p),goal_score(SimpleNamespace(is_high_load=False,met=2,unit='회'),p))

    def test_no_evidence(self):
        self.assertIsNone(ability([], 'squat', TODAY)['score'])
        self.assertEqual(ability([rec(0),rec(0)],'squat',TODAY)['factor'],1)
        self.assertEqual(ability([rec(1,skip=True),rec(0)],'squat',TODAY)['count'],1)
        self.assertEqual(ability([rec(1,effort=None),rec(0,effort=None)],'squat',TODAY)['factor'],1)

    def test_adjust(self):
        easy=[rec(2),rec(0)]
        hard=[rec(2,1,'힘들었어요'),rec(0,1,'힘들었어요')]
        self.assertEqual(ability(easy,'squat',TODAY)['factor'],1.05)
        self.assertEqual(ability(hard,'squat',TODAY)['factor'],.9)
        ex=SimpleNamespace(name='스쿼트',is_high_load=False)
        self.assertEqual(adapt_item(Item(),ex,easy,TODAY)[0].reps,21)
        self.assertEqual(adapt_item(Item(),ex,hard,TODAY)[0].reps,18)
        self.assertEqual(adapt_item(Item(),ex,easy,TODAY,light=True)[0].reps,20)
        ex.is_high_load=True
        self.assertEqual(adapt_item(Item(),ex,easy,TODAY)[0].reps,20)

    def test_plan_report(self):
        by_id={'squat':SimpleNamespace(part='하체')}
        rows=weekly_plan([rec(2),rec(0)],by_id,TODAY,4)
        self.assertEqual(len(rows),7)
        self.assertEqual(sum(r['status']=='완료' for r in rows),2)
        self.assertLessEqual(sum(r['status']=='추천' for r in rows),2)
        self.assertEqual(rows[2]['status'],'완료')
        data=report([rec(2),rec(0),rec(-1)],by_id,TODAY,[])
        self.assertEqual(data['weeks'][-1]['minutes'],10)
        self.assertEqual(data['parts']['하체'],4)

if __name__=='__main__': unittest.main()
