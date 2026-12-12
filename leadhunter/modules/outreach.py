"""
Outreach Generator module — creates personalized WhatsApp and Email
messages based on the lead analysis and detected gaps.
"""

from groq import Groq
import json
from urllib.parse import quote, urlencode

from .config import (
    GROQ_API_KEY,
    GROQ_MODEL,
    YOUR_SERVICES,
    YOUR_NAME,
    YOUR_COMPANY,
    YOUR_PHONE,
    YOUR_EMAIL,
    OUTREACH_TONE,
)

client = Groq(api_key=GROQ_API_KEY or "missing-groq-api-key")


def build_mailto_uri(recipient: str, subject: str, body: str) -> str:
    """Build a mailto link that opens an editable draft in the user's mail app."""
    address = quote((recipient or "").strip(), safe="@+")
    query = urlencode(
        {
            "subject": subject or "",
            "body": body or "",
        },
        quote_via=quote,
    )
    return f"mailto:{address}?{query}"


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
- Reference only observed website signals. Phrase missing signals as "not found on the page I checked"
- Recommend a service only when the observed evidence supports it
- If no website evidence is available, do not imply that you inspected a website or identified a specific problem
- A missing website URL does not prove that the business has no website
- Mention 1-2 services only when the evidence supports them
- If no specific evidence is available, use a neutral introduction and do not claim an observed detail
- End with a clear, low-pressure call to action (e.g., "Can I show you a quick example?")
- Don't use emojis unless it feels natural
- Sound natural; be specific only when the available evidence supports it
- Do not claim that the business has no website unless that fact is explicitly verified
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
- Lead with a specific, observed detail about their digital presence
- Phrase missing signals as "not found on the page I checked"; do not claim the business lacks a feature
- If no website evidence is available, do not imply that you inspected a website or identified a specific problem
- A missing website URL does not prove that the business has no website
- If no specific evidence is available, use a neutral introduction and do not claim an observed detail
- Do not invent customer results, social proof, or other business facts
- Tailor the offer to the prospect's provided category without claiming specialist experience or results
- Do not claim prior clients or results unless that evidence is explicitly provided
- Recommend a service only when the observed evidence supports it
- End with a clear, low-friction next step
- Do not write a sign-off or include sender contact details; the app appends the configured signature
- Tone: {tone}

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
        gaps.append("A website URL was not supplied by the source; website existence is unverified.")
    if analysis.get("missing_viewport_metadata"):
        gaps.append("No mobile viewport metadata was detected on the scanned page.")
    if analysis.get("no_ssl"):
        gaps.append("The scanned page was served over HTTP rather than HTTPS.")
    if analysis.get("no_booking"):
        gaps.append("No booking-related text was detected on the scanned page.")
    if analysis.get("no_chatbot"):
        gaps.append("No chat-related text was detected on the scanned page.")
    if analysis.get("no_contact_form"):
        gaps.append("No contact form was detected on the scanned page.")
    if analysis.get("outdated_design"):
        gaps.append("The scanned website design was assessed as outdated.")
    if analysis.get("no_social_media"):
        gaps.append("No social media links were detected on the scanned page.")
    if analysis.get("missing_vertical_features"):
        gaps.append("Configured vertical-specific signals were not detected on the scanned page.")

    gap_details = "\n".join(gaps) if gaps else "Limited data available on specific gaps."
    strengths = analysis.get("strengths", "Limited data available.")
    recommended_services = analysis.get("recommended_services", [])
    recommended = (
        ", ".join(recommended_services)
        if recommended_services
        else "None supported by the available evidence. Do not invent a gap or recommend a service."
    )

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
                )},
            ],
            temperature=0.7,
            max_completion_tokens=400,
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
                )},
            ],
            temperature=0.7,
            max_completion_tokens=600,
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

        signature_lines = [
            value.strip()
            for value, placeholder in (
                (YOUR_NAME, "Your Name"),
                (YOUR_COMPANY, "Your Company"),
            )
            if value.strip() and value.strip().casefold() != placeholder.casefold()
        ]
        if YOUR_PHONE.strip() and YOUR_PHONE.strip() != "+254XXXXXXXXX":
            signature_lines.append(f"Phone: {YOUR_PHONE.strip()}")
        if YOUR_EMAIL.strip() and YOUR_EMAIL.strip().casefold() != "you@email.com":
            signature_lines.append(f"Email: {YOUR_EMAIL.strip()}")
        if signature_lines:
            email_body = (
                f"{email_body.rstrip()}\n\nBest regards,\n"
                + "\n".join(signature_lines)
            )

    except Exception as e:
        email_body = f"[Error generating email message: {str(e)[:100]}]"
        subject_line = "Inquiry regarding your digital presence"

    return {
        "whatsapp_message": whatsapp_message,
        "email_message": email_body,
        "subject_line": subject_line,
    }


def generate_outreach_for_all(
    scored_leads: list[dict],
    progress_callback=None,
    tone: str = None,
) -> list[dict]:
    """
    Generate outreach messages for all scored leads.

    Args:
        scored_leads: List of scored lead dicts (from scoring module)
        progress_callback: Optional callback for UI progress
        tone: Optional message tone selected in the dashboard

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
            tone=tone,
        )

        lead["whatsapp_message"] = outreach["whatsapp_message"]
        lead["email_message"] = outreach["email_message"]
        lead["email_subject"] = outreach["subject_line"]

        # Small delay between API calls
        if i < len(scored_leads) - 1:
            time.sleep(0.5)

    return scored_leads
