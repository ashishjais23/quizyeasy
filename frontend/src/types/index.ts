export type DifficultyLevel = 'Easy' | 'Medium' | 'Hard' | 'Analytical Thinking'
export type SelectionMode = 'entire_pdf' | 'chapter' | 'topic'
export type OptionKey = 'A' | 'B' | 'C' | 'D'

export interface TopicNode {
  id: string
  title: string
  page_start: number
  page_end: number
  summary?: string | null
}

export interface ChapterNode {
  id: string
  title: string
  page_start: number
  page_end: number
  topics: TopicNode[]
}

export interface DocumentDetail {
  id: string
  filename: string
  file_size_bytes: number
  page_count: number
  extraction_method: string
  ocr_pages: number
  status: string
  word_count: number
  chapters: ChapterNode[]
  created_at: string
  quiz_count: number
}

export interface DocumentListItem {
  id: string
  filename: string
  file_size_bytes: number
  page_count: number
  extraction_method: string
  chapter_count: number
  topic_count: number
  quiz_count: number
  created_at: string
}

export interface QuizGenerateRequest {
  document_id: string
  selection_mode: SelectionMode
  selected_chapter_ids: string[]
  selected_topic_ids: string[]
  num_questions: number
  difficulty: DifficultyLevel
}

export interface MCQOptionMap {
  A: string
  B: string
  C: string
  D: string
}

export interface PublicMCQItem {
  id: number
  topic: string
  question: string
  options: MCQOptionMap
}

export interface QuizSessionResponse {
  quiz_id: string
  document_id: string
  document_filename: string
  title: string
  difficulty: DifficultyLevel
  selection_mode: SelectionMode
  total_questions: number
  questions: PublicMCQItem[]
  warning?: string | null
  created_at: string
}

export interface ReviewedQuestion {
  id: number
  topic: string
  question: string
  options: MCQOptionMap
  selected_answer: OptionKey | null
  correct_answer: OptionKey
  is_correct: boolean
  is_unattempted: boolean
  explanation: string
  source_reference: string
}

export interface QuizResultResponse {
  attempt_id: string
  quiz_id: string
  document_id: string
  title: string
  difficulty: DifficultyLevel
  total_questions: number
  correct_count: number
  incorrect_count: number
  unattempted_count: number
  accuracy_percent: number
  performance_summary: string
  questions: ReviewedQuestion[]
  submitted_at: string
}

export interface HealthResponse {
  status: string
  ai_configured: boolean
  llm_provider: string
  active_model: string
  max_file_size_mb: number
  ocr_available: boolean
}

export interface ProgressEvent {
  stage: string
  message: string
  percent: number
}
