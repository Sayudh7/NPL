import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Radio } from 'lucide-react'
import { EmptyState } from '../common/StatusStates'

export function ScorecardView({ scorecard }) {
  const [activeIdx, setActiveIdx] = useState(0)

  if (!scorecard || !scorecard.innings || scorecard.innings.length === 0) {
    return (
      <EmptyState
        title="Scorecard Not Available Yet"
        description="Innings have not started for this match. Live ball-by-ball scores will appear here once play begins."
      />
    )
  }

  const safeIdx = Math.min(activeIdx, scorecard.innings.length - 1)
  const inn = scorecard.innings[safeIdx]
  const live = scorecard.live_state

  return (
    <div className="space-y-6">
      {/* Live Match Strip (shown when an innings is in progress) */}
      {live && (
        <div className="rounded-xl bg-npl-navy text-white p-5 border border-white/10 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-bold">
                <Radio className="h-3 w-3 animate-pulse" /> LIVE
              </span>
              <span className="font-bold text-sm">
                {live.batting_team_name} — {live.score}/{live.wickets} ({live.overs} ov)
              </span>
            </div>
            <div className="flex flex-wrap gap-4 text-xs text-slate-300">
              <span>CRR: <strong className="text-white">{live.current_run_rate.toFixed(2)}</strong></span>
              {live.target && (
                <span>
                  Target: <strong className="text-npl-gold">{live.target}</strong> (Need{' '}
                  <strong className="text-white">{live.runs_needed}</strong> off{' '}
                  <strong className="text-white">{live.balls_remaining}</strong> balls
                  {live.required_run_rate ? `, RRR ${live.required_run_rate.toFixed(2)}` : ''})
                </span>
              )}
              <span>
                Partnership: <strong className="text-white">{live.partnership_runs}</strong> ({live.partnership_balls})
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
            {live.striker && (
              <div className="rounded-lg bg-white/10 p-3">
                <p className="text-slate-300">Striker *</p>
                <p className="font-bold text-sm mt-0.5">
                  {live.striker.full_name} — {live.striker.runs} ({live.striker.balls})
                </p>
              </div>
            )}
            {live.non_striker && (
              <div className="rounded-lg bg-white/10 p-3">
                <p className="text-slate-300">Non-Striker</p>
                <p className="font-bold text-sm mt-0.5">
                  {live.non_striker.full_name} — {live.non_striker.runs} ({live.non_striker.balls})
                </p>
              </div>
            )}
            {live.current_bowler && (
              <div className="rounded-lg bg-white/10 p-3">
                <p className="text-slate-300">Current Bowler</p>
                <p className="font-bold text-sm mt-0.5">
                  {live.current_bowler.full_name} — {live.current_bowler.wickets}/{live.current_bowler.runs} ({live.current_bowler.overs})
                </p>
              </div>
            )}
          </div>

          {live.recent_deliveries.length > 0 && (
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs text-slate-400 font-semibold">Recent:</span>
              {live.recent_deliveries.map((badge, idx) => (
                <span
                  key={`${badge}-${idx}`}
                  className={`inline-flex h-7 min-w-[28px] px-1.5 items-center justify-center rounded-full text-xs font-bold ${
                    badge === 'W'
                      ? 'bg-npl-crimson text-white'
                      : badge === '6'
                        ? 'bg-npl-gold text-npl-navy'
                        : badge === '4'
                          ? 'bg-npl-blue text-white'
                          : 'bg-white/15 text-white'
                  }`}
                >
                  {badge}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Innings Switcher Tabs */}
      <div className="flex flex-wrap gap-2">
        {scorecard.innings.map((item, idx) => (
          <button
            key={item.innings_id}
            type="button"
            onClick={() => setActiveIdx(idx)}
            className={`px-4 py-2 rounded-lg text-sm font-semibold border transition ${
              safeIdx === idx
                ? 'bg-npl-navy text-white border-npl-navy'
                : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
            }`}
          >
            {item.is_super_over ? 'Super Over: ' : ''}
            {item.batting_team_short_name} {item.total_runs}/{item.total_wickets} ({item.overs})
          </button>
        ))}
      </div>

      {/* Batting Table */}
      <div className="rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm">
        <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-bold text-slate-900">
            {inn.batting_team_name} Innings
            {inn.is_super_over ? ' (Super Over)' : ''}
          </h3>
          <span className="font-display font-extrabold text-slate-900">
            {inn.total_runs}/{inn.total_wickets}{' '}
            <span className="text-xs font-normal text-slate-500">
              ({inn.overs} ov • RR {inn.run_rate.toFixed(2)})
            </span>
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs font-semibold uppercase text-slate-500 bg-white">
                <th className="py-3 px-4">Batter</th>
                <th className="py-3 px-4">Dismissal</th>
                <th className="py-3 px-3 text-right">R</th>
                <th className="py-3 px-3 text-right">B</th>
                <th className="py-3 px-3 text-right">4s</th>
                <th className="py-3 px-3 text-right">6s</th>
                <th className="py-3 px-4 text-right">SR</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {inn.batting.map((b) => (
                <tr key={b.player_id} className="hover:bg-slate-50">
                  <td className="py-2.5 px-4 font-semibold">
                    <Link to={`/players/${b.player_id}`} className="text-slate-900 hover:text-npl-blue">
                      {b.full_name}
                      {!b.is_out && <span className="text-npl-blue ml-1">*</span>}
                    </Link>
                  </td>
                  <td className="py-2.5 px-4 text-xs text-slate-500">{b.dismissal_text}</td>
                  <td className="py-2.5 px-3 text-right font-bold text-slate-900">{b.runs}</td>
                  <td className="py-2.5 px-3 text-right text-slate-600">{b.balls}</td>
                  <td className="py-2.5 px-3 text-right text-slate-600">{b.fours}</td>
                  <td className="py-2.5 px-3 text-right text-slate-600">{b.sixes}</td>
                  <td className="py-2.5 px-4 text-right text-slate-600">
                    {b.strike_rate.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between text-xs text-slate-600 gap-2">
          <span>
            <strong>Extras:</strong> {inn.extras.total} (wd {inn.extras.wides}, nb{' '}
            {inn.extras.no_balls}, b {inn.extras.byes}, lb {inn.extras.leg_byes}
            {inn.extras.penalty > 0 ? `, pen ${inn.extras.penalty}` : ''})
          </span>
          <span className="font-bold text-slate-900">
            Total: {inn.total_runs}/{inn.total_wickets} ({inn.overs} Overs)
          </span>
        </div>
      </div>

      {/* Fall of Wickets */}
      {inn.fall_of_wickets.length > 0 && (
        <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">
            Fall of Wickets
          </h4>
          <div className="flex flex-wrap gap-2">
            {inn.fall_of_wickets.map((fow) => (
              <span
                key={fow.wicket_number}
                className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs text-slate-700"
              >
                <strong>
                  {fow.score}-{fow.wicket_number}
                </strong>{' '}
                ({fow.player_name}, {fow.overs} ov)
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Bowling Table */}
      <div className="rounded-xl bg-white border border-slate-200 overflow-hidden shadow-sm">
        <div className="px-5 py-3.5 bg-slate-50 border-b border-slate-200">
          <h3 className="font-bold text-slate-900">{inn.bowling_team_name} Bowling</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs font-semibold uppercase text-slate-500">
                <th className="py-3 px-4">Bowler</th>
                <th className="py-3 px-3 text-right">O</th>
                <th className="py-3 px-3 text-right">M</th>
                <th className="py-3 px-3 text-right">R</th>
                <th className="py-3 px-3 text-right">W</th>
                <th className="py-3 px-3 text-right">WD</th>
                <th className="py-3 px-3 text-right">NB</th>
                <th className="py-3 px-4 text-right">Econ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {inn.bowling.map((bw) => (
                <tr key={bw.player_id} className="hover:bg-slate-50">
                  <td className="py-2.5 px-4 font-semibold">
                    <Link to={`/players/${bw.player_id}`} className="text-slate-900 hover:text-npl-blue">
                      {bw.full_name}
                    </Link>
                  </td>
                  <td className="py-2.5 px-3 text-right text-slate-700">{bw.overs}</td>
                  <td className="py-2.5 px-3 text-right text-slate-600">{bw.maidens}</td>
                  <td className="py-2.5 px-3 text-right text-slate-700">{bw.runs}</td>
                  <td className="py-2.5 px-3 text-right font-bold text-npl-crimson">{bw.wickets}</td>
                  <td className="py-2.5 px-3 text-right text-slate-500">{bw.wides}</td>
                  <td className="py-2.5 px-3 text-right text-slate-500">{bw.no_balls}</td>
                  <td className="py-2.5 px-4 text-right font-semibold text-slate-800">
                    {bw.economy.toFixed(2)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
