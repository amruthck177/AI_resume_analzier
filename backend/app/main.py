import os
from dotenv import load_dotenv

# Load backend/.env so GEMINI_API_KEY (and others) are available to the analyzer
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '..', '.env'))

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
from .models import AnalysisResponse
from .parser import extract_text_from_pdf, extract_text_from_docx, parse_resume_text
from .analyzer import analyze_resume

app = FastAPI(title="AI Resume Analyzer API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("RESUME_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_TEXT_LENGTH = 100_000
MAX_JD_LENGTH = 20_000

SAMPLE_RESUME_TEXT = """SAMPLE CANDIDATE
Example City · candidate@example.com

EXPERIENCE
Frontend Engineering Intern — Studio X (Jan 2024 – Present)
• Built responsive dashboard components in React and Vanilla CSS, reducing bundle size by 35%.
• Worked with the design team on UI improvements and feature rollout across 4 client applications.
• Implemented client-side caching mechanisms that accelerated initial dashboard load time by 40%.
• Assisted in code reviews and sprint planning for the frontend team.

PROJECTS
Personal Portfolio & Design System — React, CSS, Three.js
• Engineered interactive 3D portfolio experience with procedural shaders and WebGL canvas.
• Cut initial page load time 40% on main app webapp by implementing lazy loading and asset compression.
• Authored comprehensive design system guidelines adopted across 3 collaborative projects.

SKILLS
• Languages & Frameworks: JavaScript, TypeScript, React, HTML5, CSS3, Python, Node.js
• Tools & Methodologies: Git, Vite, TailwindCSS, Figma, REST APIs, Agile Development
• Core Competencies: Responsive Design, Performance Optimization, State Management

EDUCATION
Bachelor of Technology in Computer Science & Engineering
Visvesvaraya Technological University, Belagavi (2021 – 2025)
"""


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "AI Resume Analyzer"}


@app.get("/api/sample", response_model=AnalysisResponse)
async def get_sample():
    doc = parse_resume_text(SAMPLE_RESUME_TEXT)
    sample_jd = """Senior Frontend Engineer Requirements:
Looking for strong React and TypeScript experience. Must have demonstrated expertise in automated testing (Jest, Cypress), CI/CD pipelines, state management, and quantifiable performance optimization."""
    return await analyze_resume(doc, sample_jd)


@app.post("/api/analyze", response_model=AnalysisResponse)
async def analyze(
    file: Optional[UploadFile] = File(None),
    text: Optional[str] = Form(None),
    job_description: Optional[str] = Form(None),
    allow_external_ai: bool = Form(False),
):
    raw_text = ""
    if job_description and len(job_description) > MAX_JD_LENGTH:
        raise HTTPException(status_code=413, detail="Job description is too long.")
    if text and len(text) > MAX_TEXT_LENGTH:
        raise HTTPException(status_code=413, detail="Resume text is too long.")
    if file and file.filename:
        try:
            content = await file.read(MAX_UPLOAD_BYTES + 1)
        finally:
            await file.close()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Resume files must be 5 MB or smaller.")
        filename_lower = file.filename.lower()
        if not filename_lower.endswith((".pdf", ".docx", ".txt")):
            raise HTTPException(status_code=400, detail="Unsupported file format. Please upload PDF, DOCX, or TXT.")
        try:
            if filename_lower.endswith(".pdf"):
                raw_text = extract_text_from_pdf(content)
            elif filename_lower.endswith(".docx"):
                raw_text = extract_text_from_docx(content)
            else:
                raw_text = content.decode("utf-8")
        except Exception:
            raise HTTPException(status_code=400, detail="Couldn't parse that file. Try a valid text-based PDF, DOCX, or TXT.")

    if not raw_text.strip() and text:
        raw_text = text.strip()

    if not raw_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Couldn't read that file — try a text-based PDF or DOCX (scanned images aren't supported yet)."
        )
    if len(raw_text) > MAX_TEXT_LENGTH:
        raise HTTPException(status_code=413, detail="Extracted resume text is too long.")

    doc = parse_resume_text(raw_text)
    return await analyze_resume(doc, job_description, allow_external_ai=allow_external_ai)

