# CalorieFlow — Phase 4 backend

## Setup (local developer environment)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

In Neon, select the `calorieflow` project / `production` branch / `neondb`, choose **Connect**, and copy the PostgreSQL connection URL into your local `.env` as `DATABASE_URL`. Do not share the URL in chat, commit `.env`, or put it in browser-side code. The existing `.gitignore` excludes `.env`. The backend requires TLS by default. For deployment, configure the connection URL as a server-side secret. The PostgreSQL role is currently supplied by the developer; use a restricted application role before a public release.

```powershell
python backend.py
python -m unittest -v test_backend
```

`backend.py` is a read-only connection smoke test when run directly. With the seeded Neon database, expected count is 139 foods. Offline tests use a disposable SQLite fixture, not Neon. They validate service and common SQL paths but do not verify psycopg2 / SQLAlchemy PostgreSQL integration. No test records are written to the real Neon project. Dependencies could not be installed in the current build environment.

## Backend API (Python methods, not HTTP endpoints)

| Method | Purpose |
|---|---|
| `health()` | Read-only database catalog check |
| `search_foods(query, cuisine=..., food_type=..., limit=...)` | Case/accent-insensitive search, with origin/portion metadata; filters out review rows |
| `food_portions(food_id)` | Available units for one food |
| `preview_food(portion_id, amount, basis='unit')` | Estimate intake interval without saving |
| `ensure_user(auth_subject, tz=...)` | Create or find account from a verified identity-provider subject |
| `create_recipe(user_id, name, servings, ingredients)` | Atomic recipe creation and snapshot per ingredient |
| `get_recipe`, `list_recipes` | Owner-scoped recipe lookup |
| `log_food`, `log_recipe` | Save actual intake with historical energy snapshots |
| `list_activities`, `log_activity` | Reference physical activity and record completed activity |
| `daily_summary(user_id, day)` | Local calendar-day food logs, intake range and independent activity totals |
| `delete_food_log`, `delete_activity_log` | Owner-scoped correction/deletion |

## Example usage (trusted server code)

```python
from datetime import date
from backend import SQLAlchemyDatabase, CalorieFlow

# Configure once per process; dispose engine when the process shuts down.
db = SQLAlchemyDatabase()
service = CalorieFlow(db)
foods = service.search_foods('pho bo', limit=10)
# Use the actual `portion_id` from a returned row, not the food_id.
if foods:
    estimate = service.preview_food(foods[0]['portion_id'], 1)
    print(estimate.low, estimate.high)

# Future authenticated request: the following arguments must have come
# from a verified server-side login, never from an arbitrary UI field.
# uid = service.ensure_user(verified_auth_subject)
# service.log_food(uid, selected_portion_id, 1, meal='lunch')
# service.daily_summary(uid, date.today())
```

## Conventions

- For a portion defined as `100 g`, `amount=150, basis='unit'` means 150 g; for a serving defined as `1 bowl`, `amount=1.5` means 1.5 bowls. `basis='grams'` is permitted only when a gram weight exists. The stored quantity is converted back to the source unit, and uncertainty is retained as min/max energy. Do not use fabricated grams.
- `recipes.servings` is the number of portions the batch makes. Sum ingredient snapshots then divide by servings. Log the recipe OR the ingredients, not both. Recipe creation is atomic; source changes do not rewrite logged energy.
- Completed activity uses the MET approximation of gross session energy only when a weight is supplied; an unknown estimate stays NULL, not zero. This is not total daily energy expenditure. The backend does not prescribe exercise to offset food intake or calculate a compensatory exercise quota.
- Local calendar days are bounded with timezone-aware UTC timestamps (Asia/Ho_Chi_Minh default). User data queries and mutations are scoped by trusted authenticated user ID. SQL queries use bound parameters. **Authentication and database row-level security are not yet implemented**; sequence integration with verified server-side identity, least-privilege access and UI before deployment.
- Search currently scans the small catalog in memory to normalize Vietnamese accents; for a larger dataset, migrate to indexed search (e.g., normalized search column or PostgreSQL text search).
- No automatic goal, weight-loss or notification logic is enabled. These require separate product decisions and safe, non-judgmental design.

## Test coverage

9 offline tests: accent-insensitive search and reviewed-row filtering; portion conversions, ranges and invalid values; recipe snapshots; owner isolation; failed recipe atomicity; timezone day boundaries and DST; physical activity and missing estimates; catalog health. Live PostgreSQL connectivity is the next integration check, followed by Streamlit UI.
