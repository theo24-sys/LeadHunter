import unittest

from modules.data_platform import reconcile_source_records
from modules.scoring import score_all_leads, score_lead
import pandas as pd


class LeadScoringTests(unittest.TestCase):
    def test_missing_website_is_not_scored_as_a_verified_absence(self):
        result = score_lead({
            "no_website": False,
            "not_mobile_friendly": False,
            "no_ssl": False,
            "no_booking": False,
            "no_chatbot": False,
            "outdated_design": False,
            "no_social_media": False,
            "no_contact_form": False,
            "missing_vertical_features": False,
        })

        self.assertEqual(result["score"], 0)
        self.assertFalse(result["breakdown"]["no_website"]["gap_found"])

    def test_scanned_website_score_uses_only_signals_the_scanner_measures(self):
        result = score_lead({
            "website_verification_status": "verified",
            "missing_viewport_metadata": True,
            "no_ssl": True,
            "no_booking": False,
            "no_chatbot": False,
            "no_social_media": False,
            "no_contact_form": False,
        })

        self.assertEqual(result["score"], 42)
        self.assertEqual(result["max_score"], 60)
        self.assertEqual(result["breakdown"]["outdated_design"]["max_points"], 0)
        self.assertEqual(result["breakdown"]["missing_vertical_features"]["max_points"], 0)

    def test_unavailable_or_unverified_website_has_no_numeric_score(self):
        for status in ("unverified", "unavailable"):
            with self.subTest(status=status):
                result = score_lead({
                    "website_verification_status": status,
                    "missing_viewport_metadata": False,
                })

                self.assertIsNone(result["score"])
                self.assertEqual(result["urgency"], "unknown")

    def test_missing_analysis_has_no_numeric_score(self):
        result = score_lead(None)

        self.assertIsNone(result["score"])
        self.assertEqual(result["urgency"], "unknown")

    def test_score_output_preserves_county_and_source_statuses(self):
        lead = {
            "business_name": "Example",
            "category": "clinic",
            "location": "Nairobi",
            "county": "Nairobi",
            "source_name": "OpenStreetMap",
            "source_id": "node/123",
            "discovery_status": "discovered",
            "verification_status": "unverified",
            "website_verification_status": "unavailable",
        }

        scored = score_all_leads(
            [{
                **lead,
                "analysis": None,
                "review_count": 0,
            }],
            pd.DataFrame([lead]),
        )[0]

        self.assertEqual(scored["county"], "Nairobi")
        self.assertEqual(scored["source_name"], "OpenStreetMap")
        self.assertEqual(scored["verification_status"], "unverified")
        self.assertEqual(scored["website_verification_status"], "unavailable")
        self.assertIsNone(scored["score"])
        self.assertEqual(scored["urgency"], "unknown")

    def test_reconcile_marks_disagreeing_fields_across_sources(self):
        records = pd.DataFrame([
            {
                "business_name": "Example Clinic",
                "website": "https://example.test",
                "category": "clinic",
                "location": "Westlands, Nairobi",
                "phone": "+254700000001",
                "source_name": "OpenStreetMap",
                "verification_status": "unverified",
            },
            {
                "business_name": "Example Clinic",
                "website": "https://example.test",
                "category": "clinic",
                "location": "Westlands, Nairobi",
                "phone": "+254700000002",
                "source_name": "Uploaded directory",
                "verification_status": "unverified",
            },
        ])

        reconciled = reconcile_source_records(records)

        self.assertEqual(len(reconciled), 2)
        self.assertTrue((reconciled["verification_status"] == "conflicting").all())
        self.assertTrue(reconciled["conflicting_fields"].str.contains("phone").all())


if __name__ == "__main__":
    unittest.main()
