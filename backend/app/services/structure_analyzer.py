import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from app.config import settings
from app.services.pdf_processor import HeadingCandidate, ProcessedPDF

logger = logging.getLogger(__name__)
ProgressCallback = Optional[Callable[[str, str, int], None]]


class _LLMStructureTopic(BaseModel):
    title: str = Field(description="Topic or subtopic title strictly from the document")
    page_start: int = Field(description="1-indexed start page")
    page_end: int = Field(description="1-indexed end page")


class _LLMStructureChapter(BaseModel):
    title: str = Field(description="Chapter or major section title")
    page_start: int = Field(description="1-indexed start page")
    page_end: int = Field(description="1-indexed end page")
    topics: List[_LLMStructureTopic] = Field(default_factory=list)


class _LLMStructureResponse(BaseModel):
    chapters: List[_LLMStructureChapter]


def _slug_id(prefix: str, idx: int) -> str:
    return f"{prefix}_{idx}"


def _build_deterministic_structure(processed: ProcessedPDF) -> List[Dict[str, Any]]:
    """
    Build clean chapter -> topic hierarchy from TOC bookmarks, detected headings,
    or intelligent page-section grouping when headings are unavailable.
    """
    total_pages = processed.page_count

    # Prefer embedded TOC if reasonably detailed
    candidates = (
        processed.toc_entries
        if len(processed.toc_entries) >= 2
        else processed.heading_candidates
    )

    # Deduplicate consecutive identical headings on same page
    deduped: List[HeadingCandidate] = []
    seen = set()
    for h in candidates:
        key = (h.page, h.title.lower().strip())
        if key not in seen:
            seen.add(key)
            deduped.append(h)

    # If no headings at all, create logical page-based sections
    if not deduped:
        if total_pages <= 3:
            return [
                {
                    "id": "ch_1",
                    "title": "Section 1: Document Overview & Core Concepts",
                    "page_start": 1,
                    "page_end": total_pages,
                    "topics": [
                        {
                            "id": "top_1_1",
                            "title": "Main Content",
                            "page_start": 1,
                            "page_end": total_pages,
                        }
                    ],
                }
            ]
        # Group into ~3-5 page sections
        step = max(2, min(5, (total_pages + 3) // 4))
        chapters: List[Dict[str, Any]] = []
        ch_idx = 1
        for start in range(1, total_pages + 1, step):
            end = min(total_pages, start + step - 1)
            # Use first non-empty line of start page as hint if clean
            first_lines = [
                ln.strip()
                for ln in processed.pages[start - 1].text.splitlines()
                if 4 <= len(ln.strip()) <= 70
            ]
            hint = first_lines[0] if first_lines else f"Pages {start}–{end}"
            if hint.endswith("."):
                hint = f"Pages {start}–{end}"
            chapters.append(
                {
                    "id": _slug_id("ch", ch_idx),
                    "title": f"Section {ch_idx}: {hint}",
                    "page_start": start,
                    "page_end": end,
                    "topics": [
                        {
                            "id": f"top_{ch_idx}_1",
                            "title": f"Core Concepts (Pages {start}–{end})",
                            "page_start": start,
                            "page_end": end,
                        }
                    ],
                }
            )
            ch_idx += 1
        return chapters

    # Partition into level-1 chapters and level-2/3 topics
    level1 = [h for h in deduped if h.level == 1]
    if not level1:
        # Promote all headings to chapters if only level-2 existed
        level1 = [
            HeadingCandidate(level=1, title=h.title, page=h.page, source=h.source)
            for h in deduped
        ]
        deduped = level1

    # Cap excessive top-level headings if PDF had noisy bold lines
    if len(level1) > 25:
        # Keep pattern/toc headings or spread evenly
        filtered = [h for h in level1 if h.source in ("toc", "pattern")]
        if len(filtered) >= 2:
            level1 = filtered[:25]
        else:
            step = max(1, len(level1) // 12)
            level1 = level1[::step][:15]

    chapters = []
    for i, ch in enumerate(level1):
        p_start = ch.page
        p_end = level1[i + 1].page if i + 1 < len(level1) else total_pages
        if p_end < p_start:
            p_end = p_start

        # Collect topics falling within this chapter's page span (and before next chapter)
        ch_topics: List[Dict[str, Any]] = []
        t_idx = 1
        for h in deduped:
            if h.level > 1 and p_start <= h.page <= p_end:
                if h.title.lower() == ch.title.lower():
                    continue
                ch_topics.append(
                    {
                        "id": f"top_{i + 1}_{t_idx}",
                        "title": h.title,
                        "page_start": h.page,
                        "page_end": p_end,
                    }
                )
                t_idx += 1

        # Fix topic page_end bounds sequentially
        for ti in range(len(ch_topics) - 1):
            next_start = ch_topics[ti + 1]["page_start"]
            ch_topics[ti]["page_end"] = max(ch_topics[ti]["page_start"], next_start)

        if not ch_topics:
            ch_topics = [
                {
                    "id": f"top_{i + 1}_1",
                    "title": ch.title,
                    "page_start": p_start,
                    "page_end": p_end,
                }
            ]
        elif len(ch_topics) > 15:
            ch_topics = ch_topics[:15]

        chapters.append(
            {
                "id": _slug_id("ch", i + 1),
                "title": ch.title,
                "page_start": p_start,
                "page_end": p_end,
                "topics": ch_topics,
            }
        )

    return chapters


def _try_llm_structure_refinement(
    processed: ProcessedPDF,
    heuristic_chapters: List[Dict[str, Any]],
) -> Optional[List[Dict[str, Any]]]:
    if not settings.is_ai_configured():
        return None

    # Build a compact page-level outline digest for the LLM
    page_snippets: List[str] = []
    max_pages_for_outline = min(processed.page_count, 80)
    step = max(1, processed.page_count // max_pages_for_outline)
    for idx in range(0, processed.page_count, step):
        p = processed.pages[idx]
        snippet = re.sub(r"\s+", " ", p.text[:420]).strip()
        heading_str = ", ".join(h.title for h in p.headings[:5])
        page_snippets.append(
            f"[Page {p.page_number}] Headings: [{heading_str}] | Preview: {snippet}"
        )

    toc_str = "\n".join(
        f"- L{t.level} (p.{t.page}): {t.title}" for t in processed.toc_entries[:60]
    )
    heuristic_str = json.dumps(heuristic_chapters[:20], indent=1)

    prompt = (
        f"You are analyzing a {processed.page_count}-page PDF study document to identify its real hierarchical structure "
        "(Chapters or Major Sections -> Topics/Subtopics).\n"
        "Rules:\n"
        "1. Rely ONLY on the document previews, TOC, and heading candidates below. Do NOT invent topics not in the document.\n"
        "2. If the document lacks formal chapters (e.g., lecture notes, essays, or technical papers), organize it into clear logical major sections and subtopics.\n"
        "3. Every chapter must have 1 to 10 concise topics with accurate 1-indexed page_start and page_end within 1..{total}.\n"
        "4. Cover the whole document cleanly without dropping major pages.\n\n"
        f"Embedded TOC:\n{toc_str or '(none)'}\n\n"
        f"Heuristic Outline:\n{heuristic_str}\n\n"
        "Page Previews:\n" + "\n".join(page_snippets)
    ).replace("{total}", str(processed.page_count))

    try:
        if settings.llm_provider == "openai":
            from openai import OpenAI

            client = OpenAI(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
            )
            resp = client.chat.completions.create(
                model=settings.openai_model,
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Return valid JSON matching: "
                            '{"chapters": [{"title": str, "page_start": int, "page_end": int, '
                            '"topics": [{"title": str, "page_start": int, "page_end": int}]}]}'
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
            )
            raw = resp.choices[0].message.content or ""
            parsed = _LLMStructureResponse.model_validate_json(raw)
        else:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key)
            interaction = client.interactions.create(
                model=settings.gemini_model,
                input=prompt,
                system_instruction="Extract an accurate, non-invented chapter and topic structure from the PDF outline.",
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": _LLMStructureResponse.model_json_schema(),
                },
            )
            parsed = _LLMStructureResponse.model_validate_json(interaction.output_text or "")

        if not parsed.chapters:
            return None

        normalized: List[Dict[str, Any]] = []
        for ci, ch in enumerate(parsed.chapters, start=1):
            c_start = max(1, min(processed.page_count, ch.page_start))
            c_end = max(c_start, min(processed.page_count, ch.page_end))
            topics_out: List[Dict[str, Any]] = []
            for ti, top in enumerate(ch.topics, start=1):
                t_start = max(c_start, min(c_end, top.page_start))
                t_end = max(t_start, min(c_end, top.page_end))
                topics_out.append(
                    {
                        "id": f"top_{ci}_{ti}",
                        "title": top.title.strip(),
                        "page_start": t_start,
                        "page_end": t_end,
                    }
                )
            if not topics_out:
                topics_out.append(
                    {
                        "id": f"top_{ci}_1",
                        "title": ch.title.strip(),
                        "page_start": c_start,
                        "page_end": c_end,
                    }
                )
            normalized.append(
                {
                    "id": f"ch_{ci}",
                    "title": ch.title.strip(),
                    "page_start": c_start,
                    "page_end": c_end,
                    "topics": topics_out,
                }
            )
        return normalized
    except Exception as exc:
        logger.warning("LLM structure refinement fell back to heuristic outline: %s", exc)
        return None


def build_chunks_for_structure(
    processed: ProcessedPDF,
    chapters: List[Dict[str, Any]],
    max_chunk_chars: int = 5500,
    overlap_chars: int = 300,
) -> List[Dict[str, Any]]:
    """
    Create context-preserving text chunks mapped to chapters, topics, and page ranges.
    """
    chunks: List[Dict[str, Any]] = []
    chunk_counter = 1
    page_map = {p.page_number: p.text for p in processed.pages}

    for ch in chapters:
        topics = ch.get("topics") or [
            {
                "id": f"{ch['id']}_t1",
                "title": ch["title"],
                "page_start": ch["page_start"],
                "page_end": ch["page_end"],
            }
        ]
        for topic in topics:
            p_start = max(1, int(topic["page_start"]))
            p_end = min(processed.page_count, max(p_start, int(topic["page_end"])))

            # Combine page texts with explicit page markers
            combined_parts: List[Tuple[int, str]] = []
            for p_num in range(p_start, p_end + 1):
                txt = (page_map.get(p_num) or "").strip()
                if txt:
                    combined_parts.append((p_num, f"[Page {p_num}]\n{txt}"))

            if not combined_parts:
                continue

            full_text = "\n\n".join(part for _, part in combined_parts)
            # Split into overlapping chunks while respecting paragraph boundaries
            pos = 0
            n = len(full_text)
            while pos < n:
                end = min(n, pos + max_chunk_chars)
                if end < n:
                    # Try breaking cleanly at a paragraph or sentence boundary
                    newline_break = full_text.rfind("\n\n", pos + max_chunk_chars // 2, end)
                    if newline_break != -1:
                        end = newline_break
                    else:
                        period_break = full_text.rfind(". ", pos + max_chunk_chars // 2, end)
                        if period_break != -1:
                            end = period_break + 1

                slice_text = full_text[pos:end].strip()
                if slice_text:
                    # Infer actual page span inside this slice
                    page_nums = [int(m) for m in re.findall(r"\[Page (\d+)\]", slice_text)]
                    c_p_start = min(page_nums) if page_nums else p_start
                    c_p_end = max(page_nums) if page_nums else p_end

                    chunks.append(
                        {
                            "id": f"chunk_{chunk_counter}",
                            "chapter_id": ch["id"],
                            "chapter_title": ch["title"],
                            "topic_id": topic["id"],
                            "topic_title": topic["title"],
                            "page_start": c_p_start,
                            "page_end": c_p_end,
                            "text": slice_text,
                            "char_count": len(slice_text),
                        }
                    )
                    chunk_counter += 1

                if end >= n:
                    break
                next_pos = max(pos + 1, end - overlap_chars)
                pos = next_pos

    return chunks


def analyze_document_structure(
    processed: ProcessedPDF,
    progress_cb: ProgressCallback = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    def emit(stage: str, detail: str, pct: int) -> None:
        if progress_cb:
            progress_cb(stage, detail, pct)

    emit("structuring", "Identifying chapters, sections, and topics...", 72)
    heuristic_chapters = _build_deterministic_structure(processed)

    emit("structuring", "Refining semantic topic structure...", 84)
    refined_chapters = _try_llm_structure_refinement(processed, heuristic_chapters)
    chapters = refined_chapters or heuristic_chapters

    emit("chunking", "Building context-preserving content chunks...", 92)
    chunks = build_chunks_for_structure(processed, chapters)

    # Guarantee at least 1 chunk if pages had text
    if not chunks:
        all_text = "\n\n".join(
            f"[Page {p.page_number}]\n{p.text}" for p in processed.pages if p.text.strip()
        )
        if all_text:
            chunks = [
                {
                    "id": "chunk_1",
                    "chapter_id": chapters[0]["id"],
                    "chapter_title": chapters[0]["title"],
                    "topic_id": chapters[0]["topics"][0]["id"],
                    "topic_title": chapters[0]["topics"][0]["title"],
                    "page_start": 1,
                    "page_end": processed.page_count,
                    "text": all_text[:6000],
                    "char_count": min(len(all_text), 6000),
                }
            ]

    return chapters, chunks
