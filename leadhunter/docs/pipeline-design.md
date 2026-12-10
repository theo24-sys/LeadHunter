# Import Pipeline Design

## Flow

1. Collect input from a user-submitted CSV/Excel file, a manual entry, or a bounded OpenStreetMap/Overpass search.
2. Save an unchanged copy of the input file or raw Overpass response under `data/raw/`.
3. Normalize field names and supported values, retaining OSM object ID, source URL, and retrieval time in each record's raw JSON.
4. Validate required fields and basic URL, phone, and email formats.
5. Write rejected rows to `rejections`.
6. Match or create a stable business.
7. Insert source records transactionally.
8. Complete the `import_runs` record with source and quality counts.
9. Initialize and update persistent outreach/project stages as leads are reviewed.

Set `DATABASE_URL` to a PostgreSQL URI to store pipeline tables in Supabase; the app uses SQLite when it is unset. PostgreSQL connections require SSL. Raw snapshots are still written to the local `data/raw/` directory, so hosted deployments need a durable object-storage target before relying on raw files for long-term lineage.

OSM discovery supports a county-wide search for any of Kenya's 47 counties or a 1–10 km radius search around a geocoded place. The county search resolves an administrative boundary through Nominatim and queries mapped objects in that area; the radius search resolves a place and searches around its coordinates. Both modes support mapped categories and an "all businesses" option built from supported OSM tags. The configurable result limit is at most 250 per search, not a coverage guarantee. Identical searches are cached for 24 hours in the running app, while geocoding results are cached during the app process. County-wide queries may time out on shared public Overpass infrastructure. Keep requests user-triggered and modest.

Every online record includes its source, source ID/URL, retrieval time, and discovery status. Business verification defaults to `unverified`; a successful website fetch sets only website status to `verified`, meaning a public HTML page responded, not that the business owns or operates that site. Failed website checks are `unavailable`, while omitted URLs remain unverified. Cross-source comparisons can mark matching records `conflicting` when comparable fields disagree; duplicate/conflict reconciliation is conservative and does not establish a definitive real-world identity. Missing page signals are observations, not proof the business lacks a feature.

The `lead_pipeline_status` table tracks `New`, `Contacted`, `Responded`, `Accepted`, `In progress`, `Completed`, and `Rejected` stages. A lead's stage is keyed by the same normalized business key used for deduplication, initialized to `New` when first reviewed in triage, and persisted in SQLite or Supabase. History & Exports reports counts across all saved pipeline records.

## Idempotency

The source payload hash and a normalized record hash prevent identical inputs from inserting the same source records twice. Rejected and duplicate rows are reported rather than silently discarded.

## OpenStreetMap attribution

Display attribution to OpenStreetMap contributors and observe the ODbL when storing or redistributing OSM data. Review current [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass usage guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html).

## Retention

The `data/` directory is gitignored. Raw files and SQLite data are local inputs and should be considered sensitive. Add explicit retention and deletion procedures before using real customer or prospect contact data.
