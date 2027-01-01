"""CalorieFlow backend: PostgreSQL repository and nutrition/activity services.

Private methods require an authenticated user identity resolved by a trusted caller.
Do not expose these services through a public UI until authentication is integrated.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import os
import unicodedata
from uuid import uuid4
from zoneinfo import ZoneInfo

ZERO = Decimal('0')
CENT = Decimal('0.01')
MEALS = {'breakfast', 'lunch', 'dinner', 'snack', 'other'}


class BackendError(ValueError):
    """Invalid input, inaccessible record or missing reference data."""


def number(value, label: str, *, allow_zero: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise BackendError(f'{label} không hợp lệ') from None
    if not result.is_finite() or result < 0 or (not allow_zero and result == 0):
        raise BackendError(f'{label} phải là số hữu hạn và {"không âm" if allow_zero else "dương"}')
    return result


def round_kcal(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def normalize_search(value: str) -> str:
    text = unicodedata.normalize('NFD', value.casefold().replace('đ', 'd'))
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def clean_text(value: str, label: str, max_length: int = 200) -> str:
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
        raise BackendError(f'{label} cần có 1–{max_length} ký tự')
    return value.strip()


def utc_time(value: datetime | None = None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise BackendError('Thời gian cần có múi giờ')
    return value.astimezone(timezone.utc)


def day_bounds(day: date, tz: str) -> tuple[datetime, datetime]:
    if type(day) is not date:
        raise BackendError('Ngày không hợp lệ')
    zone = ZoneInfo(tz)
    return (datetime.combine(day, time.min, zone).astimezone(timezone.utc),
            datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(timezone.utc))


@dataclass(frozen=True)
class EnergyRange:
    low: Decimal
    high: Decimal

    def __post_init__(self):
        low = number(self.low, 'Calo thấp nhất', allow_zero=True)
        high = number(self.high, 'Calo cao nhất', allow_zero=True)
        if high < low:
            raise BackendError('Khoảng calo không hợp lệ')
        object.__setattr__(self, 'low', low)
        object.__setattr__(self, 'high', high)

    def scale(self, factor: Decimal) -> EnergyRange:
        factor = number(factor, 'Hệ số')
        return EnergyRange(self.low * factor, self.high * factor)

    def rounded(self) -> EnergyRange:
        return EnergyRange(round_kcal(self.low), round_kcal(self.high))


def sum_energy(ranges) -> EnergyRange:
    low = high = ZERO
    for item in ranges:
        low += item.low
        high += item.high
    return EnergyRange(low, high)


def portion_energy(portion: dict, amount, basis: str = 'unit') -> tuple[Decimal, EnergyRange]:
    """Return source-unit amount and range; e.g. 150 g / 100 g = 1.5x."""
    if portion['status'] == 'review':
        raise BackendError('Khẩu phần này đang chờ kiểm tra')
    amount = number(amount, 'Số lượng')
    quantity = number(portion['quantity'], 'Khẩu phần nguồn')
    if basis == 'unit':
        source_amount = amount
    elif basis == 'grams':
        if portion['grams'] is None:
            raise BackendError('Nguồn không cung cấp khối lượng, hãy dùng đơn vị khẩu phần')
        source_amount = amount * quantity / number(portion['grams'], 'Khối lượng nguồn')
    else:
        raise BackendError('Đơn vị nhập phải là unit hoặc grams')
    energy = EnergyRange(portion['kcal_min'], portion['kcal_max']).scale(source_amount / quantity)
    return source_amount, energy


def activity_energy(met, duration_minutes, weight_kg) -> Decimal:
    """Approximate gross activity energy for a completed session, not a target."""
    met = number(met, 'MET')
    minutes = number(duration_minutes, 'Thời lượng')
    weight = number(weight_kg, 'Cân nặng')
    return round_kcal(met * Decimal('3.5') * weight * minutes / Decimal('200'))


class SQLAlchemyDatabase:
    """Connection pool with bound parameters and explicit transaction scopes."""
    def __init__(self, database_url: str | None = None):
        try:
            from sqlalchemy import create_engine, text
            from sqlalchemy.engine import make_url
            from dotenv import load_dotenv
        except ImportError:
            raise RuntimeError('Cài dependency: python -m pip install -r requirements.txt') from None
        load_dotenv()
        raw = database_url or os.environ.get('DATABASE_URL')
        if not raw:
            raise RuntimeError('Chưa cấu hình DATABASE_URL trong môi trường hoặc .env')
        if raw.startswith('postgres://'):
            raw = 'postgresql://' + raw[len('postgres://'):]
        try:
            url = make_url(raw)
            if url.get_backend_name() != 'postgresql':
                raise ValueError
            url = url.set(drivername='postgresql+psycopg2')
            if 'sslmode' not in url.query:
                url = url.update_query_dict({'sslmode': 'require'})
        except Exception:
            raise RuntimeError('DATABASE_URL phải là URL PostgreSQL hợp lệ') from None
        self._engine = create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2,
                                     hide_parameters=True, connect_args={'connect_timeout': 10})
        self._text = text

    @contextmanager
    def transaction(self):
        with self._engine.begin() as conn:
            yield _SQLAlchemySession(conn, self._text)

    def dispose(self):
        self._engine.dispose()


class _SQLAlchemySession:
    def __init__(self, conn, text):
        self.conn = conn
        self.text = text

    def rows(self, sql: str, **params) -> list[dict]:
        return [dict(row) for row in self.conn.execute(self.text(sql), params).mappings()]

    def execute(self, sql: str, **params):
        self.conn.execute(self.text(sql), params)


class CalorieFlow:
    def __init__(self, db):
        self.db = db

    @staticmethod
    def _one(tx, sql, message, **params):
        rows = tx.rows(sql, **params)
        if not rows:
            raise BackendError(message)
        return rows[0]

    def health(self):
        with self.db.transaction() as tx:
            return self._one(tx, 'SELECT COUNT(*) AS foods FROM foods', 'Không truy cập được danh mục')

    def ensure_user(self, auth_subject: str, tz: str = 'Asia/Ho_Chi_Minh') -> str:
        """Trusted identity-provider subject ONLY; never accept a user-supplied subject from UI."""
        subject = clean_text(auth_subject, 'Auth subject', 300)
        try:
            ZoneInfo(tz)
        except (TypeError, ValueError, KeyError):
            raise BackendError('Múi giờ không hợp lệ') from None
        with self.db.transaction() as tx:
            tx.execute('INSERT INTO app_users (user_id,auth_subject,timezone) VALUES (:id,:subject,:tz) '
                       'ON CONFLICT (auth_subject) DO NOTHING', id=str(uuid4()), subject=subject, tz=tz)
            return str(self._one(tx, 'SELECT user_id FROM app_users WHERE auth_subject=:subject',
                                 'Không tìm thấy người dùng', subject=subject)['user_id'])

    def _user(self, tx, user_id):
        return self._one(tx, 'SELECT user_id,timezone FROM app_users WHERE user_id=:uid',
                         'Không tìm thấy người dùng', uid=user_id)

    def search_foods(self, query='', *, cuisine=None, food_type=None, limit=50):
        """Accent-insensitive search for small MVP catalog; one result per available portion."""
        if not isinstance(query, str) or len(query) > 200 or type(limit) is not int or not 1 <= limit <= 200:
            raise BackendError('Từ khóa hoặc giới hạn không hợp lệ')
        needle = normalize_search(query)
        with self.db.transaction() as tx:
            rows = tx.rows('SELECT * FROM food_catalog WHERE status <> \'review\' ORDER BY name_vi,portion_id')
        result = []
        for row in rows:
            if cuisine and normalize_search(row['cuisine']) != normalize_search(cuisine):
                continue
            if food_type and row['food_type'] != food_type:
                continue
            haystack = normalize_search(' '.join(str(row.get(k) or '') for k in ('name_vi','name_en','brand','cuisine')))
            if all(word in haystack for word in needle.split()):
                result.append(row)
                if len(result) == limit:
                    break
        return result

    def food_portions(self, food_id):
        with self.db.transaction() as tx:
            return tx.rows("SELECT * FROM food_catalog WHERE food_id=:id AND status <> 'review' ORDER BY quantity,portion_id", id=food_id)

    def _portion(self, tx, portion_id):
        return self._one(tx, 'SELECT * FROM food_catalog WHERE portion_id=:id', 'Không tìm thấy khẩu phần', id=portion_id)

    def preview_food(self, portion_id, amount, basis='unit') -> EnergyRange:
        with self.db.transaction() as tx:
            return portion_energy(self._portion(tx, portion_id), amount, basis)[1].rounded()

    def create_recipe(self, user_id, name, servings, ingredients):
        """ingredients = [{'portion_id': str, 'amount': number, 'basis': 'unit'|'grams'}]."""
        name = clean_text(name, 'Tên công thức')
        servings = number(servings, 'Số phần')
        if not isinstance(ingredients, (list, tuple)) or not 1 <= len(ingredients) <= 200:
            raise BackendError('Công thức cần 1–200 nguyên liệu')
        with self.db.transaction() as tx:
            self._user(tx, user_id)
            prepared = []
            for i in ingredients:
                if not isinstance(i, dict) or 'portion_id' not in i or 'amount' not in i:
                    raise BackendError('Thiếu thông tin nguyên liệu')
                p = self._portion(tx, i['portion_id'])
                amount, energy = portion_energy(p, i['amount'], i.get('basis','unit'))
                prepared.append((p['portion_id'], amount, energy.rounded()))
            recipe = self._one(tx, 'INSERT INTO recipes (user_id,name,servings) VALUES (:uid,:name,:servings) RETURNING recipe_id',
                               'Không tạo được công thức', uid=user_id, name=name, servings=servings)
            rid = recipe['recipe_id']
            for pid, amount, energy in prepared:
                tx.execute('INSERT INTO recipe_ingredients (recipe_id,portion_id,quantity,kcal_min_snapshot,kcal_max_snapshot) '
                           'VALUES (:rid,:pid,:qty,:low,:high)', rid=rid,pid=pid,qty=amount,low=energy.low,high=energy.high)
            energy = sum_energy(x[2] for x in prepared)
            return {'recipe_id':rid,'name':name,'servings':servings,'total':energy,'per_serving':energy.scale(1/servings).rounded()}

    def _recipe(self, tx, user_id, recipe_id):
        recipe = self._one(tx, 'SELECT recipe_id,name,servings FROM recipes WHERE recipe_id=:rid AND user_id=:uid',
                           'Không tìm thấy công thức của người dùng', rid=recipe_id, uid=user_id)
        items = tx.rows('SELECT i.*,f.name_vi,p.unit FROM recipe_ingredients i JOIN food_portions p ON p.portion_id=i.portion_id '
                        'JOIN foods f ON f.food_id=p.food_id WHERE i.recipe_id=:rid ORDER BY i.ingredient_id', rid=recipe_id)
        total = sum_energy(EnergyRange(i['kcal_min_snapshot'],i['kcal_max_snapshot']) for i in items)
        recipe['ingredients'] = items
        recipe['total'] = total
        recipe['per_serving'] = total.scale(1/number(recipe['servings'],'Số phần')).rounded()
        return recipe

    def get_recipe(self, user_id, recipe_id):
        with self.db.transaction() as tx:
            return self._recipe(tx,user_id,recipe_id)

    def list_recipes(self, user_id):
        with self.db.transaction() as tx:
            self._user(tx,user_id)
            return tx.rows('SELECT recipe_id,name,servings,created_at FROM recipes WHERE user_id=:uid ORDER BY recipe_id DESC',uid=user_id)

    def log_food(self, user_id, portion_id, amount, *, meal, eaten_at=None, basis='unit'):
        with self.db.transaction() as tx:
            self._user(tx,user_id)
            qty, energy = portion_energy(self._portion(tx,portion_id),amount,basis)
            return self._insert_food(tx,user_id,portion_id,None,qty,energy,meal,eaten_at)

    def log_recipe(self, user_id, recipe_id, servings, *, meal, eaten_at=None):
        amount = number(servings,'Số phần đã ăn')
        with self.db.transaction() as tx:
            recipe = self._recipe(tx,user_id,recipe_id)
            energy = recipe['total'].scale(amount / number(recipe['servings'],'Số phần'))
            return self._insert_food(tx,user_id,None,recipe_id,amount,energy,meal,eaten_at)

    def _insert_food(self,tx,user_id,portion_id,recipe_id,qty,energy,meal,eaten_at):
        if meal not in MEALS:
            raise BackendError('Bữa ăn không hợp lệ')
        energy = energy.rounded()
        return self._one(tx,'INSERT INTO food_logs (user_id,portion_id,recipe_id,eaten_at,meal,quantity,kcal_min_snapshot,kcal_max_snapshot) '
                         'VALUES (:uid,:pid,:rid,:at,:meal,:qty,:low,:high) RETURNING log_id,quantity,kcal_min_snapshot,kcal_max_snapshot',
                         'Không ghi được nhật ký',uid=user_id,pid=portion_id,rid=recipe_id,at=utc_time(eaten_at),meal=meal,qty=qty,low=energy.low,high=energy.high)

    def list_activities(self):
        with self.db.transaction() as tx:
            return tx.rows('SELECT * FROM activities ORDER BY category,activity_vi')

    def log_activity(self,user_id,activity_code,duration_minutes,*,distance_m=None,weight_kg=None,performed_at=None):
        minutes = number(duration_minutes,'Thời lượng')
        distance = None if distance_m is None else number(distance_m,'Khoảng cách',allow_zero=True)
        with self.db.transaction() as tx:
            self._user(tx,user_id)
            activity = self._one(tx,'SELECT met FROM activities WHERE activity_code=:code','Không tìm thấy hoạt động',code=activity_code)
            met = number(activity['met'],'MET')
            energy = None if weight_kg is None else activity_energy(met,minutes,weight_kg)
            return self._one(tx,'INSERT INTO activity_logs (user_id,activity_code,performed_at,duration_minutes,distance_m,estimated_kcal,met_snapshot) '
                             'VALUES (:uid,:code,:at,:mins,:distance,:energy,:met) RETURNING activity_log_id,duration_minutes,estimated_kcal',
                             'Không ghi được vận động',uid=user_id,code=activity_code,at=utc_time(performed_at),mins=minutes,distance=distance,energy=energy,met=met)

    def daily_summary(self,user_id,day: date):
        with self.db.transaction() as tx:
            user = self._user(tx,user_id)
            start,end = day_bounds(day,user['timezone'])
            food = tx.rows('SELECT l.*,COALESCE(f.name_vi,r.name) AS name,p.unit FROM food_logs l '
                           'LEFT JOIN food_portions p ON l.portion_id=p.portion_id LEFT JOIN foods f ON p.food_id=f.food_id '
                           'LEFT JOIN recipes r ON r.recipe_id=l.recipe_id AND r.user_id=l.user_id '
                           'WHERE l.user_id=:uid AND l.eaten_at>=:start AND l.eaten_at<:end ORDER BY l.eaten_at,l.log_id',uid=user_id,start=start,end=end)
            activity = tx.rows('SELECT l.*,a.activity_vi FROM activity_logs l JOIN activities a ON a.activity_code=l.activity_code '
                               'WHERE l.user_id=:uid AND l.performed_at>=:start AND l.performed_at<:end ORDER BY l.performed_at,l.activity_log_id',uid=user_id,start=start,end=end)
        intake = sum_energy(EnergyRange(r['kcal_min_snapshot'],r['kcal_max_snapshot']) for r in food)
        known = [number(r['estimated_kcal'],'Calo vận động',allow_zero=True) for r in activity if r['estimated_kcal'] is not None]
        return {'date':day,'timezone':user['timezone'],'food_logs':food,'activity_logs':activity,
                'intake':intake,'activity_kcal_known':sum(known,ZERO),'activity_estimates_missing':len(activity)-len(known),
                'activity_minutes':sum((number(r['duration_minutes'],'Thời lượng') for r in activity),ZERO)}

    def delete_food_log(self,user_id,log_id):
        with self.db.transaction() as tx:
            return bool(tx.rows('DELETE FROM food_logs WHERE user_id=:uid AND log_id=:id RETURNING log_id',uid=user_id,id=log_id))

    def delete_activity_log(self,user_id,activity_log_id):
        with self.db.transaction() as tx:
            return bool(tx.rows('DELETE FROM activity_logs WHERE user_id=:uid AND activity_log_id=:id RETURNING activity_log_id',uid=user_id,id=activity_log_id))


def main():
    """Read-only smoke test; never print connection credentials."""
    db = None
    try:
        db = SQLAlchemyDatabase()
        service = CalorieFlow(db)
        print('Database OK:', service.health()['foods'], 'foods')
        print('Example search:', [r['name_vi'] for r in service.search_foods('pho bo',limit=5)])
    except Exception as exc:
        # Avoid emitting the connection URL, credentials or query parameters.
        raise SystemExit(f'Connection smoke test failed ({type(exc).__name__}). Check dependencies, .env and Neon access.') from None
    finally:
        if db is not None:
            db.dispose()


if __name__ == '__main__':
    main()
