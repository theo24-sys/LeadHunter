"""
LeadHunter Dashboard — Streamlit App
A clean, modern dashboard for finding leads, analyzing websites,
scoring opportunities, and generating outreach messages.
"""

import streamlit as st
import pandas as pd
from pathlib import Path
import time

# Import modules
from modules.config import (
    validate_config,
    YOUR_NAME,
    YOUR_COMPANY,
    YOUR_SERVICES,
    VERTICAL,
    OUTREACH_TONE,
    OSM_CONTACT_EMAIL,
    NOMINATIM_URL,
    OVERPASS_URL,
)
from modules.lead_finder import load_leads_from_file, create_sample_leads, save_leads
from modules.website_analyzer import analyze_all_leads
from modules.scoring import score_all_leads
from modules.outreach import generate_outreach_for_all
from modules.exporter import export_to_excel, export_to_csv
from modules.data_platform import DataPlatform
from modules.osm_discovery import CATEGORY_TAGS, OSMDiscoveryClient, OSMDiscoveryError


# ── Page Config ──────────────────────────────────────────────────────
st.set_page_config(
    page_title="LeadHunter",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(ttl=24 * 60 * 60, max_entries=64)
def search_osm_cached(
    category,
    location,
    radius_km,
    result_limit,
    contact_email,
    nominatim_url,
    overpass_url,
):
    client = OSMDiscoveryClient(
        contact_email=contact_email,
        nominatim_url=nominatim_url,
        overpass_url=overpass_url,
    )
    return client.search_businesses(category, location, radius_km, result_limit)


# ── Custom CSS ───────────────────────────────────────────────────────
st.markdown("""
<style>
    :root {
        --ink: #20363a;
        --muted: #52696e;
        --brand: #087c85;
        --brand-button: #087d86;
        --brand-button-hover: #06666e;
        --accent: #d99b55;
        --line: #bccdce;
        --surface: #eaf0ef;
        --surface-raised: #e3ebeb;
        --canvas: #d7e1e1;
    }

    .stApp {
        background:
            radial-gradient(ellipse at 82% 0%, rgba(48, 156, 162, 0.13), transparent 34rem),
            var(--canvas);
        color: var(--ink);
    }

    .block-container {
        max-width: 1440px;
        padding-top: 1.7rem;
        padding-bottom: 3rem;
    }

    [data-testid="stHeader"] {
        background: rgba(215, 225, 225, 0.92);
    }

    [data-testid="stSidebar"] {
        background: #cbd8d8;
        border-right: 1px solid var(--line);
    }

    [data-testid="stSidebar"] > div:first-child {
        background: #cbd8d8;
    }

    .dashboard-header {
        animation: rise-in 420ms ease-out both;
        background:
            radial-gradient(circle at 86% 32%, rgba(156, 232, 224, 0.24), transparent 13rem),
            linear-gradient(115deg, #344d52 0%, #28686e 60%, #278d91 100%);
        border: 1px solid rgba(190, 239, 234, 0.3);
        border-radius: 20px;
        box-shadow: 0 14px 32px rgba(35, 72, 76, 0.18);
        margin: 0 0 1.5rem;
        overflow: hidden;
        padding: 1.8rem 2.2rem;
        position: relative;
    }

    .dashboard-header::after {
        border: 1px solid rgba(210, 245, 241, 0.18);
        border-radius: 50%;
        box-shadow:
            0 0 0 24px rgba(210, 245, 241, 0.06),
            0 0 0 50px rgba(210, 245, 241, 0.04);
        content: "";
        height: 150px;
        pointer-events: none;
        position: absolute;
        right: 7%;
        top: -60px;
        width: 150px;
    }

    .brand-lockup {
        align-items: center;
        display: flex;
        gap: 1rem;
        position: relative;
        z-index: 1;
    }

    .brand-mark {
        animation: mark-arrive 650ms cubic-bezier(0.2, 0.8, 0.2, 1) both;
        background: linear-gradient(145deg, #32a6a4, #176b73);
        border: 1px solid rgba(213, 250, 245, 0.58);
        border-radius: 16px;
        box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.24), 0 7px 18px rgba(22, 57, 59, 0.2);
        flex: 0 0 56px;
        height: 56px;
        position: relative;
        width: 56px;
    }

    .brand-mark::before {
        border: 2px solid #d5f5f0;
        border-radius: 50%;
        content: "";
        height: 25px;
        left: 10px;
        position: absolute;
        top: 9px;
        width: 25px;
    }

    .brand-mark::after {
        background: #d5f5f0;
        border-radius: 3px;
        content: "";
        height: 3px;
        left: 33px;
        position: absolute;
        top: 34px;
        transform: rotate(45deg);
        transform-origin: left center;
        width: 13px;
    }

    .brand-mark-dot {
        animation: dot-glow 2.8s ease-in-out infinite;
        background: var(--accent);
        border: 2px solid #247579;
        border-radius: 50%;
        height: 11px;
        left: 19px;
        position: absolute;
        top: 16px;
        width: 11px;
    }

    .brand-copy h1 {
        color: #f2f7f3;
        font-size: clamp(2rem, 4vw, 2.65rem);
        font-weight: 750;
        letter-spacing: -0.045em;
        line-height: 1.05;
        margin: 0 0 0.4rem;
    }

    .brand-copy p {
        color: #e1efed;
        font-size: 1rem;
        margin: 0;
    }

    .hero-kicker {
        color: #c7e9e6;
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.16em;
        margin: 1.35rem 0 0;
        position: relative;
        text-transform: uppercase;
        z-index: 1;
    }

    .metric-card {
        animation: rise-in 480ms ease-out both;
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 16px;
        box-shadow: 0 5px 16px rgba(38, 70, 72, 0.08);
        min-height: 116px;
        padding: 1.2rem 1rem;
        text-align: center;
        transition: transform 160ms ease, box-shadow 160ms ease;
    }

    .metric-card:hover {
        border-color: #81b8b8;
        box-shadow: 0 10px 24px rgba(38, 70, 72, 0.15);
        transform: translateY(-2px);
    }

    .metric-card .label {
        color: var(--muted);
        font-size: 0.78rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        margin-bottom: 0.65rem;
    }

    .metric-card .value {
        color: var(--brand);
        font-size: 2.1rem;
        font-weight: 700;
        letter-spacing: -0.04em;
    }

    .score-hot {
        background: #f4e3df;
        color: #9c473b;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.85rem;
    }

    .score-warm {
        background: #f5ebd9;
        color: #835b1d;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.85rem;
    }

    .score-lukewarm {
        background: #dcece5;
        color: #246653;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.85rem;
    }

    .score-cold {
        background: #e1e8e8;
        color: #52676a;
        padding: 4px 12px;
        border-radius: 20px;
        font-weight: 700;
        font-size: 0.85rem;
    }

    .stButton > button {
        background: var(--brand-button);
        border: 1px solid var(--brand-button);
        border-radius: 10px;
        color: #ffffff;
        font-weight: 600;
        min-height: 2.65rem;
        transition: background 150ms ease, box-shadow 150ms ease, transform 150ms ease;
    }

    .stButton > button:hover {
        background: var(--brand-button-hover);
        border-color: var(--brand-button-hover);
        color: #ffffff;
        transform: translateY(-1px);
        box-shadow: 0 5px 16px rgba(52, 123, 81, 0.28);
    }

    .stButton > button:focus-visible {
        box-shadow: 0 0 0 3px rgba(8, 125, 134, 0.28);
        outline: none;
    }

    .section-title {
        color: var(--ink);
        font-size: 1.35rem;
        font-weight: 600;
        margin: 1.75rem 0 1rem;
        padding-bottom: 0.7rem;
        border-bottom: 1px solid var(--line);
    }

    .stProgress > div > div {
        background: linear-gradient(90deg, #087d86, #63c9c3);
    }

    .stTabs [data-baseweb="tab-list"] {
        background: rgba(201, 216, 216, 0.7);
        border-bottom: 1px solid var(--line);
        gap: 0.35rem;
        padding: 0.3rem 0.35rem 0;
    }

    .stTabs [data-baseweb="tab"] {
        background: transparent;
        border-radius: 10px 10px 0 0;
        color: var(--muted);
        font-weight: 600;
        padding: 0.75rem 1rem;
    }

    .stTabs [aria-selected="true"] {
        background: #c5e1e0;
        color: #155e63;
    }

    .config-warning {
        background: #f5eddf;
        border: 1px solid #e6d3ae;
        border-radius: 12px;
        padding: 1rem;
        margin-bottom: 1rem;
    }

    [data-testid="stDataFrame"],
    [data-testid="stTable"],
    [data-testid="stExpander"] {
        border: 1px solid var(--line);
        border-radius: 12px;
        overflow: hidden;
    }

    [data-testid="stAlert"] {
        background: var(--surface-raised);
        border: 1px solid var(--line);
        border-radius: 12px;
        color: var(--ink);
    }

    [data-testid="stTextInput"] input,
    [data-testid="stNumberInput"] input,
    [data-testid="stTextArea"] textarea {
        background: var(--surface);
        border-color: var(--line);
        border-radius: 9px;
        color: var(--ink);
    }

    [data-testid="stExpander"] {
        background: var(--surface);
    }

    @keyframes rise-in {
        from {
            opacity: 0;
            transform: translateY(9px);
        }
        to {
            opacity: 1;
            transform: translateY(0);
        }
    }

    @keyframes mark-arrive {
        from { opacity: 0; transform: scale(0.82) rotate(-8deg); }
        to { opacity: 1; transform: scale(1) rotate(0); }
    }

    @keyframes dot-glow {
        0%, 100% { box-shadow: 0 0 0 3px rgba(217, 155, 85, 0.14); }
        50% { box-shadow: 0 0 0 6px rgba(217, 155, 85, 0.3); }
    }

    @media (max-width: 640px) {
        .block-container {
            padding-left: 1rem;
            padding-right: 1rem;
        }

        .dashboard-header {
            padding: 1.35rem;
        }

        .brand-lockup {
            align-items: flex-start;
            gap: 0.8rem;
        }

        .brand-copy p {
            font-size: 0.9rem;
        }

        .hero-kicker {
            font-size: 0.62rem;
            letter-spacing: 0.1em;
        }
    }

    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            scroll-behavior: auto !important;
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.01ms !important;
        }
    }
</style>
""", unsafe_allow_html=True)

# ── Initialize Session State ─────────────────────────────────────────
if "leads_df" not in st.session_state:
    st.session_state.leads_df = None

if "analyzed_leads" not in st.session_state:
    st.session_state.analyzed_leads = []

if "scored_leads" not in st.session_state:
    st.session_state.scored_leads = []

if "outreach_generated" not in st.session_state:
    st.session_state.outreach_generated = False

if "current_step" not in st.session_state:
    st.session_state.current_step = 1

# ── Header ───────────────────────────────────────────────────────────
st.markdown("""
<div class="dashboard-header">
    <div class="brand-lockup">
        <div class="brand-mark" aria-hidden="true"><span class="brand-mark-dot"></span></div>
        <div class="brand-copy">
            <h1>LeadHunter</h1>
            <p>Find promising businesses. Spot opportunities. Build better outreach.</p>
        </div>
    </div>
    <div class="hero-kicker">Local business intelligence · Discovery to outreach</div>
</div>
""", unsafe_allow_html=True)

# ── Config Check ─────────────────────────────────────────────────────
config_issues = validate_config()
if config_issues:
    for issue in config_issues:
        st.warning(f"**Configuration:** {issue}")

# ── Sidebar ──────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ Settings")
    st.markdown(f"**Vertical:** {VERTICAL}")
    st.markdown(f"**Services:** {YOUR_SERVICES}")
    st.markdown(f"**Your Name:** {YOUR_NAME}")
    st.markdown(f"**Company:** {YOUR_COMPANY}")
    st.markdown("---")
    st.markdown("### 📊 Status")
    if st.session_state.leads_df is not None:
        st.markdown(f"**Leads loaded:** {len(st.session_state.leads_df)}")
    else:
        st.markdown("**Leads loaded:** 0")

    if st.session_state.scored_leads:
        hot = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "hot")
        warm = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "warm")
        st.markdown(f"**Hot leads:** {hot}")
        st.markdown(f"**Warm leads:** {warm}")
    st.markdown("---")

    # Navigation
    st.markdown("### 🧭 Navigation")
    nav_choice = st.radio(
        "Go to:",
        ["1. Load Leads", "2. Analyze", "3. Review & Score", "4. Outreach", "5. Export"],
        label_visibility="collapsed",
    )

    if nav_choice == "1. Load Leads":
        st.session_state.current_step = 1
    elif nav_choice == "2. Analyze":
        st.session_state.current_step = 2
    elif nav_choice == "3. Review & Score":
        st.session_state.current_step = 3
    elif nav_choice == "4. Outreach":
        st.session_state.current_step = 4
    elif nav_choice == "5. Export":
        st.session_state.current_step = 5

    st.markdown("---")
    st.markdown("### 💡 Tips")
    st.markdown("- Start with **sample data** to test the system")
    st.markdown("- Focus on leads with **score 60+**")
    st.markdown("- Customize your outreach tone in `.env`")

