# LeadHunter — Business Discovery & Lead Analysis

LeadHunter is a Streamlit app for finding local businesses with OpenStreetMap, reviewing data quality, analyzing public websites, scoring opportunities, and drafting outreach. It includes a local data pipeline and supports Supabase PostgreSQL for hosted pipeline storage.

---

## What It Does

1. **Discovers businesses** with user-triggered OpenStreetMap/Overpass searches, or accepts CSV/Excel and manual entries.
2. **Validates and normalizes imports**, tracks accepted/rejected/duplicate rows, and stores raw inputs locally.
3. **Checks public websites** using bounded HTTP requests and extracts factual signals.
4. **Uses Groq AI** to summarize website gaps, then scores leads with an explainable rule set.
5. **Drafts WhatsApp and email outreach** for user review; it does not send messages.
6. **Exports results** to Excel or CSV.
7. **Tracks pipeline provenance** in SQLite locally, or Supabase PostgreSQL when configured.

---

## Tech Stack

| Component | Tool | Why |
|-----------|------|-----|
| Lead Discovery | OpenStreetMap / Overpass API | Community data for modest, user-triggered searches |
| Place Search | Nominatim | Resolves a town or area before the Overpass query |
| Website Analysis | Requests + BeautifulSoup | Bounded HTTP fetches and lightweight HTML signals |
| AI Engine | Groq API | Configurable model |
| Scoring | Custom weighted algorithm | Transparent, tweakable |
| Dashboard | Streamlit | Fast to build, looks great, deploys easily |
| Data Export | Pandas + openpyxl | Clean Excel output |
| Pipeline storage | SQLite locally; Supabase PostgreSQL when `DATABASE_URL` is set | Import history and normalized business records |

---

## Install on Windows 10/11

Open PowerShell and change to the project folder (the folder containing `app.py`):

```powershell
cd "C:\path\to\LeadHunter\leadhunter"
py --version
```

Use Python 3.10 or later. Create and activate a virtual environment, then install the packages:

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

