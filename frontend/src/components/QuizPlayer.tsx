import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Flag,
  Loader2,
  Send,
} from 'lucide-react'
import { submitQuiz } from '../lib/api'
import type { OptionKey, QuizResultResponse, QuizSessionResponse } from '../types'

interface QuizPlayerProps {
  quiz: QuizSessionResponse
  onExit: () => void
  onSubmitted: (result: QuizResultResponse) => void
}

const OPTION_KEYS: OptionKey[] = ['A', 'B', 'C', 'D']

export function QuizPlayer({ quiz, onExit, onSubmitted }: QuizPlayerProps) {
  const [currentIdx, setCurrentIdx] = useState(0)
  const [answers, setAnswers] = useState<Record<string, OptionKey | null>>({})
  const [showConfirmSubmit, setShowConfirmSubmit] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const currentQuestion = quiz.questions[currentIdx]
  const total = quiz.questions.length
  const answeredCount = quiz.questions.filter((q) => Boolean(answers[String(q.id)])).length
  const unansweredCount = total - answeredCount
  const progressPercent = total > 0 ? Math.round((answeredCount / total) * 100) : 0

  const selectOption = (key: OptionKey) => {
    setAnswers((prev) => ({
      ...prev,
      [String(currentQuestion.id)]: key,
    }))
  }

  const doSubmit = async () => {
    setSubmitError(null)
    setIsSubmitting(true)
    try {
      const payload: Record<string, OptionKey | null> = {}
      for (const q of quiz.questions) {
        payload[String(q.id)] = answers[String(q.id)] ?? null
      }
      const result = await submitQuiz(quiz.quiz_id, payload)
      onSubmitted(result)
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : 'Failed to submit quiz.')
      setShowConfirmSubmit(false)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleSubmitClick = () => {
    if (unansweredCount > 0) {
      setShowConfirmSubmit(true)
    } else {
      void doSubmit()
    }
  }

  const selectedForCurrent = answers[String(currentQuestion.id)] ?? null

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
      {/* Warning if fewer questions than requested could be grounded */}
      {quiz.warning && (
        <div className="mb-5 flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <p>{quiz.warning}</p>
        </div>
      )}

      {submitError && (
        <div className="mb-5 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          {submitError}
        </div>
      )}

      {/* Top Quiz Header */}
      <div className="mb-6 rounded-[18px] border border-slate-200/90 bg-white p-4 shadow-sm sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-display text-lg font-bold text-slate-900">
                {quiz.title}
              </h1>
              <span className="rounded-full bg-[#635BFF]/10 px-2.5 py-0.5 text-xs font-semibold text-[#635BFF]">
                {quiz.difficulty}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              {quiz.document_filename} • {answeredCount} of {total} answered
            </p>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onExit}
              className="rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 cursor-pointer"
            >
              Exit Quiz
            </button>
            <button
              type="button"
              onClick={handleSubmitClick}
              disabled={isSubmitting}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-60 cursor-pointer"
            >
              {isSubmitting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Send className="h-3.5 w-3.5" />
              )}
              Submit Quiz
            </button>
          </div>
        </div>

        {/* Progress Bar */}
        <div className="mt-4 h-2 w-full overflow-hidden rounded-full bg-slate-100">
          <motion.div
            className="h-full rounded-full bg-gradient-to-r from-[#635BFF] to-[#3B82F6]"
            animate={{ width: `${progressPercent}%` }}
            transition={{ duration: 0.25 }}
          />
        </div>
      </div>

      {/* Main Split: Question Card + Navigation Panel */}
      <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
        {/* Question Card */}
        <AnimatePresence mode="wait">
          <motion.div
            key={currentQuestion.id}
            initial={{ opacity: 0, x: 8 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -8 }}
            transition={{ duration: 0.18 }}
            className="flex flex-col justify-between rounded-[18px] border border-slate-200/90 bg-white p-6 shadow-sm sm:p-8"
          >
            <div>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold tracking-wider text-[#635BFF]">
                  QUESTION {String(currentIdx + 1).padStart(2, '0')} /{' '}
                  {String(total).padStart(2, '0')}
                </span>
                <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">
                  {currentQuestion.topic}
                </span>
              </div>

              <h2 className="font-display text-lg font-bold leading-snug text-slate-900 sm:text-xl">
                {currentQuestion.question}
              </h2>

              <div className="mt-6 space-y-3">
                {OPTION_KEYS.map((key) => {
                  const isSelected = selectedForCurrent === key
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => selectOption(key)}
                      className={`flex w-full items-start gap-3.5 rounded-2xl border p-4 text-left transition-all cursor-pointer ${
                        isSelected
                          ? 'border-[#635BFF] bg-[#635BFF]/[0.06] ring-2 ring-[#635BFF]/15'
                          : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/80'
                      }`}
                    >
                      <span
                        className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-xs font-bold transition-colors ${
                          isSelected
                            ? 'bg-[#635BFF] text-white'
                            : 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {key}
                      </span>
                      <span className="pt-0.5 text-sm leading-relaxed text-slate-800 sm:text-[15px]">
                        {currentQuestion.options[key]}
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Footer Prev/Next Controls */}
            <div className="mt-8 flex items-center justify-between border-t border-slate-100 pt-5">
              <button
                type="button"
                disabled={currentIdx === 0}
                onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
              >
                <ArrowLeft className="h-4 w-4" />
                Previous
              </button>

              {currentIdx < total - 1 ? (
                <button
                  type="button"
                  onClick={() => setCurrentIdx((i) => Math.min(total - 1, i + 1))}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#635BFF] px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-[#635BFF]/20 transition-all hover:bg-[#5249F5] cursor-pointer"
                >
                  Next
                  <ArrowRight className="h-4 w-4" />
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleSubmitClick}
                  disabled={isSubmitting}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-700 cursor-pointer"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Finish & Submit
                </button>
              )}
            </div>
          </motion.div>
        </AnimatePresence>

        {/* Question Navigation Panel */}
        <aside className="h-fit rounded-[18px] border border-slate-200/90 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="font-display text-sm font-bold text-slate-900">
              Question Navigator
            </h3>
            <span className="text-xs font-medium text-slate-500">
              {answeredCount}/{total}
            </span>
          </div>

          <div className="grid grid-cols-5 gap-2">
            {quiz.questions.map((q, idx) => {
              const isCurrent = idx === currentIdx
              const isAnswered = Boolean(answers[String(q.id)])
              return (
                <button
                  key={q.id}
                  type="button"
                  onClick={() => setCurrentIdx(idx)}
                  className={`flex h-10 items-center justify-center rounded-xl text-xs font-bold transition-all cursor-pointer ${
                    isCurrent
                      ? 'border-2 border-[#635BFF] bg-[#635BFF]/10 text-[#635BFF]'
                      : isAnswered
                        ? 'bg-[#635BFF] text-white'
                        : 'border border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {idx + 1}
                </button>
              )
            })}
          </div>

          <div className="mt-5 space-y-2 border-t border-slate-100 pt-4 text-xs text-slate-600">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-sm bg-[#635BFF]" />
                Answered
              </span>
              <span className="font-semibold text-slate-900">{answeredCount}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2">
                <span className="h-3 w-3 rounded-sm border border-slate-300 bg-slate-50" />
                Unanswered
              </span>
              <span className="font-semibold text-slate-900">{unansweredCount}</span>
            </div>
          </div>
        </aside>
      </div>

      {/* Confirm Submit Modal if Unanswered Questions Exist */}
      {showConfirmSubmit && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-xs">
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-amber-100 text-amber-700">
              <Flag className="h-5 w-5" />
            </div>
            <h3 className="font-display text-lg font-bold text-slate-900">
              Submit with {unansweredCount} unanswered{' '}
              {unansweredCount === 1 ? 'question' : 'questions'}?
            </h3>
            <p className="mt-1.5 text-sm text-slate-600">
              Unanswered questions will be marked as unattempted. You can return to
              review them before submitting.
            </p>
            <div className="mt-6 flex items-center justify-end gap-3">
              <button
                type="button"
                onClick={() => setShowConfirmSubmit(false)}
                className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
              >
                Keep Reviewing
              </button>
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => void doSubmit()}
                className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 cursor-pointer"
              >
                {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
                Submit Anyway
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
