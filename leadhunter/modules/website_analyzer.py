"""
Website Analyzer module — visits each website, extracts content,
and uses Groq (Llama 3.1 70B) to analyze for gaps.
"""

import json
import ipaddress
import socket
import time
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from groq import Groq

from .config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    YOUR_SERVICES,
)

# ── LLM Client ───────────────────────────────────────────────────────
client = Groq(api_key=GROQ_API_KEY or "missing-groq-api-key")


# ── Website Fetching ─────────────────────────────────────────────────

MAX_PAGE_BYTES = 1_000_000
MAX_REDIRECTS = 3


def _empty_fetch_result(error: str = "") -> dict:
    return {
        "success": False,
        "title": "",
        "meta_description": "",
        "has_viewport_meta": False,
        "html_snippet": "",
        "has_form": False,
        "has_booking_keywords": False,
        "has_chat_keywords": False,
        "has_social_links": False,
        "has_ssl": False,
        "external_links": [],
        "error": error,
    }


def _validate_public_url(url: str) -> str:
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid website URL.") from exc

    if parsed.scheme.lower() not in ("http", "https") or not hostname:
        raise ValueError("Website URL must use HTTP or HTTPS.")
    if parsed.username or parsed.password:
        raise ValueError("Website URLs containing credentials are not allowed.")

    try:
        addresses = [ipaddress.ip_address(hostname)]
    except ValueError:
        try:
            resolved = socket.getaddrinfo(
                hostname,
                port or (443 if parsed.scheme.lower() == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        except OSError as exc:
            raise ValueError("Website host could not be resolved.") from exc
        addresses = [ipaddress.ip_address(item[4][0].split("%", 1)[0]) for item in resolved]

    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Website must resolve only to public IP addresses.")
    return url


def _read_limited_body(response) -> str:
    chunks = []
    total_bytes = 0
    for chunk in response.iter_content(chunk_size=8192):
        if not chunk:
            continue
        remaining = MAX_PAGE_BYTES - total_bytes
        chunks.append(chunk[:remaining])
        total_bytes += min(len(chunk), remaining)
        if total_bytes >= MAX_PAGE_BYTES:
            break
    return b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")


def fetch_website_content(url: str) -> dict:
    """
    Fetch a public website with bounded HTTP requests and extract basic signals.
    """
    if not url or not url.strip():
        return _empty_fetch_result("No URL provided")

    candidate = url.strip()
    try:
        if not urlsplit(candidate).scheme:
            candidate = "https://" + candidate
    except ValueError as exc:
        return _empty_fetch_result(str(exc)[:200])

    session = requests.Session()
    session.trust_env = False
    response = None
    try:
        for redirect_count in range(MAX_REDIRECTS + 1):
            candidate = _validate_public_url(candidate)
            response = session.get(
                candidate,
                headers={"User-Agent": "LeadHunter/0.1 (public business website checks)"},
                timeout=(5, 10),
                allow_redirects=False,
                stream=True,
            )
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("Location")
                response.close()
                response = None
                if not location or redirect_count == MAX_REDIRECTS:
                    return _empty_fetch_result("Website redirected too many times or without a target.")
                candidate = urljoin(candidate, location)
                continue

            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").lower()
            if content_type and "html" not in content_type:
                return _empty_fetch_result("Website response is not HTML.")

            html = _read_limited_body(response)
            final_url = response.url or candidate
            soup = BeautifulSoup(html, "html.parser")
            body = soup.body or soup
            body_text = body.get_text(" ", strip=True)
            text_lower = body_text.lower()
            links = [
                anchor.get("href", "")
                for anchor in soup.select("a[href]")
                if anchor.get("href")
            ][:30]
            social_sites = ("facebook.com", "twitter.com", "instagram.com", "linkedin.com", "tiktok.com")
            booking_keywords = ("book", "appointment", "reservation", "calendly", "booking", "schedule")
            chat_keywords = (
                "live chat", "chatbot", "tawk", "intercom", "drift", "zendesk",
                "crisp", "chat with us", "whatsapp",
            )

            result = _empty_fetch_result()
            result.update({
                "success": True,
                "title": soup.title.get_text(strip=True) if soup.title else "",
                "meta_description": (
                    (soup.find("meta", attrs={"name": "description"}) or {}).get("content", "")
                ),
                "has_viewport_meta": soup.find("meta", attrs={"name": "viewport"}) is not None,
                "html_snippet": body_text[:3000],
                "has_form": soup.find("form") is not None,
                "has_booking_keywords": any(word in text_lower for word in booking_keywords),
                "has_chat_keywords": any(word in text_lower for word in chat_keywords),
                "has_social_links": any(
                    site in href.lower() for href in links for site in social_sites
                ),
                "has_ssl": urlsplit(final_url).scheme.lower() == "https",
                "external_links": links,
            })
            return result
    except (ValueError, requests.RequestException) as exc:
        return _empty_fetch_result(str(exc)[:200])
    finally:
        if response is not None:
            response.close()
        session.close()

    return _empty_fetch_result("Website could not be fetched.")


# ── AI Analysis ──────────────────────────────────────────────────────

ANALYSIS_PROMPT = """You explain a website scan using only the evidence below.

The scan, not you, determines factual signals and scores. Do not infer that a business
does not have a feature merely because it was not visible on the scanned page. Describe
absent signals as "not detected on the scanned page". Do not invent business facts,
customer claims, or services. Recommend only services from the provided list.

BUSINESS CONTEXT (not independently verified):
- Name: {business_name}
- Category: {category}
- Location: {location}
- Website URL: {url}

OBSERVED PAGE EVIDENCE:
- Page title: {title}
- Viewport metadata present: {has_viewport}
- Contact form detected: {has_form}
- Booking-related text detected: {has_booking}
- Chat-related text detected: {has_chat}
- Social links detected: {has_social}
- HTTPS observed: {has_ssl}
- Meta description present: {has_meta_desc}
- Page text excerpt: {snippet}

Services offered: {services}

Return ONLY JSON with this shape:
{{"explanation": "A concise, cautious explanation limited to the evidence above.",
 "recommended_services": ["only exact services from the services offered list"]}}
"""


def _empty_analysis(
    verification_status: str,
    summary: str,
) -> dict:
    return {
        "no_website": False,
        "missing_viewport_metadata": False,
        "no_ssl": False,
        "no_booking": False,
        "no_chatbot": False,
        "outdated_design": False,
        "no_social_media": False,
        "no_contact_form": False,
        "missing_vertical_features": False,
        "verification_status": verification_status,
        "website_verification_status": verification_status,
        "key_gaps_summary": summary,
        "ai_explanation": "",
        "strengths": "No direct website evidence available.",
        "recommended_services": [],
        "evidence": {},
    }


def _evidence_summary(fetch_result: dict) -> tuple[dict, str]:
    evidence = {
        "page_reachable": "verified",
        "https": "verified" if fetch_result.get("has_ssl") else "not detected",
        "viewport_metadata": (
            "detected" if fetch_result.get("has_viewport_meta") else "not detected"
        ),
        "booking_signal": (
            "detected" if fetch_result.get("has_booking_keywords") else "not detected"
        ),
        "chat_signal": (
            "detected" if fetch_result.get("has_chat_keywords") else "not detected"
        ),
        "social_links": (
            "detected" if fetch_result.get("has_social_links") else "not detected"
        ),
        "contact_form": "detected" if fetch_result.get("has_form") else "not detected",
    }
    observations = []
    if not fetch_result.get("has_ssl"):
        observations.append("The scanned page did not use HTTPS.")
    for label, field in (
        ("viewport metadata", "has_viewport_meta"),
        ("booking-related text", "has_booking_keywords"),
        ("chat-related text", "has_chat_keywords"),
        ("social links", "has_social_links"),
        ("a contact form", "has_form"),
    ):
        if not fetch_result.get(field):
            observations.append(f"No {label} was detected on the scanned page.")
    summary = " ".join(observations) or (
        "The scanned page loaded successfully; no listed gaps were detected on that page."
    )
    return evidence, summary


def analyze_website(
    business_name: str,
    category: str,
    location: str,
    url: str,
    fetch_result: dict,
) -> dict:
    """Return scan-backed signals and an explicitly non-authoritative AI explanation."""
    if not url or not url.strip():
        return _empty_analysis(
            "unverified",
            "No website URL was provided by the source; website existence is unverified.",
        )
    if not fetch_result.get("success"):
        return _empty_analysis(
            "unavailable",
            "The supplied website could not be accessed; no website analysis was performed.",
        )

    evidence, summary = _evidence_summary(fetch_result)
    analysis = {
        "no_website": False,
        "missing_viewport_metadata": not bool(fetch_result.get("has_viewport_meta")),
        "no_ssl": not bool(fetch_result.get("has_ssl")),
        "no_booking": not bool(fetch_result.get("has_booking_keywords")),
        "no_chatbot": not bool(fetch_result.get("has_chat_keywords")),
        "outdated_design": False,
        "no_social_media": not bool(fetch_result.get("has_social_links")),
        "no_contact_form": not bool(fetch_result.get("has_form")),
        "missing_vertical_features": False,
        "verification_status": "unverified",
        "website_verification_status": "verified",
        "key_gaps_summary": summary,
        "strengths": (
            "A public HTML page responded to the website check; this does not verify "
            "ownership or business identity."
        ),
        "recommended_services": [],
        "evidence": evidence,
    }
    prompt = ANALYSIS_PROMPT.format(
        business_name=business_name,
        category=category,
        location=location,
        url=url,
        title=fetch_result.get("title", ""),
        has_viewport=fetch_result.get("has_viewport_meta", False),
        has_form=fetch_result.get("has_form", False),
        has_booking=fetch_result.get("has_booking_keywords", False),
        has_chat=fetch_result.get("has_chat_keywords", False),
        has_social=fetch_result.get("has_social_links", False),
        has_ssl=fetch_result.get("has_ssl", False),
        has_meta_desc=bool(fetch_result.get("meta_description", "")),
        snippet=fetch_result.get("html_snippet", ""),
        services=YOUR_SERVICES,
    )

    try:
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are a digital presence analyst. You return ONLY valid JSON. No markdown. No explanation.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_completion_tokens=1024,
        )

        raw = response.choices[0].message.content.strip()

        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw
            raw = raw.rstrip("`").strip()

        explanation = json.loads(raw)
        if not isinstance(explanation, dict):
            raise ValueError("AI explanation must be a JSON object.")
        analysis["ai_explanation"] = str(explanation.get("explanation", "")).strip()
        offered_services = {item.strip() for item in YOUR_SERVICES.split(",") if item.strip()}
        suggestions = explanation.get("recommended_services", [])
        if isinstance(suggestions, list):
            analysis["recommended_services"] = [
                str(item).strip()
                for item in suggestions
                if str(item).strip() in offered_services
            ]
    except Exception as e:
        print(f"[ERROR] Analysis failed for {business_name}: {e}")
    return analysis


def analyze_lead(lead: dict) -> dict:
    """
    Full analysis pipeline for one lead:
    1. Fetch website
    2. AI analysis
    3. Return combined result
    """
    result = {
        "business_name": lead.get("business_name", ""),
        "category": lead.get("category", ""),
        "location": lead.get("location", ""),
        "website": lead.get("website", ""),
        "phone": lead.get("phone", ""),
        "email": lead.get("email", ""),
        "analysis": None,
        "fetch_result": None,
        "error": None,
    }
    for field in (
        "county",
        "source_name",
        "source_id",
        "source_url",
        "retrieved_at",
        "discovery_status",
        "verification_status",
        "website_verification_status",
        "conflicting_fields",
        "latitude",
        "longitude",
    ):
        if field in lead:
            result[field] = lead[field]

    url = lead.get("website", "").strip()
    result["verification_status"] = lead.get("verification_status") or "unverified"

    if not url:
        result["analysis"] = analyze_website(
            business_name=lead.get("business_name", ""),
            category=lead.get("category", ""),
            location=lead.get("location", ""),
            url="",
            fetch_result={},
        )
        result["website_verification_status"] = "unverified"
        return result

    fetch_result = fetch_website_content(url)
    result["fetch_result"] = fetch_result
    result["website_verification_status"] = (
        "verified" if fetch_result.get("success") else "unavailable"
    )
    if not fetch_result.get("success"):
        result["error"] = fetch_result.get("error", "Website could not be accessed.")
        result["analysis"] = analyze_website(
            business_name=lead.get("business_name", ""),
            category=lead.get("category", ""),
            location=lead.get("location", ""),
            url=url,
            fetch_result=fetch_result,
        )
        return result

    analysis = analyze_website(
        business_name=lead.get("business_name", ""),
        category=lead.get("category", ""),
        location=lead.get("location", ""),
        url=url,
        fetch_result=fetch_result,
    )
    result["analysis"] = analysis

    return result


def analyze_all_leads(leads_df, progress_callback=None) -> list[dict]:
    """
    Analyze all leads in a DataFrame.
    Optional progress_callback(current, total, lead_name) for UI updates.
    Returns list of analysis result dicts.
    """
    results = []
    total = len(leads_df)

    for i, (_, row) in enumerate(leads_df.iterrows()):
        lead = row.to_dict()
        if progress_callback:
            progress_callback(i + 1, total, lead.get("business_name", "Unknown"))

        result = analyze_lead(lead)
        results.append(result)

        # Small delay to avoid rate limiting
        if i < total - 1:
            time.sleep(0.5)

    return results
