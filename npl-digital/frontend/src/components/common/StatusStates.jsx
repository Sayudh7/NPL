import { AlertCircle, Inbox, Loader2 } from 'lucide-react'

export function LoadingState({ message = 'Loading NPL Digital data...' }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-slate-500">
      <Loader2 className="h-8 w-8 animate-spin text-npl-blue mb-3" />
      <p className="text-sm font-medium">{message}</p>
    </div>
  )
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-center max-w-lg mx-auto my-8">
      <AlertCircle className="h-8 w-8 text-red-600 mx-auto mb-2" />
      <h3 className="text-base font-semibold text-red-900">Unable to Load Data</h3>
      <p className="text-sm text-red-700 mt-1">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 inline-flex items-center rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700 transition"
        >
          Retry
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title, description }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-10 text-center">
      <Inbox className="h-9 w-9 text-slate-400 mx-auto mb-3" />
      <h3 className="text-base font-semibold text-slate-800">{title}</h3>
      <p className="text-sm text-slate-500 mt-1 max-w-md mx-auto">{description}</p>
    </div>
  )
}
