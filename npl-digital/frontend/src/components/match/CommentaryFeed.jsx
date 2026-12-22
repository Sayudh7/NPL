import { EmptyState } from '../common/StatusStates'

export function CommentaryFeed({ items, inningsOptions, selectedInnings, onSelectInnings }) {
  return (
    <div className="space-y-4">
      {inningsOptions && inningsOptions.length > 1 && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onSelectInnings('')}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
              selectedInnings === ''
                ? 'bg-npl-navy text-white border-npl-navy'
                : 'bg-white text-slate-700 border-slate-200'
            }`}
          >
            All Innings
          </button>
          {inningsOptions.map((inn) => (
            <button
              key={inn.innings_id}
              type="button"
              onClick={() => onSelectInnings(String(inn.innings_number))}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                selectedInnings === String(inn.innings_number)
                  ? 'bg-npl-navy text-white border-npl-navy'
                  : 'bg-white text-slate-700 border-slate-200'
              }`}
            >
              Innings {inn.innings_number} ({inn.batting_team_short_name})
            </button>
          ))}
        </div>
      )}

      {!items || items.length === 0 ? (
        <EmptyState
          title="No commentary recorded yet"
          description="Ball-by-ball updates will appear here in reverse-chronological order."
        />
      ) : (
        <div className="rounded-xl bg-white border border-slate-200 divide-y divide-slate-100 shadow-sm">
          {items.map((c) => (
            <div key={c.delivery_id} className="p-4 flex items-start gap-4">
              <div className="w-14 shrink-0 text-center">
                <span className="text-xs font-bold text-slate-500 block">{c.ball_display}</span>
                <span
                  className={`mt-1 inline-flex h-7 min-w-[28px] px-1.5 items-center justify-center rounded-full text-xs font-extrabold ${
                    c.is_wicket
                      ? 'bg-npl-crimson text-white'
                      : c.is_six
                        ? 'bg-amber-400 text-npl-navy'
                        : c.is_four
                          ? 'bg-npl-blue text-white'
                          : c.extra_runs > 0
                            ? 'bg-amber-100 text-amber-900'
                            : 'bg-slate-100 text-slate-700'
                  }`}
                >
                  {c.badge}
                </span>
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold text-slate-500">
                  Innings {c.innings_number} • Over {c.over_number} • {c.bowler_name} to{' '}
                  {c.striker_name}
                </p>
                <p className="text-sm text-slate-800 mt-1">{c.commentary}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
