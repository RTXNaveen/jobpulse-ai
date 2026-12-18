import os
import json
import tempfile
from datetime import datetime

APPLIED_FILE = "applied_jobs.json"

def load_applied_jobs() -> dict:
    if os.path.exists(APPLIED_FILE):
        try:
            with open(APPLIED_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_applied_jobs(data: dict):
    with open(APPLIED_FILE, "w") as f:
        json.dump(data, f, indent=2)
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from pypdf import PdfReader
from pydantic import BaseModel
from google import genai
from google.genai import types
from jobspy import scrape_jobs

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)

st.set_page_config(page_title="AI Resume Job Finder", page_icon="🔍", layout="wide")
st.title("🔍 AI Resume-to-Job Finder")
st.caption("Upload your resume, filter by city, radius, internships, experience, and salary.")

class ResumeProfile(BaseModel):
    target_role: str
    top_skills: list[str]
    summary: str

def read_resume(pdf_path: str) -> str:
    reader = PdfReader(pdf_path)
    return "\n".join(page.extract_text() or "" for page in reader.pages)

def analyze_resume(resume_text: str, job_type_label: str, experience_label: str) -> ResumeProfile:
    prompt = f"""
    Analyze this resume and extract:
    1. target_role: The single best job search query tailored to:
       - Preferred Job Type: {job_type_label}
       - Experience Level: {experience_label}
       (Example: if Internship is selected, output something like "Software Engineer Intern" or "AI Intern". If Fresher is selected, output something like "Junior Software Engineer" or "Entry Level Python Developer". Keep it short: 2-4 words.)
    2. top_skills: Top 6 technical skills.
    3. summary: A 1-sentence candidate pitch.

    RESUME:
    {resume_text}
    """
    import time
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
    last_err = None
    for attempt in range(3):
        for model_name in models_to_try:
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=ResumeProfile,
                    ),
                )
                return ResumeProfile.model_validate_json(response.text)
            except Exception as e:
                last_err = e
                time.sleep(2)
    raise last_err

def estimate_annual_lpa(row):
    max_amt = row.get("max_amount")
    min_amt = row.get("min_amount")
    val = max_amt if pd.notna(max_amt) else (min_amt if pd.notna(min_amt) else None)
    if val is None:
        return None
    try:
        val = float(val)
    except (ValueError, TypeError):
        return None
    interval = str(row.get("interval", "")).lower()
    if "month" in interval:
        annual = val * 12
    elif "week" in interval:
        annual = val * 52
    elif "hour" in interval:
        annual = val * 2080
    else:
        annual = val
    return annual / 100000.0

def format_salary(row):
    min_amt = row.get("min_amount")
    max_amt = row.get("max_amount")
    interval = row.get("interval")
    currency = row.get("currency") if pd.notna(row.get("currency")) else "INR"
    if pd.isna(min_amt) and pd.isna(max_amt):
        return "Salary not disclosed"
    parts = []
    if pd.notna(min_amt):
        parts.append(f"{int(float(min_amt)):,}")
    if pd.notna(max_amt) and max_amt != min_amt:
        parts.append(f"{int(float(max_amt)):,}")
    amt_str = " – ".join(parts)
    int_str = f" / {interval}" if pd.notna(interval) else ""
    return f"{currency} {amt_str}{int_str}"

