import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from phase2_etl import run, search_key, number, read_csv, transform

class TestETL(unittest.TestCase):
    def test_offline_run(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp)
            summary = run(output=output)
            self.assertEqual(summary["foods"], 7)
            self.assertEqual(summary["activities"], 15)
            portions = read_csv("food_portions.csv", output)
            self.assertEqual(float(portions[1]["kcal_per_portion"]), 195)
            self.assertEqual(read_csv("activities.csv", output)[6]["activity_code"], "01015")

    def test_unicode(self):
        self.assertEqual(search_key("Ức gà"), "uc ga")
        self.assertEqual(search_key("Đậu nành"), "dau nanh")

    def test_invalid_numeric(self):
        for bad in ["nan", "inf", "-1"]:
            with self.assertRaises(ValueError):
                number(bad, "test")

    def test_orphan(self):
        portions = read_csv("portions_seed.csv")
        portions[0]["food_id"] = "UNKNOWN"
        with self.assertRaises(ValueError):
            transform(read_csv("foods_seed.csv"), portions, read_csv("activity_seed.csv"))

if __name__ == "__main__":
    unittest.main()
