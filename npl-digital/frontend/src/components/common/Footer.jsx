export function Footer() {
  return (
    <footer className="bg-npl-navy text-slate-300 border-t border-white/10 mt-16">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs">
        <div>
          <p className="font-display font-bold text-white text-sm">
            NPL DIGITAL — Nepal Premier League Platform
          </p>
          <p className="text-slate-400 mt-0.5">
            Database-driven T20 Cricket Analytics &amp; Ball-by-Ball Scoring Engine
          </p>
        </div>
        <p className="text-slate-400">
          Built with React, FastAPI &amp; PostgreSQL 16
        </p>
      </div>
    </footer>
  )
}
