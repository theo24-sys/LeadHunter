"""
Website Analyzer module — visits each website, extracts content,
and uses Groq (Llama 3.1 70B) to analyze for gaps.
"""

import json
import ipaddress
import socket
import time
import traceback
from typing import Optional
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from groq import Groq

from .config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    GROQ_BASE_URL,
    YOUR_SERVICES,
    VERTICAL,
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

ANALYSIS_PROMPT = """You are a digital presence analyst. Analyze the following website information for a {vertical} and identify gaps and opportunities.

BUSINESS INFO:
- Name: {business_name}
- Category: {category}
- Location: {location}
- Website URL: {url}
- Page Title: {title}

WEBSITE SIGNALS (from technical scan):
- Has viewport meta tag (mobile indicator): {has_viewport}
- Page loads successfully: {page_loaded}
- Has contact form: {has_form}
- Has booking/appointment keywords: {has_booking}
- Has chatbot/live chat keywords: {has_chat}
- Has social media links: {has_social}
- Uses HTTPS: {has_ssl}
- Meta description present: {has_meta_desc}

PAGE CONTENT SNIPPET (first 3000 characters):
---
{snippet}
---

YOUR SERVICES THAT COULD HELP: {services}

ANALYZE and return ONLY valid JSON (no markdown, no explanation outside JSON):

{{
  "analysis": {{
    "no_website": false,
    "not_mobile_friendly": {true/false — check viewport meta, responsive signals},
    "no_ssl": {true/false — HTTP only?},
    "no_booking": {true/false — no online booking/appointments system?},
    "no_chatbot": {true/false — no live chat or chatbot widget?},
    "outdated_design": {true/false — does it look old/generic/broken?},
    "no_social_media": {true/false — no social media links found?},
    "no_contact_form": {true/false — no way to contact via website?},
    "missing_vertical_features": {true/false — missing features typical for {vertical}s?},
    "design_quality_score": {{score 1-10}},
    "mobile_score": {{score 1-10}},
    "seo_score": {{score 1-10}},
    "recommended_services": ["list specific services from the offerings that would help"],
    "key_gaps_summary": "2-3 sentence summary of the biggest gaps",
    "strengths": "1 sentence on what they do well",
    "confidence": {{0-1 — how confident are you in this analysis}}
  }}
}}

IMPORTANT: Return ONLY the JSON object. No markdown formatting, no code blocks, no explanation.
"""


def analyze_website(
    business_name: str,
    category: str,
    location: str,
    url: str,
    fetch_result: dict,
) -> Optional[dict]:
    """
    Send website data to Groq for AI analysis.
    Returns the analysis dict or None on failure.
    """
    prompt = ANALYSIS_PROMPT.format(
        vertical=VERTICAL,
        business_name=business_name,
        category=category,
        location=location,
        url=url,
        title=fetch_result.get("title", ""),
        has_viewport=fetch_result.get("has_viewport_meta", False),
        page_loaded=fetch_result.get("success", False),
        has_form=fetch_result.get("has_form", False),
        has_booking=fetch_result.get("has_booking_keywords", False),
        has_chat=fetch_result.get("has_chat_keywords", False),
        has_social=fetch_result.get("has_social_links", False),
        has_ssl=fetch_result.get("has_ssl", False),
        has_meta_desc=bool(fetch_result.get("meta_description", "")),
        snippet=fetch_result.get("html_snippet", "No content could be extracted."),
        services=YOUR_SERVICES,
    )

    # If no website URL, skip analysis and flag as no website
    if not url or url.strip() == "":
        return {
            "no_website": True,
            "not_mobile_friendly": False,
            "no_ssl": True,
            "no_booking": True,
            "no_chatbot": True,
            "outdated_design": False,
            "no_social_media": True,
            "no_contact_form": True,
            "missing_vertical_features": True,
            "design_quality_score": 0,
            "mobile_score": 0,
            "seo_score": 0,
            "recommended_services": YOUR_SERVICES.split(","),
            "key_gaps_summary": "No website found. Complete digital presence overhaul needed.",
            "strengths": "Unknown — no website to assess.",
            "confidence": 1.0,
        }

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
            max_tokens=1024,
        )

        raw = response.choices[0].message.content.strip()

        # Clean up: remove any markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1] if "\n" in raw else raw
            raw = raw.rstrip("`").strip()

        analysis = json.loads(raw)

        # Extract the nested analysis object if wrapped
        if "analysis" in analysis:
            analysis = analysis["analysis"]

        return analysis

    except json.JSONDecodeError as e:
        print(f"[WARN] JSON parse error for {business_name}: {e}")
        print(f"[WARN] Raw response: {raw[:300]}")
        return None
    except Exception as e:
        print(f"[ERROR] Analysis failed for {business_name}: {e}")
        traceback.print_exc()
        return None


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

    url = lead.get("website", "").strip()

    # If no website, skip fetch and use default analysis
    if not url:
        result["analysis"] = analyze_website(
            business_name=lead.get("business_name", ""),
            category=lead.get("category", ""),
            location=lead.get("location", ""),
            url="",
            fetch_result={},
        )
        return result

    # Fetch the website
    fetch_result = fetch_website_content(url)
    result["fetch_result"] = fetch_result

    # AI analysis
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
