import unittest
from unittest.mock import Mock, patch

import requests

from modules import osm_discovery
from modules.kenya import KENYAN_COUNTIES
from modules.osm_discovery import (
    ALL_BUSINESSES_CATEGORY,
    OSMDiscoveryClient,
    OSMDiscoveryError,
)


class OSMDiscoveryTests(unittest.TestCase):
    def setUp(self):
        osm_discovery._GEOCODE_CACHE.clear()
        osm_discovery._LAST_GEOCODE_STARTED = 0.0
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
            self.client.search_businesses("school", "Nairobi", limit=251)

    def test_county_search_uses_boundary_area_and_sets_provenance(self):
        boundary = {
            "class": "boundary",
            "type": "administrative",
            "osm_type": "relation",
            "osm_id": 123,
            "display_name": "Nairobi County, Kenya",
        }
        payload = {
            "elements": [{
                "type": "node",
                "id": 456,
                "lat": -1.28,
                "lon": 36.82,
                "tags": {"name": "Sample Shop", "shop": "clothes"},
            }]
        }
        response = Mock()
        response.text = '{"elements":[]}'
        response.json.return_value = payload
        response.raise_for_status.return_value = None

        with patch.object(self.client, "_geocode_county_boundary", return_value=boundary):
            with patch("modules.osm_discovery.requests.post", return_value=response) as mock_post:
                leads, _, place = self.client.search_county(
                    ALL_BUSINESSES_CATEGORY,
                    "Nairobi",
                    limit=100,
                )

        query = mock_post.call_args.kwargs["data"]["data"]
        self.assertIn("area(3600000123)->.county;", query)
        self.assertIn('nwr["shop"](area.county);', query)
        self.assertEqual(place, "Nairobi County, Kenya")
        self.assertEqual(leads.iloc[0]["county"], "Nairobi")
        self.assertEqual(leads.iloc[0]["source_name"], "OpenStreetMap")
        self.assertEqual(leads.iloc[0]["discovery_status"], "discovered")
        self.assertEqual(leads.iloc[0]["verification_status"], "unverified")

    def test_county_geocoder_accepts_nominatim_category_field(self):
        historic_place = {
            "category": "boundary",
            "type": "historic",
            "osm_type": "relation",
            "osm_id": 21282311,
            "name": "Turkana",
            "address": {"state": "Turkana", "country_code": "ke"},
        }
        county_boundary = {
            "category": "boundary",
            "type": "administrative",
            "addresstype": "state",
            "osm_type": "relation",
            "osm_id": 3495564,
            "name": "Turkana",
            "address": {"state": "Turkana", "country_code": "ke"},
        }

        with patch.object(
            self.client,
            "_geocode_candidates",
            return_value=[historic_place, county_boundary],
        ):
            matched_boundary = self.client._geocode_county_boundary("Turkana")

        self.assertIs(matched_boundary, county_boundary)
        self.assertEqual(self.client._area_id(matched_boundary), 3_603_495_564)

    def test_county_geocoder_falls_back_to_county_name_query(self):
        unrelated_boundary = {
            "category": "boundary",
            "type": "administrative",
            "osm_type": "relation",
            "osm_id": 1234,
            "name": "Baringo",
            "address": {"state": "Baringo", "country_code": "ke"},
        }
        nakuru_boundary = {
            "category": "boundary",
            "type": "administrative",
            "addresstype": "state",
            "osm_type": "relation",
            "osm_id": 14649082,
            "name": "Nakuru",
            "address": {"state": "Nakuru", "country_code": "ke"},
        }

        with patch.object(
            self.client,
            "_geocode_candidates",
            side_effect=[[unrelated_boundary], [nakuru_boundary]],
        ) as geocode:
            matched_boundary = self.client._geocode_county_boundary("Nakuru")

        self.assertIs(matched_boundary, nakuru_boundary)
        self.assertEqual(
            [call.args[0] for call in geocode.call_args_list],
            ["Nakuru County, Kenya", "Nakuru, Kenya"],
        )

    def test_county_geocoder_does_not_accept_a_different_county_boundary(self):
        unrelated_boundary = {
            "category": "boundary",
            "type": "administrative",
            "osm_type": "relation",
            "osm_id": 1234,
            "name": "Baringo",
            "address": {"state": "Baringo", "country_code": "ke"},
        }

        with patch.object(
            self.client,
            "_geocode_candidates",
            return_value=[unrelated_boundary],
        ):
            with self.assertRaisesRegex(OSMDiscoveryError, "Nakuru County"):
                self.client._geocode_county_boundary("Nakuru")

    def test_nationwide_county_list_contains_47_unique_counties(self):
        self.assertEqual(len(KENYAN_COUNTIES), 47)
        self.assertEqual(len(set(KENYAN_COUNTIES)), 47)

    def test_all_business_query_covers_broad_osm_business_tags(self):
        query = self.client._build_county_query(
            self.client._tags_for_category(ALL_BUSINESSES_CATEGORY),
            3_600_000_123,
            250,
        )

        self.assertIn('nwr["shop"](area.county);', query)
        self.assertIn('nwr["office"](area.county);', query)
        self.assertIn('nwr["healthcare"](area.county);', query)
        self.assertIn('nwr["amenity"~"', query)
        self.assertIn("out tags center 250;", query)

    @patch("modules.osm_discovery.requests.get")
    def test_geocoding_http_error_is_reported_without_response_body(self, mock_get):
        response = Mock()
        response.status_code = 429
        mock_get.side_effect = requests.HTTPError("rate-limited", response=response)

        with self.assertRaisesRegex(OSMDiscoveryError, "HTTP 429"):
            self.client.search_businesses("school", "Nairobi")

    def test_overpass_retries_gateway_error_once(self):
        busy_response = Mock(status_code=502)
        successful_response = Mock()
        successful_response.status_code = 200
        successful_response.text = '{"elements":[]}'
        successful_response.json.return_value = {"elements": []}
        successful_response.raise_for_status.return_value = None

        with patch(
            "modules.osm_discovery.requests.post",
            side_effect=[busy_response, successful_response],
        ) as mock_post, patch("modules.osm_discovery.time.sleep") as mock_sleep:
            raw_response, payload = self.client._query_overpass("out;")

        self.assertEqual(raw_response, '{"elements":[]}')
        self.assertEqual(payload, {"elements": []})
        self.assertEqual(mock_post.call_count, 2)
        mock_sleep.assert_called_once_with(1)

    def test_overpass_reports_persistent_gateway_error_after_retry(self):
        busy_response = Mock(status_code=502)
        busy_response.raise_for_status.side_effect = requests.HTTPError(
            "bad gateway",
            response=Mock(status_code=502),
        )

        with patch(
            "modules.osm_discovery.requests.post",
            return_value=busy_response,
        ) as mock_post, patch("modules.osm_discovery.time.sleep"):
            with self.assertRaisesRegex(OSMDiscoveryError, "HTTP 502"):
                self.client._query_overpass("out;")

        self.assertEqual(mock_post.call_count, 2)


if __name__ == "__main__":
    unittest.main()
