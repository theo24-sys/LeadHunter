import unittest
from unittest.mock import MagicMock, patch

try:
    from overturemaps.core import StacIndexWarning
    from modules.overture_discovery import (
        OvertureDiscoveryClient,
        OvertureDiscoveryError,
    )

    OVERTURE_AVAILABLE = True
except ModuleNotFoundError:
    OVERTURE_AVAILABLE = False


@unittest.skipUnless(OVERTURE_AVAILABLE, "Overture requires Python 3.11+.")
class OvertureDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.geocoder = MagicMock()
        self.geocoder.resolve_location.return_value = {
            "lat": "0.0236",
            "lon": "37.9062",
            "display_name": "Nanyuki, Kenya",
        }

    @patch("modules.overture_discovery.record_batch_reader")
    def test_radius_search_maps_records_and_filters_outside_radius(self, reader_factory):
        batch = MagicMock()
        batch.to_pylist.return_value = [
            {
                "id": "inside",
                "names": {"primary": "Nanyuki Cafe"},
                "basic_category": "cafe",
                "taxonomy": {"primary": "cafe", "hierarchy": ["food", "cafe"]},
                "websites": ["https://example.test"],
                "phones": ["+254700000000"],
                "addresses": [{
                    "freeform": "Main Street",
                    "locality": "Nanyuki",
                    "country": "KE",
                }],
                "bbox": {
                    "xmin": 37.9062,
                    "xmax": 37.9062,
                    "ymin": 0.0236,
                    "ymax": 0.0236,
                },
                "sources": [{"dataset": "example"}],
            },
            {
                "id": "outside",
                "names": {"primary": "Far Cafe"},
                "basic_category": "cafe",
                "taxonomy": {"primary": "cafe"},
                "bbox": {
                    "xmin": 38.5,
                    "xmax": 38.5,
                    "ymin": 0.5,
                    "ymax": 0.5,
                },
            },
        ]
        reader_factory.return_value = [batch]

        frame, raw, resolved = OvertureDiscoveryClient(
            self.geocoder
        ).search_businesses("cafe", "Nanyuki", radius_km=5, limit=10)

        self.assertEqual(resolved, "Nanyuki, Kenya")
        self.assertEqual(frame["business_name"].tolist(), ["Nanyuki Cafe"])
        self.assertEqual(frame.loc[0, "source_id"], "inside")
        self.assertEqual(frame.loc[0, "source_name"], "Overture Maps")
        self.assertEqual(frame.loc[0, "website"], "https://example.test")
        self.assertIn('"dataset": "example"', raw)
        reader_factory.assert_called_once()

    @patch("modules.overture_discovery.record_batch_reader")
    def test_county_search_uses_nominatim_bounding_box(self, reader_factory):
        self.geocoder.resolve_county_boundary.return_value = {
            "boundingbox": ["-0.5", "0.5", "36.5", "37.5"],
            "geojson": {
                "type": "Polygon",
                "coordinates": [[
                    [36.5, -0.5],
                    [37.5, -0.5],
                    [37.5, 0.5],
                    [36.5, 0.5],
                    [36.5, -0.5],
                ]],
            },
            "display_name": "Nyeri, Kenya",
        }
        reader_factory.return_value = []

        frame, raw, resolved = OvertureDiscoveryClient(
            self.geocoder
        ).search_county("all businesses", "Nyeri", limit=20)

        self.assertEqual(resolved, "Nyeri County, Kenya")
        self.assertTrue(frame.empty)
        self.assertEqual(raw, "[]")
        self.geocoder.resolve_county_boundary.assert_called_once_with(
            "Nyeri",
            include_geometry=True,
        )
        reader_factory.assert_called_once_with(
            "place",
            bbox=(36.5, -0.5, 37.5, 0.5),
            connect_timeout=10,
            request_timeout=30,
        )

    @patch("modules.overture_discovery.record_batch_reader")
    def test_none_reader_is_reported_as_provider_error(self, reader_factory):
        reader_factory.return_value = None

        with self.assertRaisesRegex(OvertureDiscoveryError, "no readable result set"):
            OvertureDiscoveryClient(self.geocoder).search_businesses(
                "cafe",
                "Nanyuki",
            )

    @patch("modules.overture_discovery.record_batch_reader")
    def test_county_search_excludes_places_outside_boundary_polygon(self, reader_factory):
        self.geocoder.resolve_county_boundary.return_value = {
            "boundingbox": ["-0.5", "0.5", "36.5", "37.5"],
            "geojson": {
                "type": "Polygon",
                "coordinates": [[
                    [36.7, -0.3],
                    [37.3, -0.3],
                    [37.3, 0.3],
                    [36.7, 0.3],
                    [36.7, -0.3],
                ]],
            },
            "display_name": "Nyeri, Kenya",
        }
        batch = MagicMock()
        batch.to_pylist.return_value = [
            {
                "id": "inside",
                "names": {"primary": "Inside"},
                "basic_category": "cafe",
                "bbox": {"xmin": 37, "xmax": 37, "ymin": 0, "ymax": 0},
            },
            {
                "id": "outside",
                "names": {"primary": "Outside"},
                "basic_category": "cafe",
                "bbox": {
                    "xmin": 37.4,
                    "xmax": 37.4,
                    "ymin": 0,
                    "ymax": 0,
                },
            },
        ]
        reader_factory.return_value = [batch]

        frame, _, _ = OvertureDiscoveryClient(
            self.geocoder
        ).search_county("all businesses", "Nyeri", limit=20)

        self.assertEqual(frame["source_id"].tolist(), ["inside"])

    def test_rejects_invalid_result_limit_before_querying(self):
        with self.assertRaisesRegex(ValueError, "between 1 and 250"):
            OvertureDiscoveryClient(self.geocoder).search_businesses(
                "cafe",
                "Nanyuki",
                limit=251,
            )
        self.geocoder.resolve_location.assert_not_called()

    @patch("modules.overture_discovery.record_batch_reader")
    def test_stops_if_overture_index_would_fall_back_to_full_scan(self, reader_factory):
        reader_factory.side_effect = StacIndexWarning("index unavailable")

        with self.assertRaisesRegex(OvertureDiscoveryError, "no full-dataset scan"):
            OvertureDiscoveryClient(self.geocoder).search_businesses(
                "cafe",
                "Nanyuki",
            )


if __name__ == "__main__":
    unittest.main()
