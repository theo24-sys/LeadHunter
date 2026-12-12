"""
Small, local data-engineering layer for LeadHunter.

This module uses SQLite and standard-library tools to preserve raw imports,
validate and normalize lead rows, deduplicate businesses, and track pipeline runs.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pandas as pd


REQUIRED_COLUMNS = ("business_name", "website", "category", "location")
OPTIONAL_COLUMNS = (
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
)

PIPELINE_STATUSES = (
    "New",
    "Contacted",
    "Responded",
    "Accepted",
    "In progress",
    "Completed",
    "Rejected",
)


SCHEMA = """
CREATE TABLE IF NOT EXISTS import_runs (
    id TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    raw_path TEXT,
    status TEXT NOT NULL,
    rows_received INTEGER NOT NULL DEFAULT 0,
    rows_accepted INTEGER NOT NULL DEFAULT 0,
    rows_rejected INTEGER NOT NULL DEFAULT 0,
    rows_duplicate INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS businesses (
    id TEXT PRIMARY KEY,
    business_key TEXT NOT NULL UNIQUE,
    normalized_name TEXT NOT NULL,
    normalized_location TEXT NOT NULL,
    normalized_category TEXT,
    normalized_website TEXT,
    normalized_phone TEXT,
    normalized_email TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lead_records (
    id TEXT PRIMARY KEY,
    import_id TEXT NOT NULL,
    business_id TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    source_hash TEXT NOT NULL,
    record_hash TEXT NOT NULL,
    is_duplicate INTEGER NOT NULL DEFAULT 0,
    raw_json TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    website TEXT,
    rating REAL,
    review_count INTEGER,
    address TEXT,
    google_business_url TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (import_id) REFERENCES import_runs(id),
    FOREIGN KEY (business_id) REFERENCES businesses(id),
    UNIQUE (source_hash, record_hash)
);

CREATE TABLE IF NOT EXISTS rejections (
    id TEXT PRIMARY KEY,
    import_id TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    reason TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (import_id) REFERENCES import_runs(id)
);

CREATE TABLE IF NOT EXISTS lead_pipeline_status (
    lead_key TEXT PRIMARY KEY,
    business_name TEXT NOT NULL,
    category TEXT,
    county TEXT,
    status TEXT NOT NULL DEFAULT 'New',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (status IN ('New', 'Contacted', 'Responded', 'Accepted', 'In progress', 'Completed', 'Rejected'))
);

CREATE INDEX IF NOT EXISTS idx_lead_records_business ON lead_records(business_id);
CREATE INDEX IF NOT EXISTS idx_rejections_import ON rejections(import_id);
CREATE INDEX IF NOT EXISTS idx_pipeline_status_status ON lead_pipeline_status(status);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value: object) -> str:
    if value is None or pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def normalize_name(value: object) -> str:
    return normalize_text(value).casefold()


def normalize_category(value: object) -> str:
    return normalize_text(value).casefold()


def normalize_location(value: object) -> str:
    return normalize_text(value).casefold()


def normalize_url(value: object) -> str:
    url = normalize_text(value)
    if not url:
        return ""
    url = re.sub(r"^https?://", "", url, flags=re.I)
    url = url.rstrip("/")
    url = re.sub(r"^www\.", "", url, flags=re.I)
    return url.casefold()


def normalize_phone(value: object) -> str:
    phone = normalize_text(value)
    if not phone:
        return ""
    return re.sub(r"(?!^\+)\D", "", phone)


def normalize_email(value: object) -> str:
    return normalize_text(value).casefold()


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [
        str(col).strip().lower().replace(" ", "_").replace("-", "_")
        for col in df.columns
    ]

    if "business_name" not in df and "name" in df:
        df["business_name"] = df["name"]
    if "website" not in df:
        df["website"] = ""
    if "category" not in df:
        for candidate in ("fsq_category_labels", "fsq_category_ids", "basic_category"):
            if candidate in df:
                df["category"] = df[candidate].map(_join_values)
                break
    if "location" not in df:
        location_columns = [
            column
            for column in ("address", "locality", "region", "postcode", "country")
            if column in df
        ]
        if location_columns:
            df["location"] = df[location_columns].apply(
                lambda row: ", ".join(
                    dict.fromkeys(
                        value
                        for item in row
                        if (value := _join_values(item))
                    )
                ),
                axis=1,
            )
    if "phone" not in df and "tel" in df:
        df["phone"] = df["tel"]
    if "source_id" not in df and "fsq_place_id" in df:
        df["source_id"] = df["fsq_place_id"]
    if "fsq_place_id" in df and "source_name" not in df:
        df["source_name"] = "Foursquare OS Places"
    if "fsq_place_id" in df and "source_url" not in df:
        df["source_url"] = (
            "https://docs.foursquare.com/data-products/docs/access-fsq-os-places"
        )

    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}.")

    for column in OPTIONAL_COLUMNS:
        if column not in df.columns:
            df[column] = ""

    df["business_name"] = df["business_name"].map(normalize_text)
    df["category"] = df["category"].map(normalize_text)
    df["location"] = df["location"].map(normalize_text)
    df["website"] = df["website"].map(normalize_text)
    df["county"] = df["county"].map(normalize_text)
    df["source_name"] = df["source_name"].map(normalize_text)
    df["discovery_status"] = df["discovery_status"].map(normalize_text)
    df["verification_status"] = df["verification_status"].map(normalize_text)
    df["website_verification_status"] = df["website_verification_status"].map(normalize_text)
    df["phone"] = df["phone"].map(normalize_phone)
    df["email"] = df["email"].map(normalize_email)
    return df


