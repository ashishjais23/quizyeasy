from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


DifficultyLevel = Literal["Easy", "Medium", "Hard", "Analytical Thinking"]
SelectionMode = Literal["entire_pdf", "chapter", "topic"]


class TopicNode(BaseModel):
    id: str
    title: str
    page_start: int
    page_end: int
    summary: Optional[str] = None


class ChapterNode(BaseModel):
    id: str
    title: str
    page_start: int
    page_end: int
    topics: List[TopicNode] = Field(default_factory=list)


class DocumentChunk(BaseModel):
    id: str
    chapter_id: str
    chapter_title: str
    topic_id: str
    topic_title: str
    page_start: int
    page_end: int
    text: str
    char_count: int


class DocumentDetail(BaseModel):
    id: str
    filename: str
    file_size_bytes: int
    page_count: int
    extraction_method: str
    ocr_pages: int = 0
    status: str
    word_count: int
    chapters: List[ChapterNode]
    created_at: str
    quiz_count: int = 0


class DocumentListItem(BaseModel):
    id: str
    filename: str
    file_size_bytes: int
    page_count: int
    extraction_method: str
    chapter_count: int
    topic_count: int
    quiz_count: int
    created_at: str


class QuizGenerateRequest(BaseModel):
    document_id: str
    selection_mode: SelectionMode
    selected_chapter_ids: List[str] = Field(default_factory=list)
    selected_topic_ids: List[str] = Field(default_factory=list)
    num_questions: int = Field(ge=1, le=50)
    difficulty: DifficultyLevel


class MCQOptionMap(BaseModel):
    A: str
    B: str
    C: str
    D: str


class MCQItem(BaseModel):
    id: int
    topic: str
    question: str
    options: MCQOptionMap
    correct_answer: Literal["A", "B", "C", "D"]
    explanation: str
    source_reference: str

    @field_validator("question", "explanation", "source_reference", "topic")
    @classmethod
    def non_empty_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty")
        return cleaned


class GeneratedQuizPayload(BaseModel):
    title: str
    difficulty: DifficultyLevel
    total_questions: int
    questions: List[MCQItem]


class PublicMCQItem(BaseModel):
    id: int
    topic: str
    question: str
    options: MCQOptionMap


class QuizSessionResponse(BaseModel):
    quiz_id: str
    document_id: str
    document_filename: str
    title: str
    difficulty: DifficultyLevel
    selection_mode: SelectionMode
    total_questions: int
    questions: List[PublicMCQItem]
    warning: Optional[str] = None
    created_at: str


class QuizSubmitRequest(BaseModel):
    answers: Dict[str, Optional[Literal["A", "B", "C", "D"]]]


class ReviewedQuestion(BaseModel):
    id: int
    topic: str
    question: str
    options: MCQOptionMap
    selected_answer: Optional[Literal["A", "B", "C", "D"]]
    correct_answer: Literal["A", "B", "C", "D"]
    is_correct: bool
    is_unattempted: bool
    explanation: str
    source_reference: str


class QuizResultResponse(BaseModel):
    attempt_id: str
    quiz_id: str
    document_id: str
    title: str
    difficulty: DifficultyLevel
    total_questions: int
    correct_count: int
    incorrect_count: int
    unattempted_count: int
    accuracy_percent: float
    performance_summary: str
    questions: List[ReviewedQuestion]
    submitted_at: str


class HealthResponse(BaseModel):
    status: str
    ai_configured: bool
    llm_provider: str
    active_model: str
    max_file_size_mb: int
    ocr_available: bool
