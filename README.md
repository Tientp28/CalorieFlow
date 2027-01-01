# CalorieFlow

Python-based nutrition and physical activity tracker, designed around Vietnamese meals and household portions.

## Status

Phase 4 — Python backend implemented and offline-tested (9 tests passed). The Neon PostgreSQL database has 12 tables, 1 view, 139 food records, 146 portions, 13 source records and 15 activity records. Live Python-to-Neon integration, authentication and the Streamlit UI are still pending.

- [Database ERD](ERD_DATABASE.md)
- [Database bootstrap SQL](bootstrap_v1.sql)
- [Backend setup, API and limitations](BACKEND.md)
- [Backend implementation](backend.py) and [offline tests](test_backend.py)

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

The starter Streamlit page does not need a database URL yet. For the backend, set `DATABASE_URL` privately in `.env` and run `python backend.py` for a read-only connection check. Run `python -m unittest -v test_backend` for offline tests. Never commit secrets.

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
