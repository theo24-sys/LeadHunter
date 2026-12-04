"""
Outreach Generator module — creates personalized WhatsApp and Email
messages based on the lead analysis and detected gaps.
"""

from groq import Groq
import json

from .config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    YOUR_SERVICES,
    YOUR_NAME,
    YOUR_COMPANY,
    YOUR_PHONE,
    YOUR_EMAIL,
    VERTICAL,
    OUTREACH_TONE,
)

client = Groq(api_key=GROQ_API_KEY or "missing-groq-api-key")

# ── WhatsApp Message Prompt ──────────────────────────────────────────

WHATSAPP_PROMPT = """You are a sales outreach specialist. Write a short, personalized WhatsApp message to a local business owner.

ABOUT YOU (the sender):
- Name: {your_name}
- Company: {your_company}
- Phone: {your_phone}
- Email: {your_email}
- Services you offer: {your_services}

ABOUT THE PROSPECT:
- Business: {business_name}
- Category: {category}
- Location: {location}

WHAT YOU FOUND (from their digital presence):
{gap_details}

THEIR STRENGTHS:
{strengths}

RECOMMENDED SERVICES:
{recommended_services}

INSTRUCTIONS:
- Write a SHORT WhatsApp message (max 150 words)
- Be friendly and conversational, not salesy
- Reference SPECIFIC gaps you found (not generic complaints)
- Mention 1-2 services that would solve their biggest problem
- End with a clear, low-pressure call to action (e.g., "Can I show you a quick example?")
- Don't use emojis unless it feels natural
- Don't sound like a bot — sound like a real person who actually looked at their situation
- If they have no website at all, lead with that as the biggest opportunity
- Tone: {tone}

Return ONLY the message text. No labels, no markdown, no explanation.
"""


# ── Email Message Prompt ─────────────────────────────────────────────

EMAIL_PROMPT = """You are a sales outreach specialist. Write a professional but warm cold email to a local business owner.

ABOUT YOU (the sender):
- Name: {your_name}
- Company: {your_company}
- Phone: {your_phone}
- Email: {your_email}
- Services you offer: {your_services}

ABOUT THE PROSPECT:
- Business: {business_name}
- Category: {category}
- Location: {location}

WHAT YOU FOUND (from analyzing their digital presence):
{gap_details}

THEIR STRENGTHS:
{strengths}

RECOMMENDED SERVICES:
{recommended_services}

INSTRUCTIONS:
- Write a professional email (150-250 words)
- Subject line should be specific and curiosity-driven (not "Web Design Services")
- Lead with a specific observation about their digital presence
- Show you actually looked at their situation (reference 2-3 specific gaps)
- Position yourself as someone who helps {vertical}s specifically
- Mention relevant social proof (e.g., "I've helped similar {vertical}s in {location}")
- End with a clear, low-friction next step
- Tone: {tone}
- Include your contact info at the bottom

Return ONLY the email text (including subject line as the first line, prefixed with "Subject: "). No labels, no markdown outside the email content, no explanation.
"""


