# CalorieFlow — Streamlit MVP (Phase 5–6)

## Run the demo (no account, no database credentials)

```powershell
git pull origin main
python -m pip install -r requirements.txt
python -m unittest -v test_backend test_app_support
streamlit run app.py
```

Open the Streamlit URL printed in your terminal. The demo loads the full reference dataset from `bootstrap_v1.sql` into an isolated, in-memory SQLite database per session. No personal demo data is sent to Neon; a session restart loses the demo diary. Avoid entering personal health data in a public demo. `app.py` supports five tabs: daily/weekly dashboard, food logging, saved recipes, completed activities and in-app notices.

### Persistent mode (Neon + OIDC)

1. Use the existing Neon project `calorieflow` / `production` / `neondb`. The v2 SQL migration adds an idempotency key for notification records. It is safe to re-run.
2. Configure `DATABASE_URL` via `.env` locally or a server-side deployment secret. Do not commit or share it. For production, use a restricted DB role and assess privacy, retention and row-level security.
3. Create an OpenID Connect client with your chosen identity provider. Set its authorized redirect URI to `http://localhost:8501/oauth2callback` for local development (HTTPS deployed URL for hosting). Configure `.streamlit/secrets.toml` locally or in Streamlit secrets management, using the actual issuer-specific metadata URL:

```toml
[auth]
redirect_uri = "http://localhost:8501/oauth2callback"
cookie_secret = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
client_id = "REPLACE_WITH_OIDC_CLIENT_ID"
client_secret = "REPLACE_WITH_OIDC_CLIENT_SECRET"
server_metadata_url = "REPLACE_WITH_ISSUER_OPENID_CONFIGURATION_URL"
```

Only verified server-side OIDC sessions with issuer, subject and unexpired identity claims can enter persistent mode. Identity is keyed by an issuer+subject hash, never an arbitrary username or an email entered into the UI. Streamlit authentication setup: https://docs.streamlit.io/develop/concepts/connections/authentication . Do not deploy persistent mode before end-to-end authentication and authorization testing, restricted database credentials, privacy controls, and deployment review.

### What is implemented

- Food search uses Vietnamese accent normalization; supports portion ranges and household units. Recipe quantities follow source units. Diary energy snapshots preserve source values.
- Activity logging accepts actual completed time and optional distance/weight, and estimates gross session energy only where inputs exist. Food and activity summaries are separate.
- Dashboard has local calendar dates, deletion/correction, independent seven-day charts and distinguishes days with no logs from actual zero values.
- Contextual in-app notices: empty journal, estimated ranges and missing activity estimates. User can save a notice, and mark it read. Unique per user/date/category; no push, email or background jobs. No exercise prescriptions to offset food intake, daily deficit targets or restrictive calorie budgets.

### Test status and limitations

15 offline tests passed (9 backend, 6 app support); the latter use the full 139-food catalog and check isolation, deduplication, authorization, identities and missing-data behavior. Source compiles. Streamlit, SQLAlchemy and psycopg2 are not installable in the current build environment, so browser rendering and real Python-to-Neon connection/authentication have not been verified. PostgreSQL migration can be verified in Neon independently. UI is an MVP without separate web/mobile responsive QA. Seven-day summary uses multiple read queries and catalog search scans the small reference dataset; optimize before larger scale. App demo uses a specific SQLite conversion of v1 bootstrap, not a general PostgreSQL emulator. No credentials are committed.