def _join_values(value: object) -> str:
    if value is None:
        return ""
    if hasattr(value, "tolist") and not isinstance(value, (str, bytes)):
        value = value.tolist()
    if isinstance(value, (list, tuple, set)):
        return ", ".join(text for item in value if (text := normalize_text(item)))
    return normalize_text(value)


def validate_row(row: dict) -> list[str]:
    reasons = []
    if not normalize_name(row.get("business_name")):
        reasons.append("missing_business_name")
    if not normalize_location(row.get("location")):
        reasons.append("missing_location")
    if not normalize_category(row.get("category")):
        reasons.append("missing_category")

    website = normalize_text(row.get("website"))
    if website:
        lowered = website.casefold()
        if not re.match(r"^(https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?:[/?:#].*)?$", lowered):
            reasons.append("invalid_website")

    email = normalize_text(row.get("email"))
    if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        reasons.append("invalid_email")

    phone = normalize_text(row.get("phone"))
    if phone and len(re.sub(r"\D", "", phone)) < 7:
        reasons.append("invalid_phone")

    rating = normalize_text(row.get("rating"))
    if rating:
        try:
            if not math.isfinite(float(rating)):
                reasons.append("invalid_rating")
        except ValueError:
            reasons.append("invalid_rating")

    review_count = normalize_text(row.get("review_count"))
    if review_count:
        try:
            count = float(review_count)
            if not math.isfinite(count) or count < 0 or not count.is_integer():
                reasons.append("invalid_review_count")
        except ValueError:
            reasons.append("invalid_review_count")

    return reasons


def business_key(row: dict) -> str:
    name = normalize_name(row.get("business_name"))
    location = normalize_location(row.get("location"))
    website = normalize_url(row.get("website"))
    if website:
        identity = f"website|{website}"
    else:
        identity = f"name_location|{name}|{location}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def reconcile_source_records(df: pd.DataFrame) -> pd.DataFrame:
    """Deduplicate repeated source records and flag cross-source conflicts."""
    if df.empty:
        return df.copy()

    records = df.to_dict("records")
    seen_source_ids = set()
    seen_source_records = set()
    unique_records = []
    for row in records:
        source_id = normalize_text(row.get("source_id"))
        if source_id:
            if source_id in seen_source_ids:
                continue
            seen_source_ids.add(source_id)
        else:
            source_record = (
                normalize_text(row.get("source_name")) or "Unknown source",
                stable_record_hash(row),
            )
            if source_record in seen_source_records:
                continue
            seen_source_records.add(source_record)
        row["conflicting_fields"] = ""
        unique_records.append(row)

    groups = {}
    for row in unique_records:
        identity = (
            normalize_name(row.get("business_name")),
            normalize_location(row.get("location")),
        )
        if all(identity):
            groups.setdefault(identity, []).append(row)

    comparable_fields = {
        "business_name": normalize_name,
        "category": normalize_category,
        "location": normalize_location,
        "county": normalize_location,
        "website": normalize_url,
        "phone": normalize_phone,
        "email": normalize_email,
    }
    for group in groups.values():
        sources = {
            normalize_text(row.get("source_name")) or "Unknown source"
            for row in group
        }
        if len(sources) < 2:
            continue
        conflicts = set()
        for field, normalize in comparable_fields.items():
            values_by_source = {}
            for row in group:
                value = normalize(row.get(field))
                if value:
                    source = normalize_text(row.get("source_name")) or "Unknown source"
                    values_by_source.setdefault(source, set()).add(value)
            distinct_values = set().union(*values_by_source.values()) if values_by_source else set()
            if len(values_by_source) > 1 and len(distinct_values) > 1:
                conflicts.add(field)
        if conflicts:
            conflict_list = ", ".join(sorted(conflicts))
            for row in group:
                row["conflicting_fields"] = conflict_list
                row["verification_status"] = "conflicting"

    return pd.DataFrame(unique_records)


