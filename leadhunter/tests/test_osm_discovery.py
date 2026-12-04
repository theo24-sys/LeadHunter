import unittest
from unittest.mock import Mock, patch

import requests

from modules.osm_discovery import OSMDiscoveryClient, OSMDiscoveryError


class OSMDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.client = OSMDiscoveryClient(contact_email="test@example.com")

    @patch("modules.osm_discovery.requests.post")
    @patch("modules.osm_discovery.requests.get")
    def test_search_maps_osm_tags_and_preserves_response(self, mock_get, mock_post):
        geocode_response = Mock()
        geocode_response.json.return_value = [{
            "lat": "-1.2864",
            "lon": "36.8172",
            "display_name": "Nairobi, Kenya",
        }]
        geocode_response.raise_for_status.return_value = None
        mock_get.return_value = geocode_response

        raw_response = (
            '{"elements":[{"type":"node","id":123,"lat":-1.28,"lon":36.82,'
            '"tags":{"name":"Sample School","amenity":"school",'
            '"website":"https://school.example","phone":"+254700123456"}}]}'
        )
        overpass_response = Mock()
        overpass_response.text = raw_response
        overpass_response.json.return_value = {
            "elements": [{
                "type": "node",
                "id": 123,
                "lat": -1.28,
                "lon": 36.82,
                "tags": {
                    "name": "Sample School",
                    "amenity": "school",
                    "website": "https://school.example",
                    "phone": "+254700123456",
                },
            }],
        }
        overpass_response.raise_for_status.return_value = None
        mock_post.return_value = overpass_response

        leads, returned_raw, resolved_place = self.client.search_businesses(
            "school", "Nairobi, Kenya", radius_km=5, limit=10
        )

        self.assertEqual(leads.iloc[0]["business_name"], "Sample School")
        self.assertEqual(leads.iloc[0]["source_id"], "node/123")
        self.assertEqual(leads.iloc[0]["source_url"], "https://www.openstreetmap.org/node/123")
        self.assertTrue(leads.iloc[0]["retrieved_at"])
        self.assertEqual(returned_raw, raw_response)
        self.assertEqual(resolved_place, "Nairobi, Kenya")
        self.assertIn('around:5000,-1.2864,36.8172', mock_post.call_args.kwargs["data"]["data"])
        self.assertIn("out tags center 10;", mock_post.call_args.kwargs["data"]["data"])
        self.assertIn("contact: test@example.com", mock_post.call_args.kwargs["headers"]["User-Agent"])

    @patch("modules.osm_discovery.requests.get")
    def test_search_reports_unmatched_places(self, mock_get):
        response = Mock()
        response.json.return_value = []
        response.raise_for_status.return_value = None
        mock_get.return_value = response

        with self.assertRaisesRegex(OSMDiscoveryError, "No matching place"):
            self.client.search_businesses("school", "Nowhere")

    def test_search_validates_category_radius_and_limit(self):
        with self.assertRaises(ValueError):
            self.client.search_businesses("unknown", "Nairobi")
        with self.assertRaises(ValueError):
            self.client.search_businesses("school", "Nairobi", radius_km=11)
        with self.assertRaises(ValueError):
            self.client.search_businesses("school", "Nairobi", limit=51)

    @patch("modules.osm_discovery.requests.get")
    def test_geocoding_http_error_is_reported_without_response_body(self, mock_get):
        response = Mock()
        response.status_code = 429
        mock_get.side_effect = requests.HTTPError("rate-limited", response=response)

        with self.assertRaisesRegex(OSMDiscoveryError, "HTTP 429"):
            self.client.search_businesses("school", "Nairobi")


if __name__ == "__main__":
    unittest.main()
