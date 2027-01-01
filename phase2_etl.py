"""CalorieFlow Phase 2: local master-data ETL with explicit provenance."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import unicodedata

BASE = Path(__file__).resolve().parent
OUTPUT = BASE / "processed"

def read_csv(name, base=BASE):
    with (base / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def write_csv(path, rows):
    if not rows:
        raise ValueError(f"Empty dataset: {path.name}")
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def number(raw, label, minimum=0, maximum=10000):
    value = float(raw)
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"Invalid {label}: {raw}")
    return value

def unique(rows, key):
    ids = [r[key] for r in rows]
    if any(not i.strip() for i in ids) or len(ids) != len(set(ids)):
        raise ValueError(f"Missing or duplicate {key}")

def search_key(value):
    text = unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())

def refresh_usda(food):
    """Only retrieve explicitly mapped FDC IDs; never auto-select fuzzy matches."""
    import requests
    from dotenv import load_dotenv
    load_dotenv(BASE.parent / ".env")
    load_dotenv(BASE / ".env")
    key = os.getenv("USDA_API_KEY")
    if not key:
        raise ValueError("Set USDA_API_KEY in .env or environment")
    response = requests.get(
        f"https://api.nal.usda.gov/fdc/v1/food/{food['fdc_id']}",
        params={"api_key": key}, timeout=30)
    if not response.ok:
        raise RuntimeError(f"USDA HTTP {response.status_code} for {food['fdc_id']}")
    record = response.json()
    if record.get("dataType") != "SR Legacy":
        raise ValueError("Expected SR Legacy nutritional record")
    energies = [n["amount"] for n in record["foodNutrients"]
                if n.get("nutrient", {}).get("id") == 1008
                and n["nutrient"].get("unitName", "").upper() == "KCAL"
                and n.get("amount") is not None]
    if len(energies) != 1:
        raise ValueError(f"Ambiguous or missing energy for {food['fdc_id']}")
    food["kcal_per_100g"] = number(energies[0], "energy", 0, 900)
    food["source_url"] = f"https://fdc.nal.usda.gov/food-details/{food['fdc_id']}/nutrients"
    food["verification"] = "USDA_API_SR_LEGACY"
    return food

def transform(foods, portions, activities):
    unique(foods, "food_id")
    unique(portions, "portion_id")
    unique(activities, "activity_code")
    for f in foods:
        if not f["name_vi"].strip() or not f["source_url"].startswith("https://"):
            raise ValueError("Food missing name or source")
        f["kcal_per_100g"] = number(f["kcal_per_100g"], "energy", 0, 900)
        f["search_key"] = search_key(f["name_vi"])
    lookup = {f["food_id"]: f for f in foods}
    for p in portions:
        if p["food_id"] not in lookup:
            raise ValueError(f"Orphan portion {p['portion_id']}")
        p["grams"] = number(p["grams"], "portion grams", 0.001, 5000)
        p["kcal_per_portion"] = round(p["grams"] * lookup[p["food_id"]]["kcal_per_100g"] / 100, 2)
    for a in activities:
        if not a["source_url"].startswith("https://"):
            raise ValueError("Missing MET source")
        a["met"] = number(a["met"], "MET", 0.1, 30)
        a["source_version"] = "Adult Compendium 2024"
    return foods, portions, activities

def run(base=BASE, output=OUTPUT, online=False):
    foods = read_csv("foods_seed.csv", base)
    if online:
        foods = [refresh_usda(f) if f["fdc_id"] else f for f in foods]
    foods, portions, activities = transform(foods, read_csv("portions_seed.csv", base),
                                            read_csv("activity_seed.csv", base))
    backlog = read_csv("prepared_food_backlog.csv", base)
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "foods.csv", foods)
    write_csv(output / "food_portions.csv", portions)
    write_csv(output / "activities.csv", activities)
    report = {"foods": len(foods), "portions": len(portions), "activities": len(activities),
              "prepared_foods_pending": len(backlog), "online_refresh": online}
    (output / "quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-usda", action="store_true", help="Refresh only explicit FDC IDs")
    args = parser.parse_args()
    print(json.dumps(run(online=args.refresh_usda), indent=2))
