"""
Lead Finder module — handles importing lead data from CSV/Excel
or generating sample data for testing.
"""

import pandas as pd
from pathlib import Path


REQUIRED_COLUMNS = ["business_name", "website", "category", "location"]

OPTIONAL_COLUMNS = [
    "phone",
    "email",
    "rating",
    "review_count",
    "address",
    "google_business_url",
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
]


def load_leads_from_file(file_path: str) -> pd.DataFrame:
    """
    Load leads from a CSV or Excel file.
    Returns a DataFrame with normalized column names.
    """
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext in (".csv", ".txt"):
        df = pd.read_csv(file_path, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(file_path)
    else:
        raise ValueError(f"Unsupported file format: {ext}. Use .csv or .xlsx")

    # Normalize column names to lowercase, replace spaces with underscores
    df.columns = [
        col.strip().lower().replace(" ", "_").replace("-", "_")
        for col in df.columns
    ]

    # Validate required columns
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}. Please add them to your file.")

    # Ensure optional columns exist (fill with empty string)
    for col in OPTIONAL_COLUMNS:
        if col not in df.columns:
            df[col] = ""

    # Clean up empty rows
    df = df.dropna(subset=["business_name"])
    df = df[df["business_name"].str.strip() != ""]

    return df.reset_index(drop=True)


def create_sample_leads() -> pd.DataFrame:
    """Generate sample leads for testing the system."""
    data = [
        {
            "business_name": "Greenfield Primary School",
            "website": "https://www.greenfieldprimary.ac.ke",
            "category": "school",
            "location": "Nairobi",
            "phone": "+254700123456",
            "email": "info@greenfieldprimary.ac.ke",
            "rating": 4.2,
            "review_count": 45,
            "address": "Langata Road, Nairobi",
            "google_business_url": "",
        },
        {
            "business_name": "Sunrise Medical Clinic",
            "website": "https://www.sunriseclinic.com",
            "category": "clinic",
            "location": "Nairobi",
            "phone": "+254712345678",
            "email": "contact@sunriseclinic.com",
            "rating": 4.5,
            "review_count": 78,
            "address": "Westlands, Nairobi",
            "google_business_url": "",
        },
        {
            "business_name": "Jua Kali Restaurant",
            "website": "https://www.juakalirestaurant.co.ke",
            "category": "restaurant",
            "location": "Mombasa",
            "phone": "+254722334455",
            "email": "bookings@juakalirestaurant.co.ke",
            "rating": 4.0,
            "review_count": 120,
            "address": "Nyali, Mombasa",
            "google_business_url": "",
        },
        {
            "business_name": "Hope Community Church",
            "website": "",
            "category": "church",
            "location": "Kisumu",
            "phone": "+254733445566",
            "email": "",
            "rating": 4.8,
            "review_count": 32,
            "address": "Milimani, Kisumu",
            "google_business_url": "",
        },
        {
            "business_name": "Savannah Hotel & Lodge",
            "website": "https://www.savannahhotel.com",
            "category": "hotel",
            "location": "Nairobi",
            "phone": "+254744556677",
            "email": "reservations@savannahhotel.com",
            "rating": 3.9,
            "review_count": 210,
            "address": "Karen, Nairobi",
            "google_business_url": "",
        },
        {
            "business_name": "Bright Future Academy",
            "website": "https://brightfutureacademy.ke",
            "category": "school",
            "location": "Eldoret",
            "phone": "+254755667788",
            "email": "admissions@brightfutureacademy.ke",
            "rating": 4.6,
            "review_count": 89,
            "address": "Oloo Street, Eldoret",
            "google_business_url": "",
        },
        {
            "business_name": "Fresh Bites Cafe",
            "website": "",
            "category": "restaurant",
            "location": "Nairobi",
            "phone": "+254766778899",
            "email": "",
            "rating": 4.3,
            "review_count": 56,
            "address": "CBD, Nairobi",
            "google_business_url": "",
        },
        {
            "business_name": "Unity SACCO Society",
            "website": "https://www.unitysacco.org",
            "category": "sacco",
            "location": "Nakuru",
            "phone": "+254777889900",
            "email": "info@unitysacco.org",
            "rating": 4.1,
            "review_count": 23,
            "address": "Kenyatta Avenue, Nakuru",
            "google_business_url": "",
        },
    ]

    df = pd.DataFrame(data)
    df["county"] = [
        "Nairobi", "Nairobi", "Mombasa", "Kisumu",
        "Nairobi", "Uasin Gishu", "Nairobi", "Nakuru",
    ]
    df["source_name"] = "Fictional sample data"
    df["discovery_status"] = "unverified"
    df["verification_status"] = "unverified"
    df["website_verification_status"] = "unverified"
    df["conflicting_fields"] = ""
    return df


def save_leads(df: pd.DataFrame, filepath: str = None) -> str:
    """Save leads DataFrame to Excel. Returns the filepath."""
    if filepath is None:
        filepath = str(Path("data/leads_export.xlsx"))

    df.to_excel(filepath, index=False, engine="openpyxl")
    return filepath
