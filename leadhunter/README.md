# LeadHunter — Business Discovery & Lead Analysis

LeadHunter is a Streamlit app for discovering businesses across Kenya, reviewing source and verification status, analyzing public websites, scoring evidence-backed opportunities, and drafting outreach. Its modern Streamlit dashboard follows a five-step workflow from discovery through export, with a master-detail lead review. It includes local pipeline storage and supports Supabase PostgreSQL.

---

## What It Does

1. **Discovers businesses** with user-triggered OpenStreetMap/Overpass or Overture Maps searches, offers an optional temporary Google Places preview, and accepts CSV/Excel/Parquet and manual entries.
2. **Validates and normalizes imports**, tracks accepted/rejected/duplicate rows, and stores raw inputs locally.
3. **Checks public websites** using bounded HTTP requests and extracts factual signals.
4. **Uses Groq AI** only to explain observed website evidence and suggest configured services; deterministic page signals drive the explainable score.
5. **Drafts WhatsApp and email outreach** for user review; it does not send messages.
6. **Exports results** to Excel or CSV.
7. **Tracks pipeline provenance** in SQLite locally, or Supabase PostgreSQL when configured.

---

## Tech Stack

| Component | Tool | Why |
|-----------|------|-----|
| Lead Discovery | OpenStreetMap / Overpass API; Overture Maps | User-triggered searches with selectable data providers |
| Place Search | Nominatim | Resolves locations and county boundaries for OSM/Overture searches |
| Website Analysis | Requests + BeautifulSoup | Bounded HTTP fetches and lightweight HTML signals |
| AI Engine | Groq API | Configurable model |
| Scoring | Custom weighted algorithm | Transparent, tweakable |
| Dashboard | Streamlit + streamlit-shadcn-ui | Workflow navigation, lead triage, and compact metric/status components |
| Data Export | Pandas + openpyxl | Clean Excel output |
| Pipeline storage | SQLite locally; Supabase PostgreSQL when `DATABASE_URL` is set | Import history and normalized business records |

---

## Install on Windows 10/11

Open PowerShell and change to the project folder (the folder containing `app.py`):

```powershell
cd "C:\path\to\LeadHunter\leadhunter"
py --version
```

