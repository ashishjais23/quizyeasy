import { useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import {
  AlertCircle,
  ArrowLeft,
  BookOpen,
  Brain,
  Check,
  FileText,
  Flame,
  Layers,
  ListChecks,
  Loader2,
  Sparkles,
  Target,
  Zap,
} from 'lucide-react'
import { generateQuizStream } from '../lib/api'
import type {
  DifficultyLevel,
  DocumentDetail,
  ProgressEvent,
  QuizSessionResponse,
  SelectionMode,
} from '../types'

interface QuizConfigScreenProps {
  document: DocumentDetail
  aiConfigured: boolean
  onBack: () => void
  onQuizGenerated: (quiz: QuizSessionResponse) => void
}

const PRESET_COUNTS = [5, 10, 15, 20, 30]

interface DifficultyCardSpec {
  level: DifficultyLevel
  subtitle: string
  description: string
  icon: typeof Zap
  accentBorder: string
  accentBg: string
  iconStyle: string
  badgeStyle: string
}

const DIFFICULTY_CARDS: DifficultyCardSpec[] = [
  {
    level: 'Easy',
    subtitle: 'Foundational Recall',
    description:
      'Test basic definitions, fundamental concepts, terminology, and direct factual understanding.',
    icon: Zap,
    accentBorder: 'border-emerald-500 ring-2 ring-emerald-500/20',
    accentBg: 'bg-emerald-50/70',
    iconStyle: 'bg-emerald-100 text-emerald-700',
    badgeStyle: 'bg-emerald-600 text-white',
  },
  {
    level: 'Medium',
    subtitle: 'Conceptual Fluency',
    description:
      'Test conceptual understanding, relationships between concepts, applications, and moderate challenges.',
    icon: Target,
    accentBorder: 'border-[#3B82F6] ring-2 ring-[#3B82F6]/20',
    accentBg: 'bg-blue-50/70',
    iconStyle: 'bg-blue-100 text-[#3B82F6]',
    badgeStyle: 'bg-[#3B82F6] text-white',
  },
  {
    level: 'Hard',
    subtitle: 'Deep Mastery',
    description:
      'Test deeper understanding, tricky conceptual distinctions, advanced applications, and multi-step reasoning.',
    icon: Flame,
    accentBorder: 'border-amber-500 ring-2 ring-amber-500/20',
    accentBg: 'bg-amber-50/70',
    iconStyle: 'bg-amber-100 text-amber-700',
    badgeStyle: 'bg-amber-600 text-white',
  },
  {
    level: 'Analytical Thinking',
    subtitle: 'Applied Reasoning',
    description:
      'Test logical reasoning, problem-solving, scenario-based understanding, and applying concepts in new situations.',
    icon: Brain,
    accentBorder: 'border-[#635BFF] ring-2 ring-[#635BFF]/20',
    accentBg: 'bg-[#635BFF]/[0.06]',
    iconStyle: 'bg-[#635BFF]/15 text-[#635BFF]',
    badgeStyle: 'bg-[#635BFF] text-white',
  },
]

export function QuizConfigScreen({
  document,
  aiConfigured,
  onBack,
  onQuizGenerated,
}: QuizConfigScreenProps) {
  const [selectionMode, setSelectionMode] = useState<SelectionMode>('entire_pdf')
  const [selectedChapters, setSelectedChapters] = useState<string[]>([])
  const [selectedTopics, setSelectedTopics] = useState<string[]>([])
  const [questionCount, setQuestionCount] = useState<number>(10)
  const [isCustomCount, setIsCustomCount] = useState<boolean>(false)
  const [customCountInput, setCustomCountInput] = useState<string>('12')
  const [difficulty, setDifficulty] = useState<DifficultyLevel>('Medium')

  const [isGenerating, setIsGenerating] = useState(false)
  const [progress, setProgress] = useState<ProgressEvent | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const effectiveCount = useMemo(() => {
    if (!isCustomCount) return questionCount
    const parsed = parseInt(customCountInput, 10)
    return Number.isNaN(parsed) ? 0 : parsed
  }, [isCustomCount, questionCount, customCountInput])

  const toggleChapter = (id: string) => {
    setSelectedChapters((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const toggleTopic = (id: string) => {
    setSelectedTopics((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const toggleAllTopicsInChapter = (chapterId: string) => {
    const ch = document.chapters.find((c) => c.id === chapterId)
    if (!ch) return
    const topicIds = ch.topics.map((t) => t.id)
    const allSelected = topicIds.every((id) => selectedTopics.includes(id))
    if (allSelected) {
      setSelectedTopics((prev) => prev.filter((id) => !topicIds.includes(id)))
    } else {
      setSelectedTopics((prev) => Array.from(new Set([...prev, ...topicIds])))
    }
  }

  const handleGenerate = async () => {
    setErrorMsg(null)

    if (selectionMode === 'chapter' && selectedChapters.length === 0) {
      setErrorMsg('Please select at least one chapter to practice.')
      return
    }
    if (selectionMode === 'topic' && selectedTopics.length === 0) {
      setErrorMsg('Please select at least one topic to practice.')
      return
    }
    if (effectiveCount < 1 || effectiveCount > 50) {
      setErrorMsg('Please enter a valid number of questions between 1 and 50.')
      return
    }

    setIsGenerating(true)
    setProgress({
      stage: 'analyzing',
      message: 'Analyzing your document...',
      percent: 8,
    })

    try {
      const quiz = await generateQuizStream(
        {
          document_id: document.id,
          selection_mode: selectionMode,
          selected_chapter_ids: selectionMode === 'chapter' ? selectedChapters : [],
          selected_topic_ids: selectionMode === 'topic' ? selectedTopics : [],
          num_questions: effectiveCount,
          difficulty,
        },
        (evt) => {
          setProgress(evt)
        },
      )
      onQuizGenerated(quiz)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to generate MCQs.')
    } finally {
      setIsGenerating(false)
    }
  }

  if (isGenerating) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-16 sm:px-6">
        <motion.div
          initial={{ opacity: 0, scale: 0.98 }}
          animate={{ opacity: 1, scale: 1 }}
          className="rounded-[18px] border border-slate-200 bg-white p-8 text-center shadow-sm sm:p-12"
        >
          <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-[#635BFF]/15 to-[#3B82F6]/15 text-[#635BFF]">
            <Loader2 className="h-8 w-8 animate-spin" />
          </div>
          <h2 className="font-display text-2xl font-bold text-slate-900">
            Crafting Your Practice Quiz
          </h2>
          <p className="mt-2 text-sm text-slate-500">
            {document.filename} • {effectiveCount} Questions • {difficulty}
          </p>

          <div className="mx-auto mt-8 max-w-md">
            <div className="mb-2 flex items-center justify-between text-xs font-semibold">
              <span className="text-[#635BFF]">
                {progress?.message || 'Preparing questions...'}
              </span>
              <span className="text-slate-500">{progress?.percent ?? 10}%</span>
            </div>
            <div className="h-3 w-full overflow-hidden rounded-full bg-slate-100">
              <motion.div
                className="h-full rounded-full bg-gradient-to-r from-[#635BFF] to-[#3B82F6]"
                animate={{ width: `${progress?.percent ?? 10}%` }}
                transition={{ duration: 0.35 }}
              />
            </div>
          </div>
        </motion.div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
      {/* Top Bar */}
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-200/60 hover:text-slate-900 cursor-pointer"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Document
        </button>

        <div className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs">
          <FileText className="h-3.5 w-3.5 text-[#635BFF]" />
          <span className="max-w-[240px] truncate">{document.filename}</span>
          <span className="text-slate-400">•</span>
          <span className="text-slate-500">{document.page_count} pages</span>
        </div>
      </div>

      {!aiConfigured && (
        <div className="mb-6 flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">AI API Key Not Configured</p>
            <p className="mt-0.5 text-xs text-amber-800">
              Configure <code className="font-semibold">GEMINI_API_KEY</code> (or{' '}
              <code className="font-semibold">OPENAI_API_KEY</code>) in your server{' '}
              <code>.env</code> file before generating MCQs.
            </p>
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="mb-6 flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <p className="flex-1">{errorMsg}</p>
        </div>
      )}

      <div className="space-y-8">
        {/* Section A: Content Selection */}
        <section className="rounded-[18px] border border-slate-200/90 bg-white p-6 shadow-sm">
          <div className="mb-4">
            <span className="text-xs font-bold uppercase tracking-wider text-[#635BFF]">
              Step 1 of 3
            </span>
            <h2 className="mt-1 font-display text-xl font-bold text-slate-900">
              What would you like to practice?
            </h2>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            {[
              {
                mode: 'entire_pdf' as SelectionMode,
                title: 'Entire PDF',
                desc: 'Balanced questions across all sections',
                icon: BookOpen,
              },
              {
                mode: 'chapter' as SelectionMode,
                title: 'Specific Chapter',
                desc: 'Choose one or more chapters',
                icon: Layers,
              },
              {
                mode: 'topic' as SelectionMode,
                title: 'Specific Topic',
                desc: 'Target one or multiple topics',
                icon: ListChecks,
              },
            ].map((opt) => {
              const Icon = opt.icon
              const active = selectionMode === opt.mode
              return (
                <button
                  key={opt.mode}
                  type="button"
                  onClick={() => setSelectionMode(opt.mode)}
                  className={`flex flex-col items-start rounded-2xl border p-4 text-left transition-all cursor-pointer ${
                    active
                      ? 'border-[#635BFF] bg-[#635BFF]/[0.05] ring-2 ring-[#635BFF]/15'
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/70'
                  }`}
                >
                  <div
                    className={`mb-3 flex h-9 w-9 items-center justify-center rounded-xl ${
                      active
                        ? 'bg-[#635BFF] text-white'
                        : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                  </div>
                  <span className="font-display text-sm font-bold text-slate-900">
                    {opt.title}
                  </span>
                  <span className="mt-1 text-xs text-slate-500">{opt.desc}</span>
                </button>
              )
            })}
          </div>

          {/* Chapter Picker */}
          {selectionMode === 'chapter' && (
            <div className="mt-5 border-t border-slate-100 pt-5">
              <div className="mb-3 flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-700">
                  Select Chapters ({selectedChapters.length} selected)
                </span>
                <button
                  type="button"
                  onClick={() =>
                    setSelectedChapters(
                      selectedChapters.length === document.chapters.length
                        ? []
                        : document.chapters.map((c) => c.id),
                    )
                  }
                  className="font-semibold text-[#635BFF] hover:underline cursor-pointer"
                >
                  {selectedChapters.length === document.chapters.length
                    ? 'Clear all'
                    : 'Select all'}
                </button>
              </div>
              <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                {document.chapters.map((ch) => {
                  const checked = selectedChapters.includes(ch.id)
                  return (
                    <button
                      key={ch.id}
                      type="button"
                      onClick={() => toggleChapter(ch.id)}
                      className={`flex w-full items-center justify-between rounded-xl border px-4 py-3 text-left transition-all cursor-pointer ${
                        checked
                          ? 'border-[#635BFF] bg-[#635BFF]/[0.04]'
                          : 'border-slate-200 bg-white hover:bg-slate-50'
                      }`}
                    >
                      <div className="flex items-center gap-3">
                        <span
                          className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border text-white transition-colors ${
                            checked
                              ? 'border-[#635BFF] bg-[#635BFF]'
                              : 'border-slate-300 bg-white'
                          }`}
                        >
                          {checked && <Check className="h-3.5 w-3.5" />}
                        </span>
                        <div>
                          <p className="text-sm font-semibold text-slate-800">
                            {ch.title}
                          </p>
                          <p className="text-xs text-slate-500">
                            {ch.topics.length}{' '}
                            {ch.topics.length === 1 ? 'topic' : 'topics'} • Pages{' '}
                            {ch.page_start}–{ch.page_end}
                          </p>
                        </div>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          {/* Topic Picker */}
          {selectionMode === 'topic' && (
            <div className="mt-5 border-t border-slate-100 pt-5">
              <div className="mb-3 flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-700">
                  Select Topics ({selectedTopics.length} selected)
                </span>
                {selectedTopics.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setSelectedTopics([])}
                    className="font-semibold text-[#635BFF] hover:underline cursor-pointer"
                  >
                    Clear selection
                  </button>
                )}
              </div>
              <div className="max-h-72 space-y-4 overflow-y-auto pr-1">
                {document.chapters.map((ch) => {
                  const allInCh = ch.topics.every((t) => selectedTopics.includes(t.id))
                  return (
                    <div
                      key={ch.id}
                      className="rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5"
                    >
                      <div className="mb-2.5 flex items-center justify-between">
                        <span className="text-xs font-bold text-slate-700">
                          {ch.title}
                        </span>
                        <button
                          type="button"
                          onClick={() => toggleAllTopicsInChapter(ch.id)}
                          className="text-[11px] font-semibold text-[#635BFF] hover:underline cursor-pointer"
                        >
                          {allInCh ? 'Deselect chapter' : 'Select all'}
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {ch.topics.map((topic) => {
                          const checked = selectedTopics.includes(topic.id)
                          return (
                            <button
                              key={topic.id}
                              type="button"
                              onClick={() => toggleTopic(topic.id)}
                              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-all cursor-pointer ${
                                checked
                                  ? 'border-[#635BFF] bg-[#635BFF] text-white shadow-xs'
                                  : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300'
                              }`}
                            >
                              {checked && <Check className="h-3 w-3" />}
                              <span>{topic.title}</span>
                            </button>
                          )
                        })}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          )}
        </section>

        {/* Section B: Number of Questions */}
        <section className="rounded-[18px] border border-slate-200/90 bg-white p-6 shadow-sm">
          <div className="mb-4">
            <span className="text-xs font-bold uppercase tracking-wider text-[#635BFF]">
              Step 2 of 3
            </span>
            <h2 className="mt-1 font-display text-xl font-bold text-slate-900">
              How many questions would you like?
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {PRESET_COUNTS.map((cnt) => {
              const active = !isCustomCount && questionCount === cnt
              return (
                <button
                  key={cnt}
                  type="button"
                  onClick={() => {
                    setIsCustomCount(false)
                    setQuestionCount(cnt)
                  }}
                  className={`min-w-[64px] rounded-xl border px-4 py-2.5 text-sm font-semibold transition-all cursor-pointer ${
                    active
                      ? 'border-[#635BFF] bg-[#635BFF] text-white shadow-sm shadow-[#635BFF]/20'
                      : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50'
                  }`}
                >
                  {cnt}
                </button>
              )
            })}

            <button
              type="button"
              onClick={() => setIsCustomCount(true)}
              className={`rounded-xl border px-4 py-2.5 text-sm font-semibold transition-all cursor-pointer ${
                isCustomCount
                  ? 'border-[#635BFF] bg-[#635BFF] text-white shadow-sm shadow-[#635BFF]/20'
                  : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50'
              }`}
            >
              Custom
            </button>

            {isCustomCount && (
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={customCountInput}
                  onChange={(e) => setCustomCountInput(e.target.value)}
                  placeholder="1–50"
                  className="w-24 rounded-xl border border-[#635BFF] bg-white px-3 py-2 text-sm font-semibold text-slate-900 outline-none ring-2 ring-[#635BFF]/15"
                />
                <span className="text-xs text-slate-500">questions (max 50)</span>
              </div>
            )}
          </div>
        </section>

        {/* Section C: Difficulty Level */}
        <section className="rounded-[18px] border border-slate-200/90 bg-white p-6 shadow-sm">
          <div className="mb-4">
            <span className="text-xs font-bold uppercase tracking-wider text-[#635BFF]">
              Step 3 of 3
            </span>
            <h2 className="mt-1 font-display text-xl font-bold text-slate-900">
              Select Difficulty Level
            </h2>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            {DIFFICULTY_CARDS.map((card) => {
              const Icon = card.icon
              const selected = difficulty === card.level
              return (
                <button
                  key={card.level}
                  type="button"
                  onClick={() => setDifficulty(card.level)}
                  className={`group relative flex flex-col items-start rounded-2xl border p-5 text-left transition-all hover:-translate-y-0.5 cursor-pointer ${
                    selected
                      ? `${card.accentBorder} ${card.accentBg} shadow-sm`
                      : 'border-slate-200 bg-white hover:border-slate-300 hover:shadow-sm'
                  }`}
                >
                  <div className="mb-3 flex w-full items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div
                        className={`flex h-10 w-10 items-center justify-center rounded-xl ${card.iconStyle}`}
                      >
                        <Icon className="h-5 w-5" />
                      </div>
                      <div>
                        <h3 className="font-display text-base font-bold text-slate-900">
                          {card.level}
                        </h3>
                        <p className="text-xs font-medium text-slate-500">
                          {card.subtitle}
                        </p>
                      </div>
                    </div>

                    {selected && (
                      <span
                        className={`flex h-6 w-6 items-center justify-center rounded-full ${card.badgeStyle}`}
                      >
                        <Check className="h-3.5 w-3.5" />
                      </span>
                    )}
                  </div>
                  <p className="text-xs leading-relaxed text-slate-600">
                    {card.description}
                  </p>
                </button>
              )
            })}
          </div>
        </section>

        {/* Generate CTA */}
        <div className="flex justify-end pb-6">
          <button
            type="button"
            onClick={handleGenerate}
            className="inline-flex w-full items-center justify-center gap-2.5 rounded-2xl bg-gradient-to-r from-[#635BFF] to-[#3B82F6] px-8 py-4 text-base font-bold text-white shadow-lg shadow-[#635BFF]/25 transition-all hover:opacity-95 active:scale-[0.99] sm:w-auto cursor-pointer"
          >
            <Sparkles className="h-5 w-5" />
            Generate My MCQs
          </button>
        </div>
      </div>
    </div>
  )
}
