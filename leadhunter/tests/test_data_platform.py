import tempfile
import unittest
from pathlib import Path

import pandas as pd

from modules.data_platform import DataPlatform, normalize_url


class DataPlatformTests(unittest.TestCase):
    def test_repeat_import_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            platform = DataPlatform(project_dir)

            source = project_dir / "leads.csv"
            pd.DataFrame([
                {
                    "business_name": "Example School",
                    "website": "https://www.example.com/",
                    "category": "school",
                    "location": "Nairobi",
                    "phone": "+254 700 123 456",
                    "email": "INFO@EXAMPLE.COM",
                }
            ]).to_csv(source, index=False)

            first = platform.import_file(source)
            second = platform.import_file(source)

            self.assertEqual(first["accepted"], 1)
            self.assertEqual(second["accepted"], 0)
            self.assertEqual(second["duplicates"], 1)

            with platform.connect() as connection:
                business_count = connection.execute("SELECT COUNT(*) FROM businesses").fetchone()[0]
                record_count = connection.execute("SELECT COUNT(*) FROM lead_records").fetchone()[0]

            self.assertEqual(business_count, 1)
            self.assertEqual(record_count, 1)

    def test_invalid_rows_are_reported(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            platform = DataPlatform(project_dir)

            source = project_dir / "invalid.csv"
            pd.DataFrame([
                {
                    "business_name": "",
                    "website": "not a url",
                    "category": "",
                    "location": "",
                    "phone": "123",
                    "email": "bad-email",
                }
            ]).to_csv(source, index=False)

            report = platform.import_file(source)
            details = platform.get_import_report(report["run_id"])

            self.assertEqual(report["received"], 1)
            self.assertEqual(report["rejected"], 1)
            self.assertEqual(report["accepted"], 0)
            self.assertIn("missing_business_name", details["rejections"][0]["reason"])

    def test_url_normalization(self):
        self.assertEqual(normalize_url("https://www.Example.com/page/"), "example.com/page")

    def test_provider_import_preserves_raw_response_and_run_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            platform = DataPlatform(Path(temp_dir))
            raw_response = '{"status":"Success","data":[]}'
            leads = pd.DataFrame([{
                "business_name": "Example School",
                "website": "https://example.com",
                "category": "school",
                "location": "Nairobi",
            }])

            report = platform.import_dataframe(
                leads,
                source_name="openstreetmap_overpass: school, Nairobi",
                raw_payload=raw_response,
            )
            details = platform.get_import_report(report["run_id"])

            self.assertEqual(report["accepted"], 1)
            self.assertEqual(Path(details["run"]["raw_path"]).read_text(encoding="utf-8"), raw_response)
            self.assertEqual(
                details["run"]["source_name"],
                "openstreetmap_overpass: school, Nairobi",
            )


if __name__ == "__main__":
    unittest.main()