# ── Step 1: Load Leads ───────────────────────────────────────────────
if st.session_state.current_step == 1:
    st.markdown('<div class="section-title">📥 Step 1: Load Your Leads</div>', unsafe_allow_html=True)

    tab_search, tab_upload, tab_sample, tab_manual = st.tabs([
        "🔎 Search online",
        "📁 Upload CSV/Excel",
        "🧪 Use Sample Data",
        "✍️ Add Manually",
    ])

    with tab_search:
        st.markdown(
            "Find businesses using OpenStreetMap data via Overpass. Coverage varies by "
            "location and category. Results include their source and retrieval date. "
            "Please use searches responsibly; public servers may be busy."
        )
        st.caption(
            "Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), "
            "available under the Open Database License (ODbL)."
        )

        with st.form("osm_search"):
            search_col1, search_col2 = st.columns(2)
            with search_col1:
                search_category = st.selectbox(
                    "Business category",
                    options=list(CATEGORY_TAGS),
                    format_func=lambda value: value.title(),
                )
            with search_col2:
                search_location = st.text_input(
                    "Town or area",
                    placeholder="e.g., Nairobi, Kenya",
                    help="Include the region or country when a place name may be ambiguous.",
                )
            radius_km = st.slider("Search radius (km)", min_value=1, max_value=10, value=5)
            result_limit = st.number_input(
                "Maximum businesses to load",
                min_value=1,
                max_value=50,
                value=25,
                help="The app keeps at most this many results from the local search.",
            )
            search_submitted = st.form_submit_button(
                "🔎 Search OpenStreetMap",
                type="primary",
            )

        if search_submitted:
            try:
                with st.spinner("Geocoding the place and querying Overpass..."):
                    discovered_df, raw_response, resolved_location = search_osm_cached(
                        search_category,
                        search_location,
                        int(radius_km),
                        int(result_limit),
                        OSM_CONTACT_EMAIL,
                        NOMINATIM_URL,
                        OVERPASS_URL,
                    )
                    platform = DataPlatform(Path(__file__).parent)
                    import_report = platform.import_dataframe(
                        discovered_df,
                        source_name=f"openstreetmap_overpass: {search_category}, {resolved_location}",
                        raw_payload=raw_response,
                    )

                st.session_state.leads_df = pd.DataFrame(import_report["valid_records"])
                st.session_state.analyzed_leads = []
                st.session_state.scored_leads = []
                st.session_state.outreach_generated = False

                report_col1, report_col2, report_col3, report_col4 = st.columns(4)
                report_col1.metric("Rows received", import_report["received"])
                report_col2.metric("Accepted", import_report["accepted"])
                report_col3.metric("Rejected", import_report["rejected"])
                report_col4.metric("Duplicates", import_report["duplicates"])
                if st.session_state.leads_df.empty:
                    st.info("No named businesses were found for this category and radius.")
                else:
                    st.success(
                        f"Loaded {len(st.session_state.leads_df)} businesses near {resolved_location}."
                    )
                    st.dataframe(st.session_state.leads_df, use_container_width=True)
            except (OSMDiscoveryError, ValueError, OSError) as e:
                st.error(f"Online search failed: {e}")

    with tab_upload:
        st.markdown("Upload a CSV or Excel file with your leads. Required columns: **business_name**, **website**, **category**, **location**")
        uploaded_file = st.file_uploader(
            "Choose a file",
            type=["csv", "xlsx", "xls"],
            help="CSV should have columns: business_name, website, category, location, phone, email"
        )

        if uploaded_file is not None:
            try:
                # Save uploaded file temporarily
                platform = DataPlatform(Path(__file__).parent)
                temp_path = platform.data_dir / uploaded_file.name
                temp_path.write_bytes(uploaded_file.read())
                import_report = platform.import_file(temp_path)
                st.session_state.leads_df = load_leads_from_file(str(temp_path))
                st.success(f"Loaded {len(st.session_state.leads_df)} leads successfully!")
                report_col1, report_col2, report_col3, report_col4 = st.columns(4)
                report_col1.metric("Rows received", import_report["received"])
                report_col2.metric("Accepted", import_report["accepted"])
                report_col3.metric("Rejected", import_report["rejected"])
                report_col4.metric("Duplicates", import_report["duplicates"])
                if import_report["rejected"]:
                    rejection_details = platform.get_import_report(import_report["run_id"])
                    with st.expander("View rejected rows"):
                        st.dataframe(
                            pd.DataFrame(rejection_details["rejections"]),
                            use_container_width=True,
                        )
                st.dataframe(st.session_state.leads_df.head(10), use_container_width=True)
            except Exception as e:
                st.error(f"Error loading file: {str(e)}")

    with tab_sample:
        st.markdown("Load sample data to test the system. These are fictional businesses for demonstration.")
        if st.button("🧪 Load Sample Data", type="primary"):
            st.session_state.leads_df = create_sample_leads()
            st.success(f"Loaded {len(st.session_state.leads_df)} sample leads!")
            st.dataframe(st.session_state.leads_df, use_container_width=True)

    with tab_manual:
        st.markdown("Add leads one by one. Each lead will be added to the current list.")
        with st.form("manual_lead"):
            col1, col2 = st.columns(2)
            with col1:
                name = st.text_input("Business Name *")
                website = st.text_input("Website URL")
                category = st.text_input("Category *", placeholder="e.g., school, clinic, restaurant")
            with col2:
                location = st.text_input("Location *")
                phone = st.text_input("Phone")
                email = st.text_input("Email")

            submitted = st.form_submit_button("➕ Add Lead", type="primary")
            if submitted:
                if name and category and location:
                    new_lead = pd.DataFrame([{
                        "business_name": name,
                        "website": website,
                        "category": category,
                        "location": location,
                        "phone": phone,
                        "email": email,
                        "rating": "",
                        "review_count": "",
                        "address": "",
                        "google_business_url": "",
                    }])
                    if st.session_state.leads_df is not None:
                        st.session_state.leads_df = pd.concat([st.session_state.leads_df, new_lead], ignore_index=True)
                    else:
                        st.session_state.leads_df = new_lead
                    st.success(f"Added '{name}' to your leads!")
                else:
                    st.error("Please fill in all required fields (marked with *)")

    # Show current leads
    if st.session_state.leads_df is not None and len(st.session_state.leads_df) > 0:
        st.markdown(f"### Current Lead List ({len(st.session_state.leads_df)} leads)")
        st.dataframe(st.session_state.leads_df, use_container_width=True)

        if st.button("➡️ Continue to Analysis", type="primary"):
            st.session_state.current_step = 2
            st.rerun()

