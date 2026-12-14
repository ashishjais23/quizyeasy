# QuizLens — AI-Powered PDF to MCQ Generator

QuizLens is a focused study and exam preparation platform that converts uploaded PDFs (lecture notes, textbook chapters, technical papers, and scanned handouts) into structured practice quizzes grounded strictly in the uploaded document.

## Features

- **Smart PDF Understanding**: Page-wise text extraction (`PyMuPDF` + `pdfplumber`), automatic OCR fallback (`RapidOCR`) for scanned PDFs, heading/chapter/topic detection (even when formal chapter headings are absent), and context-preserving chunking.
- **Targeted Practice Configuration**: Practice the **Entire PDF**, **Specific Chapters**, or **Specific Topics** (multi-select), choose `5`, `10`, `15`, `20`, `30`, or a custom question count (`1–50`), and select from four difficulty modes (`Easy`, `Medium`, `Hard`, `Analytical Thinking`).
- **Grounded AI MCQ Engine**: Uses the official `google-genai` SDK (`gemini-4-hydrogen` by default, or configurable OpenAI-compatible provider) with structured JSON schema validation, deduplication, retry/correction, and honest insufficient-content reporting.
- **Distraction-Free Quiz & Detailed Review**: Progress tracker, question navigator, unanswered-question check, server-side grading, accuracy summary, and PDF-referenced explanations.
- **My Documents**: Persistent SQLite document history with quiz counts, reopen, and delete.

## Prerequisites

- **Python 3.11+** (tested with Python 3.13)
- **Node.js 20+** and **npm**
- A **Gemini API Key** from [Google AI Studio](https://aistudio.google.com/) (or an OpenAI-compatible API key)

## Setup Instructions

### 1. Configure Environment Variables

Copy `.env.example` to `.env` in the project root and set your API key:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_actual_gemini_api_key
GEMINI_MODEL=gemini-4-hydrogen
```

> Never put API keys in frontend files. All AI requests run exclusively on the FastAPI backend.

### 2. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 3. Frontend Setup

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

## Running Automated Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_pdf_and_api.py -v
```
