"""
Configuration module — loads .env and provides app-wide settings.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
_env_path = Path(__file__).parent.parent / ".env"
load_dotenv(_env_path)

# ── Groq / LLM Settings ──────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-70b-versatile")
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OSM_CONTACT_EMAIL = os.getenv("OSM_CONTACT_EMAIL", "")
NOMINATIM_URL = os.getenv("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
OVERPASS_URL = os.getenv("OVERPASS_URL", "https://overpass-api.de/api/interpreter")

# ── Your Business Info (used in outreach messages) ───────────────────
DEFAULT_YOUR_SERVICES = "Website Redesign,AI Chatbot,Online Booking"
YOUR_SERVICES = os.getenv("YOUR_SERVICES", DEFAULT_YOUR_SERVICES).strip() or DEFAULT_YOUR_SERVICES
YOUR_NAME = os.getenv("YOUR_NAME", "Your Name")
YOUR_COMPANY = os.getenv("YOUR_COMPANY", "Your Company")
YOUR_PHONE = os.getenv("YOUR_PHONE", "+254XXXXXXXXX")
YOUR_EMAIL = os.getenv("YOUR_EMAIL", "you@email.com")

# ── Vertical / Category ─────────────────────────────────────────────
VERTICAL = os.getenv("VERTICAL", "schools")

# ── Paths ────────────────────────────────────────────────────────────
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# ── Scoring Weights (editable) ──────────────────────────────────────
SCORING_WEIGHTS = {
    "no_website": 25,
    "not_mobile_friendly": 15,
    "no_ssl": 10,
    "no_booking": 15,
    "no_chatbot": 10,
    "outdated_design": 10,
    "no_social_media": 5,
    "no_contact_form": 5,
    "missing_vertical_features": 15,
    "high_review_count": 5,
}

# ── Outreach Tone ───────────────────────────────────────────────────
OUTREACH_TONE = os.getenv("OUTREACH_TONE", "friendly-professional")


def validate_config() -> list[str]:
    """Return a list of missing or invalid config items."""
    issues = []
    if not GROQ_API_KEY:
        issues.append("GROQ_API_KEY is not set in .env")
    if YOUR_SERVICES == DEFAULT_YOUR_SERVICES:
        issues.append(
            "YOUR_SERVICES is still the example list. Set it to the services you offer "
            "in your local .env or your hosting provider's environment settings."
        )
    return issues
