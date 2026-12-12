import unittest
from unittest.mock import Mock, patch

import requests

from modules.google_places_preview import (
    GooglePlacesPreviewClient,
    GooglePlacesPreviewError,
    MAX_PREVIEW_RESULTS,
    PLACES_FIELD_MASK,
)


class GooglePlacesPreviewTests(unittest.TestCase):
    def setUp(self):
        self.client = GooglePlacesPreviewClient("demo-key")

    @patch("modules.google_places_preview.requests.post")
    def test_search_maps_only_display_fields_and_caps_results(self, mock_post):
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "places": [{
                "id": "place-id",
                "displayName": {"text": "Sample Cafe", "languageCode": "en"},
                "formattedAddress": "Nairobi, Kenya",
                "googleMapsUri": "https://maps.google.com/?cid=123",
            }]
        }
        mock_post.return_value = response

        results = self.client.search_text("cafes in Nairobi, Kenya", limit=20)

        self.assertEqual(results, [{
            "Business": "Sample Cafe",
            "Address": "Nairobi, Kenya",
            "Google Maps": "https://maps.google.com/?cid=123",
        }])
        request = mock_post.call_args
        self.assertEqual(request.kwargs["headers"]["X-Goog-Api-Key"], "demo-key")
        self.assertEqual(request.kwargs["headers"]["X-Goog-FieldMask"], PLACES_FIELD_MASK)
        self.assertEqual(request.kwargs["json"]["pageSize"], MAX_PREVIEW_RESULTS)
        self.assertNotIn("id", results[0])

    def test_search_requires_key_query_and_bounded_result_limit(self):
        with self.assertRaisesRegex(GooglePlacesPreviewError, "GOOGLE_MAPS_DEMO_API_KEY"):
            GooglePlacesPreviewClient("").search_text("cafes in Nairobi")
        with self.assertRaisesRegex(ValueError, "category and location"):
            self.client.search_text(" ")
        with self.assertRaisesRegex(ValueError, "between 1 and 20"):
            self.client.search_text("cafes in Nairobi", limit=21)

    @patch("modules.google_places_preview.requests.post")
    def test_http_and_timeout_errors_are_reported(self, mock_post):
        response = Mock()
        response.status_code = 403
        response.json.return_value = {
            "error": {"message": "API key is not authorized"}
        }
        mock_post.return_value = response

        with self.assertRaisesRegex(GooglePlacesPreviewError, "HTTP 403"):
            self.client.search_text("cafes in Nairobi")

        mock_post.side_effect = requests.Timeout("timeout")
        with self.assertRaisesRegex(GooglePlacesPreviewError, "timed out"):
            self.client.search_text("cafes in Nairobi")


if __name__ == "__main__":
    unittest.main()
