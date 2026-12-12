"""Temporary, non-persistent Google Places search preview."""

import requests


PLACES_TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
PLACES_FIELD_MASK = (
    "places.displayName,"
    "places.formattedAddress,"
    "places.googleMapsUri"
)
MAX_PREVIEW_RESULTS = 20


class GooglePlacesPreviewError(Exception):
    """Raised when a Google Places preview request fails."""


class GooglePlacesPreviewClient:
    def __init__(self, api_key: str):
        self.api_key = api_key.strip()

    def search_text(self, query: str, limit: int = 10) -> list[dict]:
        query = query.strip()
        if not self.api_key:
            raise GooglePlacesPreviewError(
                "Set GOOGLE_MAPS_DEMO_API_KEY in .env or Streamlit secrets to use the preview."
            )
        if not query:
            raise ValueError("Enter a business category and location.")
        if not 1 <= limit <= MAX_PREVIEW_RESULTS:
            raise ValueError(
                f"Preview result limit must be between 1 and {MAX_PREVIEW_RESULTS}."
            )

        try:
            response = requests.post(
                PLACES_TEXT_SEARCH_URL,
                headers={
                    "Content-Type": "application/json",
                    "X-Goog-Api-Key": self.api_key,
                    "X-Goog-FieldMask": PLACES_FIELD_MASK,
                },
                json={
                    "textQuery": query,
                    "pageSize": limit,
                    "regionCode": "KE",
                },
                timeout=(5, 20),
            )
        except requests.Timeout as exc:
            raise GooglePlacesPreviewError("Google Places preview timed out.") from exc
        except requests.RequestException as exc:
            raise GooglePlacesPreviewError(
                "Could not connect to Google Places."
            ) from exc

        if response.status_code >= 400:
            try:
                body = response.json()
            except ValueError:
                body = {}
            error = body.get("error", {}) if isinstance(body, dict) else {}
            message = error.get("message") if isinstance(error, dict) else None
            detail = f": {message}" if message else ""
            raise GooglePlacesPreviewError(
                f"Google Places returned HTTP {response.status_code}{detail}"
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise GooglePlacesPreviewError(
                "Google Places returned invalid JSON."
            ) from exc

        places = payload.get("places", []) if isinstance(payload, dict) else None
        if not isinstance(places, list):
            raise GooglePlacesPreviewError(
                "Google Places returned an invalid results list."
            )

        results = []
        for place in places[:limit]:
            if not isinstance(place, dict):
                continue
            display_name = place.get("displayName")
            results.append({
                "Business": (
                    display_name.get("text", "")
                    if isinstance(display_name, dict)
                    else ""
                ),
                "Address": place.get("formattedAddress", ""),
                "Google Maps": place.get("googleMapsUri", ""),
            })
        return results
