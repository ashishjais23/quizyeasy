import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from pydantic import BaseModel, Field

from app.config import settings
from app.models.schemas import DifficultyLevel, GeneratedQuizPayload, MCQItem

logger = logging.getLogger(__name__)
ProgressCallback = Optional[Callable[[str, str, int], None]]


class AIGenerationError(Exception):
    """Raised when AI configuration is missing or generation fails cleanly."""


DIFFICULTY_RUBRICS: Dict[DifficultyLevel, str] = {
    "Easy": (
        "EASY LEVEL: Focus on core definitions, fundamental terminology, basic facts, "
        "and direct recall explicitly stated in the study material. Keep stems crisp and unambiguous."
    ),
    "Medium": (
        "MEDIUM LEVEL: Focus on conceptual understanding, relationships between ideas, "
        "cause-and-effect, comparisons, and standard applications described in the text."
    ),
    "Hard": (
        "HARD LEVEL: Focus on deep conceptual mastery, subtle distinctions, edge cases, "
        "multi-step reasoning across concepts in the document, and challenging distractors "
        "that expose common misconceptions."
    ),
    "Analytical Thinking": (
        "ANALYTICAL THINKING LEVEL: Do NOT test rote definitions or merely write longer sentences. "
        "Create realistic hypothetical scenarios, mini case studies, troubleshooting/design situations, "
        "or logical deductions where the student must apply principles from the PDF to unfamiliar "
        "contexts, predict outcomes, compare trade-offs, or interpret relationships."
    ),
}


class _AIQuizEnvelope(BaseModel):
    title: str = Field(description="Concise quiz title reflecting the selected content")
    insufficient_material_reason: Optional[str] = Field(
        default=None,
        description="Set ONLY if the provided source text truly lacks enough distinct facts for all requested questions.",
    )
    questions: List[MCQItem]


def _normalize_stem(text: str) -> Set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    stopwords = {
        "the", "a", "an", "is", "are", "was", "were", "of", "in", "on", "to",
        "for", "which", "following", "best", "describes", "what", "when", "how",
        "why", "that", "this", "with", "from", "by", "as", "it", "be",
    }
    return {t for t in tokens if t not in stopwords and len(t) > 2}


def _is_duplicate_question(candidate: str, existing_stems: List[Set[str]]) -> bool:
    cand_tokens = _normalize_stem(candidate)
    if not cand_tokens:
        return False
    for prev in existing_stems:
        if not prev:
            continue
        intersection = len(cand_tokens & prev)
        union = len(cand_tokens | prev)
        if union > 0 and (intersection / union) >= 0.62:
            return True
    return False


