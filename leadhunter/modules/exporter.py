"""
Exporter module — exports scored leads to Excel/CSV with formatting.
"""

import pandas as pd
from pathlib import Path
from datetime import datetime

from .config import DATA_DIR


EXPORT_COLUMNS = [
    "business_name",
    "category",
    "location",
    "county",
    "pipeline_status",
    "source_name",
    "source_id",
    "source_url",
    "retrieved_at",
    "discovery_status",
    "verification_status",
    "website_verification_status",
    "conflicting_fields",
    "phone",
    "email",
    "website",
    "rating",
    "review_count",
    "score",
    "urgency",
    "key_gaps",
    "recommended_services",
    "design_quality",
    "mobile_score",
    "strengths",
    "no_website",
    "missing_viewport_metadata",
    "no_ssl",
    "no_booking",
    "no_chatbot",
    "outdated_design",
    "no_social_media",
    "no_contact_form",
    "missing_vertical_features",
    "whatsapp_message",
    "email_subject",
    "email_message",
]


def export_to_excel(scored_leads: list[dict], filename: str = None) -> str:
    """
    Export scored leads to a formatted Excel file.
    Returns the filepath.
    """
    if not scored_leads:
        return ""

    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"leads_export_{timestamp}.xlsx"

    filepath = Path(DATA_DIR) / filename

    # Remove raw analysis dict before export (not needed in Excel)
    clean_leads = []
    for lead in scored_leads:
        lead_copy = {k: v for k, v in lead.items() if k != "analysis_raw"}
        clean_leads.append(lead_copy)

    df = pd.DataFrame(clean_leads)

    # Reorder columns to match export order
    existing_cols = [col for col in EXPORT_COLUMNS if col in df.columns]
    extra_cols = [col for col in df.columns if col not in EXPORT_COLUMNS]
    df = df[existing_cols + extra_cols]

    # Write to Excel
    df.to_excel(filepath, index=False, engine="openpyxl")

    # Add some formatting
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

    wb = load_workbook(filepath)
    ws = wb.active

    # Header styling
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        cell.border = thin_border

    # Auto-width columns (approximate)
    for col in ws.columns:
        max_length = 0
        col_letter = col[0].column_letter
        for cell in col:
            try:
                if cell.value:
                    max_length = max(max_length, len(str(cell.value)))
            except:
                pass
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[col_letter].width = adjusted_width

    # Color-code urgency column
    urgency_col = None
    for i, cell in enumerate(ws[1], 1):
        if cell.value == "urgency":
            urgency_col = i
            break

    if urgency_col:
        color_map = {
            "hot": PatternFill(start_color="FF6B6B", end_color="FF6B6B", fill_type="solid"),
            "warm": PatternFill(start_color="FFD93D", end_color="FFD93D", fill_type="solid"),
            "lukewarm": PatternFill(start_color="6BCB77", end_color="6BCB77", fill_type="solid"),
            "cold": PatternFill(start_color="4D96FF", end_color="4D96FF", fill_type="solid"),
        }
        for row in range(2, len(clean_leads) + 2):
            cell = ws.cell(row=row, column=urgency_col)
            value = str(cell.value).lower()
            if value in color_map:
                cell.fill = color_map[value]
                cell.font = Font(bold=True)

    # Color-code score column
    score_col = None
    for i, cell in enumerate(ws[1], 1):
        if cell.value == "score":
            score_col = i
            break

    if score_col:
        for row in range(2, len(clean_leads) + 2):
            cell = ws.cell(row=row, column=score_col)
            try:
                score = int(cell.value)
                if score >= 80:
                    cell.fill = PatternFill(start_color="90EE90", end_color="90EE90", fill_type="solid")
                    cell.font = Font(bold=True, color="006400")
                elif score >= 60:
                    cell.fill = PatternFill(start_color="FFFF99", end_color="FFFF99", fill_type="solid")
                elif score >= 40:
                    cell.fill = PatternFill(start_color="FFD700", end_color="FFD700", fill_type="solid")
                else:
                    cell.fill = PatternFill(start_color="FFCCCB", end_color="FFCCCB", fill_type="solid")
            except (ValueError, TypeError):
                pass

    wb.save(filepath)
    return str(filepath)


def export_to_csv(scored_leads: list[dict], filename: str = None) -> str:
    """Export scored leads to CSV (simpler format)."""
    if not scored_leads:
        return ""

    if filename is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"leads_export_{timestamp}.csv"

    filepath = Path(DATA_DIR) / filename

    clean_leads = []
    for lead in scored_leads:
        lead_copy = {k: v for k, v in lead.items() if k != "analysis_raw"}
        clean_leads.append(lead_copy)

    df = pd.DataFrame(clean_leads)
    existing_cols = [col for col in EXPORT_COLUMNS if col in df.columns]
    extra_cols = [col for col in df.columns if col not in EXPORT_COLUMNS]
    df = df[existing_cols + extra_cols]

    df.to_csv(filepath, index=False, encoding="utf-8-sig")
    return str(filepath)
