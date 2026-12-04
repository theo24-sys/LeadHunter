# Import Pipeline Design

## Flow

1. Collect input from a user-submitted CSV/Excel file or a bounded OpenStreetMap/Overpass search.
2. Save an unchanged copy of the input file or raw Overpass response under `data/raw/`.
3. Normalize field names and supported values, retaining OSM object ID, source URL, and retrieval time in each record's raw JSON.
4. Validate required fields and basic URL, phone, and email formats.
5. Write rejected rows to `rejections`.
6. Match or create a stable business.
7. Insert source records transactionally.
8. Complete the `import_runs` record with source and quality counts.

Set `DATABASE_URL` to a PostgreSQL URI to store pipeline tables in Supabase; the app uses SQLite when it is unset. PostgreSQL connections require SSL. Raw snapshots are still written to the local `data/raw/` directory, so hosted deployments need a durable object-storage target before relying on raw files for long-term lineage.

OSM discovery geocodes one user-entered place with Nominatim and runs one local-radius category query with Overpass. The app caches identical searches for 24 hours and caches place geocoding during the app process. Keep requests user-triggered and modest; public services are shared infrastructure.

## Idempotency

The source payload hash and a normalized record hash prevent identical inputs from inserting the same source records twice. Rejected and duplicate rows are reported rather than silently discarded.

## OpenStreetMap attribution

Display attribution to OpenStreetMap contributors and observe the ODbL when storing or redistributing OSM data. Review current [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/) and [Overpass usage guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html).

## Retention

The `data/` directory is gitignored. Raw files and SQLite data are local inputs and should be considered sensitive. Add explicit retention and deletion procedures before using real customer or prospect contact data.