Use Python 3.10 or later. Overture Maps search requires Python 3.11 or later; OpenStreetMap and file uploads are available on Python 3.10. Create and activate a virtual environment, then install the packages:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, use the current terminal session only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Create your local settings file from the template:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `GROQ_API_KEY` to a new key from the [Groq Console](https://console.groq.com/keys), and configure `YOUR_NAME`, `YOUR_COMPANY`, `YOUR_PHONE`, `YOUR_EMAIL`, and `YOUR_SERVICES` for your sender identity and services. These details are appended to generated email signatures. Keep `.env` private and never commit it. If a key has been shared or exposed, revoke it and create a replacement.

Leave `DATABASE_URL` blank for local SQLite. Optional Supabase setup is described below. `OSM_CONTACT_EMAIL` is recommended for identifying Nominatim requests; online OSM discovery itself does not require an API key.

For a temporary Google Places search preview, enable Places API (New) and set `GOOGLE_MAPS_API_KEY` in `.env` using a key from [Google Maps Platform Credentials](https://console.cloud.google.com/google/maps-apis/credentials). Restrict the key to Places API (New). Usage-based charges may apply after any applicable free allowance; check your project's quotas and current [pricing](https://developers.google.com/maps/billing-and-pricing/pricing). The preview is capped at 20 results and is not saved, scored, imported, or exported. Follow [Google Places policies](https://developers.google.com/maps/documentation/places/web-service/policies); use OpenStreetMap for saved LeadHunter records. Existing `.env` files using `GOOGLE_MAPS_DEMO_API_KEY` remain supported as a fallback.

Run the app from the project folder:

```powershell
streamlit run app.py
```

Open `http://localhost:8501` in your browser. The app uses a muted grey/aqua dashboard theme.

Online discovery lets you select one provider per search: OpenStreetMap/Overpass or Overture Maps. Searches support county-wide areas in any of Kenya's 47 counties, or a 1–10 km radius around a town or other geocoded place. Results are capped at 250 per search and cached in the running app for 24 hours; caps do not guarantee completeness. Coverage varies, and shared services can time out or return partial results. Use modest, user-triggered searches. OpenStreetMap data requires attribution and is available under the ODbL; review the [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/), [Overpass usage guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html), and [OSM copyright and license terms](https://www.openstreetmap.org/copyright). Overture includes multiple upstream sources with potentially different attribution and license conditions; review its [attribution guidance](https://docs.overturemaps.org/attribution/) before retaining, exporting, or redistributing results.

---

## How It Works (Flow)

### 1. Find or Load Businesses

The first dashboard step provides these input options:

- **Search online** by category and county or around a town, selecting either OpenStreetMap/Overpass or Overture Maps for each search
- **Preview Google Places** results temporarily with a Google Maps Platform API key; these are not added to saved leads
- **Upload CSV, Excel, or Parquet** with business names, websites, phone numbers, emails, categories, and locations; Foursquare OS Places exports are mapped from common field names
- **Use the built-in sample data** to test the system first
- **Add a business manually** in the dashboard

County-wide and town searches use Nominatim to resolve a boundary or center. OpenStreetMap queries Overpass; Overture searches the Places theme within the bounding box and applies the selected category and radius filters. Results are capped at 250. Coverage and category taxonomies differ by provider, so some searches may return no results even when businesses exist. Overture results retain source metadata in the raw discovery snapshot; upstream attribution and license requirements can vary. Identical online searches are cached for 24 hours in the running app. Raw provider responses and uploaded files are saved under `data/raw/`.

Foursquare OS Places is currently supplied through its Places Portal/catalog workflow rather than a live text-search API. Export a filtered result set from your Foursquare portal query as CSV or Parquet, then upload it; LeadHunter maps common fields such as `fsq_place_id`, `name`, `fsq_category_labels`, `locality`, `tel`, and `website`. Foursquare OS Places is licensed under Apache 2.0; check the current portal terms and include the required license notice when redistributing data.

Records distinguish **discovered** (returned by a source), **unverified** (business details have not been independently confirmed), **conflicting** (comparable fields disagree across matching records from different sources), and **unavailable** (a supplied website could not be reached). A successful website fetch verifies only that a public HTML page responded; it does not verify the business identity or its ownership of that site. Online search results come from the selected provider; file uploads and manual entry are additional input methods, not independently verified providers.

Generic CSV/Excel/Parquet files should have these columns:
- `business_name`
- `category` (e.g., school, clinic, restaurant)
- `location` (city/area)
- `website` (optional URL; leave blank if unknown)
- `phone` (optional)
- `email` (optional)

Imports are normalized and checked for missing names, locations/categories, invalid websites, phone numbers, and email addresses. The dashboard reports rows received, accepted, rejected, and duplicates; rejected-row details are available for file uploads.

### 2. Analyze Websites

Go to **Analyze** and start analysis. The system will:

1. Make bounded HTTP(S) requests only to hosts resolving to public IP addresses
2. Validate redirects, use request timeouts, and read at most 1 MB of HTML per page
3. Extract factual page signals with BeautifulSoup
4. Send the extracted content to Groq using the configured model
5. Identify gaps such as mobile-friendliness, SSL, booking, chat, and contact forms; return an AI analysis for scoring

### 3. Review, Score, and Filter

The triage workspace shows aggregate metrics, a filterable lead list, and a detail inspector with source, verification, observed evidence, score breakdown, and a persistent pipeline status. Track each lead as **New**, **Contacted**, **Responded**, **Accepted**, **In progress**, **Completed**, or **Rejected**; filter by stage, update stages in triage or **History & Exports**, and review saved status counts. Statuses are stored in SQLite locally or Supabase when configured. Filter leads by score, urgency, industry/category, county, and pipeline stage. The 0–100 score is based on configured scan signals, not AI conclusions. A missing URL or unreachable page is not treated as proof that a business has no website, and features not detected on the scanned page are not proof that the business lacks them. Website checks are lightweight heuristics and should be reviewed before outreach.

### 4. Draft Outreach Messages

Select leads and generate:

- A **WhatsApp message** (short, conversational)
- An **Email message** (professional, detailed)

Drafts use the business details and analysis. Use **Open in mail app** to create an editable draft in your computer's default mail handler, then review and send it yourself. LeadHunter does not send messages. The recipient, subject, and current message edits are included in the `mailto:` link.

### 5. Export Results

Download the current results as Excel or CSV.

### Pipeline Storage

The data platform records import runs, normalized businesses, source-specific lead records, rejected rows, and lead pipeline statuses. SQLite is used by default. When `DATABASE_URL` points to PostgreSQL, those tables are stored in Supabase instead. Raw source files and exports remain in the local `data/` directory, and the active lead/analysis workflow remains in Streamlit session state.

---

## Project Structure

```
leadhunter/
├── .streamlit/config.toml  # Streamlit theme and local-server settings
├── app.py                  # Streamlit dashboard and workflow
├── modules/
│   ├── config.py           # Environment-based configuration
│   ├── data_platform.py    # SQLite/PostgreSQL pipeline storage and validation
│   ├── kenya.py            # Reference list of Kenya's 47 counties
│   ├── osm_discovery.py    # Nominatim and Overpass discovery/geocoding
│   ├── overture_discovery.py # Overture Maps Places search
│   ├── google_places_preview.py # Temporary, non-persistent Google Places preview
│   ├── website_analyzer.py # Bounded website checks and Groq analysis
│   ├── scoring.py          # Explainable lead scores
│   ├── outreach.py         # Outreach message drafts
│   ├── lead_finder.py      # CSV/Excel and sample input
│   └── exporter.py         # Excel/CSV export
├── tests/                  # Unit tests with mocked provider/network requests
├── docs/                   # Data dictionary, pipeline, privacy notes
├── data/                   # Local database, raw inputs, and exports (gitignored)
├── .env.example            # Environment settings template
├── render.yaml             # Optional Render deployment configuration
└── requirements.txt        # Python dependencies
```

---

## Scoring System

The configured scan-signal weights are:

| Signal | Points | Weight |
|--------|--------|--------|
| Missing viewport metadata | +15 | High |
| No SSL / HTTP only | +10 | High |
| Booking-related text not detected | +15 | High |
| Chat-related text not detected | +10 | Medium |
| Social links not detected | +5 | Low |
| Contact form not detected | +5 | Low |

Scores are normalized to 0–100 using only these six signals on a successfully scanned website. Signals the scanner does not currently detect are excluded from the denominator. A missing URL remains unverified, and a failed fetch is unavailable; either is shown as not scored rather than as a zero. "Not detected" signals describe the scanned page only; they do not prove the feature is absent from the business. Scores are deterministic and AI-generated text does not change them.

**Urgency bands:**
- **80–100**: Hot lead — immediate outreach
- **60–79**: Warm lead — good opportunity
- **40–59**: Warm-ish — worth considering
- **Below 40**: Cold lead — skip for now

---

## Customizing for Your Needs

### Change Your Services

Edit `.env`:
```env
YOUR_SERVICES=Website Redesign,AI Chatbot,Online Booking,Mobile App
```

### Change Your Vertical

Edit `.env`:
```env
VERTICAL=schools
```

Then customize the gap detection in `modules/website_analyzer.py` by adjusting the analysis prompt. If you see the default-services warning, set your real `YOUR_SERVICES` value in `.env`; for Render, set it in the service's environment settings.

### Adjust Scoring Weights

Edit the weights in `modules/scoring.py`. Simple dictionary — change the numbers.

### Change the AI Model

Set `GROQ_MODEL` in `.env` or your hosting provider's environment settings:
```env
GROQ_MODEL=openai/gpt-oss-20b
```

The app automatically maps the retired `llama-3.1-70b-versatile` setting to
`openai/gpt-oss-20b` and shows a configuration warning.

---

## Streamlit Community Cloud and Supabase Deployment

Use this deployment for a **private test or personal trial** first. The application stores pipeline tables in Supabase when configured, but its uploaded source snapshots, exports, and active workflow state are not durable on Streamlit Community Cloud. Read the production data limitations below before using real prospect data.

### Files needed in the GitHub app directory

The GitHub repository root (or selected app root) must contain:

```text
app.py
modules/
requirements.txt
.streamlit/
  config.toml
.gitignore
```

`README.md` is useful but not required to run the app. `tests/`, `docs/`, `.vscode/`, `Procfile`, and `render.yaml` are not required by Streamlit Community Cloud. Do not upload `.env`, `.streamlit/secrets.toml`, `data/`, `.venv/`, or `__pycache__/`. The checked-in `.gitignore` excludes local secrets and data; keep it.

### Deploy step by step

1. **Rotate exposed credentials first.** Any Supabase database password previously stored in or shared from a local `.env` must be considered compromised. Revoke it, create a replacement, and do not paste it into source files or chat.
2. **Prepare Supabase.** Create or select a project, then copy its PostgreSQL connection URI from **Connect**. Use the session pooler if the direct endpoint is unreachable from the host. URL-encode special characters in the password. The app requires SSL; its database tables are initialized on first connection.
3. **Create a GitHub repository.** Put the files listed above at the repository root, or keep them inside a subfolder and select that folder as the app root in the next step. Check that `.env`, `secrets.toml`, and local `data/` are not included before pushing.
4. **Create the Streamlit app.** Sign in to Streamlit Community Cloud, choose **Create app**, select the GitHub repository and branch, set the main file to `app.py`, and choose the app root if `app.py` is in a subfolder. In advanced settings, select Python 3.10 or later; the shadcn UI components require Streamlit 1.60 or later, pinned as a minimum in `requirements.txt`.
5. **Set private access.** Set app visibility to **Private** and grant access only to intended users. Private visibility controls who can open the app; it does not create per-user database permissions.
6. **Add app secrets.** In the app's **Settings → Secrets**, copy the TOML structure from [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example), then replace the placeholders. At minimum configure `DATABASE_URL`, `GROQ_API_KEY`, and an accurate `YOUR_SERVICES` value. Add sender fields only if they should appear in outreach drafts. Never commit the secrets file.
7. **Deploy and smoke-test.** Deploy from the app page, wait for the install/build to finish, then open the app. Load sample data and check the dashboard. For a database check, import a harmless test record and confirm the import run and record appear in Supabase; remove the test record afterward.
8. **Update later.** Push code changes to the selected GitHub branch; Streamlit Community Cloud will rebuild the app. Review application logs in the app settings if installation or startup fails.

Streamlit Community Cloud secrets are read through Streamlit's secrets API; local `.env` values continue to work for development. The app adds `sslmode=require` when the connection string does not specify an SSL mode.

**Production data limitations:** Supabase currently stores the import history, businesses, lead records, rejections, and pipeline statuses. Uploaded source snapshots and exports are written to the app's local `data/` directory, which is not durable on Streamlit Community Cloud. Active lead/analysis workflow state is held in Streamlit session state. Do not treat this as production-ready for real prospect data until durable file storage, persistent workflow state, and backup/deletion procedures are implemented. Private app access limits who can open the UI; it is not per-user authorization inside the database.

---

## Daily Usage Workflow

From PowerShell, in the `leadhunter` project directory:

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```

In the dashboard: search OpenStreetMap or load sample/file/manual leads, review import quality, analyze websites, review scores, generate outreach drafts, then export to Excel or CSV. Outreach is not sent automatically.

Run the unit tests from the same directory:

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

---

## Troubleshooting

**Groq API errors:**
- Check `GROQ_API_KEY` in `.env` locally or the hosting provider's environment settings
- Revoke and replace the key if it was exposed
- Verify you're connected to the internet
- Check that `GROQ_MODEL` is supported by your Groq account

**Streamlit won't start:**
```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
streamlit run app.py
```

**PowerShell blocks virtual-environment activation:**

Use the process-scoped policy change shown in the Windows installation section; it applies only to the current terminal.

**Supabase/PostgreSQL connection errors:**
- Check that `DATABASE_URL` is the PostgreSQL connection URI, not a Supabase API key
- Use the Supabase pooler URI when the host cannot connect to the direct database endpoint
- Confirm the database password is URL-encoded and the Supabase project is active
- Do not paste the connection URI into chat or commit it

**Analysis is slow:**
- Website requests have timeouts and Groq analyzes leads sequentially
- Reduce the number of leads per analysis run if needed

---

## Legal Notes

- Only use publicly available business information
- Include opt-out language in your outreach messages
- Respect Kenya's Data Protection Act (2019)
- Don't scrape personal data — only business contact info
- Keep a record of consent for any follow-up communication
