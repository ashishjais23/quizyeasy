import { useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  FileText,
  Layers,
  Loader2,
  RefreshCw,
  ScanText,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { uploadPdfStream } from '../lib/api'
import { formatBytes } from '../lib/format'
import type { DocumentDetail, ProgressEvent } from '../types'

interface UploadDashboardProps {
  maxFileSizeMb: number
  activeDocument: DocumentDetail | null
  onDocumentReady: (doc: DocumentDetail) => void
  onRemoveDocument: () => void
  onProceedToConfig: () => void
}

export function UploadDashboard({
  maxFileSizeMb,
  activeDocument,
  onDocumentReady,
  onRemoveDocument,
  onProceedToConfig,
}: UploadDashboardProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [isProcessing, setIsProcessing] = useState(false)
  const [uploadPercent, setUploadPercent] = useState(0)
  const [progressInfo, setProgressInfo] = useState<ProgressEvent | null>(null)
  const [pendingFilename, setPendingFilename] = useState<string>('')
  const [pendingFileSize, setPendingFileSize] = useState<number>(0)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [expandedChapters, setExpandedChapters] = useState<Record<string, boolean>>({})

  const validateAndProcessFile = async (file: File) => {
    setErrorMsg(null)

    if (!file.name.toLowerCase().endsWith('.pdf') && file.type !== 'application/pdf') {
      setErrorMsg('Only PDF documents are accepted. Please select a .pdf file.')
      return
    }
    if (file.size === 0) {
      setErrorMsg('This file is empty. Please choose a valid PDF document.')
      return
    }
    if (file.size > maxFileSizeMb * 1024 * 1024) {
      setErrorMsg(`File exceeds the ${maxFileSizeMb} MB size limit.`)
      return
    }

    setPendingFilename(file.name)
    setPendingFileSize(file.size)
    setIsProcessing(true)
    setUploadPercent(0)
    setProgressInfo({ stage: 'uploading', message: 'Uploading PDF...', percent: 5 })

    try {
      const doc = await uploadPdfStream(
        file,
        (pct) => {
          setUploadPercent(pct)
          if (pct < 100) {
            setProgressInfo({
              stage: 'uploading',
              message: `Uploading PDF (${pct}%)...`,
              percent: Math.max(5, Math.round(pct * 0.15)),
            })
          }
        },
        (evt) => {
          setProgressInfo(evt)
        },
      )

      const defaultExpanded: Record<string, boolean> = {}
      doc.chapters.slice(0, 3).forEach((ch) => {
        defaultExpanded[ch.id] = true
      })
      setExpandedChapters(defaultExpanded)
      onDocumentReady(doc)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to process PDF.')
    } finally {
      setIsProcessing(false)
      if (inputRef.current) inputRef.current.value = ''
    }
  }

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    e.stopPropagation()
    setIsDragging(false)
    if (isProcessing) return
    const file = e.dataTransfer.files?.[0]
    if (file) void validateAndProcessFile(file)
  }

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) void validateAndProcessFile(file)
  }

  const toggleChapter = (id: string) => {
    setExpandedChapters((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const totalTopics = activeDocument
    ? activeDocument.chapters.reduce((sum, ch) => sum + ch.topics.length, 0)
    : 0

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-12">
      {/* Hero */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="mb-8 text-center"
      >
        <div className="mb-3 inline-flex items-center gap-2 rounded-full border border-[#635BFF]/20 bg-[#635BFF]/8 px-3.5 py-1 text-xs font-semibold text-[#635BFF]">
          <BookOpen className="h-3.5 w-3.5" />
          University Exam & Study Companion
        </div>
        <h1 className="font-display text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl lg:text-[42px]">
          Turn your PDFs into smarter practice.
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-base text-slate-600 sm:text-lg">
          Upload your study material and generate intelligent MCQs tailored to your
          preparation.
        </p>
      </motion.div>

      {/* Hidden file input */}
      <input
        ref={inputRef}
        type="file"
        accept=".pdf,application/pdf"
        onChange={handleFileChange}
        className="hidden"
      />

      {/* Error Banner */}
      <AnimatePresence>
        {errorMsg && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            className="mb-6 flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 shadow-sm"
          >
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
            <div className="flex-1">
              <p className="font-semibold">PDF Processing Failed</p>
              <p className="mt-0.5 text-rose-700">{errorMsg}</p>
            </div>
            <button
              type="button"
              onClick={() => setErrorMsg(null)}
              className="rounded-lg px-2 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100 cursor-pointer"
            >
              Dismiss
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Upload / Processing / Uploaded State */}
      {!activeDocument || isProcessing ? (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          onDragOver={(e) => {
            e.preventDefault()
            if (!isProcessing) setIsDragging(true)
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`relative overflow-hidden rounded-[18px] border-2 border-dashed bg-white p-8 text-center shadow-sm transition-all sm:p-12 ${
            isDragging
              ? 'border-[#635BFF] bg-[#635BFF]/[0.03] shadow-md shadow-[#635BFF]/10'
              : 'border-slate-200 hover:border-[#635BFF]/50 hover:shadow-md'
          }`}
        >
          {isProcessing ? (
            <div className="mx-auto max-w-md py-4">
              <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#635BFF]/10 text-[#635BFF]">
                <Loader2 className="h-7 w-7 animate-spin" />
              </div>
              <p className="font-display text-lg font-bold text-slate-900">
                {pendingFilename}
              </p>
              <p className="mt-1 text-xs font-medium text-slate-500">
                {formatBytes(pendingFileSize)}
              </p>

              <div className="mt-6">
                <div className="mb-2 flex items-center justify-between text-xs font-medium">
                  <span className="text-[#635BFF]">
                    {progressInfo?.message || 'Processing document...'}
                  </span>
                  <span className="text-slate-500">
                    {progressInfo?.percent ?? uploadPercent}%
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                  <motion.div
                    className="h-full rounded-full bg-gradient-to-r from-[#635BFF] to-[#3B82F6]"
                    initial={{ width: 0 }}
                    animate={{ width: `${progressInfo?.percent ?? 10}%` }}
                    transition={{ duration: 0.25 }}
                  />
                </div>
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-md">
              <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-[#635BFF]/12 to-[#3B82F6]/12 text-[#635BFF]">
                <UploadCloud className="h-8 w-8" />
              </div>
              <h2 className="font-display text-xl font-bold text-slate-900">
                Drop your PDF study material here
              </h2>
              <p className="mt-2 text-sm text-slate-500">
                Lecture notes, textbook chapters, research papers, or scanned handouts
              </p>

              <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#635BFF] px-5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-[#635BFF]/25 transition-all hover:bg-[#5249F5] active:scale-[0.98] cursor-pointer"
                >
                  <FileText className="h-4 w-4" />
                  Browse Files
                </button>
              </div>

              <div className="mt-6 flex flex-wrap items-center justify-center gap-3 text-xs text-slate-500">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 font-medium text-slate-600">
                  <FileText className="h-3.5 w-3.5 text-[#635BFF]" />
                  PDF only
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 font-medium text-slate-600">
                  Max {maxFileSizeMb} MB
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 font-medium text-slate-600">
                  <ScanText className="h-3.5 w-3.5 text-[#3B82F6]" />
                  OCR Supported
                </span>
              </div>
            </div>
          )}
        </motion.div>
      ) : (
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-6"
        >
          {/* Processed Document Summary Card */}
          <div className="rounded-[18px] border border-slate-200/90 bg-white p-6 shadow-sm">
            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
              <div className="flex items-start gap-4">
                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
                  <FileText className="h-6 w-6" />
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="font-display text-lg font-bold text-slate-900 break-all">
                      {activeDocument.filename}
                    </h2>
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Ready for Practice
                    </span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-500">
                    <span>{formatBytes(activeDocument.file_size_bytes)}</span>
                    <span>{activeDocument.page_count} pages</span>
                    <span>{activeDocument.word_count.toLocaleString()} words</span>
                    <span>
                      {activeDocument.extraction_method === 'ocr'
                        ? 'OCR Extracted'
                        : activeDocument.extraction_method === 'hybrid_ocr'
                          ? `Text + OCR (${activeDocument.ocr_pages} pages)`
                          : 'Text Extracted'}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 self-start sm:self-center">
                <button
                  type="button"
                  onClick={() => inputRef.current?.click()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 cursor-pointer"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Replace
                </button>
                <button
                  type="button"
                  onClick={onRemoveDocument}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50/70 px-3.5 py-2 text-xs font-semibold text-rose-700 transition-colors hover:bg-rose-100 cursor-pointer"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Remove
                </button>
              </div>
            </div>

            {/* Detected Structure Tree */}
            <div className="mt-6 border-t border-slate-100 pt-5">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Layers className="h-4 w-4 text-[#635BFF]" />
                  <h3 className="font-display text-sm font-bold text-slate-900">
                    Detected Document Structure
                  </h3>
                </div>
                <span className="text-xs font-medium text-slate-500">
                  {activeDocument.chapters.length}{' '}
                  {activeDocument.chapters.length === 1 ? 'section' : 'sections'} •{' '}
                  {totalTopics} {totalTopics === 1 ? 'topic' : 'topics'}
                </span>
              </div>

              <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {activeDocument.chapters.map((chapter) => {
                  const isOpen = !!expandedChapters[chapter.id]
                  return (
                    <div
                      key={chapter.id}
                      className="rounded-xl border border-slate-200/80 bg-slate-50/70 transition-colors"
                    >
                      <button
                        type="button"
                        onClick={() => toggleChapter(chapter.id)}
                        className="flex w-full items-center justify-between px-4 py-3 text-left cursor-pointer"
                      >
                        <div className="flex items-center gap-2.5">
                          {isOpen ? (
                            <ChevronDown className="h-4 w-4 shrink-0 text-[#635BFF]" />
                          ) : (
                            <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" />
                          )}
                          <span className="text-sm font-semibold text-slate-800">
                            {chapter.title}
                          </span>
                        </div>
                        <span className="ml-3 shrink-0 rounded-lg bg-white px-2 py-0.5 text-[11px] font-medium text-slate-500 shadow-xs">
                          p. {chapter.page_start}
                          {chapter.page_end > chapter.page_start
                            ? `–${chapter.page_end}`
                            : ''}
                        </span>
                      </button>

                      {isOpen && chapter.topics.length > 0 && (
                        <div className="border-t border-slate-200/70 bg-white px-4 py-2.5 rounded-b-xl">
                          <ul className="space-y-1.5">
                            {chapter.topics.map((topic) => (
                              <li
                                key={topic.id}
                                className="flex items-center justify-between text-xs text-slate-600"
                              >
                                <span className="flex items-center gap-2">
                                  <span className="h-1.5 w-1.5 rounded-full bg-[#3B82F6]" />
                                  {topic.title}
                                </span>
                                <span className="text-[11px] text-slate-400">
                                  p. {topic.page_start}
                                  {topic.page_end > topic.page_start
                                    ? `–${topic.page_end}`
                                    : ''}
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button
                type="button"
                onClick={onProceedToConfig}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-[#635BFF] to-[#3B82F6] px-6 py-3 text-sm font-semibold text-white shadow-md shadow-[#635BFF]/20 transition-all hover:opacity-95 active:scale-[0.99] sm:w-auto cursor-pointer"
              >
                Configure Practice Quiz
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        </motion.div>
      )}
    </div>
  )
}
