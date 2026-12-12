import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd

from modules.data_platform import (
    DataPlatform,
    _PostgresConnection,
    normalize_dataframe,
    normalize_url,
    validate_row,
)


class DataPlatformTests(unittest.TestCase):
    def test_postgres_executemany_uses_cursor(self):
        connection = MagicMock()
        cursor = MagicMock()
        connection.cursor.return_value.__enter__.return_value = cursor
        rows = [("first",), ("second",)]

        _PostgresConnection(connection).executemany(
            "INSERT INTO example (name) VALUES (?)",
            rows,
        )

        cursor.executemany.assert_called_once_with(
            "INSERT INTO example (name) VALUES (%s)",
            rows,
        )

    def test_postgres_url_enforces_ssl_and_supports_supabase_postgres_scheme(self):
        url = DataPlatform._normalize_database_url(
            "postgres://user:password@db.example.test:6543/leadhunter"
        )

        self.assertTrue(url.startswith("postgresql://user:password@db.example.test:6543/leadhunter"))
        self.assertIn("sslmode=require", url)

    def test_postgres_url_preserves_explicit_ssl_mode(self):
        url = DataPlatform._normalize_database_url(
            "postgresql://user:password@db.example.test/leadhunter?sslmode=verify-full"
        )

        self.assertEqual(url.count("sslmode="), 1)
        self.assertIn("sslmode=verify-full", url)

    def test_rejects_non_postgres_database_url(self):
        with self.assertRaisesRegex(ValueError, "postgres or postgresql"):
            DataPlatform._normalize_database_url("sqlite:///not-supported.db")

    def test_invalid_numeric_fields_are_reported_before_loading(self):
        reasons = validate_row({
            "business_name": "Example Business",
            "category": "clinic",
            "location": "Nairobi",
            "website": "",
            "rating": "not-a-number",
            "review_count": "1.5",
        })

        self.assertIn("invalid_rating", reasons)
        self.assertIn("invalid_review_count", reasons)

    def test_repeat_import_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            platform = DataPlatform(project_dir, database_url="")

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
            platform = DataPlatform(project_dir, database_url="")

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

    def test_foursquare_export_fields_are_normalized(self):
        frame = normalize_dataframe(pd.DataFrame([{
            "fsq_place_id": "fsq-123",
            "name": "Example Cafe",
            "fsq_category_labels": ["Food", "Cafe"],
            "address": "1 Main Street",
            "locality": "Nanyuki",
            "region": "Laikipia",
            "country": "KE",
            "tel": "+254 700 123 456",
        }]))

        row = frame.iloc[0]
        self.assertEqual(row["business_name"], "Example Cafe")
        self.assertEqual(row["category"], "Food, Cafe")
        self.assertEqual(row["location"], "1 Main Street, Nanyuki, Laikipia, KE")
        self.assertEqual(row["website"], "")
        self.assertEqual(row["phone"], "+254700123456")
        self.assertEqual(row["source_id"], "fsq-123")
        self.assertEqual(row["source_name"], "Foursquare OS Places")
        self.assertIn("foursquare.com", row["source_url"])

    def test_imports_foursquare_parquet_extract(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            platform = DataPlatform(project_dir, database_url="")
            source = project_dir / "fsq_extract.parquet"
            pd.DataFrame([{
                "fsq_place_id": "fsq-123",
                "name": "Example Cafe",
                "fsq_category_labels": ["Food", "Cafe"],
                "locality": "Nanyuki",
                "country": "KE",
            }]).to_parquet(source, index=False)

            report = platform.import_file(source)

            self.assertEqual(report["accepted"], 1)
            self.assertEqual(report["valid_records"][0]["source_name"], "Foursquare OS Places")
            self.assertEqual(report["valid_records"][0]["source_id"], "fsq-123")

    def test_url_normalization(self):
        self.assertEqual(normalize_url("https://www.Example.com/page/"), "example.com/page")

    def test_provider_import_preserves_raw_response_and_run_source(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            platform = DataPlatform(Path(temp_dir), database_url="")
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
            self.assertEqual(
                report["valid_records"][0]["source_name"],
                "openstreetmap_overpass: school, Nairobi",
            )
            self.assertEqual(report["valid_records"][0]["discovery_status"], "discovered")
            self.assertEqual(report["valid_records"][0]["verification_status"], "unverified")
            self.assertEqual(Path(details["run"]["raw_path"]).read_text(encoding="utf-8"), raw_response)
            self.assertEqual(
                details["run"]["source_name"],
                "openstreetmap_overpass: school, Nairobi",
            )
            history = platform.list_import_runs()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["id"], report["run_id"])

    def test_import_history_rejects_unbounded_limits(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            platform = DataPlatform(Path(temp_dir), database_url="")
            with self.assertRaisesRegex(ValueError, "between 1 and 100"):
                platform.list_import_runs(101)

    def test_pipeline_status_persists_and_analytics_count_saved_leads(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            project_dir = Path(temp_dir)
            lead = {
                "lead_key": "osm:node/123",
                "business_name": "Example Clinic",
                "category": "clinic",
                "county": "Nairobi",
            }
            platform = DataPlatform(project_dir, database_url="")

            statuses = platform.ensure_pipeline_leads([lead])
            self.assertEqual(statuses["osm:node/123"], "New")

            platform.update_pipeline_status(lead, "Accepted")

            reloaded = DataPlatform(project_dir, database_url="")
            statuses = reloaded.ensure_pipeline_leads([lead])
            counts = reloaded.pipeline_status_counts()

            self.assertEqual(statuses["osm:node/123"], "Accepted")
            self.assertEqual(counts["Accepted"], 1)
            self.assertEqual(counts["New"], 0)
            tracked_leads = reloaded.list_pipeline_leads()
            self.assertEqual(tracked_leads[0]["business_name"], "Example Clinic")
            self.assertEqual(tracked_leads[0]["status"], "Accepted")
            with self.assertRaisesRegex(ValueError, "between 1 and 500"):
                reloaded.list_pipeline_leads(501)

    def test_pipeline_status_rejects_unknown_status(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            platform = DataPlatform(Path(temp_dir), database_url="")
            with self.assertRaisesRegex(ValueError, "Unsupported pipeline status"):
                platform.update_pipeline_status(
                    {"lead_key": "example"},
                    "Maybe",
                )


if __name__ == "__main__":
    unittest.main()