def generate_outreach_messages(
    business_name: str,
    category: str,
    location: str,
    analysis: dict,
    tone: str = None,
) -> dict:
    """
    Generate both WhatsApp and Email outreach messages for a lead.

    Returns:
        dict with "whatsapp_message", "email_message", and "subject_line"
    """
    if tone is None:
        tone = OUTREACH_TONE

    if not analysis:
        return {
            "whatsapp_message": "Unable to generate message — no analysis data available.",
            "email_message": "Unable to generate message — no analysis data available.",
            "subject_line": "N/A",
        }

    # Build gap details string
    gaps = []
    if analysis.get("no_website"):
        gaps.append("This business has NO website at all — they're completely invisible online.")
    if analysis.get("not_mobile_friendly"):
        gaps.append("Their website is NOT mobile-friendly — most visitors on phones will have a poor experience.")
    if analysis.get("no_ssl"):
        gaps.append("Their website doesn't use HTTPS/SSL — it shows as 'Not Secure' in browsers, hurting trust.")
    if analysis.get("no_booking"):
        gaps.append("No online booking or appointment system — customers can't book digitally.")
    if analysis.get("no_chatbot"):
        gaps.append("No live chat or chatbot — visitors can't get quick answers.")
    if analysis.get("outdated_design"):
        gaps.append("The website design looks outdated and doesn't reflect a professional image.")
    if analysis.get("no_social_media"):
        gaps.append("No social media links on the website — missing engagement opportunities.")
    if analysis.get("missing_vertical_features"):
        gaps.append(f"Missing key features that {VERTICAL}s in this market typically need.")

    gap_details = "\n".join(gaps) if gaps else "Limited data available on specific gaps."
    strengths = analysis.get("strengths", "Limited data available.")
    recommended = ", ".join(analysis.get("recommended_services", YOUR_SERVICES.split(",")))

    # Generate WhatsApp message
    try:
        whatsapp_response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": "You write short, natural WhatsApp messages. Return only the message text."},
                {"role": "user", "content": WHATSAPP_PROMPT.format(
                    your_name=YOUR_NAME,
                    your_company=YOUR_COMPANY,
                    your_phone=YOUR_PHONE,
                    your_email=YOUR_EMAIL,
                    your_services=YOUR_SERVICES,
                    business_name=business_name,
                    category=category,
                    location=location,
                    gap_details=gap_details,
                    strengths=strengths,
                    recommended_services=recommended,
                    tone=tone,
                    vertical=VERTICAL,
                )},
            ],
            temperature=0.7,
            max_tokens=400,
        )
        whatsapp_message = whatsapp_response.choices[0].message.content.strip()
    except Exception as e:
        whatsapp_message = f"[Error generating WhatsApp message: {str(e)[:100]}]"

    # Generate Email message
    try:
        email_response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": "You write professional cold emails. Return only the email content."},
                {"role": "user", "content": EMAIL_PROMPT.format(
                    your_name=YOUR_NAME,
                    your_company=YOUR_COMPANY,
                    your_phone=YOUR_PHONE,
                    your_email=YOUR_EMAIL,
                    your_services=YOUR_SERVICES,
                    business_name=business_name,
                    category=category,
                    location=location,
                    gap_details=gap_details,
                    strengths=strengths,
                    recommended_services=recommended,
                    tone=tone,
                    vertical=VERTICAL,
                )},
            ],
            temperature=0.7,
            max_tokens=600,
        )
        email_content = email_response.choices[0].message.content.strip()

        # Extract subject line if present
        subject_line = "Inquiry regarding your digital presence"
        email_body = email_content
        if email_content.lower().startswith("subject:"):
            parts = email_content.split("\n", 1)
            subject_line = parts[0].replace("Subject:", "").strip()
            email_body = parts[1].strip() if len(parts) > 1 else email_content
        elif email_content.lower().startswith("**subject:**"):
            parts = email_content.split("\n", 1)
            subject_line = parts[0].replace("**Subject:**", "").strip().strip("*")
            email_body = parts[1].strip() if len(parts) > 1 else email_content

    except Exception as e:
        email_body = f"[Error generating email message: {str(e)[:100]}]"
        subject_line = "Inquiry regarding your digital presence"

    return {
        "whatsapp_message": whatsapp_message,
        "email_message": email_body,
        "subject_line": subject_line,
    }


def generate_outreach_for_all(scored_leads: list[dict], progress_callback=None) -> list[dict]:
    """
    Generate outreach messages for all scored leads.

    Args:
        scored_leads: List of scored lead dicts (from scoring module)
        progress_callback: Optional callback for UI progress

    Returns:
        Updated list with outreach messages added
    """
    import time

    for i, lead in enumerate(scored_leads):
        if progress_callback:
            progress_callback(i + 1, len(scored_leads), lead.get("business_name", ""))

        analysis = lead.get("analysis_raw")

        outreach = generate_outreach_messages(
            business_name=lead.get("business_name", ""),
            category=lead.get("category", ""),
            location=lead.get("location", ""),
            analysis=analysis,
        )

        lead["whatsapp_message"] = outreach["whatsapp_message"]
        lead["email_message"] = outreach["email_message"]
        lead["email_subject"] = outreach["subject_line"]

        # Small delay between API calls
        if i < len(scored_leads) - 1:
            time.sleep(0.5)

    return scored_leads
