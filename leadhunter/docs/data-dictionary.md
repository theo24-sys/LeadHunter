# LeadHunter Data Dictionary

## Import and lineage

| Table | Purpose |
|---|---|
| `import_runs` | One row per ingestion run (file or online search), including source hash and received/accepted/rejected/duplicate counts |
| `rejections` | Rejected row number, reason, and raw JSON |
| `lead_records` | Source-specific contact and lead values linked to a business and import; the raw JSON retains provider-specific provenance such as OSM object ID, source URL, and retrieval time |
| `businesses` | Stable, normalized business identity |
| `lead_pipeline_status` | Persistent outreach/project stage for each lead key, including business metadata and created/updated timestamps |

## Business keys

The `business_key` is the deduplication identity:

- If a normalized website exists, the key is `website|<normalized-domain/path>`.
- Otherwise, the key is `name_location|<normalized-name>|<normalized-location>`.

The same file is idempotent because `lead_records` has a unique identity combining `source_hash` and a stable record hash. The design is conservative: uncertain matches are not automatically merged.

## Record provenance and verification

| Field | Meaning |
|---|---|
| `source_name` | Source that supplied this record (for example, OpenStreetMap or an uploaded file) |
| `source_id` / `source_url` | Provider-specific record identifier and source link when available |
| `retrieved_at` | Time the source result was retrieved |
| `discovery_status` | Whether a source returned the listing; this is not identity verification |
| `verification_status` | Business-level status, normally `unverified`; can be `conflicting` when matching records from distinct sources disagree on comparable fields |
| `website_verification_status` | `verified` means a public HTML page responded, `unavailable` means a supplied URL could not be fetched, and `unverified` means no successful check established a response |
| `conflicting_fields` | Names of comparable fields that disagree across matching source records |

These statuses are independent: a responding website does not verify business ownership or identity. Website feature checks are observations from the scanned page, not proof that a feature is absent from the business.

## Outreach and project pipeline

`lead_pipeline_status.status` is one of `New`, `Contacted`, `Responded`, `Accepted`, `In progress`, `Completed`, or `Rejected`. New leads are registered when they first reach lead triage; users can update the stage from the lead inspector. The History & Exports screen counts persisted leads by stage. Statuses are stored in the same SQLite or PostgreSQL database as the import pipeline.
