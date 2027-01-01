# Phase 2 — Data Foundation

Run from this directory:

    python phase2_etl.py
    python -m unittest test_phase2_etl -v

For optional live refresh, set USDA_API_KEY in the repository root .env and run:

    python phase2_etl.py --refresh-usda

Never commit your actual API key. The initial offline seeds are a small, source-linked pilot from USDA SR Legacy mirrors, an archived USDA record, and USDA SR28. A live refresh uses explicitly mapped FDC IDs only, not automatically picked search results. The hard-boiled egg is sourced from SR28 NDB 01129 and is not refreshed until its FDC ID is mapped and confirmed.

- USDA: https://fdc.nal.usda.gov/api-guide/
- FAO listing of printed Vietnamese Food Composition Table (2017): https://www.fao.org/food-composition/tables-and-databases/detail/%28viet-nam--2017%29-vietnamese-food-composition-table/en
- Adult Compendium 2024: https://pacompendium.com/adult-compendium/
- Household units are editable defaults, not universal portion sizes. Grams refer to edible portions. Do not use raw and cooked food interchangeably.
- Prepared Vietnamese dishes are a pending-source backlog, not validated nutrition records. Establish recipe yield and portion size or verified reference before publishing energy values.
- MET values are standardized adult estimates, not a direct measurement or an exercise prescription.

Output files are generated in processed/. PostgreSQL import is Phase 3. No app features or production data are enabled by this pilot yet.
