"""
Scoring module — calculates opportunity score for each lead
based on detected gaps and weighted criteria.
"""

from .config import SCORING_WEIGHTS


def score_lead(analysis: dict, has_contact_info: bool = False) -> dict:
    """
    Calculate a 0–100 score for a lead based on detected gaps.

    Args:
        analysis: The AI analysis dict from website_analyzer
        has_contact_info: Whether we have phone or email to reach them

    Returns:
        dict with score, breakdown, and recommendation
    """
    if not analysis:
        return {
            "score": 0,
            "breakdown": {},
            "max_score": sum(SCORING_WEIGHTS.values()),
            "recommendation": "Unable to analyze — no data available.",
            "urgency": "unknown",
        }

    breakdown = {}
    total_possible = sum(SCORING_WEIGHTS.values())
    points_earned = 0

    # Check each gap signal
    gap_signals = [
        ("no_website", "no_website"),
        ("missing_viewport_metadata", "missing_viewport_metadata"),
        ("no_ssl", "no_ssl"),
        ("no_booking", "no_booking"),
        ("no_chatbot", "no_chatbot"),
        ("outdated_design", "outdated_design"),
        ("no_social_media", "no_social_media"),
        ("no_contact_form", "no_contact_form"),
        ("missing_vertical_features", "missing_vertical_features"),
    ]

    for signal_key, breakdown_key in gap_signals:
        weight = SCORING_WEIGHTS.get(signal_key, 0)
        has_gap = analysis.get(signal_key, False)

        if has_gap:
            points_earned += weight

        breakdown[breakdown_key] = {
            "gap_found": has_gap,
            "points": weight if has_gap else 0,
            "max_points": weight,
        }

    # Calculate percentage score (0-100)
    # We need to account for "no_website" case where website-based checks are N/A
    no_website = analysis.get("no_website", False)

    if no_website:
        # If no website, we can't check website-specific things
        # But "no_website" itself is the biggest signal
        # Adjust: only score what's applicable
        applicable_max = SCORING_WEIGHTS["no_website"] + SCORING_WEIGHTS["missing_vertical_features"]
        applicable_earned = (
            (SCORING_WEIGHTS["no_website"] if breakdown["no_website"]["gap_found"] else 0)
            + (SCORING_WEIGHTS["missing_vertical_features"] if breakdown["missing_vertical_features"]["gap_found"] else 0)
        )
        if applicable_max > 0:
            score = min(100, round((applicable_earned / applicable_max) * 100))
        else:
            score = 50
    else:
        # Standard scoring
        score = min(100, round((points_earned / total_possible) * 100))

    # Determine urgency level
    if score >= 80:
        urgency = "hot"
    elif score >= 60:
        urgency = "warm"
    elif score >= 40:
        urgency = "lukewarm"
    else:
        urgency = "cold"

    # Build recommendation
    recommended = analysis.get("recommended_services", [])
    gaps_summary = analysis.get("key_gaps_summary", "N/A")

    if recommended:
        recommendation = f"Offer: {', '.join(recommended[:3])}. {gaps_summary}"
    else:
        recommendation = gaps_summary

    return {
        "score": score,
        "breakdown": breakdown,
        "max_score": total_possible,
        "recommendation": recommendation,
        "urgency": urgency,
        "has_contact_info": has_contact_info,
    }


def score_all_leads(results: list[dict], leads_df) -> list[dict]:
    """
    Score all analyzed leads and merge with original data.

    Args:
        results: List of analysis result dicts from website_analyzer
        leads_df: Original DataFrame with leads

    Returns:
        List of dicts with full lead info + score
    """
    scored_leads = []

    for i, result in enumerate(results):
        analysis = result.get("analysis")
        review_count = int(result.get("review_count", 0) or 0)
        has_contact = bool(result.get("phone") or result.get("email"))

        scoring = score_lead(analysis, has_contact)

        # Combine everything into one flat dict
        scored_lead = {
            "business_name": result.get("business_name", ""),
            "category": result.get("category", ""),
            "location": result.get("location", ""),
            "county": result.get("county", ""),
            "pipeline_status": result.get("pipeline_status", "New"),
            "phone": result.get("phone", ""),
            "email": result.get("email", ""),
            "website": result.get("website", ""),
            "source_name": result.get("source_name", ""),
            "source_id": result.get("source_id", ""),
            "source_url": result.get("source_url", ""),
            "retrieved_at": result.get("retrieved_at", ""),
            "discovery_status": result.get("discovery_status", "discovered"),
            "verification_status": result.get("verification_status", "unverified"),
            "website_verification_status": result.get(
                "website_verification_status",
                "unverified",
            ),
            "conflicting_fields": result.get("conflicting_fields", ""),
            "latitude": result.get("latitude", ""),
            "longitude": result.get("longitude", ""),
            "rating": result.get("rating", ""),
            "review_count": review_count,
            "score": scoring["score"],
            "urgency": scoring["urgency"],
            "scoring_breakdown": scoring["breakdown"],
            "key_gaps": scoring["recommendation"],
            "recommended_services": ", ".join(analysis.get("recommended_services", [])) if analysis else "N/A",
            "design_quality": analysis.get("design_quality_score", "N/A") if analysis else "N/A",
            "mobile_score": analysis.get("mobile_score", "N/A") if analysis else "N/A",
            "strengths": analysis.get("strengths", "") if analysis else "",
            "key_gaps_summary": analysis.get("key_gaps_summary", "") if analysis else "",
            "no_website": analysis.get("no_website", False) if analysis else False,
            "missing_viewport_metadata": (
                analysis.get("missing_viewport_metadata", False) if analysis else False
            ),
            "no_ssl": analysis.get("no_ssl", False) if analysis else False,
            "no_booking": analysis.get("no_booking", False) if analysis else False,
            "no_chatbot": analysis.get("no_chatbot", False) if analysis else False,
            "outdated_design": analysis.get("outdated_design", False) if analysis else False,
            "no_social_media": analysis.get("no_social_media", False) if analysis else False,
            "missing_vertical_features": analysis.get("missing_vertical_features", False) if analysis else False,
            "analysis_raw": analysis,  # Keep raw for outreach generation
        }

        scored_leads.append(scored_lead)

    return scored_leads
