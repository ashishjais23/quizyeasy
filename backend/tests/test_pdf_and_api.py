import io
import json
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.db.database import Database
from app.main import app
from app.routers import documents as docs_router
from app.routers import quizzes as quizzes_router
from app.services import ai_engine
from app.services.pdf_processor import PDFExtractionError, extract_pdf_content


def make_text_pdf(pages_content: list[list[tuple[str, str, int]]]) -> bytes:
    """
    Create a real PDF using reportlab.
    Each page is a list of (text, font_name, font_size).
    """
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for page_lines in pages_content:
        y = 740
        for line, font_name, size in page_lines:
            c.setFont(font_name, size)
            c.drawString(54, y, line)
            y -= size + 8
            if y < 60:
                c.showPage()
                y = 740
        c.showPage()
    c.save()
    return buf.getvalue()


def make_scanned_image_pdf(lines: list[str]) -> bytes:
    """
    Create a purely image-based PDF (no text layer) so OCR must read it.
    """
    img = Image.new("RGB", (1400, 1000), color="white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 32)
    except Exception:
        font = ImageFont.load_default()

    y = 80
    for ln in lines:
        draw.text((80, y), ln, fill="black", font=font)
        y += 54

    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")
    img_bytes.seek(0)

    doc = pymupdf.open()
    page = doc.new_page(width=700, height=500)
    page.insert_image(pymupdf.Rect(0, 0, 700, 500), stream=img_bytes.getvalue())
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    test_db = Database(str(tmp_path / "test.db"))
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(docs_router, "db", test_db)
    monkeypatch.setattr(quizzes_router, "db", test_db)
    monkeypatch.setattr(settings, "upload_dir", str(upload_dir))
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openai_api_key", "")
    return TestClient(app)


def test_small_pdf_upload_and_structure(isolated_env: TestClient):
    pdf_bytes = make_text_pdf(
        [
            [
                ("Introduction to Cell Biology", "Helvetica-Bold", 18),
                ("Cells are the basic structural and functional units of all living organisms.", "Helvetica", 11),
                ("Prokaryotic cells lack a membrane-bound nucleus, whereas eukaryotic cells possess one.", "Helvetica", 11),
                ("Mitochondria generate ATP through cellular respiration in eukaryotic organisms.", "Helvetica", 11),
            ]
        ]
    )
    res = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("cell_bio.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["filename"] == "cell_bio.pdf"
    assert data["page_count"] == 1
    assert data["extraction_method"] == "text"
    assert len(data["chapters"]) >= 1
    assert data["word_count"] >= 20


def test_multi_chapter_technical_pdf_detection(isolated_env: TestClient):
    pdf_bytes = make_text_pdf(
        [
            [
                ("Chapter 1: Introduction to Data Structures", "Helvetica-Bold", 18),
                ("1.1 Linear Data Structures", "Helvetica-Bold", 13),
                ("Arrays store elements in contiguous memory locations with O(1) index access.", "Helvetica", 11),
                ("Linked lists store nodes dynamically using pointers and allow O(1) insertion at head.", "Helvetica", 11),
            ],
            [
                ("Chapter 2: Trees and Graphs", "Helvetica-Bold", 18),
                ("2.1 Binary Search Trees", "Helvetica-Bold", 13),
                ("In a Binary Search Tree, left subtree keys are smaller than the root key.", "Helvetica", 11),
                ("Balanced BSTs like AVL trees maintain O(log n) search, insert, and delete time.", "Helvetica", 11),
            ],
        ]
    )
    res = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("data_structures.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["page_count"] == 2
    chapter_titles = [ch["title"] for ch in data["chapters"]]
    assert any("Chapter 1" in t for t in chapter_titles)
    assert any("Chapter 2" in t for t in chapter_titles)


def test_large_pdf_and_unclear_headings(isolated_env: TestClient):
    # 18-page document with plain prose and no bold headings
    pages = []
    for p in range(1, 19):
        pages.append(
            [
                (f"Lecture discussion on thermodynamics principle number {p} and entropy.", "Helvetica", 11),
                ("Heat engines convert thermal energy into mechanical work according to the laws.", "Helvetica", 11),
                ("Carnot efficiency depends strictly on the absolute temperatures of hot and cold reservoirs.", "Helvetica", 11),
                ("Reversible processes achieve the theoretical maximum thermodynamic efficiency possible.", "Helvetica", 11),
            ]
        )
    pdf_bytes = make_text_pdf(pages)
    res = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("thermo_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["page_count"] == 18
    assert len(data["chapters"]) >= 2  # Intelligent section grouping even without headings


def test_scanned_pdf_ocr_fallback(isolated_env: TestClient):
    pdf_bytes = make_scanned_image_pdf(
        [
            "Chapter 1: Photosynthesis Overview",
            "Chlorophyll absorbs red and blue light inside chloroplasts.",
            "The light-dependent reactions produce ATP and NADPH.",
            "The Calvin cycle fixes carbon dioxide into glucose sugars.",
        ]
    )
    res = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("scanned_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["extraction_method"] in ("ocr", "hybrid_ocr")
    assert data["ocr_pages"] == 1
    assert data["word_count"] >= 10


def test_invalid_and_blank_pdfs_rejected(isolated_env: TestClient):
    # Non-PDF bytes disguised as .pdf
    res1 = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("fake.pdf", b"not a real pdf file", "application/pdf")},
    )
    assert res1.status_code == 400

    # Blank image PDF with no text
    blank_doc = pymupdf.open()
    blank_doc.new_page()
    blank_bytes = blank_doc.tobytes()
    blank_doc.close()
    res2 = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("blank.pdf", blank_bytes, "application/pdf")},
    )
    assert res2.status_code == 400


def test_quiz_generation_validation_scoring_and_documents_crud(
    isolated_env: TestClient, monkeypatch
):
    pdf_bytes = make_text_pdf(
        [
            [
                ("Chapter 1: Operating Systems", "Helvetica-Bold", 18),
                ("1.1 Process Scheduling", "Helvetica-Bold", 13),
                ("A process is a program in execution with its own address space and PCB.", "Helvetica", 11),
                ("Context switching saves the CPU state of the current process and loads the next.", "Helvetica", 11),
                ("Round-robin scheduling assigns a fixed time quantum to each ready process in order.", "Helvetica", 11),
                ("Deadlock occurs when processes hold resources while waiting indefinitely for others.", "Helvetica", 11),
                ("Coffman conditions for deadlock include mutual exclusion, hold and wait, no preemption, and circular wait.", "Helvetica", 11),
            ]
        ]
    )
    upload_res = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("os_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_res.status_code == 200
    doc_id = upload_res.json()["id"]

    # Mock LLM call to test JSON validation, deduplication, and scoring pipeline
    call_count = {"n": 0}

    def fake_llm_json(*, system_instruction: str, prompt: str, schema: dict) -> str:
        call_count["n"] += 1
        return json.dumps(
            {
                "title": "Operating Systems — Medium Practice",
                "insufficient_material_reason": None,
                "questions": [
                    {
                        "id": 1,
                        "topic": "Process Scheduling",
                        "question": "What does context switching do during CPU scheduling?",
                        "options": {
                            "A": "Deletes the running process memory permanently",
                            "B": "Saves the current process state and loads the next process state",
                            "C": "Compiles source code into machine instructions",
                            "D": "Allocates secondary disk partitions",
                        },
                        "correct_answer": "B",
                        "explanation": "Context switching saves the CPU state of the current process and restores the state of the next scheduled process.",
                        "source_reference": "Chapter 1 - Process Scheduling (Page 1)",
                    },
                    {
                        "id": 2,
                        "topic": "Process Scheduling",
                        "question": "How does round-robin scheduling allocate CPU time?",
                        "options": {
                            "A": "Gives infinite CPU time to the largest job",
                            "B": "Runs only kernel threads exclusively",
                            "C": "Assigns a fixed time quantum to each ready process in cyclic order",
                            "D": "Executes processes strictly by alphabetical name",
                        },
                        "correct_answer": "C",
                        "explanation": "Round-robin assigns a fixed time quantum to every process in the ready queue sequentially.",
                        "source_reference": "Chapter 1 - Process Scheduling (Page 1)",
                    },
                ],
            }
        )

    monkeypatch.setattr(ai_engine, "_call_llm_json", fake_llm_json)

    gen_res = isolated_env.post(
        "/api/quizzes/generate",
        json={
            "document_id": doc_id,
            "selection_mode": "entire_pdf",
            "selected_chapter_ids": [],
            "selected_topic_ids": [],
            "num_questions": 2,
            "difficulty": "Medium",
        },
    )
    assert gen_res.status_code == 200, gen_res.text
    quiz = gen_res.json()
    assert call_count["n"] == 1
    assert quiz["total_questions"] == 2
    # Ensure correct answers are NOT leaked before submission
    assert "correct_answer" not in quiz["questions"][0]
    assert "explanation" not in quiz["questions"][0]

    # Submit 1 right, 1 wrong
    submit_res = isolated_env.post(
        f"/api/quizzes/{quiz['quiz_id']}/submit",
        json={"answers": {"1": "B", "2": "A"}},
    )
    assert submit_res.status_code == 200, submit_res.text
    result = submit_res.json()
    assert result["correct_count"] == 1
    assert result["incorrect_count"] == 1
    assert result["unattempted_count"] == 0
    assert result["accuracy_percent"] == 50.0
    assert result["questions"][0]["is_correct"] is True
    assert result["questions"][1]["is_correct"] is False
    assert result["questions"][1]["correct_answer"] == "C"

    # Verify My Documents lists quiz_count == 1 and Delete cleans up
    list_res = isolated_env.get("/api/documents")
    assert list_res.status_code == 200
    docs_list = list_res.json()
    assert len(docs_list) == 1
    assert docs_list[0]["quiz_count"] == 1

    del_res = isolated_env.delete(f"/api/documents/{doc_id}")
    assert del_res.status_code == 200
    assert isolated_env.get("/api/documents").json() == []


def test_missing_api_key_returns_clear_error(isolated_env: TestClient):
    pdf_bytes = make_text_pdf(
        [
            [
                ("Chapter 1: Networking", "Helvetica-Bold", 18),
                ("TCP provides reliable ordered byte-stream delivery over IP networks using acknowledgements, sequence numbers, and congestion control windows.", "Helvetica", 11),
                ("UDP provides lightweight connectionless datagram delivery without retransmission guarantees or handshakes.", "Helvetica", 11),
                ("DNS translates human-readable domain names into IP addresses across hierarchical resolvers.", "Helvetica", 11),
            ]
        ]
    )
    up = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("net.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 200
    doc_id = up.json()["id"]

    res = isolated_env.post(
        "/api/quizzes/generate",
        json={
            "document_id": doc_id,
            "selection_mode": "entire_pdf",
            "selected_chapter_ids": [],
            "selected_topic_ids": [],
            "num_questions": 5,
            "difficulty": "Easy",
        },
    )
    assert res.status_code == 400
    assert "API key is not configured" in res.json()["detail"]


def test_sse_upload_and_quiz_generation_streams(isolated_env: TestClient, monkeypatch):
    pdf_bytes = make_text_pdf(
        [
            [
                ("Chapter 1: Databases", "Helvetica-Bold", 18),
                ("ACID properties guarantee Atomicity, Consistency, Isolation, and Durability in database transactions.", "Helvetica", 11),
                ("B-Trees keep sorted keys balanced in disk pages for logarithmic search and range scans.", "Helvetica", 11),
                ("Normalization reduces update anomalies by decomposing relations into higher normal forms.", "Helvetica", 11),
            ]
        ]
    )
    up_stream = isolated_env.post(
        "/api/documents/upload-stream",
        files={"file": ("db_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_stream.status_code == 200
    assert "text/event-stream" in up_stream.headers["content-type"]
    events = [
        json.loads(line[6:])
        for line in up_stream.text.splitlines()
        if line.startswith("data: ")
    ]
    assert any(e["type"] == "progress" for e in events)
    complete_evts = [e for e in events if e["type"] == "complete"]
    assert len(complete_evts) == 1
    doc = complete_evts[0]["document"]

    def fake_llm_stream(*, system_instruction: str, prompt: str, schema: dict) -> str:
        return json.dumps(
            {
                "title": "Databases — Analytical Practice",
                "insufficient_material_reason": None,
                "questions": [
                    {
                        "id": 1,
                        "topic": "ACID Properties",
                        "question": "If a power failure occurs immediately after a transaction commits, which ACID property ensures the committed changes survive?",
                        "options": {
                            "A": "Atomicity",
                            "B": "Consistency",
                            "C": "Isolation",
                            "D": "Durability",
                        },
                        "correct_answer": "D",
                        "explanation": "Durability guarantees that once a transaction commits, its effects persist even across system crashes or power loss.",
                        "source_reference": "Chapter 1 - Databases (Page 1)",
                    }
                ],
            }
        )

    monkeypatch.setattr(ai_engine, "_call_llm_json", fake_llm_stream)

    gen_stream = isolated_env.post(
        "/api/quizzes/generate-stream",
        json={
            "document_id": doc["id"],
            "selection_mode": "chapter",
            "selected_chapter_ids": [doc["chapters"][0]["id"]],
            "selected_topic_ids": [],
            "num_questions": 1,
            "difficulty": "Analytical Thinking",
        },
    )
    assert gen_stream.status_code == 200
    q_events = [
        json.loads(line[6:])
        for line in gen_stream.text.splitlines()
        if line.startswith("data: ")
    ]
    assert any(e["type"] == "progress" for e in q_events)
    q_complete = [e for e in q_events if e["type"] == "complete"]
    assert len(q_complete) == 1
    assert q_complete[0]["quiz"]["total_questions"] == 1


def test_digital_pdf_with_cover_image_skips_ocr(isolated_env: TestClient, monkeypatch):
    # Page 1: Cover image with minimal text; Pages 2-3: full selectable text
    img = Image.new("RGB", (600, 400), color="navy")
    img_bytes = io.BytesIO()
    img.save(img_bytes, format="PNG")

    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_image(pymupdf.Rect(50, 50, 550, 350), stream=img_bytes.getvalue())
    p1.insert_text((60, 400), "Title Slide")

    p2 = doc.new_page()
    p2.insert_text(
        (50, 80),
        "Chapter 1: Computer Networks\n"
        "The OSI model defines seven layers from Physical up to Application.\n"
        "TCP operates at the Transport layer providing reliable ordered delivery.\n"
        "IP operates at the Network layer handling logical addressing and routing across subnets.",
    )
    pdf_bytes = doc.tobytes()
    doc.close()

    def fail_if_ocr_called(*args, **kwargs):
        raise AssertionError("OCR should not run on predominantly digital PDFs with a cover image")

    from app.services import pdf_processor

    monkeypatch.setattr(pdf_processor, "_run_ocr_on_page", fail_if_ocr_called)

    res = isolated_env.post(
        "/api/documents/upload",
        files={"file": ("cover_plus_text.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200, res.text
    assert res.json()["extraction_method"] == "text"
    assert res.json()["ocr_pages"] == 0

