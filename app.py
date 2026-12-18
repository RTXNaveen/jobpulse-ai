import os
import streamlit as st
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, Process, LLM

# 1. Load Gemini API key securely (supports both local .env and Streamlit Cloud secrets)
load_dotenv(override=True)
api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    try:
        api_key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        api_key = None

# 2. Configure Free Gemini Model
gemini_llm = LLM(
    model="gemini/gemini-3.5-flash-lite",
    api_key=api_key
)

# 3. Streamlit Web Interface
st.set_page_config(page_title="Multi-Agent Code Reviewer", layout="wide")
st.title("Multi-Agent Code Debugger & Reviewer")
st.write("Upload a code file or paste your code below. Four specialized AI agents will debug, audit security, optimize, and document it.")

# --- FILE UPLOAD ---
uploaded_file = st.file_uploader("Upload a code file (optional)", type=["py", "java", "c", "cpp"])

languages = ["Python", "Java", "C", "C++"]
default_lang_index = 0
loaded_code = ""

if uploaded_file is not None:
    loaded_code = uploaded_file.read().decode("utf-8")
    ext = uploaded_file.name.split(".")[-1].lower()
    ext_map = {"py": 0, "java": 1, "c": 2, "cpp": 3}
    default_lang_index = ext_map.get(ext, 0)
    st.info(f"Loaded `{uploaded_file.name}` successfully.")

language = st.selectbox("Select Programming Language", languages, index=default_lang_index)
code_input = st.text_area(
    "Paste or review your code here:",
    value=loaded_code,
    height=250,
    placeholder="def add(a, b):\n    return a - b"
)

if st.button("Run Multi-Agent Review", type="primary"):
    if not api_key:
        st.error("GEMINI_API_KEY not found. Please check your .env file or Streamlit Secrets.")
    elif not code_input.strip():
        st.warning("Please upload a file or paste some code first.")
    else:
        with st.spinner("4 Agents are collaborating on your code..."):

            # --- AGENT 1: BUG HUNTER ---
            bug_hunter = Agent(
                role="Senior Bug Hunter",
                goal=f"Find all syntax, runtime, and logic errors in the given {language} code.",
                backstory="You are an expert QA engineer who catches subtle bugs and edge cases.",
                llm=gemini_llm,
                verbose=False
            )

            # --- AGENT 2: SECURITY REVIEWER ---
            security_reviewer = Agent(
                role="Application Security Engineer",
                goal=f"Identify security vulnerabilities, hardcoded secrets, injection risks, or unsafe practices in the {language} code.",
                backstory="You are a cybersecurity specialist who audits source code for OWASP Top 10 vulnerabilities and data leaks.",
                llm=gemini_llm,
                verbose=False
            )

            # --- AGENT 3: OPTIMIZER ---
            optimizer = Agent(
                role="Code Optimizer",
                goal=f"Fix all bugs and security issues found, and rewrite the {language} code to be cleaner, safer, and faster.",
                backstory="You are a senior software architect focused on clean, secure code and time/space complexity.",
                llm=gemini_llm,
                verbose=False
            )

            # --- AGENT 4: DOCUMENTER ---
            documenter = Agent(
                role="Technical Educator",
                goal="Explain the bugs, security risks, and the final optimized code in simple, beginner-friendly terms.",
                backstory="You are a great CS tutor who explains complex fixes clearly with bullet points.",
                llm=gemini_llm,
                verbose=False
            )

            # --- TASKS ---
            task_debug = Task(
                description=f"Analyze this {language} code and list every syntax, runtime, or logic bug:\n\n{code_input}",
                expected_output="A clear bulleted list of all bugs found with line/logic explanations.",
                agent=bug_hunter
            )

            task_security = Task(
                description=f"Audit this {language} code for security vulnerabilities (e.g., hardcoded API keys/passwords, SQL/command injection, unsafe functions, buffer overflows):\n\n{code_input}",
                expected_output="A bulleted list of security risks with severity levels (High/Medium/Low) and how to fix them. If none are found, state that clearly.",
                agent=security_reviewer
            )

            task_optimize = Task(
                description=f"Using both the bug report and the security audit, fix all issues and optimize the {language} code for readability, security, and performance.",
                expected_output=f"The complete, corrected, secure, and optimized {language} code block.",
                agent=optimizer,
                context=[task_debug, task_security]
            )

            task_document = Task(
                description="Summarize what bugs and security issues were found, what changed, and how the final code works in simple terms.",
                expected_output="A beginner-friendly explanation with a 'Before vs. After' summary.",
                agent=documenter,
                context=[task_debug, task_security, task_optimize]
            )

            # --- CREW EXECUTION ---
            crew = Crew(
                agents=[bug_hunter, security_reviewer, optimizer, documenter],
                tasks=[task_debug, task_security, task_optimize, task_document],
                process=Process.sequential
            )

            crew.kickoff()

        # 4. Display Output in 4 Tabs
        st.success("Review Complete!")

        # --- OPTION 4: EXPORT FULL REPORT AS MARKDOWN ---
        full_report = f"""# Multi-Agent Code Review Report ({language})

## 1. Bug Hunter Report
{task_debug.output.raw}

---

## 2. Security Audit Report
{task_security.output.raw}

---

## 3. Optimized & Fixed Code
{task_optimize.output.raw}

---

## 4. Technical Documentation & Summary
{task_document.output.raw}
"""
        st.download_button(
            label="Download Full Review Report (.md)",
            data=full_report,
            file_name="code_review_report.md",
            mime="text/markdown"
        )

        tab1, tab2, tab3, tab4 = st.tabs([
            "1. Bug Hunter",
            "2. Security Reviewer",
            "3. Optimizer",
            "4. Documenter"
        ])

        with tab1:
            st.markdown(task_debug.output.raw)
        with tab2:
            st.markdown(task_security.output.raw)
        with tab3:
            st.markdown(task_optimize.output.raw)
        with tab4:
            st.markdown(task_document.output.raw)
