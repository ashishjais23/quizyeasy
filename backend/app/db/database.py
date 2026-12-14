import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from app.config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = Path(db_path or settings.database_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    page_count INTEGER NOT NULL,
                    extraction_method TEXT NOT NULL,
                    ocr_pages INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    word_count INTEGER NOT NULL DEFAULT 0,
                    structure_json TEXT NOT NULL,
                    chunks_json TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS quizzes (
                    id TEXT PRIMARY KEY,
                    document_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    selection_mode TEXT NOT NULL,
                    selected_chapters_json TEXT NOT NULL,
                    selected_topics_json TEXT NOT NULL,
                    total_questions INTEGER NOT NULL,
                    questions_json TEXT NOT NULL,
                    warning TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS quiz_attempts (
                    id TEXT PRIMARY KEY,
                    quiz_id TEXT NOT NULL,
                    answers_json TEXT NOT NULL,
                    correct_count INTEGER NOT NULL,
                    incorrect_count INTEGER NOT NULL,
                    unattempted_count INTEGER NOT NULL,
                    total_questions INTEGER NOT NULL,
                    accuracy_percent REAL NOT NULL,
                    submitted_at TEXT NOT NULL,
                    FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE
                );
                """
            )

    def save_document(
        self,
        *,
        doc_id: str,
        filename: str,
        file_size_bytes: int,
        page_count: int,
        extraction_method: str,
        ocr_pages: int,
        status: str,
        word_count: int,
        chapters: List[Dict[str, Any]],
        chunks: List[Dict[str, Any]],
        file_path: str,
    ) -> Dict[str, Any]:
        created_at = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, file_size_bytes, page_count, extraction_method,
                    ocr_pages, status, word_count, structure_json, chunks_json,
                    file_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    filename,
                    file_size_bytes,
                    page_count,
                    extraction_method,
                    ocr_pages,
                    status,
                    word_count,
                    json.dumps(chapters),
                    json.dumps(chunks),
                    file_path,
                    created_at,
                ),
            )
        return self.get_document(doc_id)  # type: ignore[return-value]

    def list_documents(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    d.id,
                    d.filename,
                    d.file_size_bytes,
                    d.page_count,
                    d.extraction_method,
                    d.structure_json,
                    d.created_at,
                    COUNT(q.id) AS quiz_count
                FROM documents d
                LEFT JOIN quizzes q ON q.document_id = d.id
                GROUP BY d.id
                ORDER BY d.created_at DESC
                """
            ).fetchall()

        items: List[Dict[str, Any]] = []
        for row in rows:
            chapters = json.loads(row["structure_json"])
            topic_count = sum(len(ch.get("topics", [])) for ch in chapters)
            items.append(
                {
                    "id": row["id"],
                    "filename": row["filename"],
                    "file_size_bytes": row["file_size_bytes"],
                    "page_count": row["page_count"],
                    "extraction_method": row["extraction_method"],
                    "chapter_count": len(chapters),
                    "topic_count": topic_count,
                    "quiz_count": row["quiz_count"],
                    "created_at": row["created_at"],
                }
            )
        return items

    def get_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT d.*, COUNT(q.id) AS quiz_count
                FROM documents d
                LEFT JOIN quizzes q ON q.document_id = d.id
                WHERE d.id = ?
                GROUP BY d.id
                """,
                (doc_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "filename": row["filename"],
            "file_size_bytes": row["file_size_bytes"],
            "page_count": row["page_count"],
            "extraction_method": row["extraction_method"],
            "ocr_pages": row["ocr_pages"],
            "status": row["status"],
            "word_count": row["word_count"],
            "chapters": json.loads(row["structure_json"]),
            "chunks": json.loads(row["chunks_json"]),
            "file_path": row["file_path"],
            "created_at": row["created_at"],
            "quiz_count": row["quiz_count"],
        }

    def delete_document(self, doc_id: str) -> Optional[str]:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT file_path FROM documents WHERE id = ?", (doc_id,)
            ).fetchone()
            if not row:
                return None
            file_path = row["file_path"]
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        return file_path

    def save_quiz(
        self,
        *,
        quiz_id: str,
        document_id: str,
        title: str,
        difficulty: str,
        selection_mode: str,
        selected_chapter_ids: List[str],
        selected_topic_ids: List[str],
        questions: List[Dict[str, Any]],
        warning: Optional[str] = None,
    ) -> Dict[str, Any]:
        created_at = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO quizzes (
                    id, document_id, title, difficulty, selection_mode,
                    selected_chapters_json, selected_topics_json,
                    total_questions, questions_json, warning, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    quiz_id,
                    document_id,
                    title,
                    difficulty,
                    selection_mode,
                    json.dumps(selected_chapter_ids),
                    json.dumps(selected_topic_ids),
                    len(questions),
                    json.dumps(questions),
                    warning,
                    created_at,
                ),
            )
        return self.get_quiz(quiz_id)  # type: ignore[return-value]

    def get_quiz(self, quiz_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT q.*, d.filename AS document_filename
                FROM quizzes q
                JOIN documents d ON d.id = q.document_id
                WHERE q.id = ?
                """,
                (quiz_id,),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "document_id": row["document_id"],
            "document_filename": row["document_filename"],
            "title": row["title"],
            "difficulty": row["difficulty"],
            "selection_mode": row["selection_mode"],
            "selected_chapter_ids": json.loads(row["selected_chapters_json"]),
            "selected_topic_ids": json.loads(row["selected_topics_json"]),
            "total_questions": row["total_questions"],
            "questions": json.loads(row["questions_json"]),
            "warning": row["warning"],
            "created_at": row["created_at"],
        }

    def save_attempt(
        self,
        *,
        attempt_id: str,
        quiz_id: str,
        answers: Dict[str, Optional[str]],
        correct_count: int,
        incorrect_count: int,
        unattempted_count: int,
        total_questions: int,
        accuracy_percent: float,
    ) -> str:
        submitted_at = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO quiz_attempts (
                    id, quiz_id, answers_json, correct_count, incorrect_count,
                    unattempted_count, total_questions, accuracy_percent, submitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt_id,
                    quiz_id,
                    json.dumps(answers),
                    correct_count,
                    incorrect_count,
                    unattempted_count,
                    total_questions,
                    accuracy_percent,
                    submitted_at,
                ),
            )
        return submitted_at


db = Database()