# ── Step 2: Analyze ──────────────────────────────────────────────────
elif st.session_state.current_step == 2:
    st.markdown('<div class="section-title">🔍 Step 2: Analyze Websites</div>', unsafe_allow_html=True)

    if st.session_state.leads_df is None or len(st.session_state.leads_df) == 0:
        st.warning("No leads loaded. Please go back to Step 1 and load some leads first.")
        if st.button("⬅️ Back to Load Leads"):
            st.session_state.current_step = 1
            st.rerun()
    else:
        st.markdown(f"Ready to analyze **{len(st.session_state.leads_df)}** leads. The system will:")
        st.markdown("1. Check public websites using bounded HTTP requests")
        st.markdown("2. Extract page content and technical signals")
        st.markdown("3. Use AI (Groq/Llama 3.1 70B) to identify gaps and opportunities")

        st.info("⏱️ Each lead takes ~5-10 seconds to analyze. For 10 leads, expect about 1-2 minutes.")

        if st.button("🚀 Start Analysis", type="primary"):
            progress_bar = st.progress(0)
            status_text = st.empty()

            def update_progress(current, total, name):
                progress = current / total
                progress_bar.progress(progress)
                status_text.text(f"Analyzing: {name} ({current}/{total})")

            with st.spinner("Analyzing leads... This may take a few minutes."):
                try:
                    results = analyze_all_leads(
                        st.session_state.leads_df,
                        progress_callback=update_progress,
                    )
                    st.session_state.analyzed_leads = results
                    progress_bar.progress(1.0)
                    status_text.text("✅ Analysis complete!")
                    st.success(f"Analyzed {len(results)} leads successfully!")
                except Exception as e:
                    st.error(f"Analysis failed: {str(e)}")
                    st.info("Make sure your Groq API key is set in .env and dependencies are installed.")

        # Show previous results if available
        if st.session_state.analyzed_leads:
            st.markdown("### Previous Analysis Results")
            for result in st.session_state.analyzed_leads[:5]:
                with st.expander(f"{result.get('business_name', 'Unknown')}"):
                    st.json(result.get("analysis", {}))

        if st.button("➡️ Continue to Scoring"):
            st.session_state.current_step = 3
            st.rerun()

