# LeadHunter — Local Lead Finder & Outreach Tool

An AI-powered tool that finds local businesses, analyzes their digital presence for gaps, scores the opportunity, and generates personalized outreach messages. Built for personal use.

---

## What It Does

1. **Finds businesses** by location and category (schools, clinics, restaurants, etc.)
2. **Analyzes their websites** for gaps (no mobile optimization, no SSL, no booking system, outdated design, etc.)
3. **Scores each lead** 0–100 based on how well it matches your services
4. **Generates personalized outreach messages** (WhatsApp + Email variants)
5. **Exports everything** to a clean Excel spreadsheet
6. **Dashboard** for reviewing leads, filtering, and tracking outreach

---

## Tech Stack

| Component | Tool | Why |
|-----------|------|-----|
| Lead Discovery | OpenStreetMap / Overpass API | Community data for modest, user-triggered searches |
| Place Search | Nominatim | Resolves a town or area before the Overpass query |
| Website Analysis | Requests + BeautifulSoup | Bounded HTTP fetches and lightweight HTML signals |
| AI Engine | Groq (Llama 3.1 70B) | Free, fast, OpenAI-compatible |
| Scoring | Custom weighted algorithm | Transparent, tweakable |
| Dashboard | Streamlit | Fast to build, looks great, deploys easily |
| Data Export | Pandas + openpyxl | Clean Excel output |

---

## Installation (Zorin OS)

### Step 1 — Install Python 3.10+

Zorin OS comes with Python pre-installed. Check your version:

```bash
python3 --version
```

If it's below 3.10, update it:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install python3 python3-pip python3-venv -y
```

### Step 2 — Clone / Copy the Project

Place the `leadhunter` folder anywhere you like (e.g., your home directory):

```bash
# Example: if you copied it to ~/leadhunter
cd ~/leadhunter
```

### Step 3 — Create a Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate
```

You'll know it's active when you see `(venv)` at the start of your terminal prompt.

### Step 4 — Install Dependencies

```bash
pip install -r requirements.txt
```

This installs Streamlit, Requests, BeautifulSoup, the Groq client, Pandas, and other dependencies.

### Step 5 — Get Your Groq API Key

