"""
Website Analyzer module — visits each website, extracts content,
and uses Groq (Llama 3.1 70B) to analyze for gaps.
"""

import json
import time
import traceback
from typing import Optional

from groq import Groq

from .config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    GROQ_BASE_URL,
    YOUR_SERVICES,
    VERTICAL,
)

# ── LLM Client ───────────────────────────────────────────────────────
client = Groq(api_key=GROQ_API_KEY)


# ── Website Fetching ─────────────────────────────────────────────────

def fetch_website_content(url: str) -> dict:
    """
    Fetch a website and extract key info using Playwright.
    Returns a dict with html snippet, meta info, and fetch status.
    """
    try:
        from playwright.sync_api import sync_playwright

        result = {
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
            "error": "",
        }

        if not url or url.strip() == "":
            result["error"] = "No URL provided"
            return result

        # Normalize URL
        if not url.startswith("http"):
            url = "https://" + url

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = context.new_page()

            try:
                page.goto(url, timeout=15000, wait_until="domcontentloaded")
                result["success"] = True
                result["title"] = page.title() or ""
                result["has_ssl"] = url.startswith("https")

                # Extract meta description
                meta_desc = page.query_selector("meta[name='description']")
                if meta_desc:
                    result["meta_description"] = meta_desc.get_attribute("content") or ""

                # Check viewport meta
                viewport = page.query_selector("meta[name='viewport']")
                result["has_viewport_meta"] = viewport is not None

                # Check for forms (contact, booking)
                forms = page.query_selector_all("form")
                result["has_form"] = len(forms) > 0

                # Get a text snippet for analysis (first 3000 chars)
                body_text = page.inner_text("body") if page.query_selector("body") else ""
                result["html_snippet"] = body_text[:3000]

                # Check for booking/appointment keywords
                booking_keywords = ["book", "appointment", "reservation", "calendly", "booking", "schedule"]
                text_lower = body_text.lower()
                result["has_booking_keywords"] = any(kw in text_lower for kw in booking_keywords)

                # Check for chat/chatbot keywords
                chat_keywords = ["live chat", "chatbot", "tawk", "intercom", "drift", "zendesk", "crisp", "chat with us", "whatsapp"]
                result["has_chat_keywords"] = any(kw in text_lower for kw in chat_keywords)

                # Check for social media links
                social_keywords = ["facebook.com", "twitter.com", "instagram.com", "linkedin.com", "tiktok.com"]
                all_links = page.query_selector_all("a[href]")
                for link in all_links:
                    href = link.get_attribute("href") or ""
                    if any(sk in href.lower() for sk in social_keywords):
                        result["has_social_links"] = True
                        break

            except Exception as e:
                result["error"] = str(e)[:200]

            finally:
                browser.close()

        return result

    except Exception as e:
        return {
            "success": False,
            "error": str(e)[:200],
            "title": "",
            "meta_description": "",
            "has_viewport_meta": False,
            "html_snippet": "",
            "has_form": False,
            "has_booking_keywords": False,
            "has_chat_keywords": False,
            "has_social_links": False,
            "has_ssl": False,
        }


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
