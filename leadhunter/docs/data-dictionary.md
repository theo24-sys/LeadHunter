# LeadHunter Data Dictionary

## Import and lineage

| Table | Purpose |
|---|---|
| `import_runs` | One row per ingestion run (file or online search), including source hash and received/accepted/rejected/duplicate counts |
| `rejections` | Rejected row number, reason, and raw JSON |
| `lead_records` | Source-specific contact and lead values linked to a business and import; the raw JSON retains provider-specific provenance such as OSM object ID, source URL, and retrieval time |
| `businesses` | Stable, normalized business identity |

## Business keys

The `business_key` is the deduplication identity:

- If a normalized website exists, the key is `website|<normalized-domain/path>`.
- Otherwise, the key is `name_location|<normalized-name>|<normalized-location>`.

The same file is idempotent because `lead_records` has a unique identity combining `source_hash` and a stable record hash. The design is conservative: uncertain matches are not automatically merged.
