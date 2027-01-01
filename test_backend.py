"""Offline repository + service tests using SQLite with a PostgreSQL-shaped fixture.
Run: python -m unittest -v test_backend
Does not require database credentials or network; does not prove PG driver integration.
"""
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
import sqlite3
import unittest
from backend import CalorieFlow, BackendError, EnergyRange, portion_energy, activity_energy, day_bounds, normalize_search


class SQLiteSession:
    def __init__(self, conn): self.conn=conn
    def _params(self,p):
        return {k:(str(v) if isinstance(v, Decimal) else v.isoformat() if isinstance(v,datetime) else v) for k,v in p.items()}
    def rows(self,sql,**params): return [dict(r) for r in self.conn.execute(sql,self._params(params)).fetchall()]
    def execute(self,sql,**params): self.conn.execute(sql,self._params(params))


class SQLiteDB:
    def __init__(self):
        self.conn=sqlite3.connect(':memory:'); self.conn.row_factory=sqlite3.Row
        self.conn.executescript('''
PRAGMA foreign_keys=ON;
CREATE TABLE sources(source_id TEXT PRIMARY KEY,name TEXT,url TEXT);
CREATE TABLE foods(food_id TEXT PRIMARY KEY,name_vi TEXT,name_en TEXT,cuisine TEXT,food_type TEXT,brand TEXT);
CREATE TABLE food_portions(portion_id TEXT PRIMARY KEY,food_id TEXT REFERENCES foods,source_id TEXT REFERENCES sources,unit TEXT,quantity NUMERIC,grams NUMERIC,kcal_min NUMERIC,kcal_max NUMERIC,status TEXT);
CREATE VIEW food_catalog AS SELECT f.*,p.portion_id,p.unit,p.quantity,p.grams,p.kcal_min,p.kcal_max,p.status,s.name AS source_name,s.url AS source_url FROM foods f JOIN food_portions p USING(food_id) JOIN sources s USING(source_id);
CREATE TABLE app_users(user_id TEXT PRIMARY KEY,auth_subject TEXT UNIQUE,timezone TEXT);
CREATE TABLE recipes(recipe_id INTEGER PRIMARY KEY,user_id TEXT REFERENCES app_users,name TEXT,servings NUMERIC,created_at TEXT DEFAULT CURRENT_TIMESTAMP,UNIQUE(recipe_id,user_id));
CREATE TABLE recipe_ingredients(ingredient_id INTEGER PRIMARY KEY,recipe_id INTEGER REFERENCES recipes,portion_id TEXT REFERENCES food_portions,quantity NUMERIC,kcal_min_snapshot NUMERIC,kcal_max_snapshot NUMERIC);
CREATE TABLE food_logs(log_id INTEGER PRIMARY KEY,user_id TEXT REFERENCES app_users,portion_id TEXT REFERENCES food_portions,recipe_id INTEGER,eaten_at TEXT,meal TEXT,quantity NUMERIC,kcal_min_snapshot NUMERIC,kcal_max_snapshot NUMERIC,CHECK((portion_id IS NULL) <> (recipe_id IS NULL)),FOREIGN KEY(recipe_id,user_id) REFERENCES recipes(recipe_id,user_id));
CREATE TABLE activities(activity_code TEXT PRIMARY KEY,activity_vi TEXT,category TEXT,met NUMERIC,source_url TEXT);
CREATE TABLE activity_logs(activity_log_id INTEGER PRIMARY KEY,user_id TEXT REFERENCES app_users,activity_code TEXT REFERENCES activities,performed_at TEXT,duration_minutes NUMERIC,distance_m NUMERIC,estimated_kcal NUMERIC,met_snapshot NUMERIC);
INSERT INTO sources VALUES('s','Test source','https://example.invalid');
INSERT INTO foods VALUES ('rice','Cơm trắng chín','White rice','Quốc tế','basic',''),('chicken','Ức gà','Chicken breast','Quốc tế','ingredient',''),('tea','Trà sữa','Milk tea','Việt Nam','drink',''),('pho','Phở bò','Beef pho','Việt Nam','dish','');
INSERT INTO food_portions VALUES ('rice100','rice','s','g',100,100,130,130,'reference'),('bowl','rice','s','chén',1,150,195,195,'estimate'),('chicken100','chicken','s','g',100,100,120,120,'reference'),('tea1','tea','s','ly',1,NULL,400,600,'estimate'),('pho1','pho','s','tô',1,NULL,450,450,'estimate'),('bad','pho','s','tô',1,NULL,1,1,'review');
INSERT INTO activities VALUES ('walk','Đi bộ','walking',3.8,'https://example.invalid');
''')
    @contextmanager
    def transaction(self):
        with self.conn:
            yield SQLiteSession(self.conn)


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.db=SQLiteDB(); self.s=CalorieFlow(self.db)
        self.u=self.s.ensure_user('test:one'); self.other=self.s.ensure_user('test:two')
        self.at=datetime(2027,1,1,17,0,tzinfo=timezone.utc)  # 00:00 Jan 2 Vietnam
        self.day=date(2027,1,2)
    def tearDown(self): self.db.conn.close()
    def test_search(self):
        self.assertEqual(normalize_search('ĐẬU HŨ'), 'dau hu')
        self.assertEqual([x['portion_id'] for x in self.s.search_foods('pho bo')],['pho1'])
        self.assertEqual(len(self.s.search_foods('white rice')),2)
        self.assertEqual(len(self.s.search_foods(cuisine='Viet Nam')),2)
        self.assertEqual(self.s.search_foods("' OR 1=1 --"),[])
    def test_portions(self):
        self.assertEqual(self.s.preview_food('rice100',150),EnergyRange(195,195))
        self.assertEqual(self.s.preview_food('bowl',75,'grams'),EnergyRange(97.5,97.5))
        self.assertEqual(self.s.preview_food('tea1',0.5),EnergyRange(200,300))
        for amount in (0,-1,'nan','inf','x'):
            with self.assertRaises(BackendError): self.s.preview_food('bowl',amount)
        with self.assertRaises(BackendError): self.s.preview_food('tea1',100,'grams')
        with self.assertRaises(BackendError): self.s.preview_food('bad',1)
    def test_recipe_and_snapshot(self):
        r=self.s.create_recipe(self.u,'Cơm gà',2,[{'portion_id':'rice100','amount':200},{'portion_id':'chicken100','amount':100}])
        self.assertEqual(r['total'],EnergyRange(380,380)); self.assertEqual(r['per_serving'],EnergyRange(190,190))
        self.assertEqual(len(self.s.get_recipe(self.u,r['recipe_id'])['ingredients']),2)
        self.assertEqual(len(self.s.list_recipes(self.u)),1)
        self.s.log_recipe(self.u,r['recipe_id'],1,meal='lunch',eaten_at=self.at)
        with self.db.conn: self.db.conn.execute("UPDATE food_portions SET kcal_min=999,kcal_max=999 WHERE portion_id='rice100'")
        self.assertEqual(self.s.daily_summary(self.u,self.day)['intake'],EnergyRange(190,190))
        self.assertEqual(self.s.get_recipe(self.u,r['recipe_id'])['total'],EnergyRange(380,380))
    def test_ownership(self):
        self.assertEqual(self.s.ensure_user('test:one'),self.u)
        r=self.s.create_recipe(self.u,'Mine',1,[{'portion_id':'bowl','amount':1}])
        with self.assertRaises(BackendError): self.s.get_recipe(self.other,r['recipe_id'])
        with self.assertRaises(BackendError): self.s.log_recipe(self.other,r['recipe_id'],1,meal='lunch')
        log=self.s.log_food(self.u,'tea1',1,meal='snack',eaten_at=self.at)
        self.assertFalse(self.s.delete_food_log(self.other,log['log_id']))
        self.assertEqual(self.s.daily_summary(self.other,self.day)['intake'],EnergyRange(0,0))
        self.assertTrue(self.s.delete_food_log(self.u,log['log_id']))
    def test_recipe_failure_atomic(self):
        with self.assertRaises(BackendError): self.s.create_recipe(self.u,'Invalid',1,[{'portion_id':'bowl','amount':1},{'portion_id':'missing','amount':1}])
        self.assertEqual(self.s.list_recipes(self.u),[])
    def test_daily_timezone(self):
        self.s.log_food(self.u,'bowl',1,meal='breakfast',eaten_at=self.at)
        self.s.log_food(self.u,'tea1',1,meal='snack',eaten_at=datetime(2027,1,1,16,59,tzinfo=timezone.utc))
        self.assertEqual(self.s.daily_summary(self.u,self.day)['intake'],EnergyRange(195,195))
        self.assertEqual(self.s.daily_summary(self.u,date(2027,1,1))['intake'],EnergyRange(400,600))
        with self.assertRaises(BackendError): self.s.log_food(self.u,'bowl',1,meal='wrong')
        with self.assertRaises(BackendError): self.s.log_food(self.u,'bowl',1,meal='lunch',eaten_at=datetime(2027,1,2))
    def test_activity(self):
        self.assertEqual(activity_energy(3.8,30,70),Decimal('139.65'))
        a=self.s.log_activity(self.u,'walk',30,weight_kg=70,distance_m=2000,performed_at=self.at)
        self.s.log_activity(self.u,'walk',10,performed_at=self.at)
        summary=self.s.daily_summary(self.u,self.day)
        self.assertEqual(summary['activity_kcal_known'],Decimal('139.65'))
        self.assertEqual(summary['activity_estimates_missing'],1)
        self.assertEqual(summary['activity_minutes'],Decimal('40'))
        self.assertFalse(self.s.delete_activity_log(self.other,a['activity_log_id']))
        self.assertTrue(self.s.delete_activity_log(self.u,a['activity_log_id']))
    def test_day_bounds_dst(self):
        start,end=day_bounds(date(2026,3,8),'America/New_York')
        self.assertEqual((end-start).total_seconds(),23*3600)
    def test_health(self): self.assertEqual(self.s.health()['foods'],4)


if __name__=='__main__': unittest.main()
