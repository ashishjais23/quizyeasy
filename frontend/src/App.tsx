import { useEffect, useState } from 'react'
import { Header, type NavTab } from './components/Header'
import { MyDocumentsView } from './components/MyDocumentsView'
import { QuizConfigScreen } from './components/QuizConfigScreen'
import { QuizPlayer } from './components/QuizPlayer'
import { ResultsScreen } from './components/ResultsScreen'
import { UploadDashboard } from './components/UploadDashboard'
import { deleteDocument, getHealth, getQuiz } from './lib/api'
import type {
  DocumentDetail,
  HealthResponse,
  QuizResultResponse,
  QuizSessionResponse,
} from './types'

type AppScreen = 'upload' | 'configure' | 'quiz' | 'results' | 'documents'

export function App() {
  const [screen, setScreen] = useState<AppScreen>('upload')
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [activeDocument, setActiveDocument] = useState<DocumentDetail | null>(null)
  const [activeQuiz, setActiveQuiz] = useState<QuizSessionResponse | null>(null)
  const [quizResult, setQuizResult] = useState<QuizResultResponse | null>(null)
  const [quizAttemptKey, setQuizAttemptKey] = useState(0)

  useEffect(() => {
    void getHealth()
      .then(setHealth)
      .catch(() => setHealth(null))
  }, [])

  const navTab: NavTab = screen === 'documents' ? 'documents' : 'home'

  const handleNavigate = (tab: NavTab) => {
    if (tab === 'documents') {
      setScreen('documents')
    } else {
      setScreen('upload')
    }
  }

  const handleRemoveActiveDoc = async () => {
    if (!activeDocument) return
    const idToRemove = activeDocument.id
    setActiveDocument(null)
    setActiveQuiz(null)
    setQuizResult(null)
    try {
      await deleteDocument(idToRemove)
    } catch {
      // Ignore if already deleted
    }
  }

  const handleRetryQuiz = async () => {
    if (!activeQuiz) return
    try {
      const freshSession = await getQuiz(activeQuiz.quiz_id)
      setActiveQuiz(freshSession)
    } catch {
      // Fall back to existing quiz object
    }
    setQuizResult(null)
    setQuizAttemptKey((k) => k + 1)
    setScreen('quiz')
  }

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900">
      <Header activeTab={navTab} onNavigate={handleNavigate} health={health} />

      <main>
        {screen === 'upload' && (
          <UploadDashboard
            maxFileSizeMb={health?.max_file_size_mb ?? 50}
            activeDocument={activeDocument}
            onDocumentReady={(doc) => {
              setActiveDocument(doc)
              setActiveQuiz(null)
              setQuizResult(null)
            }}
            onRemoveDocument={() => void handleRemoveActiveDoc()}
            onProceedToConfig={() => setScreen('configure')}
          />
        )}

        {screen === 'configure' && activeDocument && (
          <QuizConfigScreen
            document={activeDocument}
            aiConfigured={health?.ai_configured ?? true}
            onBack={() => setScreen('upload')}
            onQuizGenerated={(quiz) => {
              setActiveQuiz(quiz)
              setQuizResult(null)
              setQuizAttemptKey((k) => k + 1)
              setScreen('quiz')
            }}
          />
        )}

        {screen === 'quiz' && activeQuiz && (
          <QuizPlayer
            key={`${activeQuiz.quiz_id}-${quizAttemptKey}`}
            quiz={activeQuiz}
            onExit={() => setScreen('configure')}
            onSubmitted={(result) => {
              setQuizResult(result)
              setScreen('results')
            }}
          />
        )}

        {screen === 'results' && quizResult && (
          <ResultsScreen
            result={quizResult}
            onRetryQuiz={() => void handleRetryQuiz()}
            onGenerateAnother={() => {
              setQuizResult(null)
              if (activeDocument) {
                setScreen('configure')
              } else {
                setScreen('upload')
              }
            }}
          />
        )}

        {screen === 'documents' && (
          <MyDocumentsView
            onOpenDocument={(doc) => {
              setActiveDocument(doc)
              setActiveQuiz(null)
              setQuizResult(null)
              setScreen('configure')
            }}
            onGoToUpload={() => setScreen('upload')}
            onDocumentDeleted={(deletedId) => {
              if (activeDocument?.id === deletedId) {
                setActiveDocument(null)
                setActiveQuiz(null)
                setQuizResult(null)
              }
            }}
          />
        )}
      </main>
    </div>
  )
}

export default App