def select_relevant_chunks(
    *,
    chunks: List[Dict[str, Any]],
    selection_mode: str,
    selected_chapter_ids: List[str],
    selected_topic_ids: List[str],
    max_total_chars: int = 42000,
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Filter and stratify chunks so the prompt covers diverse sections without exceeding context budget.
    Returns (selected_chunks, scope_label).
    """
    if selection_mode == "chapter" and selected_chapter_ids:
        id_set = set(selected_chapter_ids)
        filtered = [c for c in chunks if c["chapter_id"] in id_set]
        titles = list(dict.fromkeys(c["chapter_title"] for c in filtered))
        scope_label = ", ".join(titles[:3]) + ("..." if len(titles) > 3 else "")
    elif selection_mode == "topic" and selected_topic_ids:
        id_set = set(selected_topic_ids)
        filtered = [c for c in chunks if c["topic_id"] in id_set]
        titles = list(dict.fromkeys(c["topic_title"] for c in filtered))
        scope_label = ", ".join(titles[:3]) + ("..." if len(titles) > 3 else "")
    else:
        filtered = list(chunks)
        scope_label = "Entire Document"

    if not filtered:
        return [], scope_label

    total_chars = sum(c["char_count"] for c in filtered)
    if total_chars <= max_total_chars:
        return filtered, scope_label

    # Stratified sampling across chapters/topics so all parts of the selection are represented
    selected: List[Dict[str, Any]] = []
    running_chars = 0
    step = max(1, len(filtered) // max(1, max_total_chars // 4500))
    sampled_indices = list(range(0, len(filtered), step))
    # Fill remaining budget from unsampled chunks evenly
    if len(sampled_indices) < len(filtered):
        extra = [i for i in range(len(filtered)) if i not in set(sampled_indices)]
        sampled_indices.extend(extra)

    chosen_idx = set()
    for idx in sampled_indices:
        chunk = filtered[idx]
        if running_chars + chunk["char_count"] > max_total_chars and selected:
            continue
        selected.append(chunk)
        chosen_idx.add(idx)
        running_chars += chunk["char_count"]
        if running_chars >= max_total_chars:
            break

    # Preserve original document order
    selected = [filtered[i] for i in sorted(chosen_idx)]
    return selected, scope_label


def _format_context_block(chunks: List[Dict[str, Any]]) -> str:
    blocks = []
    for c in chunks:
        header = (
            f"=== SOURCE: Chapter '{c['chapter_title']}' | "
            f"Topic '{c['topic_title']}' | Pages {c['page_start']}–{c['page_end']} ==="
        )
        blocks.append(f"{header}\n{c['text']}")
    return "\n\n".join(blocks)


def _call_llm_json(
    *,
    system_instruction: str,
    prompt: str,
    schema: Dict[str, Any],
) -> str:
    if not settings.is_ai_configured():
        raise AIGenerationError(
            "AI API key is not configured on the server. Please set GEMINI_API_KEY "
            "(or OPENAI_API_KEY with LLM_PROVIDER=openai) in your .env file and restart the backend."
        )

    if settings.llm_provider == "openai":
        from openai import OpenAI

        client = OpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        resp = client.chat.completions.create(
            model=settings.openai_model,
            temperature=0.25,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"{system_instruction}\n\n"
                        "You MUST respond with a single valid JSON object matching this JSON Schema:\n"
                        f"{json.dumps(schema)}"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        return resp.choices[0].message.content or ""

    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    interaction = client.interactions.create(
        model=settings.gemini_model,
        system_instruction=system_instruction,
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": schema,
        },
        store=False,
    )
    return interaction.output_text or ""


def _extract_json_object(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _validate_and_filter_questions(
    raw_json: str,
    existing_stems: List[Set[str]],
) -> Tuple[_AIQuizEnvelope, List[MCQItem]]:
    cleaned_json = _extract_json_object(raw_json)
    envelope = _AIQuizEnvelope.model_validate_json(cleaned_json)
    accepted: List[MCQItem] = []

    for q in envelope.questions:
        opts = [q.options.A.strip(), q.options.B.strip(), q.options.C.strip(), q.options.D.strip()]
        if any(not o for o in opts):
            continue
        # Ensure all 4 options are distinct
        if len({o.lower() for o in opts}) < 4:
            continue
        if _is_duplicate_question(q.question, existing_stems):
            continue
        existing_stems.append(_normalize_stem(q.question))
        accepted.append(q)

    return envelope, accepted


def generate_mcqs(
    *,
    document_filename: str,
    chunks: List[Dict[str, Any]],
    selection_mode: str,
    selected_chapter_ids: List[str],
    selected_topic_ids: List[str],
    num_questions: int,
    difficulty: DifficultyLevel,
    progress_cb: ProgressCallback = None,
) -> Tuple[GeneratedQuizPayload, Optional[str]]:
    def emit(stage: str, detail: str, pct: int) -> None:
        if progress_cb:
            progress_cb(stage, detail, pct)

    emit("analyzing", "Analyzing your document...", 12)
    selected_chunks, scope_label = select_relevant_chunks(
        chunks=chunks,
        selection_mode=selection_mode,
        selected_chapter_ids=selected_chapter_ids,
        selected_topic_ids=selected_topic_ids,
    )

    if not selected_chunks:
        raise AIGenerationError(
            "No extracted text was found for the selected chapter or topic. Please select a different section."
        )

    total_words = sum(len(c["text"].split()) for c in selected_chunks)
    if total_words < 35:
        raise AIGenerationError(
            f"The selected material ({scope_label}) contains only {total_words} words, which is insufficient to generate reliable MCQs."
        )

    emit("understanding", "Understanding concepts...", 28)
    context_text = _format_context_block(selected_chunks)
    schema = _AIQuizEnvelope.model_json_schema()

    system_instruction = (
        "You are an expert university professor and assessment designer. "
        "Generate high-precision multiple-choice questions strictly grounded in the provided study material. "
        "Never invent facts outside the text. Every question must have 4 distinct, plausible options (A, B, C, D), "
        "exactly 1 unambiguously correct answer, a clear educational explanation citing the underlying concept from the PDF, "
        "and a source_reference naming the chapter/topic and page number."
    )

    difficulty_guidance = DIFFICULTY_RUBRICS[difficulty]

    def build_prompt(needed: int, avoid_questions: List[str]) -> str:
        avoid_block = ""
        if avoid_questions:
            avoid_list = "\n".join(f"- {q}" for q in avoid_questions[:40])
            avoid_block = (
                "\n\nALREADY GENERATED QUESTIONS (do NOT repeat or paraphrase these concepts):\n"
                f"{avoid_list}\n"
            )
        return (
            f"Document: {document_filename}\n"
            f"Selected Scope: {scope_label}\n"
            f"Requested Questions: {needed}\n"
            f"Target Difficulty: {difficulty}\n\n"
            f"{difficulty_guidance}\n\n"
            "STRICT RULES:\n"
            "1. Generate EXACTLY the requested number of distinct questions whenever the text supports them.\n"
            "2. Spread questions across different concepts, subtopics, and pages in the material.\n"
            "3. Every option A, B, C, D must be distinct, grammatically parallel, and plausible (no 'All of the above' / 'None of the above' shortcuts unless genuinely warranted).\n"
            "4. Keep language clear, academic, and concise — avoid ambiguity.\n"
            "5. Every question and explanation MUST be strictly supported by the source text below.\n"
            "6. If the source text genuinely lacks enough distinct facts for all requested questions, generate as many valid questions as supported and explain why in `insufficient_material_reason`.\n"
            f"{avoid_block}\n"
            f"STUDY MATERIAL:\n{context_text}"
        )

    emit("preparing", "Preparing questions...", 48)
    collected: List[MCQItem] = []
    existing_stems: List[Set[str]] = []
    quiz_title = f"{scope_label} — {difficulty} Practice"
    insufficient_reason: Optional[str] = None

    max_attempts = 3
    last_error: Optional[Exception] = None

    for attempt in range(max_attempts):
        remaining = num_questions - len(collected)
        if remaining <= 0:
            break

        if attempt > 0:
            emit(
                "reviewing",
                f"Reviewing answer options & generating remaining {remaining} question(s)...",
                68 + min(18, attempt * 8),
            )

        prompt = build_prompt(remaining, [q.question for q in collected])
        try:
            raw_output = _call_llm_json(
                system_instruction=system_instruction,
                prompt=prompt,
                schema=schema,
            )
            envelope, new_items = _validate_and_filter_questions(raw_output, existing_stems)
            if attempt == 0 and envelope.title.strip():
                quiz_title = envelope.title.strip()
            if envelope.insufficient_material_reason:
                insufficient_reason = envelope.insufficient_material_reason.strip()

            collected.extend(new_items[:remaining])
            if len(collected) >= num_questions:
                break
            # If the AI explicitly reported insufficient source content and gave no more items, stop retrying
            if insufficient_reason and not new_items:
                break
        except AIGenerationError:
            raise
        except Exception as exc:
            last_error = exc
            logger.warning("MCQ generation attempt %d failed validation: %s", attempt + 1, exc)

            # Retry once with explicit JSON repair prompt if we got malformed output
            if attempt == max_attempts - 1 and not collected:
                raise AIGenerationError(
                    f"AI response failed structured validation after {max_attempts} attempts: {exc}"
                ) from exc

    if not collected:
        detail = insufficient_reason or (str(last_error) if last_error else "No valid questions could be derived.")
        raise AIGenerationError(
            f"Could not generate reliable questions from the selected material. {detail}"
        )

    emit("reviewing", "Reviewing answer options...", 84)

    # Renumber sequentially 1..N
    final_questions: List[MCQItem] = []
    for idx, item in enumerate(collected[:num_questions], start=1):
        final_questions.append(item.model_copy(update={"id": idx}))

    warning: Optional[str] = None
    if len(final_questions) < num_questions:
        warning = (
            f"Generated {len(final_questions)} of {num_questions} requested questions because "
            f"the selected source material did not contain enough distinct, verifiable concepts for {num_questions} unique MCQs."
        )
        if insufficient_reason:
            warning += f" ({insufficient_reason})"

    emit("finalizing", "Finalizing your quiz...", 96)

    payload = GeneratedQuizPayload(
        title=quiz_title,
        difficulty=difficulty,
        total_questions=len(final_questions),
        questions=final_questions,
    )
    return payload, warning
