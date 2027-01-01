# CalorieFlow

Python-based nutrition and physical activity tracker, designed around Vietnamese meals and household portions.

## Status

Phase 1 — project setup. The application currently contains a starter Streamlit page; nutrition calculations, data ingestion, persistence, authentication and analytics will be implemented in subsequent phases.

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

No database or API credentials are needed for the Phase 1 starter page.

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
