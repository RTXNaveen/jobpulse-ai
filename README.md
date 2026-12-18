# JobPulse AI — AI Resume-to-Job Finder

AI-powered Streamlit web app that analyzes PDF resumes with Gemini and finds live jobs across LinkedIn, Indeed, and Google by city, radius, experience, and salary.

**Live App:** https://jobpulse-ai-nj.streamlit.app

## Features
- PDF resume upload and analysis with Google Gemini
- Filters for cities, custom cities, and search radius (km)
- Filters for job type/internships, experience level, and salary
- Applied Jobs History tracker

## Tech Stack
- Python 3.12, Streamlit, Pandas
- Google Gemini (`google-genai`), PyPDF, Pydantic
- JobSpy (`python-jobspy`), `python-dotenv`

## Run Locally
```bash
git clone [https://github.com/RTXNaveen/jobpulse-ai.git](https://github.com/RTXNaveen/jobpulse-ai.git)
cd jobpulse-ai
pip install -r requirements.txt
```

Create a `.env` file:
```env
GEMINI_API_KEY=your_gemini_api_key
```

Run the app:
```bash
streamlit run app.py
```