# ── Step 3: Review & Score ───────────────────────────────────────────
elif st.session_state.current_step == 3:
    st.markdown('<div class="section-title">📊 Step 3: Review & Score Leads</div>', unsafe_allow_html=True)

    if not st.session_state.analyzed_leads:
        st.warning("No analysis results yet. Please go back to Step 2 and run the analysis.")
        if st.button("⬅️ Back to Analysis"):
            st.session_state.current_step = 2
            st.rerun()
    else:
        # Score the leads
        if not st.session_state.scored_leads:
            st.session_state.scored_leads = score_all_leads(
                st.session_state.analyzed_leads,
                st.session_state.leads_df,
            )

        scored = st.session_state.scored_leads

        # Summary metrics
        total = len(scored)
        hot = sum(1 for l in scored if l.get("urgency") == "hot")
        warm = sum(1 for l in scored if l.get("urgency") == "warm")
        lukewarm = sum(1 for l in scored if l.get("urgency") == "lukewarm")
        cold = sum(1 for l in scored if l.get("urgency") == "cold")
        avg_score = sum(l.get("score", 0) for l in scored) / total if total > 0 else 0

        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            st.markdown(f"""
            <div class="metric-card">
                <div class="label">Total Leads</div>
                <div class="value">{total}</div>
            </div>
            """, unsafe_allow_html=True)
        with col2:
            st.markdown(f"""
            <div class="metric-card">
                <div class="label">🔥 Hot (80-100)</div>
                <div class="value" style="color: #9c473b;">{hot}</div>
            </div>
            """, unsafe_allow_html=True)
        with col3:
            st.markdown(f"""
            <div class="metric-card">
                <div class="label">🟡 Warm (60-79)</div>
                <div class="value" style="color: #835b1d;">{warm}</div>
            </div>
            """, unsafe_allow_html=True)
        with col4:
            st.markdown(f"""
            <div class="metric-card">
                <div class="label">🟢 Lukewarm (40-59)</div>
                <div class="value" style="color: #246653;">{lukewarm}</div>
            </div>
            """, unsafe_allow_html=True)
        with col5:
            st.markdown(f"""
            <div class="metric-card">
                <div class="label">Avg Score</div>
                <div class="value">{avg_score:.0f}</div>
            </div>
            """, unsafe_allow_html=True)

        # Filters
        st.markdown("### 🔎 Filter Leads")
        filter_col1, filter_col2, filter_col3 = st.columns(3)
        with filter_col1:
            min_score = st.slider("Minimum Score", 0, 100, 0)
        with filter_col2:
            urgency_filter = st.multiselect(
                "Urgency Level",
                ["hot", "warm", "lukewarm", "cold"],
                default=["hot", "warm", "lukewarm", "cold"],
            )
        with filter_col3:
            category_filter = st.multiselect(
                "Category",
                list(st.session_state.leads_df["category"].unique()) if st.session_state.leads_df is not None else [],
                default=list(st.session_state.leads_df["category"].unique()) if st.session_state.leads_df is not None else [],
            )

        # Apply filters
        filtered = [
            l for l in scored
            if l.get("score", 0) >= min_score
            and l.get("urgency") in urgency_filter
            and l.get("category") in category_filter
        ]

        # Sort by score (descending)
        filtered.sort(key=lambda x: x.get("score", 0), reverse=True)

        # Display table
        if filtered:
            display_df = pd.DataFrame([{
                "Business": l.get("business_name", ""),
                "Category": l.get("category", ""),
                "Location": l.get("location", ""),
                "Score": l.get("score", 0),
                "Urgency": l.get("urgency", ""),
                "Website": l.get("website", ""),
                "Phone": l.get("phone", ""),
                "Email": l.get("email", ""),
                "Key Gaps": l.get("key_gaps", ""),
                "Recommended": l.get("recommended_services", ""),
            } for l in filtered])

            st.dataframe(display_df, use_container_width=True, height=400)

            # Lead detail cards
            st.markdown("### 📋 Lead Details")
            for lead in filtered:
                score = lead.get("score", 0)
                urgency = lead.get("urgency", "cold")

                score_class = {
                    "hot": "score-hot",
                    "warm": "score-warm",
                    "lukewarm": "score-lukewarm",
                    "cold": "score-cold",
                }.get(urgency, "score-cold")

                with st.expander(f"**{lead.get('business_name', 'Unknown')}** — Score: {score} ({urgency.upper()})"):
                    col_a, col_b = st.columns(2)
                    with col_a:
                        st.markdown(f"**Location:** {lead.get('location', 'N/A')}")
                        st.markdown(f"**Category:** {lead.get('category', 'N/A')}")
                        st.markdown(f"**Website:** {lead.get('website', 'No website') or 'No website'}")
                        st.markdown(f"**Phone:** {lead.get('phone', 'N/A')}")
                        st.markdown(f"**Email:** {lead.get('email', 'N/A')}")
                    with col_b:
                        st.markdown(f"**Design Quality:** {lead.get('design_quality', 'N/A')}/10")
                        st.markdown(f"**Mobile Score:** {lead.get('mobile_score', 'N/A')}/10")
                        st.markdown(f"**Strengths:** {lead.get('strengths', 'N/A')}")
                        st.markdown(f"**Key Gaps:** {lead.get('key_gaps_summary', 'N/A')}")

                    # Gap breakdown
                    st.markdown("**Gap Breakdown:**")
                    gaps_found = []
                    if lead.get("no_website"):
                        gaps_found.append("❌ No website")
                    if lead.get("not_mobile_friendly"):
                        gaps_found.append("❌ Not mobile-friendly")
                    if lead.get("no_ssl"):
                        gaps_found.append("❌ No SSL/HTTPS")
                    if lead.get("no_booking"):
                        gaps_found.append("❌ No booking system")
                    if lead.get("no_chatbot"):
                        gaps_found.append("❌ No chatbot")
                    if lead.get("outdated_design"):
                        gaps_found.append("❌ Outdated design")
                    if lead.get("no_social_media"):
                        gaps_found.append("❌ No social media")
                    if lead.get("missing_vertical_features"):
                        gaps_found.append(f"❌ Missing {VERTICAL} features")

                    for gap in gaps_found:
                        st.markdown(f"- {gap}")

        else:
            st.info("No leads match your filters. Try adjusting the filters.")

        if st.button("➡️ Continue to Outreach Generation"):
            st.session_state.current_step = 4
            st.rerun()

