import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  AlertCircle,
  ArrowRight,
  FileText,
  FolderOpen,
  Loader2,
  Trash2,
  UploadCloud,
} from 'lucide-react'
import { deleteDocument, getDocument, listDocuments } from '../lib/api'
import { formatBytes, formatDate } from '../lib/format'
import type { DocumentDetail, DocumentListItem } from '../types'

interface MyDocumentsViewProps {
  onOpenDocument: (doc: DocumentDetail) => void
  onGoToUpload: () => void
  onDocumentDeleted: (docId: string) => void
}

export function MyDocumentsView({
  onOpenDocument,
  onGoToUpload,
  onDocumentDeleted,
}: MyDocumentsViewProps) {
  const [documents, setDocuments] = useState<DocumentListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [openingId, setOpeningId] = useState<string | null>(null)
  const [deletingId, setDeletingId] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    listDocuments()
      .then((items) => {
        if (active) setDocuments(items)
      })
      .catch((err) => {
        if (active) {
          setErrorMsg(err instanceof Error ? err.message : 'Failed to load documents.')
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const handleOpen = async (id: string) => {
    setOpeningId(id)
    setErrorMsg(null)
    try {
      const doc = await getDocument(id)
      onOpenDocument(doc)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to open document.')
    } finally {
      setOpeningId(null)
    }
  }

  const handleDelete = async (id: string) => {
    setDeletingId(id)
    setErrorMsg(null)
    try {
      await deleteDocument(id)
      setDocuments((prev) => prev.filter((d) => d.id !== id))
      onDocumentDeleted(id)
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to delete document.')
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-8 sm:px-6 sm:py-10">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-extrabold text-slate-900">
            My Documents
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Reopen any previously processed PDF to generate a new practice quiz.
          </p>
        </div>

        <button
          type="button"
          onClick={onGoToUpload}
          className="inline-flex items-center gap-2 rounded-xl bg-[#635BFF] px-4 py-2.5 text-sm font-semibold text-white shadow-sm shadow-[#635BFF]/20 hover:bg-[#5249F5] cursor-pointer"
        >
          <UploadCloud className="h-4 w-4" />
          Upload New PDF
        </button>
      </div>

      {errorMsg && (
        <div className="mb-5 flex items-center gap-2.5 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
          <span>{errorMsg}</span>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center rounded-[18px] border border-slate-200 bg-white py-16">
          <Loader2 className="h-6 w-6 animate-spin text-[#635BFF]" />
        </div>
      ) : documents.length === 0 ? (
        <div className="rounded-[18px] border border-slate-200 bg-white p-12 text-center shadow-sm">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-slate-100 text-slate-400">
            <FolderOpen className="h-7 w-7" />
          </div>
          <h2 className="font-display text-lg font-bold text-slate-900">
            No documents uploaded yet
          </h2>
          <p className="mt-1.5 text-sm text-slate-500">
            Upload your first lecture note or textbook chapter to start practicing.
          </p>
          <button
            type="button"
            onClick={onGoToUpload}
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-[#635BFF] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#5249F5] cursor-pointer"
          >
            Upload a PDF
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          {documents.map((doc) => (
            <motion.div
              key={doc.id}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="flex flex-col justify-between gap-4 rounded-[16px] border border-slate-200/90 bg-white p-5 shadow-sm transition-shadow hover:shadow-md sm:flex-row sm:items-center"
            >
              <div className="flex items-start gap-3.5">
                <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#635BFF]/10 text-[#635BFF]">
                  <FileText className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="font-display text-base font-bold text-slate-900 break-all">
                    {doc.filename}
                  </h3>
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
                    <span>Uploaded {formatDate(doc.created_at)}</span>
                    <span>•</span>
                    <span>{formatBytes(doc.file_size_bytes)}</span>
                    <span>•</span>
                    <span>{doc.page_count} pages</span>
                    <span>•</span>
                    <span className="font-semibold text-[#635BFF]">
                      {doc.quiz_count}{' '}
                      {doc.quiz_count === 1 ? 'quiz generated' : 'quizzes generated'}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2 self-end sm:self-center">
                <button
                  type="button"
                  disabled={openingId === doc.id}
                  onClick={() => void handleOpen(doc.id)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#635BFF] px-4 py-2 text-xs font-semibold text-white transition-colors hover:bg-[#5249F5] disabled:opacity-60 cursor-pointer"
                >
                  {openingId === doc.id ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <>
                      <span>Open</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </>
                  )}
                </button>

                <button
                  type="button"
                  disabled={deletingId === doc.id}
                  onClick={() => void handleDelete(doc.id)}
                  aria-label={`Delete ${doc.filename}`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50/70 px-3 py-2 text-xs font-semibold text-rose-700 transition-colors hover:bg-rose-100 disabled:opacity-60 cursor-pointer"
                >
                  {deletingId === doc.id ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Trash2 className="h-3.5 w-3.5" />
                  )}
                  <span>Delete</span>
                </button>
              </div>
            </motion.div>
          ))}
        </div>
      )}
    </div>
  )
}
