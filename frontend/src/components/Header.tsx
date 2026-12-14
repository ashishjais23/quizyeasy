import { useState } from 'react'
import {
  BookOpenCheck,
  CheckCircle2,
  FolderOpen,
  Home,
  Settings,
  AlertTriangle,
  X,
} from 'lucide-react'
import type { HealthResponse } from '../types'

export type NavTab = 'home' | 'documents'

interface HeaderProps {
  activeTab: NavTab
  onNavigate: (tab: NavTab) => void
  health: HealthResponse | null
}

export function Header({ activeTab, onNavigate, health }: HeaderProps) {
  const [settingsOpen, setSettingsOpen] = useState(false)

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <button
          type="button"
          onClick={() => onNavigate('home')}
          className="flex items-center gap-2.5 text-left transition-opacity hover:opacity-85 cursor-pointer"
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#635BFF] to-[#3B82F6] text-white shadow-sm shadow-[#635BFF]/25">
            <BookOpenCheck className="h-5 w-5" />
          </div>
          <div>
            <span className="font-display text-lg font-bold tracking-tight text-slate-900">
              QuizLens
            </span>
            <span className="ml-2 hidden rounded-full bg-[#635BFF]/10 px-2 py-0.5 text-[11px] font-semibold text-[#635BFF] sm:inline-block">
              Study AI
            </span>
          </div>
        </button>

        <nav className="flex items-center gap-1 sm:gap-2">
          <button
            type="button"
            onClick={() => onNavigate('home')}
            className={`flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition-all cursor-pointer ${
              activeTab === 'home'
                ? 'bg-[#635BFF]/10 text-[#635BFF]'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
          >
            <Home className="h-4 w-4" />
            <span>Home</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('documents')}
            className={`flex items-center gap-2 rounded-xl px-3.5 py-2 text-sm font-medium transition-all cursor-pointer ${
              activeTab === 'documents'
                ? 'bg-[#635BFF]/10 text-[#635BFF]'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
          >
            <FolderOpen className="h-4 w-4" />
            <span>My Documents</span>
          </button>

          <div className="relative ml-1">
            <button
              type="button"
              onClick={() => setSettingsOpen((prev) => !prev)}
              aria-label="System status & configuration"
              className={`flex h-9 w-9 items-center justify-center rounded-xl border transition-all cursor-pointer ${
                health && !health.ai_configured
                  ? 'border-amber-300 bg-amber-50 text-amber-700 hover:bg-amber-100'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50 hover:text-slate-900'
              }`}
            >
              <Settings className="h-4 w-4" />
            </button>

            {settingsOpen && (
              <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-slate-200 bg-white p-4 shadow-xl shadow-slate-200/60">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="font-display text-sm font-bold text-slate-900">
                    System Status
                  </h3>
                  <button
                    type="button"
                    onClick={() => setSettingsOpen(false)}
                    className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 cursor-pointer"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                {health ? (
                  <div className="space-y-2.5 text-xs">
                    <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2">
                      <span className="text-slate-500">AI Engine</span>
                      {health.ai_configured ? (
                        <span className="inline-flex items-center gap-1 font-semibold text-emerald-600">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Connected
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 font-semibold text-amber-600">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          API Key Missing
                        </span>
                      )}
                    </div>
                    <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2">
                      <span className="text-slate-500">Model</span>
                      <span className="font-mono font-medium text-slate-800">
                        {health.active_model}
                      </span>
                    </div>
                    <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2">
                      <span className="text-slate-500">OCR Fallback</span>
                      <span className="font-medium text-slate-800">
                        {health.ocr_available ? 'Enabled (RapidOCR)' : 'Unavailable'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2">
                      <span className="text-slate-500">Max PDF Size</span>
                      <span className="font-medium text-slate-800">
                        {health.max_file_size_mb} MB
                      </span>
                    </div>
                    {!health.ai_configured && (
                      <p className="rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-[11px] leading-relaxed text-amber-800">
                        Set <code className="font-semibold">GEMINI_API_KEY</code> (or{' '}
                        <code className="font-semibold">OPENAI_API_KEY</code>) in your{' '}
                        <code>.env</code> file on the server to enable AI MCQ generation.
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-rose-600">
                    Unable to reach backend API. Make sure the FastAPI server is running.
                  </p>
                )}
              </div>
            )}
          </div>
        </nav>
      </div>
    </header>
  )
}