# ── Step 4: Outreach Generation ─────────────────────────────────────
elif st.session_state.current_step == 4:
    st.markdown('<div class="section-title">✉️ Step 4: Generate Outreach Messages</div>', unsafe_allow_html=True)

    if not st.session_state.scored_leads:
        st.warning("No scored leads yet. Please go back to Step 3.")
        if st.button("⬅️ Back to Scoring"):
            st.session_state.current_step = 3
            st.rerun()
    else:
        # Select leads for outreach
        st.markdown("### Select leads for outreach generation")
        st.markdown("💡 Tip: Focus on leads with score 60+ for best results.")

        scored = st.session_state.scored_leads
        scored.sort(key=lambda x: x.get("score", 0), reverse=True)

        # Get lead names for selection
        lead_names = [f"{l.get('business_name', '')} (Score: {l.get('score', 0)})" for l in scored]
        selected_indices = st.multiselect(
            "Choose leads (or leave empty for all):",
            options=range(len(scored)),
            format_func=lambda x: lead_names[x],
            default=[i for i, l in enumerate(scored) if l.get("urgency") in ("hot", "warm")],
        )

        # Tone selection
        st.markdown("### Message Tone")
        tone = st.selectbox(
            "Select tone for messages:",
            ["friendly-professional", "direct-business", "warm-casual"],
            help="Friendly-professional works best for most businesses"
        )

        if st.button("🤖 Generate Messages", type="primary"):
            leads_to_process = [scored[i] for i in selected_indices] if selected_indices else scored

            progress_bar = st.progress(0)
            status_text = st.empty()

            def update_outreach_progress(current, total, name):
                progress = current / total
                progress_bar.progress(progress)
                status_text.text(f"Generating: {name} ({current}/{total})")

            with st.spinner("Generating personalized messages..."):
                try:
                    generate_outreach_for_all(
                        leads_to_process,
                        progress_callback=update_outreach_progress,
                    )
                    st.session_state.outreach_generated = True
                    progress_bar.progress(1.0)
                    status_text.text("✅ Outreach messages generated!")
                    st.success(f"Generated messages for {len(leads_to_process)} leads!")
                except Exception as e:
                    st.error(f"Outreach generation failed: {str(e)}")

        # Show generated messages
        if st.session_state.outreach_generated and any(
            "whatsapp_message" in l for l in st.session_state.scored_leads
        ):
            st.markdown("### 📨 Generated Messages")

            for lead in scored:
                if "whatsapp_message" in lead:
                    with st.expander(f"📱 {lead.get('business_name', 'Unknown')} (Score: {lead.get('score', 0)})"):
                        st.markdown("**WhatsApp Message:**")
                        st.text_area(
                            "WhatsApp",
                            value=lead.get("whatsapp_message", ""),
                            height=150,
                            key=f"whatsapp_{lead.get('business_name', '')}",
                        )

                        st.markdown("**Email Subject:**")
                        st.text_input(
                            "Subject",
                            value=lead.get("email_subject", ""),
                            key=f"subject_{lead.get('business_name', '')}",
                        )

                        st.markdown("**Email Message:**")
                        st.text_area(
                            "Email",
                            value=lead.get("email_message", ""),
                            height=250,
                            key=f"email_{lead.get('business_name', '')}",
                        )

                        # Copy buttons
                        st.markdown("---")
                        st.markdown(f"**Contact:** Phone: {lead.get('phone', 'N/A')} | Email: {lead.get('email', 'N/A')}")

        if st.button("➡️ Continue to Export"):
            st.session_state.current_step = 5
            st.rerun()

