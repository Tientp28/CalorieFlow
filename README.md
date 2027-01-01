# CalorieFlow

Python-based nutrition and physical activity tracker, designed around Vietnamese meals and household portions.

## Status

Phase 5–6 — Streamlit MVP and in-app notices implemented; 15 offline tests passed. Neon holds 12 tables, 1 view, 139 food records, 146 portions, 13 source records and 15 activities. Notification migration verified on Neon. Demo sessions use a disposable SQLite database; live Python-to-Neon connection, OIDC and browser UI still require end-to-end verification.

- [App setup and demo](APP.md)
- [Database ERD](ERD_DATABASE.md)
- [Database bootstrap SQL](bootstrap_v1.sql) and [notification migration](migration_v2.sql)
- [Backend setup, API and limitations](BACKEND.md)
- [Backend implementation](backend.py), [backend tests](test_backend.py) and [app support tests](test_app_support.py)

## Planned features

- Food logging by household portion (bowl, plate, cup, egg) or grams.
- Ingredients, prepared dishes, personal recipes and saved meal templates.
- Estimated energy intake and expenditure, with clear uncertainty.
- Physical activity logging and optional personalized activity suggestions based on ability, preferences, and available time.
- Daily and weekly summaries, notifications, and data export.

## Stack

Python 3.11+, Streamlit, Pandas, Plotly, SQLAlchemy, Neon PostgreSQL, GitHub Actions (planned), Streamlit Community Cloud (planned).

## Run locally

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
streamlit run app.py
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
streamlit run app.py
```

No database credentials are needed for demo mode. Set `DATABASE_URL` privately and configure OIDC for persistent mode; see [APP.md](APP.md). Run `python -m unittest -v test_backend test_app_support` for all offline tests. Never commit secrets.

## Planned structure

```text
app.py
pages/
services/
database/
data/
  raw/
  processed/
pipelines/
utils/
tests/
```

## Roadmap

1. Project setup
2. Food, portion, and physical activity datasets; ETL
3. PostgreSQL schema and repository layer
4. Nutrition, recipe, meal, and activity services
5. Suggestions and notifications
6. Streamlit pages and analytics
7. Testing, authentication, and privacy controls
8. Deployment

## Data and privacy

Use verified nutrition sources and retain provenance. Calorie values are estimates. Never commit credentials or personal health logs. Keep private records scoped to the authenticated user. Activity suggestions should not be framed as a requirement to compensate for food.