1. Go to [https://console.groq.com](https://console.groq.com)
2. Sign up (free)
3. Navigate to "API Keys"
4. Create a new key
5. Copy it

### Step 6 — Configure Environment Variables

```bash
cp .env.example .env
```

Then edit `.env` with your details:

```bash
nano .env
```

Add your Groq API key, optional OSM contact email, and customize your services:

```env
GROQ_API_KEY=gsk_your_key_here
OSM_CONTACT_EMAIL=you@example.com
YOUR_SERVICES=Website Redesign,AI Chatbot,Online Booking System,Mobile App,POS System,AI Receptionist
YOUR_NAME=Your Name
YOUR_COMPANY=Your Company
YOUR_PHONE=+254XXXXXXXXX
YOUR_EMAIL=you@email.com
VERTICAL=schools
```

Online discovery needs no API key. `OSM_CONTACT_EMAIL` is optional but recommended so Nominatim requests identify the app and provide an operator contact. `NOMINATIM_URL` and `OVERPASS_URL` can be changed to another compatible service if requested. Do not put credentials in source files, README files, or chat messages, and never commit `.env`. If an API key is exposed, revoke it with the provider and create a replacement.

Find businesses using OpenStreetMap data via Overpass. Coverage varies by location and category. Results include their source and retrieval date. Please use searches responsibly; public servers may be busy. The form searches within a 1–10 km radius and loads at most 50 records. Place lookups are cached in memory and identical searches are cached for 24 hours within the running app.

OpenStreetMap data requires attribution and is available under the Open Database License (ODbL). Review the [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/), [Overpass usage guidance](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html), and [OSM copyright and license terms](https://www.openstreetmap.org/copyright) before using or redistributing data.

### Step 7 — Run the Dashboard

```bash
streamlit run app.py
```

This opens the dashboard in your browser at `http://localhost:8501`.

---

## How It Works (Flow)

### 1. Input Your Lead List

You have four options:

- **Search online** by business category and location using OpenStreetMap/Overpass
- **Upload a CSV/Excel file** with business names, websites, phone numbers, emails, categories, and locations
- **Use the built-in sample data** to test the system first
- **Add a business manually** in the dashboard

Online search uses [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) to resolve the requested place and the [Overpass API](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) to retrieve nearby mapped businesses. LeadHunter saves the unmodified Overpass response under `data/raw/`, along with the OSM object ID, source URL, and retrieval timestamp for each result.

The CSV should have these columns (minimum):
- `business_name`
- `website` (URL)
- `category` (e.g., school, clinic, restaurant)
- `location` (city/area)
- `phone` (optional)
- `email` (optional)

### 2. Analyze Websites

Click **"Analyze Leads"** in the dashboard. The system will:

1. Make bounded HTTP(S) requests to public website hosts, following only validated redirects
2. Read at most 1 MB of HTML and extract basic page signals with BeautifulSoup
3. Send the extracted content to Groq (Llama 3.1 70B) for analysis
4. Detect gaps: mobile-friendliness, SSL, booking system, chatbot, design quality, missing features
5. Score each lead 0–100

### 3. Review Scores & Filter

The dashboard shows all leads in a clean table with:
- Score (color-coded: red = low, yellow = medium, green = high)
- Key gaps detected
- Recommended services to offer

Filter by score, category, or location to find your best targets.

### 4. Generate Outreach Messages

Select your top leads and click **"Generate Outreach"**. The AI creates:

- A **WhatsApp message** (short, conversational)
- An **Email message** (professional, detailed)

Each message references specific gaps found on their website.

### 5. Export Results

Download everything as an Excel file with all data: scores, gaps, messages, and contact info.

---

## Project Structure

```
leadhunter/
├── README.md              ← This file
├── app.py                 ← Streamlit dashboard (main entry point)
├── requirements.txt       ← All Python dependencies
├── .env.example           ← Environment variables template
├── .gitignore             ← Git ignore rules
├── modules/
│   ├── __init__.py        ← Package init
│   ├── config.py          ← Loads .env and app configuration
│   ├── lead_finder.py     ← Lead discovery (CSV input / API)
│   ├── website_analyzer.py← Website scraping + AI analysis
│   ├── scoring.py         ← Weighted scoring algorithm
│   ├── outreach.py        ← Outreach message generator
│   └── exporter.py        ← Excel/CSV export
├── data/                  ← Where CSV/Excel files are stored
└── assets/                ← Logos, screenshots (optional)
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

Then customize the gap detection in `modules/website_analyzer.py` by adjusting the analysis prompt.

### Adjust Scoring Weights

Edit the weights in `modules/scoring.py`. Simple dictionary — change the numbers.

### Change the AI Model

Edit `modules/config.py`:
```python
GROQ_MODEL = "llama-3.1-70b-versatile"  # or "mixtral-8x7b-32768"
```

---

## Deployment to Render (Optional — Later)

If you want to host the dashboard online:

### Step 1 — Create a `Procfile`

```
web: streamlit run app.py --server.port $PORT --server.address 0.0.0.0
```

### Step 2 — Create a `render.yaml`

```yaml
services:
  - type: web
    name: leadhunter
    env: python
    buildCommand: pip install -r requirements.txt
    startCommand: streamlit run app.py --server.port $PORT --server.address 0.0.0.0
    envVars:
      - key: GROQ_API_KEY
        sync: false
      - key: YOUR_SERVICES
        value: "Website Redesign,AI Chatbot"
```

### Step 3 — Push to GitHub

```bash
git init
git add .
git commit -m "Initial commit"
gh repo create leadhunter --public --source=.
git push -u origin main
```

### Step 4 — Deploy on Render

1. Go to [render.com](https://render.com)
2. Sign up → New Web Service
3. Connect your GitHub repo
4. Set environment variables (GROQ_API_KEY, etc.)
5. Deploy

Render free tier will sleep after inactivity — first request takes ~30s to wake up. That's fine for personal use.

---

## Daily Usage Workflow

1. Open terminal → `cd ~/leadhunter && source venv/bin/activate`
2. Run `streamlit run app.py`
3. Upload your lead CSV (or use sample data)
4. Click "Analyze Leads"
5. Review scores, filter for top leads
6. Generate outreach messages
7. Export to Excel
8. Send messages manually (WhatsApp / Email)
9. Track which ones reply

---

## Troubleshooting

**Groq API errors:**
- Check your API key in `.env`
- Verify you're connected to the internet
- Try a different model (mixtral-8x7b-32768)

**Streamlit won't start:**
```bash
pip install --upgrade streamlit
```

**Analysis is slow:**
- Groq processes one lead at a time
- 50 leads typically take 5-10 minutes
- This is normal — let it run in the background

---

## Legal Notes

- Only use publicly available business information
- Include opt-out language in your outreach messages
- Respect Kenya's Data Protection Act (2019)
- Don't scrape personal data — only business contact info
- Keep a record of consent for any follow-up communication
