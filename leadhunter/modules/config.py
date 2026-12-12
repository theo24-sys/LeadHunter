"""
Configuration module — loads .env and provides app-wide settings.
"""

import os
from pathlib import Path
import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError
from dotenv import load_dotenv

# Load .env from project root
_env_path = Path(__file__).parent.parent / ".env"
load_dotenv(_env_path)


def _get_setting(name: str, default: str = "") -> str:
    if name in os.environ:
        return os.environ[name]
    try:
        return str(st.secrets.get(name, default))
    except StreamlitSecretNotFoundError:
        return default


# ── Groq / LLM Settings ──────────────────────────────────────────────
GROQ_API_KEY = _get_setting("GROQ_API_KEY")
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
DEPRECATED_GROQ_MODELS = {
    "llama-3.1-70b-versatile": DEFAULT_GROQ_MODEL,
}


def _resolve_groq_model(configured_model: str) -> tuple[str, str]:
    model = configured_model.strip()
    replacement = DEPRECATED_GROQ_MODELS.get(model)
    if replacement:
        return (
            replacement,
            f"Configured Groq model '{model}' is retired. Using '{replacement}' instead.",
        )
    return model or DEFAULT_GROQ_MODEL, ""


GROQ_MODEL, GROQ_MODEL_MIGRATION_NOTICE = _resolve_groq_model(
    _get_setting("GROQ_MODEL", DEFAULT_GROQ_MODEL)
)
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OSM_CONTACT_EMAIL = _get_setting("OSM_CONTACT_EMAIL")
NOMINATIM_URL = _get_setting("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
OVERPASS_URL = _get_setting("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
GOOGLE_MAPS_API_KEY = (
    _get_setting("GOOGLE_MAPS_API_KEY")
    or _get_setting("GOOGLE_MAPS_DEMO_API_KEY")
)

# ── Your Business Info (used in outreach messages) ───────────────────
DEFAULT_YOUR_SERVICES = "Website Redesign,AI Chatbot,Online Booking"
YOUR_SERVICES = _get_setting("YOUR_SERVICES", DEFAULT_YOUR_SERVICES).strip() or DEFAULT_YOUR_SERVICES
YOUR_NAME = _get_setting("YOUR_NAME", "Your Name")
YOUR_COMPANY = _get_setting("YOUR_COMPANY", "Your Company")
YOUR_PHONE = _get_setting("YOUR_PHONE", "+254XXXXXXXXX")
YOUR_EMAIL = _get_setting("YOUR_EMAIL", "you@email.com")

# ── Vertical / Category ─────────────────────────────────────────────
VERTICAL = _get_setting("VERTICAL", "schools")

# DataPlatform reads the database URL from the process environment.
DATABASE_URL = _get_setting("DATABASE_URL")
if DATABASE_URL:
    os.environ["DATABASE_URL"] = DATABASE_URL

# ── Paths ────────────────────────────────────────────────────────────
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# ── Scoring Weights (editable) ──────────────────────────────────────
SCORING_WEIGHTS = {
    "no_website": 25,
    "missing_viewport_metadata": 15,
    "no_ssl": 10,
    "no_booking": 15,
    "no_chatbot": 10,
    "outdated_design": 10,
    "no_social_media": 5,
    "no_contact_form": 5,
    "missing_vertical_features": 15,
}

# ── Outreach Tone ───────────────────────────────────────────────────
OUTREACH_TONE = _get_setting("OUTREACH_TONE", "friendly-professional")


def validate_config() -> list[str]:
    """Return a list of missing or invalid config items."""
    issues = []
    if GROQ_MODEL_MIGRATION_NOTICE:
        issues.append(GROQ_MODEL_MIGRATION_NOTICE)
    if not GROQ_API_KEY:
        issues.append("GROQ_API_KEY is not configured")
    if YOUR_SERVICES == DEFAULT_YOUR_SERVICES:
        issues.append(
            "YOUR_SERVICES is still the example list. Set it to the services you offer "
            "in your local .env or your hosting provider's environment settings."
        )
    return issues