# --- Sidebar Filters ---
with st.sidebar:
    st.header("📍 Location & Radius")
    preset_cities = [
        "Kochi, Kerala",
        "Thiruvananthapuram, Kerala",
        "Kottayam, Kerala",
        "Bengaluru, Karnataka",
        "Chennai, Tamil Nadu",
        "Hyderabad, Telangana",
        "Pune, Maharashtra",
        "Mumbai, Maharashtra",
    ]
    selected_cities = st.multiselect(
        "Select Cities",
        options=preset_cities,
        default=["Kochi, Kerala", "Bengaluru, Karnataka"],
    )
    custom_cities_input = st.text_input(
        "Add Custom Cities (comma-separated)",
        placeholder="e.g. Kozhikode, Coimbatore",
    )
    distance_km = st.slider("Search Radius (km)", min_value=5, max_value=200, value=25, step=5)

    st.divider()
    st.header("🎯 Role, Experience & Salary")
    job_type_map = {
        "Any": None,
        "Internship": "internship",
        "Full-time": "fulltime",
        "Part-time": "parttime",
        "Contract": "contract",
    }
    job_type_choice = st.selectbox("Job Type / Internships", list(job_type_map.keys()))

    experience_choice = st.selectbox(
        "Experience Level",
        [
            "Any",
            "Fresher / 0–1 years",
            "Junior / 1–3 years",
            "Mid-Level / 3–5 years",
            "Senior / 5+ years",
        ],
    )

    min_salary_lpa = st.slider(
        "Minimum Salary (₹ LPA)",
        min_value=0.0,
        max_value=30.0,
        value=0.0,
        step=0.5,
        help="Filters results based on listed pay (0 = no minimum).",
    )
    include_undisclosed = st.checkbox("Include jobs with undisclosed salary", value=True)
    hide_applied = st.checkbox("Hide already applied jobs", value=False)
    selected_sites = st.multiselect(
        "Job Boards",
        options=["linkedin", "indeed", "google", "glassdoor"],
        default=["linkedin", "indeed"],
    )

# Combine preset + custom cities
cities_to_search = list(selected_cities)
if custom_cities_input.strip():
    cities_to_search.extend([c.strip() for c in custom_cities_input.split(",") if c.strip()])

# --- Main UI ---
uploaded_file = st.file_uploader("Upload your Resume (PDF)", type=["pdf"])

if uploaded_file and st.button("🔍 Find Matching Jobs", type="primary", use_container_width=True):
    if not cities_to_search:
        st.warning("Please select or enter at least one city in the sidebar.")
    else:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(uploaded_file.getbuffer())
            tmp_pdf_path = tmp.name

        try:
            with st.status("Analyzing resume & searching live jobs...", expanded=True) as status:
                st.write("📄 Extracting text from your resume...")
                resume_text = read_resume(tmp_pdf_path)

                st.write("🧠 Matching your resume to the selected filters with Gemini...")
                profile = analyze_resume(resume_text, job_type_choice, experience_choice)
                st.session_state.profile = profile
                st.write(f"🎯 Search Query: **{profile.target_role}** ({job_type_choice} | {experience_choice})")

                distance_miles = max(1, int(round(distance_km * 0.621371)))
                all_jobs = []

                for city in cities_to_search:
                    st.write(f"🌐 Searching **{city}** within **{distance_km} km**...")
                    try:
                        scrape_kwargs = {
                            "site_name": selected_sites if selected_sites else ["linkedin", "indeed"],
                            "search_term": profile.target_role,
                            "location": city,
                            "distance": distance_miles,
                            "results_wanted": 25 if "linkedin" in selected_sites else 100,
                            "country_indeed": "India",
                        }
                        if job_type_map[job_type_choice]:
                            scrape_kwargs["job_type"] = job_type_map[job_type_choice]

                        df = scrape_jobs(**scrape_kwargs)
                        if df is not None and not df.empty:
                            df["searched_city"] = city
                            all_jobs.append(df)
                    except Exception as e:
                        st.write(f"⚠️ Skipped {city}: {e}")

                if all_jobs:
                    combined = pd.concat(all_jobs, ignore_index=True)
                    if "job_url" in combined.columns:
                        combined = combined.drop_duplicates(subset=["job_url"])
                    combined["estimated_lpa"] = combined.apply(estimate_annual_lpa, axis=1)
                    st.session_state.jobs = combined
                    status.update(label=f"✅ Found {len(combined)} live jobs!", state="complete")
                else:
                    st.session_state.jobs = pd.DataFrame()
                    status.update(label="No jobs found. Try widening the km radius or changing Job Type.", state="complete")
        finally:
            if os.path.exists(tmp_pdf_path):
                os.remove(tmp_pdf_path)

