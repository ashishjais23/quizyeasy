import { useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import {
  BookOpen,
  CheckCircle2,
  HelpCircle,
  RotateCcw,
  Sparkles,
  XCircle,
} from 'lucide-react'
import type { OptionKey, QuizResultResponse } from '../types'

interface ResultsScreenProps {
  result: QuizResultResponse
  onRetryQuiz: () => void
  onGenerateAnother: () => void
}

type ReviewFilter = 'all' | 'incorrect' | 'correct' | 'unattempted'
const OPTION_KEYS: OptionKey[] = ['A', 'B', 'C', 'D']

export function ResultsScreen({
  result,
  onRetryQuiz,
  onGenerateAnother,
}: ResultsScreenProps) {
  const [filter, setFilter] = useState<ReviewFilter>('all')

  const filteredQuestions = useMemo(() => {
    if (filter === 'incorrect') {
      return result.questions.filter((q) => !q.is_correct && !q.is_unattempted)
    }
    if (filter === 'correct') {
      return result.questions.filter((q) => q.is_correct)
    }
    if (filter === 'unattempted') {
      return result.questions.filter((q) => q.is_unattempted)
    }
    return result.questions
  }, [filter, result.questions])

  const radius = 52
  const circumference = 2 * Math.PI * radius
  const dashOffset =
    circumference - (Math.min(100, Math.max(0, result.accuracy_percent)) / 100) * circumference

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
      {/* Score Overview Card */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="rounded-[18px] border border-slate-200/90 bg-white p-6 shadow-sm sm:p-8"
      >
        <div className="flex flex-col items-center gap-6 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-col items-center gap-5 sm:flex-row">
            {/* Animated SVG Accuracy Ring */}
            <div className="relative flex h-32 w-32 shrink-0 items-center justify-center">
              <svg className="h-32 w-32 -rotate-90" viewBox="0 0 124 124">
                <circle
                  cx="62"
                  cy="62"
                  r={radius}
                  fill="none"
                  stroke="#E2E8F0"
                  strokeWidth="10"
                />
                <motion.circle
                  cx="62"
                  cy="62"
                  r={radius}
                  fill="none"
                  stroke={
                    result.accuracy_percent >= 75
                      ? '#10B981'
                      : result.accuracy_percent >= 50
                        ? '#3B82F6'
                        : '#635BFF'
                  }
                  strokeWidth="10"
                  strokeLinecap="round"
                  strokeDasharray={circumference}
                  initial={{ strokeDashoffset: circumference }}
                  animate={{ strokeDashoffset: dashOffset }}
                  transition={{ duration: 0.8, ease: 'easeOut' }}
                />
              </svg>
              <div className="absolute text-center">
                <span className="font-display text-2xl font-extrabold text-slate-900">
                  {Math.round(result.accuracy_percent)}%
                </span>
                <p className="text-[11px] font-medium text-slate-500">Accuracy</p>
              </div>
            </div>

            <div className="text-center sm:text-left">
              <span className="inline-block rounded-full bg-[#635BFF]/10 px-2.5 py-0.5 text-xs font-semibold text-[#635BFF]">
                {result.difficulty}
              </span>
              <h1 className="mt-2 font-display text-2xl font-extrabold text-slate-900">
                Your Score: {result.correct_count}/{result.total_questions}
              </h1>
              <p className="mt-1 text-sm font-medium text-slate-700">{result.title}</p>
              <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-500">
                {result.performance_summary}
              </p>
            </div>
          </div>

          <div className="flex w-full flex-col gap-2.5 sm:w-auto">
            <button
              type="button"
              onClick={onRetryQuiz}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-50 cursor-pointer"
            >
              <RotateCcw className="h-4 w-4" />
              Retry Quiz
            </button>
            <button
              type="button"
              onClick={onGenerateAnother}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#635BFF] to-[#3B82F6] px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-[#635BFF]/20 transition-opacity hover:opacity-95 cursor-pointer"
            >
              <Sparkles className="h-4 w-4" />
              Generate Another Quiz
            </button>
          </div>
        </div>

        {/* Breakdown Pills */}
        <div className="mt-6 grid grid-cols-2 gap-3 border-t border-slate-100 pt-6 sm:grid-cols-4">
          <div className="rounded-xl bg-slate-50 px-4 py-3">
            <p className="text-xs font-medium text-slate-500">Total Questions</p>
            <p className="mt-1 font-display text-xl font-bold text-slate-900">
              {result.total_questions}
            </p>
          </div>
          <div className="rounded-xl bg-emerald-50/80 px-4 py-3">
            <p className="text-xs font-medium text-emerald-700">Correct</p>
            <p className="mt-1 font-display text-xl font-bold text-emerald-700">
              {result.correct_count}
            </p>
          </div>
          <div className="rounded-xl bg-rose-50/80 px-4 py-3">
            <p className="text-xs font-medium text-rose-700">Incorrect</p>
            <p className="mt-1 font-display text-xl font-bold text-rose-700">
              {result.incorrect_count}
            </p>
          </div>
          <div className="rounded-xl bg-slate-100/80 px-4 py-3">
            <p className="text-xs font-medium text-slate-600">Unattempted</p>
            <p className="mt-1 font-display text-xl font-bold text-slate-700">
              {result.unattempted_count}
            </p>
          </div>
        </div>
      </motion.div>

      {/* Question Review Header + Filter */}
      <div className="mt-8 mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-lg font-bold text-slate-900">
          Detailed Question Review
        </h2>
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              { id: 'all', label: `All (${result.total_questions})` },
              { id: 'incorrect', label: `Incorrect (${result.incorrect_count})` },
              { id: 'correct', label: `Correct (${result.correct_count})` },
              { id: 'unattempted', label: `Unattempted (${result.unattempted_count})` },
            ] as { id: ReviewFilter; label: string }[]
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setFilter(tab.id)}
              className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                filter === tab.id
                  ? 'bg-[#635BFF] text-white'
                  : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Reviewed Questions */}
      <div className="space-y-4 pb-8">
        {filteredQuestions.map((q) => (
          <div
            key={q.id}
            className="rounded-[18px] border border-slate-200/90 bg-white p-6 shadow-sm"
          >
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-xs font-bold text-slate-500">
                  Question {String(q.id).padStart(2, '0')}
                </span>
                <span className="rounded-lg bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                  {q.topic}
                </span>
              </div>

              {q.is_correct ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Correct
                </span>
              ) : q.is_unattempted ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
                  <HelpCircle className="h-3.5 w-3.5" />
                  Unattempted
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-1 text-xs font-semibold text-rose-700">
                  <XCircle className="h-3.5 w-3.5" />
                  Incorrect
                </span>
              )}
            </div>

            <h3 className="font-display text-base font-bold text-slate-900">
              {q.question}
            </h3>

            <div className="mt-4 grid gap-2.5 sm:grid-cols-2">
              {OPTION_KEYS.map((key) => {
                const isCorrectOpt = q.correct_answer === key
                const isUserChoice = q.selected_answer === key

                let cardStyle = 'border-slate-200 bg-slate-50/50 text-slate-700'
                let badgeStyle = 'bg-slate-200/80 text-slate-700'
                if (isCorrectOpt) {
                  cardStyle = 'border-emerald-300 bg-emerald-50/80 text-emerald-950'
                  badgeStyle = 'bg-emerald-600 text-white'
                } else if (isUserChoice && !isCorrectOpt) {
                  cardStyle = 'border-rose-300 bg-rose-50/80 text-rose-950'
                  badgeStyle = 'bg-rose-600 text-white'
                }

                return (
                  <div
                    key={key}
                    className={`flex items-start gap-2.5 rounded-xl border p-3 text-xs ${cardStyle}`}
                  >
                    <span
                      className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-md font-bold ${badgeStyle}`}
                    >
                      {key}
                    </span>
                    <div className="flex-1 pt-0.5">
                      <p className="text-[13px] leading-snug">{q.options[key]}</p>
                      {isCorrectOpt && (
                        <span className="mt-1 inline-block text-[11px] font-semibold text-emerald-700">
                          Correct Answer
                        </span>
                      )}
                      {isUserChoice && !isCorrectOpt && (
                        <span className="mt-1 inline-block text-[11px] font-semibold text-rose-700">
                          Your Selection
                        </span>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>

            <div className="mt-4 rounded-xl border border-[#3B82F6]/20 bg-blue-50/50 p-4">
              <p className="text-xs font-bold text-[#3B82F6]">Explanation</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-700 sm:text-[13px]">
                {q.explanation}
              </p>
              <div className="mt-2.5 flex items-center gap-1.5 text-[11px] font-medium text-slate-500">
                <BookOpen className="h-3.5 w-3.5 text-[#635BFF]" />
                <span>Source: {q.source_reference}</span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
