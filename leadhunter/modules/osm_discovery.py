"""Small, user-triggered business discovery using Nominatim and Overpass."""
import threading
import time
from datetime import datetime, timezone

import pandas as pd
import requests


NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

CATEGORY_TAGS = {
    "school": (("amenity", "school"),),
    "clinic": (("amenity", "clinic"), ("healthcare", "clinic")),
    "hospital": (("amenity", "hospital"), ("healthcare", "hospital")),
    "dentist": (("amenity", "dentist"), ("healthcare", "dentist")),
    "pharmacy": (("amenity", "pharmacy"),),
    "restaurant": (("amenity", "restaurant"),),
    "cafe": (("amenity", "cafe"),),
    "hotel": (("tourism", "hotel"),),
    "place of worship": (("amenity", "place_of_worship"),),
    "bank": (("amenity", "bank"),),
    "supermarket": (("shop", "supermarket"),),
}
LEAD_COLUMNS = (
    "business_name",
    "website",
    "category",
    "location",
    "phone",
    "email",
    "rating",
    "review_count",
    "address",
    "google_business_url",
    "source_id",
    "source_url",
    "retrieved_at",
    "latitude",
    "longitude",
)

_GEOCODE_LOCK = threading.Lock()
_LAST_GEOCODE_STARTED = 0.0
_GEOCODE_CACHE = {}
_USER_AGENT = "LeadHunter/0.1 (local OpenStreetMap business discovery)"


class OSMDiscoveryError(Exception):
    """Raised when geocoding or an Overpass query fails."""


