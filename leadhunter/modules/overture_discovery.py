"""Bounded Overture Maps Places discovery for Kenya."""

from __future__ import annotations

import json
import math
import re
import warnings
from datetime import datetime, timezone

import pandas as pd
from pyarrow import ArrowException
from overturemaps import record_batch_reader
from overturemaps.core import StacIndexWarning

from modules.data_platform import REQUIRED_COLUMNS
from modules.kenya import KENYAN_COUNTIES
from modules.osm_discovery import ALL_BUSINESSES_CATEGORY, OSMDiscoveryClient


MAX_RESULTS = 250
OVERTURE_SOURCE = "Overture Maps"


class OvertureDiscoveryError(RuntimeError):
    """Raised when an Overture query cannot be resolved or mapped."""


class OvertureDiscoveryClient:
    def __init__(self, geocoder: OSMDiscoveryClient | None = None):
        self.geocoder = geocoder or OSMDiscoveryClient()

    def search_businesses(
        self,
        category: str,
        location: str,
        radius_km: int = 5,
        limit: int = 25,
    ) -> tuple[pd.DataFrame, str, str]:
        self._validate_search(category, location, limit)
        if not 1 <= radius_km <= 10:
            raise ValueError("Search radius must be between 1 and 10 km.")

        place = self.geocoder.resolve_location(location)
        latitude, longitude = _coordinates(place)
        bbox = _radius_bbox(latitude, longitude, radius_km)
        frame, raw = self._fetch(category, bbox, limit, place, radius_km)
        return frame, raw, place.get("display_name", location)

    def search_county(
        self,
        category: str,
        county: str,
        limit: int = 100,
    ) -> tuple[pd.DataFrame, str, str]:
        self._validate_search(category, county, limit)
        if county not in KENYAN_COUNTIES:
            raise ValueError("Select one of Kenya's 47 counties.")

        place = self.geocoder.resolve_county_boundary(county, include_geometry=True)
        if not isinstance(place.get("geojson"), dict):
            raise OvertureDiscoveryError(
                "Nominatim did not return the county boundary geometry."
            )
        try:
            south, north, west, east = (
                float(value) for value in place["boundingbox"]
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise OvertureDiscoveryError(
                "Nominatim did not return valid county boundaries."
            ) from exc
        bbox = (west, south, east, north)
        frame, raw = self._fetch(
            category,
            bbox,
            limit,
            place,
            county=county,
        )
        return frame, raw, f"{county} County, Kenya"

    @staticmethod
    def _validate_search(category: str, location: str, limit: int) -> None:
        if not category.strip():
            raise ValueError("Select an industry.")
        if not location.strip():
            raise ValueError("A location is required.")
        if not 1 <= limit <= MAX_RESULTS:
            raise ValueError(f"Result limit must be between 1 and {MAX_RESULTS}.")

    def _fetch(
        self,
        category: str,
        bbox: tuple[float, float, float, float],
        limit: int,
        place: dict,
        radius_km: int | None = None,
        county: str = "",
    ) -> tuple[pd.DataFrame, str]:
        _validate_bbox(bbox)
        center = _coordinates(place) if radius_km is not None else None
        retrieved_at = datetime.now(timezone.utc).isoformat()
        rows = []
        raw_rows = []
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", StacIndexWarning)
                reader = record_batch_reader(
                    "place",
                    bbox=bbox,
                    connect_timeout=10,
                    request_timeout=30,
                )
        except (ArrowException, OSError, StacIndexWarning) as exc:
            raise OvertureDiscoveryError(
                "Overture could not read the selected area; no full-dataset scan was started."
            ) from exc
        if reader is None:
            raise OvertureDiscoveryError(
                "Overture returned no readable result set for the selected area."
            )

        for batch in reader:
            for feature in batch.to_pylist():
                mapped = _map_feature(feature, place, county, retrieved_at)
                if mapped is None or not _matches_category(category, feature):
                    continue
                if center and not _within_radius(mapped, center, radius_km):
                    continue
                if county and not _inside_geojson(mapped, place["geojson"]):
                    continue
                rows.append(mapped)
                raw_rows.append({
                    "id": mapped["source_id"],
                    "sources": feature.get("sources") or [],
                    "lead": mapped,
                })
                if len(rows) >= limit:
                    break
            if len(rows) >= limit:
                break

        raw_payload = json.dumps(raw_rows, ensure_ascii=False, default=str)
        return pd.DataFrame(rows, columns=REQUIRED_COLUMNS + (
            "phone",
            "email",
            "address",
            "county",
            "source_name",
            "source_id",
            "source_url",
            "retrieved_at",
            "latitude",
            "longitude",
        )), raw_payload


def _validate_bbox(bbox: tuple[float, float, float, float]) -> None:
    west, south, east, north = bbox
    if (
        not all(math.isfinite(value) for value in bbox)
        or not -180 <= west < east <= 180
        or not -90 <= south < north <= 90
    ):
        raise OvertureDiscoveryError("The search area has invalid boundaries.")


def _coordinates(place: dict) -> tuple[float, float]:
    try:
        latitude = float(place["lat"])
        longitude = float(place["lon"])
    except (KeyError, TypeError, ValueError) as exc:
        raise OvertureDiscoveryError(
            "Nominatim returned invalid coordinates."
        ) from exc
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise OvertureDiscoveryError("Nominatim returned invalid coordinates.")
    return latitude, longitude


def _radius_bbox(
    latitude: float,
    longitude: float,
    radius_km: int,
) -> tuple[float, float, float, float]:
    latitude_delta = radius_km / 110.574
    longitude_delta = radius_km / (
        111.320 * max(abs(math.cos(math.radians(latitude))), 0.01)
    )
    return (
        max(-180.0, longitude - longitude_delta),
        max(-90.0, latitude - latitude_delta),
        min(180.0, longitude + longitude_delta),
        min(90.0, latitude + latitude_delta),
    )


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        return _text(value.get("primary"))
    if isinstance(value, (list, tuple)):
        return ", ".join(text for item in value if (text := _text(item)))
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def _map_feature(
    feature: dict,
    place: dict,
    county: str,
    retrieved_at: str,
) -> dict | None:
    name = _text(feature.get("names"))
    if not name:
        return None

    address_record = next(
        (
            address
            for address in feature.get("addresses") or []
            if isinstance(address, dict)
        ),
        {},
    )
    address = _text(address_record.get("freeform"))
    location_parts = (
        address,
        _text(address_record.get("locality")),
        _text(address_record.get("region")),
        _text(address_record.get("postcode")),
        _text(address_record.get("country")),
    )
    location = ", ".join(dict.fromkeys(part for part in location_parts if part))
    bbox = feature.get("bbox") or {}
    try:
        latitude = (float(bbox["ymin"]) + float(bbox["ymax"])) / 2
        longitude = (float(bbox["xmin"]) + float(bbox["xmax"])) / 2
    except (KeyError, TypeError, ValueError):
        latitude = longitude = None

    return {
        "business_name": name,
        "website": _text(feature.get("websites")).split(", ", 1)[0],
        "category": _text(
            feature.get("basic_category")
            or (feature.get("taxonomy") or {}).get("primary")
        ) or "Uncategorized",
        "location": location or place.get("display_name", ""),
        "phone": _text(feature.get("phones")).split(", ", 1)[0],
        "email": _text(feature.get("emails")).split(", ", 1)[0],
        "address": address,
        "county": county,
        "source_name": OVERTURE_SOURCE,
        "source_id": _text(feature.get("id")),
        "source_url": "https://overturemaps.org/",
        "retrieved_at": retrieved_at,
        "latitude": latitude,
        "longitude": longitude,
    }


def _matches_category(category: str, feature: dict) -> bool:
    if category == ALL_BUSINESSES_CATEGORY:
        return True
    taxonomy = feature.get("taxonomy") or {}
    categories = [
        feature.get("basic_category"),
        taxonomy.get("primary"),
        *(taxonomy.get("hierarchy") or []),
        *(taxonomy.get("alternates") or []),
    ]
    normalize = lambda value: re.sub(r"[^a-z0-9]+", "_", _text(value).casefold()).strip("_")
    requested = normalize(category)
    return any(
        requested == normalize(candidate)
        or requested in normalize(candidate)
        or normalize(candidate) in requested
        for candidate in categories
        if candidate
    )


def _within_radius(
    lead: dict,
    center: tuple[float, float],
    radius_km: int,
) -> bool:
    if lead["latitude"] is None or lead["longitude"] is None:
        return False
    latitude, longitude = center
    lead_latitude = math.radians(lead["latitude"])
    lead_longitude = math.radians(lead["longitude"])
    delta_latitude = lead_latitude - math.radians(latitude)
    delta_longitude = lead_longitude - math.radians(longitude)
    haversine = (
        math.sin(delta_latitude / 2) ** 2
        + math.cos(math.radians(latitude))
        * math.cos(lead_latitude)
        * math.sin(delta_longitude / 2) ** 2
    )
    distance_km = 6371 * 2 * math.asin(min(1, math.sqrt(haversine)))
    return distance_km <= radius_km


def _inside_geojson(lead: dict, geometry: dict) -> bool:
    if lead["latitude"] is None or lead["longitude"] is None:
        return False
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list):
        raise OvertureDiscoveryError(
            "Nominatim returned invalid county boundary coordinates."
        )
    if geometry_type == "Polygon":
        polygons = [coordinates]
    elif geometry_type == "MultiPolygon":
        polygons = coordinates
    else:
        raise OvertureDiscoveryError(
            "Nominatim returned an unsupported county boundary geometry."
        )

    longitude = lead["longitude"]
    latitude = lead["latitude"]
    for polygon in polygons or []:
        if not isinstance(polygon, list) or not polygon:
            raise OvertureDiscoveryError(
                "Nominatim returned invalid county boundary coordinates."
            )
        if not _inside_ring(longitude, latitude, polygon[0]):
            continue
        if not any(
            _inside_ring(longitude, latitude, hole)
            for hole in polygon[1:]
        ):
            return True
    return False


def _inside_ring(longitude: float, latitude: float, ring: list) -> bool:
    if not isinstance(ring, list) or len(ring) < 4:
        raise OvertureDiscoveryError(
            "Nominatim returned invalid county boundary coordinates."
        )
    inside = False
    previous = ring[-1]
    for current in ring:
        try:
            x1, y1 = float(previous[0]), float(previous[1])
            x2, y2 = float(current[0]), float(current[1])
        except (IndexError, TypeError, ValueError) as exc:
            raise OvertureDiscoveryError(
                "Nominatim returned invalid county boundary coordinates."
            ) from exc
        if (y1 > latitude) != (y2 > latitude):
            crossing_x = (x2 - x1) * (latitude - y1) / (y2 - y1) + x1
            if longitude < crossing_x:
                inside = not inside
        previous = current
    return inside
