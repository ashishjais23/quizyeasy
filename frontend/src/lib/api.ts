import type {
  DocumentDetail,
  DocumentListItem,
  HealthResponse,
  OptionKey,
  ProgressEvent,
  QuizGenerateRequest,
  QuizResultResponse,
  QuizSessionResponse,
} from '../types'

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')

function apiUrl(path: string): string {
  return `${API_BASE}${path}`
}

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json()
    if (typeof data?.detail === 'string') return data.detail
    if (typeof data?.message === 'string') return data.message
  } catch {
    // ignore JSON parse failure
  }
  return `Request failed with status ${res.status}`
}

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(apiUrl('/api/health'))
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function listDocuments(): Promise<DocumentListItem[]> {
  const res = await fetch(apiUrl('/api/documents'))
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function getDocument(docId: string): Promise<DocumentDetail> {
  const res = await fetch(apiUrl(`/api/documents/${docId}`))
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function deleteDocument(docId: string): Promise<void> {
  const res = await fetch(apiUrl(`/api/documents/${docId}`), {
    method: 'DELETE',
  })
  if (!res.ok) throw new Error(await parseError(res))
}

export async function getQuiz(quizId: string): Promise<QuizSessionResponse> {
  const res = await fetch(apiUrl(`/api/quizzes/${quizId}`))
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function submitQuiz(
  quizId: string,
  answers: Record<string, OptionKey | null>,
): Promise<QuizResultResponse> {
  const res = await fetch(apiUrl(`/api/quizzes/${quizId}/submit`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ answers }),
  })
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export function uploadPdfStream(
  file: File,
  onUploadPercent: (pct: number) => void,
  onProgress: (evt: ProgressEvent) => void,
): Promise<DocumentDetail> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const formData = new FormData()
    formData.append('file', file)

    let processedLen = 0
    let buffer = ''
    let settled = false

    const handleSseText = (chunkText: string) => {
      buffer += chunkText
      const frames = buffer.split('\n\n')
      buffer = frames.pop() ?? ''

      for (const frame of frames) {
        for (const line of frame.split('\n')) {
          if (!line.startsWith('data: ')) continue
          const payloadStr = line.slice(6).trim()
          if (!payloadStr) continue
          try {
            const payload = JSON.parse(payloadStr)
            if (payload.type === 'progress') {
              onProgress({
                stage: payload.stage,
                message: payload.message,
                percent: payload.percent,
              })
            } else if (payload.type === 'complete' && payload.document) {
              settled = true
              resolve(payload.document as DocumentDetail)
            } else if (payload.type === 'error') {
              settled = true
              reject(new Error(payload.message || 'Failed to process PDF.'))
            }
          } catch {
            // ignore partial JSON
          }
        }
      }
    }

    xhr.open('POST', apiUrl('/api/documents/upload-stream'))

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        const pct = Math.round((e.loaded / e.total) * 100)
        onUploadPercent(pct)
      }
    }

    xhr.onprogress = () => {
      const nextText = xhr.responseText.slice(processedLen)
      processedLen = xhr.responseText.length
      if (nextText) handleSseText(nextText)
    }

    xhr.onload = () => {
      const remaining = xhr.responseText.slice(processedLen)
      processedLen = xhr.responseText.length
      if (remaining) handleSseText(remaining)

      if (settled) return
      if (xhr.status >= 400) {
        try {
          const parsed = JSON.parse(xhr.responseText)
          reject(new Error(parsed?.detail || `Upload failed (${xhr.status})`))
        } catch {
          reject(new Error(`Upload failed (${xhr.status})`))
        }
        return
      }
      reject(
        new Error(
          'Server connection was interrupted while processing your PDF. If it is a large scanned PDF, please try again or test with a smaller/text PDF.',
        ),
      )
    }

    xhr.onerror = () => {
      if (!settled) {
        reject(new Error('Network error while uploading PDF. Please check that the backend server is running.'))
      }
    }

    xhr.send(formData)
  })
}

export async function generateQuizStream(
  request: QuizGenerateRequest,
  onProgress: (evt: ProgressEvent) => void,
): Promise<QuizSessionResponse> {
  const res = await fetch(apiUrl('/api/quizzes/generate-stream'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
  })

  if (!res.ok) {
    throw new Error(await parseError(res))
  }
  if (!res.body) {
    throw new Error('Streaming response body unavailable.')
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let finalQuiz: QuizSessionResponse | null = null

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const frames = buffer.split('\n\n')
    buffer = frames.pop() ?? ''

    for (const frame of frames) {
      for (const line of frame.split('\n')) {
        if (!line.startsWith('data: ')) continue
        const raw = line.slice(6).trim()
        if (!raw) continue
        const payload = JSON.parse(raw)
        if (payload.type === 'progress') {
          onProgress({
            stage: payload.stage,
            message: payload.message,
            percent: payload.percent,
          })
        } else if (payload.type === 'error') {
          throw new Error(payload.message || 'Failed to generate MCQs.')
        } else if (payload.type === 'complete' && payload.quiz) {
          finalQuiz = payload.quiz as QuizSessionResponse
        }
      }
    }
  }

  if (!finalQuiz) {
    throw new Error('Quiz generation ended without returning questions.')
  }
  return finalQuiz
}