def stable_record_hash(row: dict) -> str:
    payload = {
        "business_name": normalize_name(row.get("business_name")),
        "category": normalize_category(row.get("category")),
        "location": normalize_location(row.get("location")),
        "website": normalize_url(row.get("website")),
        "phone": normalize_phone(row.get("phone")),
        "email": normalize_email(row.get("email")),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def row_json(row: dict) -> str:
    clean = {}
    for key, value in row.items():
        if value is None or (isinstance(value, float) and pd.isna(value)):
            clean[key] = None
        elif hasattr(value, "tolist") and not isinstance(value, (str, bytes)):
            clean[key] = value.tolist()
        elif hasattr(value, "item"):
            clean[key] = value.item()
        else:
            clean[key] = value
    return json.dumps(clean, ensure_ascii=False, sort_keys=True)


class _PostgresConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query: str, parameters: tuple = ()):
        return self.connection.execute(query.replace("?", "%s"), parameters)

    def executemany(self, query: str, parameters: list[tuple]) -> None:
        with self.connection.cursor() as cursor:
            cursor.executemany(query.replace("?", "%s"), parameters)

    def executescript(self, script: str) -> None:
        for statement in script.split(";"):
            if statement.strip():
                self.connection.execute(statement)


class DataPlatform:
    def __init__(self, project_dir: Path, database_url: str | None = None):
        self.project_dir = Path(project_dir)
        self.data_dir = self.project_dir / "data"
        self.raw_dir = self.data_dir / "raw"
        self.processed_dir = self.data_dir / "processed"
        self.exports_dir = self.data_dir / "exports"
        self.db_path = self.data_dir / "leadhunter.sqlite3"
        configured_url = database_url if database_url is not None else os.getenv("DATABASE_URL", "")
        self.database_url = self._normalize_database_url(configured_url)
        for directory in (self.data_dir, self.raw_dir, self.processed_dir, self.exports_dir):
            directory.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @staticmethod
    def _normalize_database_url(database_url: str) -> str:
        database_url = database_url.strip()
        if not database_url:
            return ""

        parsed = urlsplit(database_url)
        if parsed.scheme not in ("postgres", "postgresql"):
            raise ValueError("DATABASE_URL must use the postgres or postgresql scheme.")

        query = parse_qsl(parsed.query, keep_blank_values=True)
        if not any(key == "sslmode" for key, _ in query):
            query.append(("sslmode", "require"))
        scheme = "postgresql" if parsed.scheme == "postgres" else parsed.scheme
        return urlunsplit(parsed._replace(scheme=scheme, query=urlencode(query)))

    @contextmanager
    def connect(self) -> Iterator[object]:
        if self.database_url:
            import psycopg
            from psycopg.rows import dict_row

            connection = psycopg.connect(
                self.database_url,
                row_factory=dict_row,
                prepare_threshold=None,
            )
            try:
                with connection:
                    yield _PostgresConnection(connection)
            finally:
                connection.close()
            return

        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def init_db(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA)

    def import_file(self, file_path: str | Path) -> dict:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(path)
        if path.suffix.lower() not in (".csv", ".xlsx", ".xls", ".parquet"):
            raise ValueError("Unsupported file format. Use CSV, Excel, or Parquet.")

        raw_bytes = path.read_bytes()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        raw_path = self.raw_dir / f"{timestamp}_{uuid.uuid4().hex[:8]}_{path.name}"
        raw_path.write_bytes(raw_bytes)

        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path, encoding="utf-8-sig")
        elif path.suffix.lower() in (".xlsx", ".xls"):
            df = pd.read_excel(path)
        elif path.suffix.lower() == ".parquet":
            df = pd.read_parquet(path)

        source_hash = hashlib.sha256(raw_bytes).hexdigest()
        return self._import_dataframe(df, path.name, source_hash, raw_path)

    def import_dataframe(self, df: pd.DataFrame, source_name: str, raw_payload: str) -> dict:
        """Persist a provider response unchanged, then process its normalized rows."""
        raw_bytes = raw_payload.encode("utf-8")
        source_hash = hashlib.sha256(raw_bytes).hexdigest()
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        raw_path = self.raw_dir / f"{timestamp}_{uuid.uuid4().hex[:8]}_discovery.json"
        raw_path.write_bytes(raw_bytes)
        return self._import_dataframe(df, source_name, source_hash, raw_path)

    def _import_dataframe(
        self,
        df: pd.DataFrame,
        source_name: str,
        source_hash: str,
        raw_path: Path,
    ) -> dict:
        df = normalize_dataframe(df)
        run_id = str(uuid.uuid4())
        report = {
            "run_id": run_id,
            "source_name": source_name,
            "source_hash": source_hash,
            "raw_path": str(raw_path),
            "received": len(df),
            "accepted": 0,
            "rejected": 0,
            "duplicates": 0,
            "accepted_records": [],
            "valid_records": [],
        }
        seen_record_hashes = set()

        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO import_runs (
                    id, source_name, source_hash, raw_path, status, rows_received, started_at
                ) VALUES (?, ?, ?, ?, 'running', ?, ?)
                """,
                (run_id, source_name, source_hash, str(raw_path), len(df), utc_now()),
            )

            for row_number, (_, series) in enumerate(df.iterrows(), start=2):
                row = series.to_dict()
                row["source_name"] = normalize_text(row.get("source_name")) or source_name
                row["discovery_status"] = normalize_text(row.get("discovery_status")) or "discovered"
                row["verification_status"] = normalize_text(row.get("verification_status")) or "unverified"
                row["website_verification_status"] = (
                    normalize_text(row.get("website_verification_status")) or "unverified"
                )
                reasons = validate_row(row)
                if reasons:
                    report["rejected"] += 1
                    connection.execute(
                        """
                        INSERT INTO rejections (id, import_id, row_number, reason, raw_json, created_at)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            run_id,
                            row_number,
                            ";".join(reasons),
                            row_json(row),
                            utc_now(),
                        ),
                    )
                    continue

                key = business_key(row)
                record_hash = stable_record_hash(row)
                if record_hash not in seen_record_hashes:
                    report["valid_records"].append(row)
                    seen_record_hashes.add(record_hash)
                now = utc_now()
                rating = normalize_text(row["rating"])
                review_count = normalize_text(row["review_count"])
                existing = connection.execute(
                    "SELECT id FROM businesses WHERE business_key = ?", (key,)
                ).fetchone()

                if existing:
                    business_id = existing["id"]
                    connection.execute(
                        """
                        UPDATE businesses SET
                            normalized_name = ?, normalized_location = ?, normalized_category = ?,
                            normalized_website = ?, normalized_phone = ?, normalized_email = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            normalize_name(row["business_name"]),
                            normalize_location(row["location"]),
                            normalize_category(row["category"]),
                            normalize_url(row["website"]),
                            normalize_phone(row["phone"]),
                            normalize_email(row["email"]),
                            now,
                            business_id,
                        ),
                    )
                else:
                    business_id = str(uuid.uuid4())
                    connection.execute(
                        """
                        INSERT INTO businesses (
                            id, business_key, normalized_name, normalized_location, normalized_category,
                            normalized_website, normalized_phone, normalized_email, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            business_id,
                            key,
                            normalize_name(row["business_name"]),
                            normalize_location(row["location"]),
                            normalize_category(row["category"]),
                            normalize_url(row["website"]),
                            normalize_phone(row["phone"]),
                            normalize_email(row["email"]),
                            now,
                            now,
                        ),
                    )

                duplicate = connection.execute(
                    "SELECT 1 FROM lead_records WHERE source_hash = ? AND record_hash = ?",
                    (source_hash, record_hash),
                ).fetchone()

                if duplicate:
                    report["duplicates"] += 1
                    continue

                report["accepted"] += 1
                inserted = connection.execute(
                    """
                    INSERT INTO lead_records (
                        id, import_id, business_id, row_number, source_hash, record_hash,
                        is_duplicate, raw_json, phone, email, website, rating, review_count,
                        address, google_business_url, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (source_hash, record_hash) DO NOTHING
                    """,
                    (
                        str(uuid.uuid4()),
                        run_id,
                        business_id,
                        row_number,
                        source_hash,
                        record_hash,
                        row_json(row),
                        normalize_phone(row["phone"]),
                        normalize_email(row["email"]),
                        normalize_url(row["website"]),
                        float(rating) if rating else None,
                        int(float(review_count)) if review_count else None,
                        normalize_text(row["address"]),
                        normalize_text(row["google_business_url"]),
                        now,
                    ),
                )
                if inserted.rowcount == 0:
                    report["accepted"] -= 1
                    report["duplicates"] += 1
                else:
                    report["accepted_records"].append(row)

            connection.execute(
                """
                UPDATE import_runs SET
                    status = 'completed',
                    rows_accepted = ?,
                    rows_rejected = ?,
                    rows_duplicate = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (
                    report["accepted"],
                    report["rejected"],
                    report["duplicates"],
                    utc_now(),
                    run_id,
                ),
            )

        return report

    def get_import_report(self, run_id: str) -> dict:
        with self.connect() as connection:
            run = connection.execute(
                "SELECT * FROM import_runs WHERE id = ?", (run_id,)
            ).fetchone()
            if not run:
                raise KeyError(run_id)
            rejections = connection.execute(
                "SELECT row_number, reason, raw_json FROM rejections WHERE import_id = ? ORDER BY row_number",
                (run_id,),
            ).fetchall()

        return {
            "run": dict(run),
            "rejections": [dict(rejection) for rejection in rejections],
        }

    def list_import_runs(self, limit: int = 20) -> list[dict]:
        if not 1 <= limit <= 100:
            raise ValueError("Import history limit must be between 1 and 100.")
        with self.connect() as connection:
            runs = connection.execute(
                "SELECT id, source_name, status, rows_received, rows_accepted, "
                "rows_rejected, rows_duplicate, started_at, completed_at "
                "FROM import_runs ORDER BY started_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(run) for run in runs]

    def ensure_pipeline_leads(self, leads: list[dict]) -> dict[str, str]:
        """Create default New statuses for leads not tracked yet and return their statuses."""
        now = utc_now()
        rows = []
        for lead in leads:
            lead_key = normalize_text(lead.get("lead_key"))
            if not lead_key:
                raise ValueError("Each pipeline lead must have a stable lead_key.")
            rows.append((
                lead_key,
                normalize_text(lead.get("business_name")) or "Unnamed business",
                normalize_text(lead.get("category")),
                normalize_text(lead.get("county")),
                now,
                now,
            ))

        with self.connect() as connection:
            if rows:
                connection.executemany(
                    """
                    INSERT INTO lead_pipeline_status (
                        lead_key, business_name, category, county, status, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 'New', ?, ?)
                    ON CONFLICT (lead_key) DO NOTHING
                    """,
                    rows,
                )
            statuses = connection.execute(
                "SELECT lead_key, status FROM lead_pipeline_status"
            ).fetchall()
        return {
            row["lead_key"]: row["status"]
            for row in statuses
        }

    def update_pipeline_status(self, lead: dict, status: str) -> None:
        """Create or update one lead's persistent pipeline status."""
        if status not in PIPELINE_STATUSES:
            raise ValueError(f"Unsupported pipeline status: {status}.")
        lead_key = normalize_text(lead.get("lead_key"))
        if not lead_key:
            raise ValueError("A stable lead_key is required to save pipeline status.")

        now = utc_now()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO lead_pipeline_status (
                    lead_key, business_name, category, county, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (lead_key) DO UPDATE SET
                    business_name = excluded.business_name,
                    category = excluded.category,
                    county = excluded.county,
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (
                    lead_key,
                    normalize_text(lead.get("business_name")) or "Unnamed business",
                    normalize_text(lead.get("category")),
                    normalize_text(lead.get("county")),
                    status,
                    now,
                    now,
                ),
            )

    def pipeline_status_counts(self) -> dict[str, int]:
        """Return persisted lead counts for each pipeline stage."""
        counts = {status: 0 for status in PIPELINE_STATUSES}
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT status, COUNT(*) AS count FROM lead_pipeline_status GROUP BY status"
            ).fetchall()
        for row in rows:
            if row["status"] in counts:
                counts[row["status"]] = row["count"]
        return counts

    def list_pipeline_leads(self, limit: int = 200) -> list[dict]:
        """Return recently updated tracked leads with source business details."""
        if not 1 <= limit <= 500:
            raise ValueError("Pipeline lead limit must be between 1 and 500.")
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT pipeline.lead_key, pipeline.business_name, pipeline.category,
                    pipeline.county, pipeline.status, pipeline.updated_at,
                    businesses.normalized_location AS location,
                    businesses.normalized_phone AS phone,
                    businesses.normalized_email AS email,
                    businesses.normalized_website AS website
                FROM lead_pipeline_status AS pipeline
                LEFT JOIN businesses ON businesses.business_key = pipeline.lead_key
                ORDER BY pipeline.updated_at DESC, pipeline.business_name
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
