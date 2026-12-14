import gc
import io
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import pdfplumber
import pymupdf
from PIL import Image

from app.config import settings

logger = logging.getLogger(__name__)

ProgressCallback = Optional[Callable[[str, str, int], None]]


class PDFExtractionError(Exception):
    """Raised when a PDF is invalid, encrypted, corrupted, or unreadable."""


@dataclass
class HeadingCandidate:
    level: int
    title: str
    page: int  # 1-indexed
    source: str  # "toc" or "font" or "pattern"


@dataclass
class ExtractedPage:
    page_number: int  # 1-indexed
    text: str
    used_ocr: bool = False
    headings: List[HeadingCandidate] = field(default_factory=list)


@dataclass
class ProcessedPDF:
    page_count: int
    word_count: int
    extraction_method: str  # "text", "hybrid_ocr", "ocr"
    ocr_pages: int
    pages: List[ExtractedPage]
    toc_entries: List[HeadingCandidate]
    heading_candidates: List[HeadingCandidate]


_ocr_engine = None
_ocr_checked = False
_ocr_available = False


def is_ocr_available() -> bool:
    global _ocr_checked, _ocr_available
    if not settings.enable_local_ocr:
        return False
    if _ocr_checked:
        return _ocr_available
    try:
        from rapidocr import RapidOCR  # noqa: F401

        _ocr_available = True
    except Exception:
        _ocr_available = False
    _ocr_checked = True
    return _ocr_available


def _get_ocr_engine():
    global _ocr_engine
    if _ocr_engine is not None:
        return _ocr_engine
    try:
        import cv2

        cv2.setNumThreads(1)
    except Exception:
        pass

    from rapidocr import RapidOCR

    gc.collect()
    _ocr_engine = RapidOCR(
        params={
            "Global.use_cls": False,
            "Global.max_side_len": 1024,
            "EngineConfig.onnxruntime.intra_op_num_threads": 1,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
            "EngineConfig.onnxruntime.enable_mem_pattern": False,
            "EngineConfig.onnxruntime.enable_cpu_mem_arena": False,
        }
    )
    return _ocr_engine


def _run_ocr_on_page(page: pymupdf.Page) -> str:
    if not is_ocr_available():
        return ""
    engine = _get_ocr_engine()
    # Keep DPI & image dimensions bounded so OCR stays safe on 512 MB containers
    pix = page.get_pixmap(dpi=130, alpha=False)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    del pix
    max_dim = max(img.width, img.height)
    if max_dim > 1280:
        scale = 1280 / max_dim
        img = img.resize(
            (max(1, int(img.width * scale)), max(1, int(img.height * scale))),
            Image.Resampling.LANCZOS,
        )
    result = engine(img)
    img.close()
    gc.collect()

    if result is None:
        return ""
    if hasattr(result, "txts") and result.txts:
        return "\n".join(str(t) for t in result.txts if str(t).strip())
    if isinstance(result, tuple) and result[0]:
        lines = []
        for item in result[0]:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                text_part = item[1]
                if isinstance(text_part, (list, tuple)):
                    text_part = text_part[0]
                if str(text_part).strip():
                    lines.append(str(text_part).strip())
        return "\n".join(lines)
    return ""


CHAPTER_REGEX = re.compile(
    r"^(?:chapter|unit|module|part|lesson)\s+(?:\d+|[ivxlcdm]+)\b[:.\-\s]*(.*)$",
    re.IGNORECASE,
)
NUMBERED_HEADING_REGEX = re.compile(
    r"^(\d+(?:\.\d+){0,2})\s+([A-Z][A-Za-z0-9\s,:\-()/&]{2,80})$"
)


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    cleaned_lines: List[str] = []
    blank_streak = 0
    for ln in lines:
        if not ln:
            blank_streak += 1
            if blank_streak <= 1:
                cleaned_lines.append("")
        else:
            blank_streak = 0
            cleaned_lines.append(ln)
    return "\n".join(cleaned_lines).strip()


def _looks_like_noise_heading(title: str) -> bool:
    t = title.strip()
    if len(t) < 3 or len(t) > 110:
        return True
    if t.isdigit():
        return True
    lower = t.lower()
    if lower.startswith(("page ", "http://", "https://", "www.", "figure ", "fig. ", "table ")):
        return True
    if t.endswith((".", "?", "!", ";", ",")) and not CHAPTER_REGEX.match(t):
        return True
    words = t.split()
    if len(words) > 14:
        return True
    alpha_count = sum(1 for c in t if c.isalpha())
    if alpha_count < 3:
        return True
    return False


