import unittest
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from app_support import DemoDatabase
from backend import CalorieFlow, BackendError
from energy_profile import ProfileService,energy_estimate,mean_recorded,weight_trend

class EnergyTests(unittest.TestCase):
    def test_adult_estimate(self):
        e=energy_estimate(30,170,70,'male','light')
        self.assertEqual(e['ree'],Decimal('1617.50'))
        self.assertLess(e['tdee'].low,e['tdee'].high)
        with self.assertRaises(BackendError): energy_estimate(17,170,70,'male','light')
    def test_average_missing(self):
        r,n=mean_recorded([{'intake_min':None,'intake_max':None},{'intake_min':1600,'intake_max':1800},{'intake_min':2000,'intake_max':2200}]); self.assertEqual(n,2); self.assertEqual(r.low,1800); self.assertEqual(r.high,2000)
        self.assertEqual(mean_recorded([]),(None,0))
    def test_trend(self):
        d=date(2027,1,2); before=[(d-timedelta(days=x),70) for x in (13,10)]; after=[(d-timedelta(days=x),w) for x,w in [(4,71),(1,71)]]
        self.assertEqual(weight_trend(before+after,d),'increasing')
        self.assertEqual(weight_trend(before,d),'insufficient')
        self.assertEqual(weight_trend(before+[(x,70) for x,_ in after],d),'stable')
        self.assertEqual(weight_trend(before+[(x,69) for x,_ in after],d),'decreasing')
    def test_demo_migration_and_user_scope(self):
        db=DemoDatabase(); cf=CalorieFlow(db); p=ProfileService(cf); p.ensure_demo_schema();p.ensure_demo_schema(); a=cf.ensure_user('a');b=cf.ensure_user('b');d=date(2027,1,2)
        try:
            p.save(a,1997,170,'male','light',d); self.assertEqual(p.get(a)['estimate_sex'],'male');self.assertEqual(p.get(b),{})
            p.record_weight(a,70,datetime(2027,1,2,1,tzinfo=timezone.utc)); self.assertEqual(len(p.weights(a,d)),1); self.assertEqual(p.weights(b,d),[])
            ident=p.weights(a,d)[0]['weight_log_id'];self.assertFalse(p.delete_weight(b,ident));self.assertTrue(p.delete_weight(a,ident))
        finally: db.dispose()

if __name__=='__main__': unittest.main()
