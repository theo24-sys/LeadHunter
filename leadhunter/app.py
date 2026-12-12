"""
LeadHunter Dashboard — Streamlit App
A clean, modern dashboard for finding leads, analyzing websites,
scoring opportunities, and generating outreach messages.
"""

import streamlit as st
import streamlit_shadcn_ui as ui
import pandas as pd
from pathlib import Path
import sys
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
    GOOGLE_MAPS_API_KEY,
)
from modules.lead_finder import create_sample_leads
from modules.website_analyzer import analyze_all_leads
from modules.scoring import score_all_leads
from modules.outreach import build_mailto_uri, generate_outreach_for_all
from modules.exporter import export_to_excel, export_to_csv
from modules.data_platform import (
    PIPELINE_STATUSES,
    DataPlatform,
    business_key,
    reconcile_source_records,
)
from modules.osm_discovery import (
    ALL_BUSINESSES_CATEGORY,
    CATEGORY_TAGS,
    OSMDiscoveryClient,
    OSMDiscoveryError,
)
from modules.google_places_preview import (
    GooglePlacesPreviewClient,
    GooglePlacesPreviewError,
)
if sys.version_info >= (3, 11):
    from modules.overture_discovery import (
        OvertureDiscoveryClient,
        OvertureDiscoveryError,
    )

    OVERTURE_AVAILABLE = True
else:
    OVERTURE_AVAILABLE = False

    class OvertureDiscoveryError(RuntimeError):
        pass

from modules.kenya import KENYAN_COUNTIES

NAVIGATION_STEPS = (
    "1. Discovery & Ingestion",
    "2. Website Audit",
    "3. Lead Triage",
    "4. Outreach Studio",
    "5. History & Exports",
)


def _navigate_to_selected_step():
    st.session_state.current_step = NAVIGATION_STEPS.index(
        st.session_state.navigation_step
    ) + 1


