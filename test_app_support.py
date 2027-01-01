import unittest
from datetime import date,datetime,timezone
from backend import CalorieFlow,EnergyRange
from app_support import DemoDatabase,Notices,weekly_summary,trusted_subject,contextual_notices

class AppSupportTests(unittest.TestCase):
    def setUp(self):
        self.db=DemoDatabase(); self.cf=CalorieFlow(self.db); self.uid=self.cf.ensure_user('test-a'); self.other=self.cf.ensure_user('test-b'); self.day=date(2027,1,2)
    def tearDown(self): self.db.dispose()
    def test_full_catalog(self):
        self.assertEqual(self.cf.health()['foods'],139)
        self.assertEqual(len(self.cf.list_activities()),15)
        self.assertTrue(self.cf.search_foods('pho bo'))
    def test_session_isolation(self):
        db2=DemoDatabase()
        try:
            c2=CalorieFlow(db2); user2=c2.ensure_user('test-a')
            p=self.cf.search_foods('pho bo')[0]
            self.cf.log_food(self.uid,p['portion_id'],1,meal='lunch',eaten_at=datetime(2027,1,2,1,tzinfo=timezone.utc))
            self.assertTrue(self.cf.daily_summary(self.uid,self.day)['food_logs'])
            self.assertFalse(c2.daily_summary(user2,self.day)['food_logs'])
        finally: db2.dispose()
    def test_notifications_dedup_and_scope(self):
        n=Notices(self.cf); n.refresh(self.uid,self.day); n.refresh(self.uid,self.day)
        self.assertEqual(len(n.list(self.uid)),1); self.assertEqual(n.list(self.other),[])
        ident=n.list(self.uid)[0]['notification_id']; self.assertFalse(n.mark_read(self.other,ident)); self.assertTrue(n.mark_read(self.uid,ident)); self.assertFalse(n.mark_read(self.uid,ident))
    def test_weekly_missing_not_zero(self):
        rows=weekly_summary(self.cf,self.uid,self.day); self.assertEqual(len(rows),7); self.assertIsNone(rows[-1]['intake_min']); self.assertIsNone(rows[-1]['activity_minutes'])
    def test_issuer_and_subject(self):
        self.assertEqual(trusted_subject('issuer','sub'),trusted_subject('issuer','sub'))
        self.assertNotEqual(trusted_subject('issuer2','sub'),trusted_subject('issuer','sub'))
    def test_notice_intervals(self):
        p=self.cf.search_foods('tra sua')[0]; self.cf.log_food(self.uid,p['portion_id'],1,meal='snack',eaten_at=datetime(2027,1,2,1,tzinfo=timezone.utc))
        a=self.cf.list_activities()[0];self.cf.log_activity(self.uid,a['activity_code'],10,performed_at=datetime(2027,1,2,1,tzinfo=timezone.utc))
        result=contextual_notices(self.cf.daily_summary(self.uid,self.day));self.assertEqual({r[0] for r in result},{'range','missing_activity'})

if __name__=='__main__':unittest.main()