# ── Step 5: Export ───────────────────────────────────────────────────
elif st.session_state.current_step == 5:
    st.markdown('<div class="section-title">📤 Step 5: Export Results</div>', unsafe_allow_html=True)

    if not st.session_state.scored_leads:
        st.warning("No data to export. Please complete the earlier steps first.")
    else:
        st.markdown("### Export your leads with all analysis and outreach messages")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("📊 Download as Excel", type="primary"):
                filepath = export_to_excel(st.session_state.scored_leads)
                if filepath:
                    st.success(f"Exported to: {filepath}")
                    with open(filepath, "rb") as f:
                        st.download_button(
                            label="⬇️ Download Excel",
                            data=f.read(),
                            file_name=Path(filepath).name,
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )

        with col2:
            if st.button("📄 Download as CSV", type="primary"):
                filepath = export_to_csv(st.session_state.scored_leads)
                if filepath:
                    st.success(f"Exported to: {filepath}")
                    with open(filepath, "rb") as f:
                        st.download_button(
                            label="⬇️ Download CSV",
                            data=f.read(),
                            file_name=Path(filepath).name,
                            mime="text/csv",
                        )

        st.markdown("---")
        st.markdown("### 📈 Summary")
        total = len(st.session_state.scored_leads)
        hot = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "hot")
        warm = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "warm")
        avg = sum(l.get("score", 0) for l in st.session_state.scored_leads) / total if total > 0 else 0

        st.markdown(f"| Metric | Value |")
        st.markdown(f"|--------|-------|")
        st.markdown(f"| Total Leads | {total} |")
        st.markdown(f"| Hot Leads (80-100) | {hot} |")
        st.markdown(f"| Warm Leads (60-79) | {warm} |")
        st.markdown(f"| Average Score | {avg:.1f} |")
        st.markdown(f"| Outreach Generated | {'Yes' if st.session_state.outreach_generated else 'No'} |")

        st.markdown("---")
        st.markdown("### 🔄 Start Over")
        if st.button("🗑️ Clear All Data & Start Fresh"):
            st.session_state.leads_df = None
            st.session_state.analyzed_leads = []
            st.session_state.scored_leads = []
            st.session_state.outreach_generated = False
            st.session_state.current_step = 1
            st.rerun()

        if st.button("⬅️ Back to Outreach"):
            st.session_state.current_step = 4
            st.rerun()