class OSMDiscoveryClient:
    def __init__(
        self,
        contact_email: str = "",
        nominatim_url: str = NOMINATIM_URL,
        overpass_url: str = OVERPASS_URL,
    ):
        self.contact_email = contact_email.strip()
        self.nominatim_url = nominatim_url
        self.overpass_url = overpass_url

    @property
    def headers(self) -> dict[str, str]:
        user_agent = _USER_AGENT
        if self.contact_email:
            user_agent = f"{user_agent}; contact: {self.contact_email}"
        return {"User-Agent": user_agent}

    def search_businesses(
        self,
        category: str,
        location: str,
        radius_km: int = 5,
        limit: int = 25,
    ) -> tuple[pd.DataFrame, str, str]:
        category_key = category.strip().casefold()
        location = location.strip()
        if category_key not in CATEGORY_TAGS:
            raise ValueError(f"Unsupported OSM category: {category}.")
        if not location:
            raise ValueError("A location is required.")
        if not 1 <= radius_km <= 10:
            raise ValueError("Search radius must be between 1 and 10 km.")
        if not 1 <= limit <= 50:
            raise ValueError("Result limit must be between 1 and 50.")

        place = self._geocode(location)
        try:
            latitude = float(place["lat"])
            longitude = float(place["lon"])
        except (KeyError, TypeError, ValueError) as exc:
            raise OSMDiscoveryError("Nominatim returned invalid coordinates.") from exc

        query = self._build_query(
            CATEGORY_TAGS[category_key],
            latitude,
            longitude,
            radius_km * 1000,
            limit,
        )
        try:
            response = requests.post(
                self.overpass_url,
                data={"data": query},
                headers=self.headers,
                timeout=(10, 60),
            )
            response.raise_for_status()
        except requests.Timeout as exc:
            raise OSMDiscoveryError(
                "Overpass search timed out. Try a smaller radius or search again later."
            ) from exc
        except requests.RequestException as exc:
            status_code = exc.response.status_code if exc.response is not None else "unavailable"
            raise OSMDiscoveryError(
                f"Overpass request failed (HTTP {status_code}). The public server may be busy."
            ) from exc

        raw_response = response.text
        try:
            payload = response.json()
        except ValueError as exc:
            raise OSMDiscoveryError("Overpass returned an invalid JSON response.") from exc

        elements = payload.get("elements") if isinstance(payload, dict) else None
        if not isinstance(elements, list):
            raise OSMDiscoveryError("Overpass response is missing its elements list.")

        retrieved_at = datetime.now(timezone.utc).isoformat()
        records = []
        seen_ids = set()
        for element in elements:
            if not isinstance(element, dict):
                continue
            record = self._to_lead(element, category, place, retrieved_at)
            source_id = record["source_id"]
            if source_id and source_id not in seen_ids:
                records.append(record)
                seen_ids.add(source_id)
            if len(records) >= limit:
                break

        return (
            pd.DataFrame.from_records(records, columns=LEAD_COLUMNS),
            raw_response,
            place.get("display_name", location),
        )

    def _geocode(self, location: str) -> dict:
        global _LAST_GEOCODE_STARTED

        with _GEOCODE_LOCK:
            cache_key = (self.nominatim_url, location.casefold().strip())
            cached = _GEOCODE_CACHE.get(cache_key)
            if cached is not None:
                return cached.copy()

            wait = 1.0 - (time.monotonic() - _LAST_GEOCODE_STARTED)
            if wait > 0:
                time.sleep(wait)
            _LAST_GEOCODE_STARTED = time.monotonic()

            try:
                response = requests.get(
                    self.nominatim_url,
                    params={"q": location, "format": "jsonv2", "limit": 1},
                    headers=self.headers,
                    timeout=(5, 15),
                )
                response.raise_for_status()
            except requests.Timeout as exc:
                raise OSMDiscoveryError("Nominatim geocoding timed out.") from exc
            except requests.RequestException as exc:
                status_code = exc.response.status_code if exc.response is not None else "unavailable"
                raise OSMDiscoveryError(
                    f"Nominatim request failed (HTTP {status_code}). Try again later."
                ) from exc

            try:
                results = response.json()
            except ValueError as exc:
                raise OSMDiscoveryError("Nominatim returned an invalid JSON response.") from exc
            if not isinstance(results, list) or not results:
                raise OSMDiscoveryError(
                    "No matching place found. Include a region or country to narrow the location."
                )

            result = results[0]
            _GEOCODE_CACHE[cache_key] = result.copy()
            if len(_GEOCODE_CACHE) > 256:
                _GEOCODE_CACHE.pop(next(iter(_GEOCODE_CACHE)))
            return result

    @staticmethod
    def _build_query(
        tags: tuple[tuple[str, str], ...],
        latitude: float,
        longitude: float,
        radius_m: int,
        limit: int,
    ) -> str:
        filters = "\n".join(
            f'  nwr["{key}"="{value}"](around:{radius_m},{latitude},{longitude});'
            for key, value in tags
        )
        return f"[out:json][timeout:25];\n(\n{filters}\n);\nout tags center {limit};"

    @staticmethod
    def _to_lead(
        element: dict,
        searched_category: str,
        place: dict,
        retrieved_at: str,
    ) -> dict:
        tags = element.get("tags")
        if not isinstance(tags, dict):
            tags = {}

        street = " ".join(
            part for part in (tags.get("addr:housenumber"), tags.get("addr:street")) if part
        )
        address = (
            tags.get("addr:full")
            or ", ".join(
                part
                for part in (
                    street,
                    tags.get("addr:city") or tags.get("addr:town") or tags.get("addr:village"),
                    tags.get("addr:postcode"),
                )
                if part
            )
        )
        source_id = ""
        if element.get("type") is not None and element.get("id") is not None:
            source_id = f"{element['type']}/{element['id']}"

        category = (
            tags.get("amenity")
            or tags.get("healthcare")
            or tags.get("shop")
            or tags.get("tourism")
            or searched_category
        )
        lat = element.get("lat")
        lon = element.get("lon")
        center = element.get("center")
        if isinstance(center, dict):
            lat = lat if lat is not None else center.get("lat")
            lon = lon if lon is not None else center.get("lon")

        return {
            "business_name": tags.get("name") or tags.get("name:en") or "",
            "website": tags.get("website") or tags.get("contact:website") or "",
            "category": category,
            "location": address or place.get("display_name", ""),
            "phone": tags.get("phone") or tags.get("contact:phone") or "",
            "email": tags.get("email") or tags.get("contact:email") or "",
            "rating": "",
            "review_count": "",
            "address": address,
            "google_business_url": "",
            "source_id": source_id,
            "source_url": f"https://www.openstreetmap.org/{source_id}" if source_id else "",
            "retrieved_at": retrieved_at,
            "latitude": lat,
            "longitude": lon,
        }