# --- Display Results ---
if "profile" in st.session_state and st.session_state.profile:
    p = st.session_state.profile
    st.info(f"**Search Query Used:** {p.target_role} | **Top Skills:** {', '.join(p.top_skills)}")

if "jobs" in st.session_state and st.session_state.jobs is not None and not st.session_state.jobs.empty:
    filtered_df = st.session_state.jobs.copy()

    # Apply live Salary filter
    if min_salary_lpa > 0:
        if include_undisclosed:
            filtered_df = filtered_df[
                filtered_df["estimated_lpa"].isna() | (filtered_df["estimated_lpa"] >= min_salary_lpa)
            ]
        else:
            filtered_df = filtered_df[
                filtered_df["estimated_lpa"].notna() & (filtered_df["estimated_lpa"] >= min_salary_lpa)
            ]
    elif not include_undisclosed:
        filtered_df = filtered_df[filtered_df["estimated_lpa"].notna()]

    applied_jobs = load_applied_jobs()
    if hide_applied and applied_jobs:
        def _is_not_applied(r):
            d = r.get("job_url_direct")
            u = d if isinstance(d, str) and d.startswith("http") else r.get("job_url")
            return u not in applied_jobs
        filtered_df = filtered_df[filtered_df.apply(_is_not_applied, axis=1)]

    st.subheader(f"Live Matching Jobs ({len(filtered_df)})")

    if filtered_df.empty:
        st.warning("No jobs match the current salary filter. Try lowering the Minimum Salary slider or enabling 'Include jobs with undisclosed salary'.")
    else:
        for idx, row in filtered_df.iterrows():
            with st.container(border=True):
                col1, col2 = st.columns([4, 1])
                with col1:
                    st.markdown(f"### {row.get('title', 'Untitled Role')}")
                    j_type = row.get("job_type")
                    type_badge = f" • 🏷️ {j_type}" if pd.notna(j_type) and str(j_type).strip() else ""
                    salary_text = format_salary(row)
                    st.write(
                        f"🏢 **{row.get('company', 'Unknown')}** • "
                        f"📍 {row.get('location', row.get('searched_city', ''))}"
                        f"{type_badge} • 🔗 {row.get('site', '')}"
                    )
                    st.caption(f"💰 {salary_text}")
                with col2:
                    direct = row.get("job_url_direct")
                    url = direct if isinstance(direct, str) and direct.startswith("http") else row.get("job_url")
                    if isinstance(url, str) and url.startswith("http"):
                        st.link_button("Apply Now ↗", url, type="primary", use_container_width=True)
                        if url in applied_jobs:
                            st.success("✅ Applied")
                        else:
                            if st.button("Mark Applied", key=f"mark_{idx}", use_container_width=True):
                                applied_jobs[url] = {
                                    "title": str(row.get("title", "Untitled Role")),
                                    "company": str(row.get("company", "Unknown")),
                                    "location": str(row.get("location", row.get("searched_city", ""))),
                                    "applied_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                }
                                save_applied_jobs(applied_jobs)
                                st.rerun()

# --- Applied Jobs History ---
st.divider()
applied_history = load_applied_jobs()
with st.expander(f"📋 Applied Jobs History ({len(applied_history)})", expanded=False):
    if not applied_history:
        st.caption("No applied jobs saved yet. Click 'Mark Applied' on any job card to track it here.")
    else:
        for job_url, info in list(applied_history.items()):
            c1, c2, c3 = st.columns([4, 1, 1])
            with c1:
                st.markdown(f"**{info['title']}** — {info['company']} ({info['location']})")
                st.caption(f"Applied on {info['applied_at']}")
            with c2:
                st.link_button("Open ↗", job_url, use_container_width=True)
            with c3:
                if st.button("Remove", key=f"rem_{job_url}", use_container_width=True):
                    del applied_history[job_url]
                    save_applied_jobs(applied_history)
                    st.rerun()
