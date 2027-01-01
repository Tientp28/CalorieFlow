# CalorieFlow — PostgreSQL database v1

```mermaid
erDiagram
  SOURCES ||--o{ FOOD_PORTIONS : documents
  FOODS ||--o{ FOOD_PORTIONS : offers
  APP_USERS ||--o| USER_PROFILES : has
  APP_USERS ||--o{ RECIPES : owns
  RECIPES ||--o{ RECIPE_INGREDIENTS : includes
  FOOD_PORTIONS ||--o{ RECIPE_INGREDIENTS : references
  APP_USERS ||--o{ FOOD_LOGS : records
  FOOD_PORTIONS o|--o{ FOOD_LOGS : logs
  RECIPES o|--o{ FOOD_LOGS : logs
  APP_USERS ||--o{ ACTIVITY_LOGS : records
  ACTIVITIES ||--o{ ACTIVITY_LOGS : describes
  APP_USERS ||--o{ WEIGHT_LOGS : records
  APP_USERS ||--o{ NOTIFICATIONS : receives
```

## Implementation

- `schema_v1.sql`: creates 12 tables and `food_catalog` view. `seed_v1.sql`: reference rows only. `bootstrap_v1.sql`: both scripts, compatible with Neon PostgreSQL SQL Editor. Repeated inserts do not overwrite existing rows.
- `build_seed.py`: rebuilds CSVs and SQL from curated source facts and the Phase 2 seed CSVs in the repository. No live scraper or scheduler required.
- `catalog_foods.csv`, `catalog_food_portions.csv`, `catalog_sources.csv`, `catalog_activities.csv`: machine-readable reference catalogs; keep source attribution.
- `quantity` is the quantity for the source portion (e.g. 100 g, 5 pieces or 1 bowl), not a user quantity. `grams` can be NULL. `kcal_min/max` correspond to that whole stated quantity; when entering a different equivalent amount, multiply by entered quantity / source quantity. When grams are known, grams can alternatively be used for proportionate estimates. Never assume density or grams where unknown.
- Example: cooked white rice 130 kcal / 100 g; adjustable assumed bowl 150 g = 195 kcal. Chicken breast cooked/raw kept separate. Recipe ingredients use the corresponding source portion; sum snapshots and divide by servings. Include cooking oil and sauces when specified. A recipe and its ingredients are not counted twice.
- `reference` = documented source-specific value; `estimate` = approximate or derived; `review` = exclude from default search until checked. Restaurant menu values refer to those restaurants only. Tu Farm macros excluded because of inconsistencies, and its unclear state values marked for review where known. NULL never means zero.
- Diary rows use snapshots so later changes to a reference value do not rewrite historical totals. Log time as timestamptz; local-day aggregation uses the account timezone.
- Authentication, authorization (including per-user access), data retention, and Streamlit connection setup are not implemented by these SQL files. Never expose the database URL in the public repo. No user records are seeded. Activity history is independent of meal logs; estimates are informational, not exercise quotas to compensate for food.

## Verification after import

```sql
SELECT count(*) FROM foods; -- 139
SELECT count(*) FROM food_portions; -- 146
SELECT count(*) FROM sources; -- 13
SELECT count(*) FROM activities; -- 15
SELECT cuisine, count(*) FROM foods GROUP BY cuisine ORDER BY 2 DESC;
SELECT name_vi, unit, quantity, grams, kcal_min, kcal_max, status
FROM food_catalog WHERE name_vi IN ('Cơm trắng chín','Phở bò','Trà sữa');
```

## Data coverage and limitations

Tu Farm: 68 reported food entries; YO! Sushi: 26; Panda Express: 25; Olive Garden: 13; Phase 2 USDA reference: 7. Seven additional derived household portions. Reference values are not laboratory measurements of the user's actual meal. The curated small dataset is not comprehensive for any cuisine; source permissions should be checked before public redistribution or commercial production. No article text, images or scraped layout are included. SQL executed successfully on Neon PostgreSQL 18; verified 12 tables, 1 view, 139 foods, 146 portions, 13 sources and 15 activities.
