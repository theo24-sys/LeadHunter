"""
Scoring module — calculates opportunity score for each lead
based on detected gaps and weighted criteria.
"""

from .config import SCORING_WEIGHTS


def score_lead(analysis: dict, review_count: int = 0, has_contact_info: bool = False) -> dict:
    """
    Calculate a 0–100 score for a lead based on detected gaps.

    Args:
        analysis: The AI analysis dict from website_analyzer
        review_count: Number of Google reviews (proxy for budget/activity)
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
        ("not_mobile_friendly", "not_mobile_friendly"),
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

    # Bonus: high review count (means active business with budget)
    if review_count > 50:
        bonus = SCORING_WEIGHTS.get("high_review_count", 5)
        points_earned += bonus
        breakdown["high_review_count"] = {
            "gap_found": True,  # This is a bonus, not a gap
            "points": bonus,
            "max_points": bonus,
            "note": f"High review count ({review_count}) indicates active business",
        }
    else:
        breakdown["high_review_count"] = {
            "gap_found": False,
            "points": 0,
            "max_points": SCORING_WEIGHTS.get("high_review_count", 5),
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

        scoring = score_lead(analysis, review_count, has_contact)

        # Combine everything into one flat dict
        scored_lead = {
            "business_name": result.get("business_name", ""),
            "category": result.get("category", ""),
            "location": result.get("location", ""),
            "phone": result.get("phone", ""),
            "email": result.get("email", ""),
            "website": result.get("website", ""),
            "rating": result.get("rating", ""),
            "review_count": review_count,
            "score": scoring["score"],
            "urgency": scoring["urgency"],
            "key_gaps": scoring["recommendation"],
            "recommended_services": ", ".join(analysis.get("recommended_services", [])) if analysis else "N/A",
            "design_quality": analysis.get("design_quality_score", "N/A") if analysis else "N/A",
            "mobile_score": analysis.get("mobile_score", "N/A") if analysis else "N/A",
            "strengths": analysis.get("strengths", "") if analysis else "",
            "key_gaps_summary": analysis.get("key_gaps_summary", "") if analysis else "",
            "no_website": analysis.get("no_website", False) if analysis else False,
            "not_mobile_friendly": analysis.get("not_mobile_friendly", False) if analysis else False,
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