Set `GROQ_API_KEY` to a new key from the [Groq Console](https://console.groq.com/keys), and change `YOUR_SERVICES` to the services you actually offer. Keep `.env` private and never commit it. If a key has been shared or exposed, revoke it and create a replacement.

Leave `DATABASE_URL` blank for local SQLite. Optional Supabase setup is described below. `OSM_CONTACT_EMAIL` is recommended for identifying Nominatim requests; online OSM discovery itself does not require an API key.

Run the app from the project folder:

```powershell
streamlit run app.py
```

Open `http://localhost:8501` in your browser. The app uses a muted grey/aqua dashboard theme.

Online discovery uses Nominatim to resolve a place, then Overpass to find mapped businesses. Search radius is limited to 1–10 km and results to 50. Searches are cached in the running app; coverage varies, and public servers may be busy. Use modest, user-triggered searches. OpenStreetMap data requires attribution and is available under the ODbL; review the [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/), [Overpass usage guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html), and [OSM copyright and license terms](https://www.openstreetmap.org/copyright).

---

## How It Works (Flow)

### 1. Find or Load Businesses

The first dashboard step provides four input options:

- **Search online** by business category and location using OpenStreetMap/Overpass
- **Upload a CSV/Excel file** with business names, websites, phone numbers, emails, categories, and locations
- **Use the built-in sample data** to test the system first
- **Add a business manually** in the dashboard

Online search uses [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) to resolve the requested place and the [Overpass API](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) to retrieve nearby mapped businesses. Results include OSM object IDs, source URLs, and retrieval timestamps. The unchanged Overpass response and uploaded files are saved under `data/raw/`.

The CSV should have these columns (minimum):
- `business_name`
- `website` (URL)
- `category` (e.g., school, clinic, restaurant)
- `location` (city/area)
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

The app scores each lead from 0–100 using its configured scoring rules. Review gap summaries, strengths, recommended services, and scores; filter by score, urgency, category, or location.

### 4. Draft Outreach Messages

Select leads and generate:

- A **WhatsApp message** (short, conversational)
- An **Email message** (professional, detailed)

Drafts use the business details and analysis. Review and send them yourself; LeadHunter does not send messages.

### 5. Export Results

Download the current results as Excel or CSV.

### Pipeline Storage

The data platform records import runs, normalized businesses, source-specific lead records, and rejected rows. SQLite is used by default. When `DATABASE_URL` points to PostgreSQL, those tables are stored in Supabase instead. Raw source files and exports remain in the local `data/` directory, and the active lead/analysis workflow remains in Streamlit session state.

---

## Project Structure

```
leadhunter/
├── .streamlit/config.toml  # Streamlit theme and local-server settings
├── app.py                  # Streamlit dashboard and workflow
├── modules/
│   ├── config.py           # Environment-based configuration
│   ├── data_platform.py    # SQLite/PostgreSQL pipeline storage and validation
│   ├── osm_discovery.py    # Nominatim and Overpass discovery
│   ├── website_analyzer.py # Bounded website checks and Groq analysis
│   ├── scoring.py          # Explainable lead scores
│   ├── outreach.py         # Outreach message drafts
│   ├── lead_finder.py      # CSV/Excel and sample input
│   └── exporter.py         # Excel/CSV export
├── tests/                  # Unit tests with mocked provider/network requests
├── docs/                   # Data dictionary, pipeline, privacy notes
├── data/                   # Local database, raw inputs, and exports (gitignored)
├── .env.example            # Environment settings template
├── render.yaml             # Render deployment configuration
└── requirements.txt        # Python dependencies
```

---

## Scoring System

Each lead is scored 0–100 based on:

| Signal | Points | Weight |
|--------|--------|--------|
| No website at all | +25 | Critical |
| Not mobile-friendly | +15 | High |
| No SSL / HTTP only | +10 | High |
| No online booking/appointments | +15 | High |
| No chatbot/live chat | +10 | Medium |
| Outdated design | +10 | Medium |
| No social media links | +5 | Low |
| No contact form | +5 | Low |
| High review count (>50) | +5 | Bonus |

**Score Guide:**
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
GROQ_MODEL=llama-3.1-70b-versatile
```

---

## Hosted Supabase Database and Render Deployment

SQLite is suitable for local development, but its files are not durable on many app-hosting platforms. For a hosted deployment, create a Supabase project and configure these secrets in the hosting provider's environment settings:

- `DATABASE_URL`: the PostgreSQL URI from Supabase **Connect**. Use the pooler URI if direct database networking is unavailable. The app adds `sslmode=require` if the URI does not specify an SSL mode.
- `GROQ_API_KEY`: your Groq API key.
- `YOUR_SERVICES`: a comma-separated list of services you actually offer. The example list is intentionally flagged as needing customization.

The Render blueprint declares these as unsynced environment variables. Set them in Render's service settings; do not commit them to `render.yaml`. The `YOUR_SERVICES` warning means you still need to replace the example list with your own services in `.env` locally or Render's environment settings when hosted.

1. Create a Supabase project and copy its PostgreSQL URI from **Connect**. Use the pooler URI if your hosting provider cannot reach the direct database address.
2. Connect the GitHub repository to Render and configure the service root directory as `leadhunter` (the folder containing `app.py` and `render.yaml`).
3. In Render's environment settings, provide `DATABASE_URL`, `GROQ_API_KEY`, and a customized `YOUR_SERVICES`. Keep these values private.
4. Deploy and confirm the app starts successfully and creates its import-history tables in Supabase.

The app uses SSL for the PostgreSQL connection. Supabase persists the pipeline import, business, lead-record, and rejection tables. Raw input snapshots and generated exports still use the app's local `data/` directory, which may be ephemeral on a hosting platform; active lead/analysis selections remain in Streamlit session state. Do not expose a hosted instance with real prospect data until authentication/authorization, durable raw-file storage, persistent workflow state, and backup/deletion procedures are in place.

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