# ── Page Config ──────────────────────────────────────────────────────
st.set_page_config(
    page_title="LeadHunter",
    page_icon=":material/travel_explore:",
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


@st.cache_data(ttl=24 * 60 * 60, max_entries=64)
def search_osm_county_cached(
    category,
    county,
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
    return client.search_county(category, county, result_limit)


@st.cache_data(ttl=24 * 60 * 60, max_entries=64)
def search_overture_cached(
    category,
    location,
    radius_km,
    result_limit,
    contact_email,
    nominatim_url,
):
    geocoder = OSMDiscoveryClient(
        contact_email=contact_email,
        nominatim_url=nominatim_url,
    )
    return OvertureDiscoveryClient(geocoder).search_businesses(
        category, location, radius_km, result_limit
    )


@st.cache_data(ttl=24 * 60 * 60, max_entries=64)
def search_overture_county_cached(
    category,
    county,
    result_limit,
    contact_email,
    nominatim_url,
):
    geocoder = OSMDiscoveryClient(
        contact_email=contact_email,
        nominatim_url=nominatim_url,
    )
    return OvertureDiscoveryClient(geocoder).search_county(
        category, county, result_limit
    )


def lead_identity(lead):
    source_id = lead.get("source_id")
    if source_id:
        source_name = str(lead.get("source_name") or "").casefold()
        if "overture" in source_name:
            provider = "overture"
        elif "foursquare" in source_name or "fsq" in source_name:
            provider = "foursquare"
        else:
            provider = "osm"
        return f"{provider}:{source_id}"
    return "|".join(
        str(lead.get(field) or "")
        for field in ("business_name", "county", "location", "category")
    ).casefold()


def set_current_leads(new_records, append):
    current = st.session_state.leads_df
    records = pd.DataFrame(new_records)
    if append and current is not None and not current.empty:
        records = pd.concat([current, records], ignore_index=True)
    st.session_state.leads_df = reconcile_source_records(records)
    st.session_state.analyzed_leads = []
    st.session_state.scored_leads = []
    st.session_state.outreach_generated = False
    st.session_state.outreach_selection = None


# ── Custom CSS ───────────────────────────────────────────────────────
st.markdown("""
<style>
    :root {
        --ink: #172d35;
        --muted: #61747a;
        --brand: #087c85;
        --brand-button: #087c85;
        --brand-button-hover: #06666e;
        --accent: #7bc8c2;
        --line: #d9e3e5;
        --surface: #ffffff;
        --surface-raised: #f0f5f5;
        --canvas: #f4f7f8;
    }

    .stApp {
        background: var(--canvas);
        color: var(--ink);
    }

    .block-container {
        max-width: 1280px;
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }

    [data-testid="stHeader"] {
        background: rgba(244, 247, 248, 0.96);
    }

    [data-testid="stSidebar"] {
        background: #edf2f3;
        border-right: 1px solid var(--line);
    }

    [data-testid="stSidebar"] > div:first-child {
        background: #edf2f3;
    }

    .dashboard-header {
        background:
            radial-gradient(circle at 86% 32%, rgba(123, 200, 194, 0.2), transparent 13rem),
            linear-gradient(115deg, #18333b 0%, #205962 60%, #167b80 100%);
        border: 1px solid rgba(190, 239, 234, 0.22);
        border-radius: 18px;
        box-shadow: 0 12px 30px rgba(28, 57, 63, 0.12);
        margin: 0 0 1.25rem;
        overflow: hidden;
        padding: 1.25rem 1.75rem;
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
        margin: 0.8rem 0 0;
        position: relative;
        text-transform: uppercase;
        z-index: 1;
    }

    .metric-card {
        background: var(--surface);
        border: 1px solid var(--line);
        border-radius: 14px;
        box-shadow: 0 4px 14px rgba(23, 45, 53, 0.05);
        min-height: 116px;
        padding: 1.2rem 1rem;
        text-align: center;
    }

    .metric-card:hover {
        border-color: #81b8b8;
        box-shadow: 0 8px 20px rgba(23, 45, 53, 0.09);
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
    }

    .stButton > button:hover {
        background: var(--brand-button-hover);
        border-color: var(--brand-button-hover);
        color: #ffffff;
        box-shadow: 0 4px 12px rgba(8, 124, 133, 0.2);
    }

    .stButton > button:focus-visible {
        box-shadow: 0 0 0 3px rgba(8, 125, 134, 0.28);
        outline: none;
    }

    [data-testid="stHeading"] {
        color: var(--ink);
        letter-spacing: -0.025em;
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

    [data-testid="stVerticalBlockBorderWrapper"] {
        background: var(--surface);
        border-radius: 14px;
        box-shadow: 0 4px 14px rgba(23, 45, 53, 0.045);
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

    @media (max-width: 640px) {
        .block-container {
            padding-left: 1rem;
            padding-right: 1rem;
        }

        .dashboard-header {
            padding: 1.1rem 1.25rem;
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

if "last_import_report" not in st.session_state:
    st.session_state.last_import_report = None

if "outreach_selection" not in st.session_state:
    st.session_state.outreach_selection = None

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
    st.markdown("### :material/settings: Settings")
    st.markdown(f"**Vertical:** {VERTICAL}")
    st.markdown(f"**Services:** {YOUR_SERVICES}")
    st.markdown(f"**Your Name:** {YOUR_NAME}")
    st.markdown(f"**Company:** {YOUR_COMPANY}")
    st.markdown("---")
    st.markdown("### :material/monitoring: Status")
    leads_loaded = (
        len(st.session_state.leads_df)
        if st.session_state.leads_df is not None
        else 0
    )
    with st.container(border=True):
        st.metric("Leads loaded", leads_loaded)

    if st.session_state.scored_leads:
        hot = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "hot")
        warm = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "warm")
        st.markdown(f"**Hot leads:** {hot}")
        st.markdown(f"**Warm leads:** {warm}")
    st.markdown("---")

    # Navigation
    st.markdown("### :material/near_me: Navigation")
    navigation_step = NAVIGATION_STEPS[st.session_state.current_step - 1]
    if st.session_state.get("navigation_step") != navigation_step:
        st.session_state.navigation_step = navigation_step
    st.radio(
        "Go to:",
        NAVIGATION_STEPS,
        label_visibility="collapsed",
        key="navigation_step",
        on_change=_navigate_to_selected_step,
    )

    st.markdown("---")
    st.markdown("### :material/lightbulb: Tips")
    st.markdown("- Start with **sample data** to test the system")
    st.markdown("- Focus on leads with **score 60+**")
    st.markdown("- Set deployment values in **Settings → Secrets**")
    st.markdown("- Choose an outreach tone in the Outreach Studio")

# ── Step 1: Load Leads ───────────────────────────────────────────────
if st.session_state.current_step == 1:
    st.header("Step 1: Load Your Leads", icon=":material/inbox:")

    tab_search, tab_upload, tab_sample, tab_manual = st.tabs([
        "Search online",
        "Upload CSV/Excel/Parquet",
        "Sample data",
        "Add manually",
    ])

    with tab_search:
        with st.container(border=True):
            st.caption(
                "Search one provider at a time. OpenStreetMap and Overture results can be "
                "added to your leads; Google Places is a temporary preview only."
            )
            discovery_source = st.radio(
                "Search provider",
                (
                    ["OpenStreetMap", "Overture Maps"]
                    if OVERTURE_AVAILABLE
                    else ["OpenStreetMap"]
                ) + ["Google Maps Places preview"],
                horizontal=True,
            )
            google_preview = discovery_source == "Google Maps Places preview"
            overture_search = discovery_source == "Overture Maps"
            if not OVERTURE_AVAILABLE:
                st.caption("Overture search requires Python 3.11 or later.")

            if google_preview:
                st.caption(
                    "Preview results are not saved, scored, imported, or exported. "
                    "Usage-based charges may apply under your Google Maps project; "
                    "Google Maps attribution is shown with the results."
                )
            elif overture_search:
                st.caption(
                    "Overture data is downloaded for the selected area and saved as leads. "
                    "Coverage and upstream attribution requirements vary by included source."
                )
                with st.expander("Overture coverage & attribution"):
                    st.caption(
                        "County searches are capped at 250 records; town searches use a "
                        "radius of up to 10 km. Results are not an exhaustive census."
                    )
                    st.caption(
                        "Source: [Overture Maps Foundation](https://overturemaps.org/). "
                        "Review [Overture attribution guidance]"
                        "(https://docs.overturemaps.org/attribution/) before reusing data."
                    )
            else:
                with st.expander("Data coverage & OpenStreetMap notes"):
                    st.caption(
                        "Coverage varies by region. County-wide results are capped at 250 "
                        "and are not an exhaustive census; shared public servers may time out."
                    )
                    st.caption(
                        "Map data © [OpenStreetMap contributors]"
                        "(https://www.openstreetmap.org/copyright), available under the ODbL."
                    )

            if google_preview:
                st.caption(
                    "Google Places content must not be copied into saved lead records or "
                    "exports. Use the preview only under Google's current terms."
                )
            else:
                scope_col, append_col = st.columns([1, 1])
                with scope_col:
                    search_mode = st.radio(
                        "Search scope",
                        ["County-wide", "Around a town"],
                        horizontal=True,
                    )
                with append_col:
                    append_discovered = st.checkbox(
                        "Add results to current lead list",
                        value=True,
                    )

            with st.form("online_search"):
                search_category = st.selectbox(
                    "Industry",
                    options=[ALL_BUSINESSES_CATEGORY, *sorted(CATEGORY_TAGS)],
                    format_func=lambda value: value.title(),
                )
                if google_preview:
                    search_location = st.text_input(
                        "Town, area, or county",
                        placeholder="e.g., Nakuru",
                        help="The selected industry and Kenya are added to your search.",
                    )
                    result_limit = st.number_input(
                        "Maximum preview results",
                        min_value=1,
                        max_value=20,
                        value=10,
                    )
                else:
                    if search_mode == "County-wide":
                        search_county = st.selectbox("County", KENYAN_COUNTIES)
                        result_limit = st.number_input(
                            "Maximum results for this county",
                            min_value=1,
                            max_value=250,
                            value=100,
                            help=(
                                "A safety cap for one county search. Results may be incomplete; "
                                "narrow the industry to improve coverage."
                            ),
                        )
                    else:
                        search_location = st.text_input(
                            "Town or area",
                            placeholder="e.g., Naivasha, Nakuru County",
                            help="Include the county and Kenya when a place name may be ambiguous.",
                        )
                        radius_km = st.slider(
                            "Search radius (km)",
                            min_value=1,
                            max_value=10,
                            value=5,
                        )
                        result_limit = st.number_input(
                            "Maximum businesses to load",
                            min_value=1,
                            max_value=50,
                            value=25,
                        )
                search_submitted = st.form_submit_button(
                    (
                        "Preview Google Places"
                        if google_preview
                        else "Search Overture Maps"
                        if overture_search
                        else "Search OpenStreetMap"
                    ),
                    type="primary",
                    icon=":material/search:",
                )

            if search_submitted:
                try:
                    if google_preview:
                        search_area = search_location.strip()
                        if not search_area:
                            raise ValueError("Enter a town, area, or county.")
                        category_query = (
                            "businesses"
                            if search_category == ALL_BUSINESSES_CATEGORY
                            else search_category
                        )
                        query = f"{category_query} in {search_area}, Kenya"
                        with st.spinner("Searching Google Places..."):
                            places = GooglePlacesPreviewClient(
                                GOOGLE_MAPS_API_KEY
                            ).search_text(query, int(result_limit))
                        if places:
                            st.caption("Google Maps")
                            st.dataframe(
                                pd.DataFrame(places),
                                use_container_width=True,
                                hide_index=True,
                                column_config={
                                    "Google Maps": st.column_config.LinkColumn(
                                        "Google Maps",
                                        display_text="Open",
                                    ),
                                },
                            )
                        else:
                            st.info("No places matched that search.")
                    else:
                        search_area = (
                            f"{search_county} County, Kenya"
                            if search_mode == "County-wide"
                            else search_location
                        )
                        provider_name = (
                            "Overture Maps" if overture_search else "OpenStreetMap"
                        )
                        with st.spinner(f"Searching {provider_name} for {search_area}..."):
                            if overture_search and search_mode == "County-wide":
                                discovered_df, raw_response, resolved_location = search_overture_county_cached(
                                    search_category,
                                    search_county,
                                    int(result_limit),
                                    OSM_CONTACT_EMAIL,
                                    NOMINATIM_URL,
                                )
                            elif overture_search:
                                discovered_df, raw_response, resolved_location = search_overture_cached(
                                    search_category,
                                    search_location,
                                    int(radius_km),
                                    int(result_limit),
                                    OSM_CONTACT_EMAIL,
                                    NOMINATIM_URL,
                                )
                            elif search_mode == "County-wide":
                                discovered_df, raw_response, resolved_location = search_osm_county_cached(
                                    search_category,
                                    search_county,
                                    int(result_limit),
                                    OSM_CONTACT_EMAIL,
                                    NOMINATIM_URL,
                                    OVERPASS_URL,
                                )
                            else:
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
                                source_name=(
                                    f"{'overture_maps' if overture_search else 'openstreetmap_overpass'}: "
                                    f"{search_category}, {resolved_location}"
                                ),
                                raw_payload=raw_response,
                            )

                        set_current_leads(
                            import_report["valid_records"],
                            append=append_discovered,
                        )
                        st.session_state.last_import_report = import_report

                        report_col1, report_col2, report_col3, report_col4 = st.columns(4)
                        report_col1.metric("Rows received", import_report["received"])
                        report_col2.metric("Accepted", import_report["accepted"])
                        report_col3.metric("Rejected", import_report["rejected"])
                        report_col4.metric("Duplicates", import_report["duplicates"])
                        if st.session_state.leads_df.empty:
                            st.info(f"No named businesses found in {resolved_location}.")
                        else:
                            st.success(
                                f"Current list: {len(st.session_state.leads_df)} records. "
                                f"Latest search area: {resolved_location}."
                            )
                            st.caption(
                                "Records are source-discovered, not independently verified. "
                                "Missing fields remain unknown."
                            )
                            st.dataframe(
                                st.session_state.leads_df,
                                use_container_width=True,
                                hide_index=True,
                            )
                except (
                    GooglePlacesPreviewError,
                    OSMDiscoveryError,
                    OvertureDiscoveryError,
                    ValueError,
                    OSError,
                ) as e:
                    st.error(f"Online search failed: {e}")

    with tab_upload:
        with st.container(border=True):
            st.markdown(
                "Upload CSV, Excel, or Parquet leads. Foursquare OS Places exports are "
                "supported (name, category labels, address/locality, and `fsq_place_id` "
                "are mapped automatically). Business name, category, and location are "
                "required; websites are optional."
            )
            append_uploaded = st.checkbox(
                "Add imported rows to the current lead list",
                value=True,
            )
            uploaded_file = st.file_uploader(
                "Choose a file",
                type=["csv", "xlsx", "xls", "parquet"],
                help=(
                    "Generic files should include business_name, category, and location. "
                    "Foursquare extracts may use name, fsq_category_labels, locality, "
                    "fsq_place_id, tel, and website."
                )
            )

            if uploaded_file is not None:
                try:
                    platform = DataPlatform(Path(__file__).parent)
                    temp_path = platform.data_dir / uploaded_file.name
                    temp_path.write_bytes(uploaded_file.read())
                    import_report = platform.import_file(temp_path)
                    set_current_leads(
                        import_report["valid_records"],
                        append=append_uploaded,
                    )
                    st.session_state.last_import_report = import_report
                    st.success(f"Loaded {len(st.session_state.leads_df)} leads successfully!")
                    st.caption(
                        "Imported records are discovered from the uploaded file and remain "
                        "unverified unless independently checked."
                    )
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
        with st.container(border=True):
            st.markdown("Load fictional businesses to explore the workflow without importing real data.")
            if st.button("Load Sample Data", type="primary", icon=":material/science:"):
                st.session_state.leads_df = create_sample_leads()
                st.session_state.last_import_report = None
                st.session_state.analyzed_leads = []
                st.session_state.scored_leads = []
                st.session_state.outreach_generated = False
                st.session_state.outreach_selection = None
                st.success(f"Loaded {len(st.session_state.leads_df)} sample leads!")
                st.dataframe(st.session_state.leads_df, use_container_width=True)

    with tab_manual:
        with st.container(border=True):
            st.markdown("Add a lead manually. It will be added to your current list.")
            with st.form("manual_lead"):
                col1, col2 = st.columns(2)
                with col1:
                    name = st.text_input("Business Name *")
                    website = st.text_input("Website URL")
                    category = st.text_input("Category *", placeholder="e.g., school, clinic, restaurant")
                with col2:
                    location = st.text_input("Location *")
                    county_choice = st.selectbox("County (optional)", ["Not specified", *KENYAN_COUNTIES])
                    phone = st.text_input("Phone")
                    email = st.text_input("Email")

                submitted = st.form_submit_button(
                    "Add Lead",
                    type="primary",
                    icon=":material/add:",
                )
                if submitted:
                    if name and category and location:
                        new_lead = pd.DataFrame([{
                            "business_name": name,
                            "website": website,
                            "category": category,
                            "location": location,
                            "county": "" if county_choice == "Not specified" else county_choice,
                            "phone": phone,
                            "email": email,
                            "rating": "",
                            "review_count": "",
                            "address": "",
                            "google_business_url": "",
                            "source_name": "Manual entry",
                            "discovery_status": "unverified",
                            "verification_status": "unverified",
                            "website_verification_status": "unverified",
                        }])
                        set_current_leads(new_lead.to_dict("records"), append=True)
                        st.session_state.last_import_report = None
                        st.success(f"Added '{name}' to your leads!")
                    else:
                        st.error("Please fill in all required fields (marked with *)")

    # Show current leads
    if st.session_state.leads_df is not None and len(st.session_state.leads_df) > 0:
        st.markdown(f"### Current Lead List ({len(st.session_state.leads_df)} leads)")
        st.dataframe(st.session_state.leads_df, use_container_width=True)

        if st.button("Continue to Analysis", type="primary", icon=":material/arrow_forward:"):
            st.session_state.current_step = 2
            st.rerun()

# ── Step 2: Analyze ──────────────────────────────────────────────────
elif st.session_state.current_step == 2:
    st.header("Step 2: Analyze Websites", icon=":material/travel_explore:")

    if st.session_state.leads_df is None or len(st.session_state.leads_df) == 0:
        st.warning("No leads loaded. Please go back to Step 1 and load some leads first.")
        if st.button("Back to Load Leads", icon=":material/arrow_back:"):
            st.session_state.current_step = 1
            st.rerun()
    else:
        st.markdown(f"Ready to analyze **{len(st.session_state.leads_df)}** leads. The system will:")
        st.markdown("1. Check public websites using bounded HTTP requests")
        st.markdown("2. Extract page content and technical signals")
        st.markdown("3. Use AI (Groq/Llama 3.1 70B) to identify gaps and opportunities")

        st.info("Each lead takes about 5-10 seconds to analyze. For 10 leads, expect about 1-2 minutes.")

        if st.button("Start Analysis", type="primary", icon=":material/analytics:"):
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
                    status_text.text("Analysis complete.")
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

        if st.button("Continue to Scoring", icon=":material/arrow_forward:"):
            st.session_state.current_step = 3
            st.rerun()

# ── Step 3: Review & Score ───────────────────────────────────────────
elif st.session_state.current_step == 3:
    st.header("Step 3: Review & Score Leads", icon=":material/leaderboard:")

    if not st.session_state.analyzed_leads:
        st.warning("No analysis results yet. Please go back to Step 2 and run the analysis.")
        if st.button("Back to Analysis", icon=":material/arrow_back:"):
            st.session_state.current_step = 2
            st.rerun()
    else:
        if not st.session_state.scored_leads:
            st.session_state.scored_leads = score_all_leads(
                st.session_state.analyzed_leads,
                st.session_state.leads_df,
            )

        scored = st.session_state.scored_leads
        pipeline_platform = DataPlatform(Path(__file__).parent)
        pipeline_leads = [
            {**lead, "lead_key": business_key(lead)}
            for lead in scored
        ]
        pipeline_statuses = pipeline_platform.ensure_pipeline_leads(pipeline_leads)
        for lead in scored:
            lead["pipeline_status"] = pipeline_statuses[business_key(lead)]

        total = len(scored)
        hot = sum(1 for l in scored if l.get("urgency") == "hot")
        scored_scores = [lead["score"] for lead in scored if lead.get("score") is not None]
        avg_score = sum(scored_scores) / len(scored_scores) if scored_scores else None
        no_website_listed = sum(1 for lead in scored if not lead.get("website"))
        import_report = st.session_state.last_import_report or {}
        report_delta = (
            f"+{import_report.get('accepted', 0)} import accepted / "
            f"-{import_report.get('rejected', 0)} rejected"
            if import_report
            else None
        )
        metric_columns = st.columns(4)
        with metric_columns[0]:
            ui.metric_card(
                "Valid leads",
                total,
                description="Loaded and available for review",
                delta=report_delta,
            )
        with metric_columns[1]:
            ui.metric_card(
                "High opportunity",
                hot,
                description="Score 80–100",
            )
        with metric_columns[2]:
            ui.metric_card(
                "No website listed",
                no_website_listed,
                description="Source omitted a URL; not proof no site exists",
            )
        with metric_columns[3]:
            ui.metric_card(
                "Average signal score",
                f"{avg_score:.0f}/100" if avg_score is not None else "N/A",
                description=f"Based on {len(scored_scores)} scannable websites",
            )

        st.caption(
            "Scores summarize scan signals for triage; they are not verified facts about "
            "a business. A missing source field stays unknown."
        )
        st.markdown("### :material/filter_list: Filter Leads")
        categories = sorted({str(lead.get("category") or "") for lead in scored if lead.get("category")})
        filter_col1, filter_col2, filter_col3, filter_col4, filter_col5 = st.columns(5)
        with filter_col1:
            min_score = st.slider("Minimum Score", 0, 100, 0)
        with filter_col2:
            urgency_filter = st.multiselect(
                "Urgency Level",
                ["hot", "warm", "lukewarm", "cold", "unknown"],
                default=["hot", "warm", "lukewarm", "cold", "unknown"],
            )
        with filter_col3:
            category_filter = st.multiselect(
                "Industry",
                categories,
                default=categories,
            )
        with filter_col4:
            county_filter = st.multiselect(
                "County",
                ["County not recorded", *KENYAN_COUNTIES],
                default=["County not recorded", *KENYAN_COUNTIES],
            )
        with filter_col5:
            pipeline_status_filter = st.multiselect(
                "Pipeline stage",
                PIPELINE_STATUSES,
                default=list(PIPELINE_STATUSES),
            )

        filtered = [
            l for l in scored
            if (
                (l.get("score") is not None and l["score"] >= min_score)
                or (l.get("score") is None and min_score == 0)
            )
            and l.get("urgency") in urgency_filter
            and l.get("category") in category_filter
            and (l.get("county") or "County not recorded") in county_filter
            and l.get("pipeline_status", "New") in pipeline_status_filter
        ]
        filtered.sort(
            key=lambda lead: (
                lead.get("score") is not None,
                lead.get("score") if lead.get("score") is not None else -1,
            ),
            reverse=True,
        )

        if filtered:
            display_rows = []
            for lead in filtered:
                row = {
                    "Business": lead.get("business_name", ""),
                    "Industry": lead.get("category", ""),
                    "County": lead.get("county") or "Not recorded",
                    "Location": lead.get("location", ""),
                    "Pipeline stage": lead.get("pipeline_status", "New"),
                    "Opportunity score": lead.get("score"),
                    "Website": lead.get("website", ""),
                    "Lead key": lead_identity(lead),
                }
                display_rows.append(row)
            display_df = pd.DataFrame(display_rows)

            master, detail = st.columns([1.45, 1])
            with master:
                st.markdown("### Lead list")
                st.caption("Select a row to inspect its evidence and scoring details.")
                table_event = st.dataframe(
                    display_df,
                    use_container_width=True,
                    height=520,
                    hide_index=True,
                    on_select="rerun",
                    selection_mode="single-row",
                    column_config={
                        "Opportunity score": st.column_config.ProgressColumn(
                            "Opportunity score",
                            min_value=0,
                            max_value=100,
                            format="%d",
                        ),
                        "Website": st.column_config.LinkColumn(
                            "Website",
                            display_text="Open",
                        ),
                        "Lead key": None,
                    },
                    key="lead_triage_table",
                )
            selected_rows = table_event.selection.rows
            selected_lead = filtered[selected_rows[0]] if selected_rows else filtered[0]
            with detail:
                st.markdown("### Lead inspector")
                ui.card(
                    title=selected_lead.get("business_name") or "Unnamed listing",
                    description=(
                        f"{selected_lead.get('category') or 'Industry unknown'} · "
                        f"{selected_lead.get('county') or 'County not recorded'}"
                    ),
                    content=selected_lead.get("location") or "Location not recorded",
                )
                selected_pipeline_key = business_key(selected_lead)
                current_pipeline_status = pipeline_statuses[selected_pipeline_key]
                with st.form(f"pipeline-status-{selected_pipeline_key}"):
                    selected_pipeline_status = st.selectbox(
                        "Pipeline stage",
                        PIPELINE_STATUSES,
                        index=PIPELINE_STATUSES.index(current_pipeline_status),
                        help=(
                            "Accepted means the client accepted your proposal. "
                            "In progress means project work has started."
                        ),
                    )
                    status_saved = st.form_submit_button(
                        "Save pipeline status",
                        icon=":material/save:",
                    )
                    if status_saved:
                        pipeline_platform.update_pipeline_status(
                            {
                                **selected_lead,
                                "lead_key": selected_pipeline_key,
                            },
                            selected_pipeline_status,
                        )
                        pipeline_statuses[selected_pipeline_key] = selected_pipeline_status
                        selected_lead["pipeline_status"] = selected_pipeline_status
                        st.success("Pipeline status saved.")
                ui.badge(
                    f"Discovery: {selected_lead.get('discovery_status', 'unverified')}"
                )
                ui.badge(
                    f"Record: {selected_lead.get('verification_status', 'unverified')}"
                )
                ui.badge(
                    "Website: "
                    f"{selected_lead.get('website_verification_status', 'unverified')}"
                )
                if selected_lead.get("conflicting_fields"):
                    ui.badge(
                        f"Conflicting fields: {selected_lead['conflicting_fields']}"
                    )
                st.caption(
                    f"Source: {selected_lead.get('source_name') or 'Not recorded'}"
                )
                if selected_lead.get("source_url"):
                    st.link_button(
                        "Open source listing",
                        selected_lead["source_url"],
                        icon=":material/open_in_new:",
                    )

                st.markdown("**Website evidence summary**")
                st.write(
                    selected_lead.get("key_gaps_summary")
                    or "No website evidence has been collected."
                )
                if selected_lead.get("strengths"):
                    st.caption(selected_lead["strengths"])
                analysis = selected_lead.get("analysis_raw") or {}
                if analysis.get("ai_explanation"):
                    ui.card(
                        title="AI explanation",
                        description="Generated from the scan; not an independently verified fact",
                        content=analysis["ai_explanation"],
                    )

                st.markdown("**Scoring signals**")
                breakdown = selected_lead.get("scoring_breakdown", {})
                active_signals = [
                    {
                        "Signal": key.replace("_", " ").title(),
                        "Points": details.get("points", 0),
                        "Maximum": details.get("max_points", 0),
                    }
                    for key, details in breakdown.items()
                    if details.get("points", 0)
                ]
                if active_signals:
                    st.dataframe(
                        pd.DataFrame(active_signals),
                        use_container_width=True,
                        hide_index=True,
                    )
                else:
                    st.caption("No positive scoring signals were detected.")

                selected_identity = lead_identity(selected_lead)
                if ui.button(
                    "Generate outreach",
                    key=f"quick-outreach-{selected_identity}",
                    variant="default",
                    width="stretch",
                ):
                    st.session_state.outreach_selection = [selected_identity]
                    st.session_state.current_step = 4
                    st.rerun()
        else:
            st.info("No leads match your filters. Try adjusting the filters.")

        if st.button("Continue to Outreach Generation", icon=":material/arrow_forward:"):
            st.session_state.current_step = 4
            st.rerun()

# ── Step 4: Outreach Generation ─────────────────────────────────────
elif st.session_state.current_step == 4:
    st.header("Step 4: Generate Outreach Messages", icon=":material/mail:")

    if not st.session_state.scored_leads:
        st.warning("No scored leads yet. Please go back to Step 3.")
        if st.button("Back to Scoring", icon=":material/arrow_back:"):
            st.session_state.current_step = 3
            st.rerun()
    else:
        st.markdown("### Outreach Studio")
        st.caption("Select high-opportunity records, review the evidence, then edit every draft before use.")

        scored = st.session_state.scored_leads
        scored.sort(
            key=lambda lead: lead.get("score") if lead.get("score") is not None else -1,
            reverse=True,
        )
        leads_by_identity = {lead_identity(lead): lead for lead in scored}
        if st.session_state.outreach_selection is None:
            st.session_state.outreach_selection = [
                lead_identity(lead)
                for lead in scored
                if lead.get("urgency") in ("hot", "warm")
            ]
        available_selection = [
            identity
            for identity in st.session_state.outreach_selection
            if identity in leads_by_identity
        ]
        st.session_state.outreach_selection = available_selection
        selected_keys = st.multiselect(
            "Leads to draft for",
            options=list(leads_by_identity),
            format_func=lambda identity: (
                f"{leads_by_identity[identity].get('business_name', 'Unknown')} "
                f"(score "
                f"{leads_by_identity[identity].get('score') if leads_by_identity[identity].get('score') is not None else 'not scored'})"
            ),
            key="outreach_selection",
        )

        # Tone selection
        st.markdown("### Message Tone")
        tone = st.selectbox(
            "Select tone for messages:",
            ["friendly-professional", "direct-business", "warm-casual"],
            help="Friendly-professional works best for most businesses"
        )

        if st.button(
            "Generate Messages",
            type="primary",
            icon=":material/auto_awesome:",
            disabled=not selected_keys,
        ):
            leads_to_process = [
                leads_by_identity[identity]
                for identity in selected_keys
                if identity in leads_by_identity
            ]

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
                        tone=tone,
                    )
                    st.session_state.outreach_generated = True
                    progress_bar.progress(1.0)
                    status_text.text("Outreach messages generated.")
                    st.success(f"Generated messages for {len(leads_to_process)} leads!")
                except Exception as e:
                    st.error(f"Outreach generation failed: {str(e)}")

        # Show generated messages
        if st.session_state.outreach_generated and any(
            "whatsapp_message" in l for l in st.session_state.scored_leads
        ):
            st.markdown("### :material/mark_email_read: Generated Messages")

            for lead in scored:
                if "whatsapp_message" in lead:
                    score_label = lead.get("score")
                    score_text = f"{score_label}/100" if score_label is not None else "not scored"
                    with st.expander(f"{lead.get('business_name', 'Unknown')} (Score: {score_text})"):
                        if lead.get("key_gaps_summary"):
                            st.caption(f"Observed signals: {lead['key_gaps_summary']}")
                        whatsapp_col, email_col = st.columns(2)
                        lead_key = lead_identity(lead)
                        with whatsapp_col:
                            ui.card(
                                title="WhatsApp draft",
                                description="Review and edit before sending",
                                key=f"whatsapp-draft-card-{lead_key}",
                            )
                            st.text_area(
                                "WhatsApp message",
                                value=lead.get("whatsapp_message", ""),
                                height=180,
                                key=f"whatsapp_{lead_key}",
                            )
                        with email_col:
                            ui.card(
                                title="Email draft",
                                description="Review and edit before sending",
                                key=f"email-draft-card-{lead_key}",
                            )
                            st.caption(
                                "Draft only. Open it in your default mail app to review and "
                                "send; LeadHunter does not send it."
                            )
                            st.text_input(
                                "To",
                                value=lead.get("email", ""),
                                key=f"recipient_{lead_key}",
                            )
                            st.text_input(
                                "Subject",
                                value=lead.get("email_subject", ""),
                                key=f"subject_{lead_key}",
                            )
                            st.text_area(
                                "Email message",
                                value=lead.get("email_message", ""),
                                height=220,
                                key=f"email_{lead_key}",
                            )
                            st.link_button(
                                "Open in mail app",
                                build_mailto_uri(
                                    st.session_state.get(
                                        f"recipient_{lead_key}",
                                        lead.get("email", ""),
                                    ),
                                    st.session_state.get(
                                        f"subject_{lead_key}",
                                        lead.get("email_subject", ""),
                                    ),
                                    st.session_state.get(
                                        f"email_{lead_key}",
                                        lead.get("email_message", ""),
                                    ),
                                ),
                                key=f"open-email-{lead_key}",
                                icon=":material/mail:",
                                help=(
                                    "Opens an editable draft in the default mail handler. "
                                    "You still need to review and send it."
                                ),
                            )
                        st.caption(
                            f"Contact details (source-provided): "
                            f"{lead.get('phone') or 'No phone listed'} · "
                            f"{lead.get('email') or 'No email listed'}"
                        )

        if st.button("Continue to Export", icon=":material/arrow_forward:"):
            st.session_state.current_step = 5
            st.rerun()

# ── Step 5: Export ───────────────────────────────────────────────────
elif st.session_state.current_step == 5:
    st.header("Step 5: Pipeline History & Exports", icon=":material/download:")

    if not st.session_state.scored_leads:
        st.warning("No data to export. Please complete the earlier steps first.")
    else:
        st.markdown("### Export your leads with all analysis and outreach messages")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("Prepare Excel Export", type="primary", icon=":material/table_view:"):
                filepath = export_to_excel(st.session_state.scored_leads)
                if filepath:
                    st.success(f"Exported to: {filepath}")
                    with open(filepath, "rb") as f:
                        st.download_button(
                            label="Download Excel",
                            data=f.read(),
                            file_name=Path(filepath).name,
                            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                            icon=":material/download:",
                        )

        with col2:
            if st.button("Prepare CSV Export", type="primary", icon=":material/description:"):
                filepath = export_to_csv(st.session_state.scored_leads)
                if filepath:
                    st.success(f"Exported to: {filepath}")
                    with open(filepath, "rb") as f:
                        st.download_button(
                            label="Download CSV",
                            data=f.read(),
                            file_name=Path(filepath).name,
                            mime="text/csv",
                            icon=":material/download:",
                        )

        st.markdown("---")
        st.markdown("### :material/monitoring: Summary")
        total = len(st.session_state.scored_leads)
        hot = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "hot")
        warm = sum(1 for l in st.session_state.scored_leads if l.get("urgency") == "warm")
        export_scores = [
            lead["score"]
            for lead in st.session_state.scored_leads
            if lead.get("score") is not None
        ]
        avg = sum(export_scores) / len(export_scores) if export_scores else None

        st.markdown(f"| Metric | Value |")
        st.markdown(f"|--------|-------|")
        st.markdown(f"| Total Leads | {total} |")
        st.markdown(f"| Hot Leads (80-100) | {hot} |")
        st.markdown(f"| Warm Leads (60-79) | {warm} |")
        st.markdown(f"| Average Score | {avg:.1f} |" if avg is not None else "| Average Score | N/A |")
        st.markdown(f"| Outreach Generated | {'Yes' if st.session_state.outreach_generated else 'No'} |")

        st.markdown("---")
        st.markdown("### Start Over")
        if st.button("Clear All Data & Start Fresh", icon=":material/delete_outline:"):
            st.session_state.leads_df = None
            st.session_state.analyzed_leads = []
            st.session_state.scored_leads = []
            st.session_state.outreach_generated = False
            st.session_state.last_import_report = None
            st.session_state.outreach_selection = None
            st.session_state.current_step = 1
            st.rerun()

        if st.button("Back to Outreach", icon=":material/arrow_back:"):
            st.session_state.current_step = 4
            st.rerun()

    st.markdown("### Pipeline analytics")
    try:
        pipeline_platform = DataPlatform(Path(__file__).parent)
        pipeline_records = pipeline_platform.list_pipeline_leads(limit=200)
        st.caption(
            "Update a lead's stage in the table or Lead Triage. Showing up to 200 "
            "most recently updated leads."
        )
        if pipeline_records:
            stage_filter = st.multiselect(
                "Show pipeline stages",
                PIPELINE_STATUSES,
                default=list(PIPELINE_STATUSES),
                key="pipeline_analytics_filter",
            )
            visible_records = [
                record for record in pipeline_records
                if record["status"] in stage_filter
            ]
            if visible_records:
                original_statuses = {
                    record["lead_key"]: record["status"]
                    for record in visible_records
                }
                edited_records = st.data_editor(
                    pd.DataFrame(visible_records),
                    hide_index=True,
                    use_container_width=True,
                    disabled=[
                        "lead_key",
                        "business_name",
                        "category",
                        "county",
                        "location",
                        "phone",
                        "email",
                        "website",
                        "updated_at",
                    ],
                    column_config={
                        "lead_key": None,
                        "business_name": "Business",
                        "category": "Industry",
                        "county": "County",
                        "status": st.column_config.SelectboxColumn(
                            "Pipeline stage",
                            options=PIPELINE_STATUSES,
                            required=True,
                        ),
                        "updated_at": "Last updated (UTC)",
                    },
                    key="pipeline_records_editor",
                )
                if st.button(
                    "Save stage changes",
                    icon=":material/save:",
                    key="save_pipeline_changes",
                ):
                    changed = 0
                    for record in edited_records.to_dict("records"):
                        if record["status"] != original_statuses[record["lead_key"]]:
                            pipeline_platform.update_pipeline_status(
                                record,
                                record["status"],
                            )
                            changed += 1
                    if changed:
                        st.success(f"Saved {changed} pipeline stage update(s).")
                    else:
                        st.info("No pipeline stage changes to save.")
            else:
                st.caption("No tracked leads match the selected stages.")
        else:
            st.caption("Tracked leads appear here after you review them in Lead Triage.")

        status_counts = pipeline_platform.pipeline_status_counts()
        analytics_columns = st.columns(4)
        for index, status in enumerate(PIPELINE_STATUSES):
            with analytics_columns[index % len(analytics_columns)]:
                ui.metric_card(
                    status,
                    status_counts[status],
                    description="Tracked leads",
                )
        st.caption(
            "Counts include leads first reviewed in Lead Triage and statuses saved across sessions."
        )

        st.markdown("### Recent import history")
        history = pipeline_platform.list_import_runs(limit=20)
        if history:
            st.dataframe(
                pd.DataFrame(history),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.caption("No imports have been recorded yet.")
    except Exception as exc:
        st.error(f"Could not load pipeline analytics or history: {exc}")
