import asyncio
import json
import queue
import threading
import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.db.database import db
from app.models.schemas import (
    MCQOptionMap,
    PublicMCQItem,
    QuizGenerateRequest,
    QuizResultResponse,
    QuizSessionResponse,
    QuizSubmitRequest,
    ReviewedQuestion,
)
from app.services.ai_engine import AIGenerationError, generate_mcqs
from app.utils.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/quizzes", tags=["quizzes"])


def _to_public_session(quiz_record: Dict[str, Any]) -> QuizSessionResponse:
    public_questions = [
        PublicMCQItem(
            id=q["id"],
            topic=q["topic"],
            question=q["question"],
            options=MCQOptionMap(**q["options"]),
        )
        for q in quiz_record["questions"]
    ]
    return QuizSessionResponse(
        quiz_id=quiz_record["id"],
        document_id=quiz_record["document_id"],
        document_filename=quiz_record["document_filename"],
        title=quiz_record["title"],
        difficulty=quiz_record["difficulty"],
        selection_mode=quiz_record["selection_mode"],
        total_questions=quiz_record["total_questions"],
        questions=public_questions,
        warning=quiz_record.get("warning"),
        created_at=quiz_record["created_at"],
    )


def _generate_and_save_quiz(
    req: QuizGenerateRequest,
    progress_cb=None,
) -> QuizSessionResponse:
    doc = db.get_document(req.document_id)
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found. Please upload the PDF again.",
        )

    if req.selection_mode == "chapter" and not req.selected_chapter_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select at least one chapter.",
        )
    if req.selection_mode == "topic" and not req.selected_topic_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select at least one topic.",
        )

    payload, warning = generate_mcqs(
        document_filename=doc["filename"],
        chunks=doc["chunks"],
        selection_mode=req.selection_mode,
        selected_chapter_ids=req.selected_chapter_ids,
        selected_topic_ids=req.selected_topic_ids,
        num_questions=req.num_questions,
        difficulty=req.difficulty,
        progress_cb=progress_cb,
    )

    quiz_id = uuid.uuid4().hex
    saved = db.save_quiz(
        quiz_id=quiz_id,
        document_id=doc["id"],
        title=payload.title,
        difficulty=payload.difficulty,
        selection_mode=req.selection_mode,
        selected_chapter_ids=req.selected_chapter_ids,
        selected_topic_ids=req.selected_topic_ids,
        questions=[q.model_dump() for q in payload.questions],
        warning=warning,
    )
    return _to_public_session(saved)


@router.post(
    "/generate",
    response_model=QuizSessionResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
async def generate_quiz(req: QuizGenerateRequest) -> QuizSessionResponse:
    try:
        return await asyncio.to_thread(_generate_and_save_quiz, req)
    except HTTPException:
        raise
    except AIGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/generate-stream",
    dependencies=[Depends(enforce_rate_limit)],
)
async def generate_quiz_stream(req: QuizGenerateRequest) -> StreamingResponse:
    event_queue: "queue.Queue[Dict[str, Any]]" = queue.Queue()

    def progress_cb(stage: str, message: str, percent: int) -> None:
        event_queue.put(
            {
                "type": "progress",
                "stage": stage,
                "message": message,
                "percent": percent,
            }
        )

    def worker() -> None:
        try:
            session = _generate_and_save_quiz(req, progress_cb=progress_cb)
            event_queue.put(
                {
                    "type": "complete",
                    "percent": 100,
                    "quiz": session.model_dump(),
                }
            )
        except HTTPException as exc:
            event_queue.put({"type": "error", "message": exc.detail})
        except AIGenerationError as exc:
            event_queue.put({"type": "error", "message": str(exc)})
        except Exception as exc:
            event_queue.put(
                {
                    "type": "error",
                    "message": f"Unexpected error while generating quiz: {exc}",
                }
            )
        finally:
            event_queue.put({"type": "_done"})

    threading.Thread(target=worker, daemon=True).start()

    async def event_generator():
        idle_ticks = 0
        while True:
            try:
                evt = event_queue.get_nowait()
                idle_ticks = 0
            except queue.Empty:
                idle_ticks += 1
                if idle_ticks >= 40:
                    idle_ticks = 0
                    yield ": keep-alive\n\n"
                await asyncio.sleep(0.05)
                continue
            if evt.get("type") == "_done":
                break
            yield f"data: {json.dumps(evt)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/{quiz_id}", response_model=QuizSessionResponse)
async def get_quiz(quiz_id: str) -> QuizSessionResponse:
    quiz = db.get_quiz(quiz_id)
    if not quiz:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz not found.",
        )
    return _to_public_session(quiz)


def _performance_summary(accuracy: float) -> str:
    if accuracy >= 90:
        return "Outstanding mastery! You demonstrated thorough command of the concepts in this material."
    if accuracy >= 75:
        return "Strong performance! You have a solid grasp of most concepts, with a few details worth reviewing."
    if accuracy >= 55:
        return "Good foundation! Review the explanations below to strengthen tricky concepts and distinctions."
    return "Keep practicing! Carefully review each explanation and revisit the referenced sections in your PDF."


@router.post("/{quiz_id}/submit", response_model=QuizResultResponse)
async def submit_quiz(quiz_id: str, payload: QuizSubmitRequest) -> QuizResultResponse:
    quiz = db.get_quiz(quiz_id)
    if not quiz:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz not found.",
        )

    reviewed: list[ReviewedQuestion] = []
    correct_count = 0
    incorrect_count = 0
    unattempted_count = 0

    for q in quiz["questions"]:
        q_id_str = str(q["id"])
        selected = payload.answers.get(q_id_str)
        correct_ans = q["correct_answer"]
        is_unattempted = selected is None
        is_correct = (not is_unattempted) and (selected == correct_ans)

        if is_unattempted:
            unattempted_count += 1
        elif is_correct:
            correct_count += 1
        else:
            incorrect_count += 1

        reviewed.append(
            ReviewedQuestion(
                id=q["id"],
                topic=q["topic"],
                question=q["question"],
                options=MCQOptionMap(**q["options"]),
                selected_answer=selected,
                correct_answer=correct_ans,
                is_correct=is_correct,
                is_unattempted=is_unattempted,
                explanation=q["explanation"],
                source_reference=q["source_reference"],
            )
        )

    total = len(quiz["questions"])
    accuracy = round((correct_count / total) * 100.0, 1) if total > 0 else 0.0
    attempt_id = uuid.uuid4().hex
    submitted_at = db.save_attempt(
        attempt_id=attempt_id,
        quiz_id=quiz_id,
        answers=payload.answers,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        unattempted_count=unattempted_count,
        total_questions=total,
        accuracy_percent=accuracy,
    )

    return QuizResultResponse(
        attempt_id=attempt_id,
        quiz_id=quiz_id,
        document_id=quiz["document_id"],
        title=quiz["title"],
        difficulty=quiz["difficulty"],
        total_questions=total,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        unattempted_count=unattempted_count,
        accuracy_percent=accuracy,
        performance_summary=_performance_summary(accuracy),
        questions=reviewed,
        submitted_at=submitted_at,
    )