def validate_pdf_bytes(raw_bytes: bytes, max_size_bytes: int) -> None:
    if not raw_bytes:
        raise PDFExtractionError("The uploaded file is empty.")
    if len(raw_bytes) > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise PDFExtractionError(f"File exceeds the maximum allowed size of {max_mb} MB.")
    if not raw_bytes[:1024].lstrip().startswith(b"%PDF-"):
        raise PDFExtractionError("Invalid file format. Please upload a valid PDF document.")


def extract_pdf_content(
    pdf_path: Path,
    progress_cb: ProgressCallback = None,
) -> ProcessedPDF:
    def emit(stage: str, detail: str, pct: int) -> None:
        if progress_cb:
            progress_cb(stage, detail, pct)

    emit("validating", "Opening and validating PDF structure...", 10)
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as exc:
        raise PDFExtractionError(
            "Unable to open this PDF file. It may be corrupted or malformed."
        ) from exc

    try:
        if doc.is_encrypted and doc.needs_pass:
            raise PDFExtractionError(
                "This PDF is password-protected. Please upload an unlocked PDF."
            )

        page_count = len(doc)
        if page_count == 0:
            raise PDFExtractionError("This PDF contains zero pages.")

        # 1. Extract TOC bookmarks if embedded
        toc_entries: List[HeadingCandidate] = []
        try:
            raw_toc = doc.get_toc(simple=True) or []
            for level, title, page_num in raw_toc:
                clean_title = re.sub(r"\s+", " ", str(title)).strip()
                if clean_title and 1 <= int(page_num) <= page_count:
                    toc_entries.append(
                        HeadingCandidate(
                            level=min(max(int(level), 1), 3),
                            title=clean_title,
                            page=int(page_num),
                            source="toc",
                        )
                    )
        except Exception:
            toc_entries = []

        emit("extracting", f"Extracting text across {page_count} pages...", 25)

        # 2. Streaming pass: extract plain text & compact line candidates without retaining heavy page dicts
        font_size_weights: Counter[float] = Counter()
        raw_texts: List[str] = []
        raw_line_candidates: List[List[Tuple[str, float, bool]]] = []

        for idx in range(page_count):
            page = doc[idx]
            plain_text = _clean_text(page.get_text("text") or "")
            raw_texts.append(plain_text)

            text_dict = page.get_text("dict")
            page_candidates: List[Tuple[str, float, bool]] = []
            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = [
                        s for s in line.get("spans", []) if (s.get("text") or "").strip()
                    ]
                    if not spans:
                        continue
                    for span in spans:
                        sz = round(float(span.get("size", 11.0)), 1)
                        font_size_weights[sz] += len((span.get("text") or "").strip())

                    line_text = re.sub(
                        r"\s+",
                        " ",
                        " ".join(s.get("text", "") for s in spans),
                    ).strip()
                    if not _looks_like_noise_heading(line_text):
                        max_size = max(float(s.get("size", 11.0)) for s in spans)
                        is_bold = any(
                            bool(int(s.get("flags", 0)) & 16)
                            or "bold" in str(s.get("font", "")).lower()
                            for s in spans
                        )
                        page_candidates.append((line_text, max_size, is_bold))
            raw_line_candidates.append(page_candidates)

        body_font_size = (
            font_size_weights.most_common(1)[0][0] if font_size_weights else 11.0
        )

        # Determine whether PDF is predominantly scanned vs digital text (to avoid firing OCR on cover/diagram pages)
        non_ws_counts = [len(re.sub(r"\s+", "", t)) for t in raw_texts]
        total_non_ws = sum(non_ws_counts)
        sparse_pages = sum(1 for c in non_ws_counts if c < 40)
        text_pages = page_count - sparse_pages
        mostly_digital_pdf = (
            total_non_ws >= 200
            and text_pages >= 1
            and sparse_pages <= max(1, int(page_count * 0.45))
        )

        # 3. Page-by-page pdfplumber / OCR fallback where genuinely needed
        pages: List[ExtractedPage] = []
        heading_candidates: List[HeadingCandidate] = []
        ocr_pages = 0

        for idx in range(page_count):
            page_num = idx + 1
            page = doc[idx]
            text = raw_texts[idx]
            used_ocr = False

            if len(re.sub(r"\s+", "", text)) < 40:
                # Try pdfplumber on sparse pages, then close immediately to keep RAM low
                try:
                    with pdfplumber.open(str(pdf_path)) as plumber_doc:
                        p_text = _clean_text(plumber_doc.pages[idx].extract_text() or "")
                        if len(p_text) > len(text):
                            text = p_text
                except Exception:
                    pass

            if len(re.sub(r"\s+", "", text)) < 40 and not mostly_digital_pdf:
                has_visuals = bool(page.get_images(full=True)) or bool(
                    page.get_drawings()
                )
                if has_visuals:
                    if ocr_pages == 0:
                        emit(
                            "ocr",
                            f"Scanned page detected (page {page_num}). Running OCR extraction...",
                            40,
                        )
                    ocr_text = _clean_text(_run_ocr_on_page(page))
                    if len(ocr_text) > len(text):
                        text = ocr_text
                        used_ocr = True
                        ocr_pages += 1

            # Detect headings for this page
            page_headings: List[HeadingCandidate] = []
            if not used_ocr:
                for line_text, max_size, is_bold in raw_line_candidates[idx]:
                    if CHAPTER_REGEX.match(line_text):
                        page_headings.append(
                            HeadingCandidate(level=1, title=line_text, page=page_num, source="pattern")
                        )
                    elif max_size >= body_font_size * 1.32:
                        page_headings.append(
                            HeadingCandidate(level=1, title=line_text, page=page_num, source="font")
                        )
                    elif max_size >= body_font_size * 1.14 or (
                        is_bold and NUMBERED_HEADING_REGEX.match(line_text)
                    ):
                        m = NUMBERED_HEADING_REGEX.match(line_text)
                        lvl = 2 if (m and "." in m.group(1)) else 1 if m else 2
                        page_headings.append(
                            HeadingCandidate(level=lvl, title=line_text, page=page_num, source="font")
                        )
                    elif is_bold and len(line_text.split()) <= 8 and line_text[0].isupper():
                        page_headings.append(
                            HeadingCandidate(level=2, title=line_text, page=page_num, source="font")
                        )
            else:
                for ln in text.splitlines():
                    ln_s = ln.strip()
                    if _looks_like_noise_heading(ln_s):
                        continue
                    if CHAPTER_REGEX.match(ln_s):
                        page_headings.append(
                            HeadingCandidate(level=1, title=ln_s, page=page_num, source="pattern")
                        )
                    elif NUMBERED_HEADING_REGEX.match(ln_s):
                        m = NUMBERED_HEADING_REGEX.match(ln_s)
                        lvl = 2 if (m and "." in m.group(1)) else 1
                        page_headings.append(
                            HeadingCandidate(level=lvl, title=ln_s, page=page_num, source="pattern")
                        )

            heading_candidates.extend(page_headings)
            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    text=text,
                    used_ocr=used_ocr,
                    headings=page_headings,
                )
            )

            if page_count >= 10 and (idx + 1) % max(1, page_count // 5) == 0:
                pct = 25 + int(40 * (idx + 1) / page_count)
                emit("extracting", f"Processed {idx + 1} of {page_count} pages...", pct)

        total_chars = sum(len(re.sub(r"\s+", "", p.text)) for p in pages)
        total_words = sum(len(p.text.split()) for p in pages)

        if total_chars < 60 or total_words < 12:
            if not is_ocr_available():
                raise PDFExtractionError(
                    "Could not extract readable text from this PDF (it appears to be scanned or image-based, and OCR is disabled on this server)."
                )
            raise PDFExtractionError(
                "Could not extract readable text from this PDF even after OCR. Please check that the PDF contains legible text or clear scans."
            )

        if ocr_pages == page_count:
            extraction_method = "ocr"
        elif ocr_pages > 0:
            extraction_method = "hybrid_ocr"
        else:
            extraction_method = "text"

        return ProcessedPDF(
            page_count=page_count,
            word_count=total_words,
            extraction_method=extraction_method,
            ocr_pages=ocr_pages,
            pages=pages,
            toc_entries=toc_entries,
            heading_candidates=heading_candidates,
        )
    finally:
        doc.close()
