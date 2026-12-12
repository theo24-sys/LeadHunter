"""Small, user-triggered business discovery using Nominatim and Overpass."""
import threading
import time
from datetime import datetime, timezone

import pandas as pd
import requests

from .kenya import KENYAN_COUNTIES

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
ALL_BUSINESSES_CATEGORY = "all businesses"

CATEGORY_TAGS = {
    "accountant": (("office", "accountant"),),
    "architect": (("office", "architect"),),
    "atm": (("amenity", "atm"),),
    "bakery": (("shop", "bakery"),),
    "bank": (("amenity", "bank"),),
    "bar": (("amenity", "bar"),),
    "beauty salon": (("shop", "beauty"),),
    "bicycle shop": (("shop", "bicycle"),),
    "book shop": (("shop", "books"),),
    "butcher": (("shop", "butcher"),),
    "cafe": (("amenity", "cafe"),),
    "car dealership": (("shop", "car"),),
    "car repair": (("shop", "car_repair"),),
    "car parts shop": (("shop", "car_parts"),),
    "carpenter": (("craft", "carpenter"),),
    "clinic": (("amenity", "clinic"), ("healthcare", "clinic")),
    "clothes shop": (("shop", "clothes"),),
    "college": (("amenity", "college"),),
    "computer shop": (("shop", "computer"),),
    "convenience store": (("shop", "convenience"),),
    "cosmetics shop": (("shop", "cosmetics"),),
    "dentist": (("amenity", "dentist"), ("healthcare", "dentist")),
    "department store": (("shop", "department_store"),),
    "doctors": (("amenity", "doctors"), ("healthcare", "doctor")),
    "dry cleaner": (("shop", "dry_cleaning"),),
    "driving school": (("amenity", "driving_school"),),
    "electrician": (("craft", "electrician"),),
    "electronics shop": (("shop", "electronics"),),
    "employment agency": (("office", "employment_agency"),),
    "estate agent": (("office", "estate_agent"),),
    "fast food": (("amenity", "fast_food"),),
    "florist": (("shop", "florist"),),
    "fuel station": (("amenity", "fuel"),),
    "furniture shop": (("shop", "furniture"),),
    "guest house": (("tourism", "guest_house"),),
    "hairdresser": (("shop", "hairdresser"),),
    "hardware shop": (("shop", "hardware"),),
    "hospital": (("amenity", "hospital"), ("healthcare", "hospital")),
    "hotel": (("tourism", "hotel"),),
    "hostel": (("tourism", "hostel"),),
    "insurance agency": (("office", "insurance"),),
    "kindergarten": (("amenity", "kindergarten"),),
    "lawyer": (("office", "lawyer"),),
    "library": (("amenity", "library"),),
    "laundry": (("shop", "laundry"),),
    "market": (("amenity", "marketplace"),),
    "mobile phone shop": (("shop", "mobile_phone"),),
    "motel": (("tourism", "motel"),),
    "optician": (("shop", "optician"), ("healthcare", "optometrist")),
    "pharmacy": (("amenity", "pharmacy"), ("healthcare", "pharmacy")),
    "physiotherapist": (("healthcare", "physiotherapist"),),
    "photographer": (("craft", "photographer"),),
    "place of worship": (("amenity", "place_of_worship"),),
    "plumber": (("craft", "plumber"),),
    "pub": (("amenity", "pub"),),
    "restaurant": (("amenity", "restaurant"),),
    "school": (("amenity", "school"),),
    "shoe shop": (("shop", "shoes"),),
    "supermarket": (("shop", "supermarket"),),
    "tour operator": (("tourism", "tour_operator"),),
    "travel agent": (("office", "travel_agent"),),
    "university": (("amenity", "university"),),
    "veterinary": (("amenity", "veterinary"), ("healthcare", "veterinary")),
    "wholesale shop": (("shop", "wholesale"),),
    "workshop": (("craft", "*"),),
    "professional services": (
        ("office", "accountant"),
        ("office", "architect"),
        ("office", "company"),
        ("office", "consulting"),
        ("office", "employment_agency"),
        ("office", "estate_agent"),
        ("office", "insurance"),
        ("office", "lawyer"),
        ("office", "travel_agent"),
    ),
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
    "county",
    "source_name",
    "discovery_status",
    "verification_status",
    "website_verification_status",
    "conflicting_fields",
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
        self._validate_search(category_key, location, limit)
        if not 1 <= radius_km <= 10:
            raise ValueError("Search radius must be between 1 and 10 km.")

        place = self._geocode(location)
        try:
            latitude = float(place["lat"])
            longitude = float(place["lon"])
        except (KeyError, TypeError, ValueError) as exc:
            raise OSMDiscoveryError("Nominatim returned invalid coordinates.") from exc

        query = self._build_query(
            self._tags_for_category(category_key),
            latitude,
            longitude,
            radius_km * 1000,
            limit,
        )
        raw_response, payload = self._query_overpass(query)
        return (
            self._records_to_frame(
                payload,
                category,
                place,
                datetime.now(timezone.utc).isoformat(),
                limit,
            ),
            raw_response,
            place.get("display_name", location),
        )

    def search_county(
        self,
        category: str,
        county: str,
        limit: int = 100,
    ) -> tuple[pd.DataFrame, str, str]:
        category_key = category.strip().casefold()
        if county not in KENYAN_COUNTIES:
            raise ValueError("Select one of Kenya's 47 counties.")
        self._validate_search(category_key, county, limit)

        place = self._geocode_county_boundary(county)
        query = self._build_county_query(
            self._tags_for_category(category_key),
            self._area_id(place),
            limit,
        )
        raw_response, payload = self._query_overpass(query)
        return (
            self._records_to_frame(
                payload,
                category,
                place,
                datetime.now(timezone.utc).isoformat(),
                limit,
                county=county,
            ),
            raw_response,
            f"{county} County, Kenya",
        )

    def resolve_location(self, location: str) -> dict:
        return self._geocode(location.strip())

    def resolve_county_boundary(
        self,
        county: str,
        include_geometry: bool = False,
    ) -> dict:
        if county not in KENYAN_COUNTIES:
            raise ValueError("Select one of Kenya's 47 counties.")
        return self._geocode_county_boundary(county, include_geometry)

    @staticmethod
    def _validate_search(category: str, location: str, limit: int) -> None:
        if category != ALL_BUSINESSES_CATEGORY and category not in CATEGORY_TAGS:
            raise ValueError(f"Unsupported OSM category: {category}.")
        if not location:
            raise ValueError("A location is required.")
        if not 1 <= limit <= 250:
            raise ValueError("Result limit must be between 1 and 250.")

    def _geocode_county_boundary(
        self,
        county: str,
        include_geometry: bool = False,
    ) -> dict:
        queries = [f"{county} County, Kenya", f"{county}, Kenya"]
        spaced_county = county.replace("-", " ")
        if spaced_county != county:
            queries.extend((
                f"{spaced_county} County, Kenya",
                f"{spaced_county}, Kenya",
            ))
        expected_county = county.casefold().strip()
        for query in queries:
            candidates = self._geocode_candidates(
                query,
                limit=5,
                include_geometry=include_geometry,
            )
            for result in candidates:
                address = result.get("address")
                address = address if isinstance(address, dict) else {}
                if (
                    address.get("country_code")
                    and address["country_code"].casefold() != "ke"
                ):
                    continue
                matched_names = {
                    str(value).casefold().strip()
                    for value in (result.get("name"), address.get("state"))
                    if value
                }
                if (
                    (result.get("category") or result.get("class")) == "boundary"
                    and result.get("type") == "administrative"
                    and result.get("osm_type") in ("relation", "way")
                    and expected_county in matched_names
                ):
                    return result
        raise OSMDiscoveryError(
            f"Could not find an OpenStreetMap administrative boundary for {county} County."
        )

    @staticmethod
    def _area_id(place: dict) -> int:
        try:
            osm_id = int(place["osm_id"])
        except (KeyError, TypeError, ValueError) as exc:
            raise OSMDiscoveryError("Nominatim returned a boundary without a valid OSM ID.") from exc
        if place.get("osm_type") == "relation":
            return 3_600_000_000 + osm_id
        if place.get("osm_type") == "way":
            return 2_400_000_000 + osm_id
        raise OSMDiscoveryError("The matched OSM boundary is not a relation or way.")

    def _query_overpass(self, query: str) -> tuple[str, dict]:
        for attempt in range(2):
            try:
                response = requests.post(
                    self.overpass_url,
                    data={"data": query},
                    headers=self.headers,
                    timeout=(10, 60),
                )
                if response.status_code in (502, 503, 504) and attempt == 0:
                    time.sleep(1)
                    continue
                response.raise_for_status()
                break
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

        if not isinstance(payload, dict):
            raise OSMDiscoveryError("Overpass returned an invalid JSON response.")
        return raw_response, payload

    @classmethod
    def _records_to_frame(
        cls,
        payload: dict,
        category: str,
        place: dict,
        retrieved_at: str,
        limit: int,
        county: str = "",
    ) -> pd.DataFrame:
        elements = payload.get("elements") if isinstance(payload, dict) else None
        if not isinstance(elements, list):
            raise OSMDiscoveryError("Overpass response is missing its elements list.")

        records = []
        seen_ids = set()
        for element in elements:
            if not isinstance(element, dict):
                continue
            record = cls._to_lead(element, category, place, retrieved_at, county)
            source_id = record["source_id"]
            if source_id and source_id not in seen_ids:
                records.append(record)
                seen_ids.add(source_id)
            if len(records) >= limit:
                break

        return pd.DataFrame.from_records(records, columns=LEAD_COLUMNS)

    def _geocode(self, location: str) -> dict:
        results = self._geocode_candidates(location, limit=1)
        if not results:
            raise OSMDiscoveryError(
                "No matching place found. Include a region or country to narrow the location."
            )
        return results[0]

    def _geocode_candidates(
        self,
        location: str,
        limit: int,
        include_geometry: bool = False,
    ) -> list[dict]:
        global _LAST_GEOCODE_STARTED

        with _GEOCODE_LOCK:
            cache_key = (
                self.nominatim_url,
                location.casefold().strip(),
                limit,
                include_geometry,
            )
            cached = _GEOCODE_CACHE.get(cache_key)
            if cached is not None:
                return [item.copy() for item in cached]

            wait = 1.0 - (time.monotonic() - _LAST_GEOCODE_STARTED)
            if wait > 0:
                time.sleep(wait)
            _LAST_GEOCODE_STARTED = time.monotonic()

            try:
                params = {
                    "q": location,
                    "format": "jsonv2",
                    "limit": limit,
                    "addressdetails": 1,
                }
                if include_geometry:
                    params["polygon_geojson"] = 1
                response = requests.get(
                    self.nominatim_url,
                    params=params,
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
            if not isinstance(results, list):
                raise OSMDiscoveryError("Nominatim returned an invalid result list.")

            _GEOCODE_CACHE[cache_key] = [result.copy() for result in results]
            if len(_GEOCODE_CACHE) > 256:
                _GEOCODE_CACHE.pop(next(iter(_GEOCODE_CACHE)))
            return results

    @staticmethod
    def _tags_for_category(category: str) -> tuple[tuple[str, str], ...]:
        if category != ALL_BUSINESSES_CATEGORY:
            return CATEGORY_TAGS[category]
        all_tags = [("shop", "*"), ("office", "*"), ("craft", "*"), ("healthcare", "*")]
        all_tags.extend(
            tag
            for category_tags in CATEGORY_TAGS.values()
            for tag in category_tags
        )
        return tuple(dict.fromkeys(all_tags))

    @staticmethod
    def _build_query(
        tags: tuple[tuple[str, str], ...],
        latitude: float,
        longitude: float,
        radius_m: int,
        limit: int,
    ) -> str:
        filters = OSMDiscoveryClient._tag_filters(
            tags,
            f"around:{radius_m},{latitude},{longitude}",
        )
        return f"[out:json][timeout:25];\n(\n{filters}\n);\nout tags center {limit};"

    @staticmethod
    def _build_county_query(
        tags: tuple[tuple[str, str], ...],
        area_id: int,
        limit: int,
    ) -> str:
        filters = OSMDiscoveryClient._tag_filters(tags, "area.county")
        return (
            "[out:json][timeout:60];\n"
            f"area({area_id})->.county;\n"
            "(\n"
            f"{filters}\n"
            f");\nout tags center {limit};"
        )

    @staticmethod
    def _tag_filters(
        tags: tuple[tuple[str, str], ...],
        selector: str,
    ) -> str:
        grouped = {}
        for key, value in tags:
            grouped.setdefault(key, []).append(value)
        filters = []
        for key, values in sorted(grouped.items()):
            if "*" in values:
                filters.append(f'  nwr["{key}"]({selector});')
                continue
            pattern = "|".join(sorted(set(values)))
            filters.append(f'  nwr["{key}"~"^({pattern})$"]({selector});')
        return "\n".join(filters)

    @staticmethod
    def _to_lead(
        element: dict,
        searched_category: str,
        place: dict,
        retrieved_at: str,
        county: str = "",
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
            "county": county or tags.get("addr:county", ""),
            "source_name": "OpenStreetMap",
            "discovery_status": "discovered",
            "verification_status": "unverified",
            "website_verification_status": "unverified",
            "conflicting_fields": "",
        }
