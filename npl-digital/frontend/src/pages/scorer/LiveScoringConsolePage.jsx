import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, CheckCircle, Play, Radio, RotateCcw } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { ErrorState, LoadingState } from '../../components/common/StatusStates'

const DISMISSALS = [
  'bowled',
  'caught',
  'caught_and_bowled',
  'lbw',
  'run_out',
  'stumped',
  'hit_wicket',
  'retired_out',
  'retired_hurt',
  'obstructing_the_field',
]

export function LiveScoringConsolePage() {
  const { matchId } = useParams()
  const [match, setMatch] = useState(null)
  const [scorecard, setScorecard] = useState(null)
  const [commentary, setCommentary] = useState([])
  const [allPlayers, setAllPlayers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [feedback, setFeedback] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  // Start innings form
  const [startForm, setStartForm] = useState({
    batting_team_id: '',
    bowling_team_id: '',
    striker_id: '',
    non_striker_id: '',
    bowler_id: '',
    is_super_over: false,
  })

  // Ball entry form
  const [strikerId, setStrikerId] = useState('')
  const [nonStrikerId, setNonStrikerId] = useState('')
  const [bowlerId, setBowlerId] = useState('')
  const [batterRuns, setBatterRuns] = useState(0)
  const [extraType, setExtraType] = useState('')
  const [extraRuns, setExtraRuns] = useState(1)
  const [isWicket, setIsWicket] = useState(false)
  const [dismissalType, setDismissalType] = useState('bowled')
  const [dismissedId, setDismissedId] = useState('')
  const [nextBatterId, setNextBatterId] = useState('')
  const [commentaryText, setCommentaryText] = useState('')

  const loadConsole = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [mRes, scRes, commRes, pRes] = await Promise.all([
        apiClient.get(`/matches/${matchId}`),
        apiClient.get(`/matches/${matchId}/scorecard`),
        apiClient.get(`/matches/${matchId}/commentary`, { params: { limit: 15 } }),
        apiClient.get('/players', { params: { page: 1, page_size: 100 } }),
      ])
      setMatch(mRes.data)
      setScorecard(scRes.data)
      setCommentary(commRes.data)
      setAllPlayers(pRes.data.items)

      const live = scRes.data.live_state
      if (live) {
        if (live.striker) setStrikerId(String(live.striker.player_id))
        if (live.non_striker) setNonStrikerId(String(live.non_striker.player_id))
        if (live.current_bowler) setBowlerId(String(live.current_bowler.player_id))
      } else {
        setStartForm((prev) => ({
          ...prev,
          batting_team_id: prev.batting_team_id || String(mRes.data.team1.team_id),
          bowling_team_id: prev.bowling_team_id || String(mRes.data.team2.team_id),
        }))
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load live scoring console.'))
    } finally {
      setLoading(false)
    }
  }, [matchId])

  useEffect(() => {
    loadConsole()
  }, [loadConsole])

  const handleStartInnings = async (e) => {
    e.preventDefault()
    setFeedback(null)
    setSubmitting(true)
    try {
      await apiClient.post(`/scorer/matches/${matchId}/innings/start`, {
        batting_team_id: Number(startForm.batting_team_id),
        bowling_team_id: Number(startForm.bowling_team_id),
        striker_id: Number(startForm.striker_id),
        non_striker_id: Number(startForm.non_striker_id),
        bowler_id: Number(startForm.bowler_id),
        is_super_over: startForm.is_super_over,
      })
      setFeedback({ type: 'success', text: 'Innings started! Ready for ball-by-ball entry.' })
      await loadConsole()
    } catch (err) {
      setFeedback({ type: 'error', text: extractApiErrorMessage(err) })
    } finally {
      setSubmitting(false)
    }
  }

  const handleRecordBall = async (e) => {
    e.preventDefault()
    if (!scorecard?.live_state) return
    setFeedback(null)
    setSubmitting(true)

    const extras = extraType ? [{ extra_type: extraType, runs: Number(extraRuns) }] : []
    const wicket = isWicket
      ? {
          dismissed_player_id: Number(dismissedId || strikerId),
          dismissal_type: dismissalType,
        }
      : null

    const idempotencyKey =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `ball-${Date.now()}-${Math.random()}`

    try {
      const { data } = await apiClient.post(
        `/scorer/matches/${matchId}/deliveries`,
        {
          innings_id: scorecard.live_state.innings_id,
          striker_id: Number(strikerId),
          non_striker_id: Number(nonStrikerId),
          bowler_id: Number(bowlerId),
          batter_runs: Number(batterRuns),
          is_boundary_four: Number(batterRuns) === 4 && !extraType,
          is_boundary_six: Number(batterRuns) === 6 && !extraType,
          extras,
          wicket,
          next_batter_id: isWicket && nextBatterId ? Number(nextBatterId) : null,
          commentary: commentaryText.trim() || null,
        },
        { headers: { 'Idempotency-Key': idempotencyKey } }
      )

      setBatterRuns(0)
      setExtraType('')
      setExtraRuns(1)
      setIsWicket(false)
      setNextBatterId('')
      setCommentaryText('')
      if (data.next_striker_id) setStrikerId(String(data.next_striker_id))
      if (data.next_non_striker_id) setNonStrikerId(String(data.next_non_striker_id))
      setBowlerId(data.next_bowler_id ? String(data.next_bowler_id) : '')

      setFeedback({
        type: 'success',
        text: `Ball recorded (${data.innings_total_runs}/${data.innings_total_wickets} in ${data.innings_overs_display} ov).`,
      })
      await loadConsole()
    } catch (err) {
      setFeedback({ type: 'error', text: extractApiErrorMessage(err) })
    } finally {
      setSubmitting(false)
    }
  }

  const handleVoidDelivery = async (deliveryId) => {
    const reason = window.prompt('Enter mandatory audit reason to void this delivery:')
    if (!reason || reason.trim().length < 3) return
    try {
      await apiClient.post(`/scorer/matches/${matchId}/deliveries/${deliveryId}/void`, {
        reason: reason.trim(),
      })
      setFeedback({ type: 'success', text: `Delivery #${deliveryId} voided & innings replayed.` })
      await loadConsole()
    } catch (err) {
      setFeedback({ type: 'error', text: extractApiErrorMessage(err) })
    }
  }

  const handleCompleteMatch = async () => {
    try {
      await apiClient.post(`/scorer/matches/${matchId}/complete`, {})
      setFeedback({ type: 'success', text: 'Match finalized and statistics recomputed!' })
      await loadConsole()
    } catch (err) {
      setFeedback({ type: 'error', text: extractApiErrorMessage(err) })
    }
  }

  if (loading) return <LoadingState message="Loading live scoring pad..." />
  if (error) return <ErrorState message={error} onRetry={loadConsole} />
  if (!match) return null

  const live = scorecard?.live_state

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            to="/scorer"
            className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-slate-900"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Assigned Matches
          </Link>
          <h1 className="text-2xl font-extrabold text-slate-900 mt-1">
            Live Scorer Pad: {match.team1.short_name} vs {match.team2.short_name}
          </h1>
        </div>
        <button
          type="button"
          onClick={handleCompleteMatch}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
        >
          <CheckCircle className="h-4 w-4" /> Finalize Match Result
        </button>
      </div>

      {feedback && (
        <div
          className={`rounded-lg px-4 py-3 text-sm font-medium border ${
            feedback.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-red-50 border-red-200 text-red-800'
          }`}
        >
          {feedback.text}
        </div>
      )}

      {/* Active Live Score Header OR Start Innings Panel */}
      {live ? (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <form
            onSubmit={handleRecordBall}
            className="lg:col-span-2 rounded-xl bg-white border border-slate-200 p-6 shadow-sm space-y-5"
          >
            <div className="rounded-lg bg-npl-navy text-white p-4 flex items-center justify-between">
              <div>
                <span className="inline-flex items-center gap-1 text-xs font-bold text-npl-gold">
                  <Radio className="h-3.5 w-3.5 animate-pulse" /> INNINGS {live.innings_number}
                </span>
                <h2 className="text-lg font-bold">{live.batting_team_name}</h2>
              </div>
              <div className="text-right">
                <p className="font-display text-3xl font-extrabold">
                  {live.score}/{live.wickets}
                </p>
                <p className="text-xs text-slate-300">
                  {live.overs} ov {live.target ? `• Target ${live.target}` : ''}
                </p>
              </div>
            </div>

            {/* Active Players */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Striker</label>
                <select
                  required
                  value={strikerId}
                  onChange={(e) => setStrikerId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                >
                  <option value="">Select Striker</option>
                  {allPlayers.map((p) => (
                    <option key={p.player_id} value={p.player_id}>
                      {p.full_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Non-Striker</label>
                <select
                  required
                  value={nonStrikerId}
                  onChange={(e) => setNonStrikerId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                >
                  <option value="">Select Non-Striker</option>
                  {allPlayers.map((p) => (
                    <option key={p.player_id} value={p.player_id}>
                      {p.full_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Bowler</label>
                <select
                  required
                  value={bowlerId}
                  onChange={(e) => setBowlerId(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                >
                  <option value="">Select Bowler</option>
                  {allPlayers.map((p) => (
                    <option key={p.player_id} value={p.player_id}>
                      {p.full_name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Run Buttons */}
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-2">Batter Runs</label>
              <div className="grid grid-cols-6 gap-2">
                {[0, 1, 2, 3, 4, 6].map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setBatterRuns(r)}
                    className={`py-3 rounded-lg font-display text-lg font-extrabold border transition ${
                      batterRuns === r
                        ? 'bg-npl-blue text-white border-npl-blue'
                        : 'bg-slate-50 text-slate-800 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>

            {/* Extras */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Extra Type</label>
                <select
                  value={extraType}
                  onChange={(e) => setExtraType(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">None (Normal Delivery)</option>
                  <option value="wide">Wide</option>
                  <option value="no_ball">No-Ball</option>
                  <option value="bye">Bye</option>
                  <option value="leg_bye">Leg-Bye</option>
                  <option value="penalty">Penalty</option>
                </select>
              </div>
              {extraType && (
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Extra Runs</label>
                  <input
                    type="number"
                    min={1}
                    max={10}
                    value={extraRuns}
                    onChange={(e) => setExtraRuns(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              )}
            </div>

            {/* Wicket Toggle */}
            <div className="rounded-lg border border-slate-200 p-4 space-y-3">
              <label className="inline-flex items-center gap-2 text-sm font-bold text-npl-crimson cursor-pointer">
                <input
                  type="checkbox"
                  checked={isWicket}
                  onChange={(e) => setIsWicket(e.target.checked)}
                />
                Record Wicket on this Delivery
              </label>

              {isWicket && (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
                  <select
                    value={dismissalType}
                    onChange={(e) => setDismissalType(e.target.value)}
                    className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                  >
                    {DISMISSALS.map((d) => (
                      <option key={d} value={d}>
                        {d.replaceAll('_', ' ')}
                      </option>
                    ))}
                  </select>
                  <select
                    value={dismissedId || strikerId}
                    onChange={(e) => setDismissedId(e.target.value)}
                    className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                  >
                    <option value={strikerId}>Striker Out</option>
                    <option value={nonStrikerId}>Non-Striker Out</option>
                  </select>
                  <select
                    value={nextBatterId}
                    onChange={(e) => setNextBatterId(e.target.value)}
                    className="rounded-lg border border-slate-300 px-2.5 py-2 text-xs"
                  >
                    <option value="">Incoming Batter (optional)</option>
                    {allPlayers.map((p) => (
                      <option key={p.player_id} value={p.player_id}>
                        {p.full_name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            <input
              placeholder="Live commentary note (optional)..."
              value={commentaryText}
              onChange={(e) => setCommentaryText(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-npl-crimson py-3 text-sm font-bold text-white hover:bg-red-700 disabled:opacity-50 transition"
            >
              {submitting ? 'Committing Delivery...' : 'Commit Ball to PostgreSQL'}
            </button>
          </form>

          {/* Recent Deliveries + Controlled Void Audit */}
          <div className="rounded-xl bg-white border border-slate-200 p-5 shadow-sm">
            <h3 className="text-sm font-bold text-slate-900 mb-3">Recent Balls (Audit Controls)</h3>
            <div className="divide-y divide-slate-100">
              {commentary.map((c) => (
                <div key={c.delivery_id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                  <div>
                    <span className="font-bold text-slate-900">
                      {c.ball_display} [{c.badge}]
                    </span>
                    <p className="text-slate-500 line-clamp-1">{c.commentary}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleVoidDelivery(c.delivery_id)}
                    title="Void delivery with audit log"
                    className="p-1.5 rounded text-slate-400 hover:text-red-600 hover:bg-red-50"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <form
          onSubmit={handleStartInnings}
          className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm max-w-2xl space-y-4"
        >
          <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
            <Play className="h-5 w-5 text-npl-blue" /> Start New Innings
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <select
              required
              value={startForm.batting_team_id}
              onChange={(e) => {
                const batId = e.target.value
                const bowlId =
                  batId === String(match.team1.team_id)
                    ? String(match.team2.team_id)
                    : String(match.team1.team_id)
                setStartForm({ ...startForm, batting_team_id: batId, bowling_team_id: bowlId })
              }}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value={match.team1.team_id}>Batting: {match.team1.name}</option>
              <option value={match.team2.team_id}>Batting: {match.team2.name}</option>
            </select>
            <select
              required
              value={startForm.striker_id}
              onChange={(e) => setStartForm({ ...startForm, striker_id: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="">Opening Striker</option>
              {allPlayers.map((p) => (
                <option key={p.player_id} value={p.player_id}>
                  {p.full_name}
                </option>
              ))}
            </select>
            <select
              required
              value={startForm.non_striker_id}
              onChange={(e) => setStartForm({ ...startForm, non_striker_id: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="">Opening Non-Striker</option>
              {allPlayers.map((p) => (
                <option key={p.player_id} value={p.player_id}>
                  {p.full_name}
                </option>
              ))}
            </select>
            <select
              required
              value={startForm.bowler_id}
              onChange={(e) => setStartForm({ ...startForm, bowler_id: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="">Opening Bowler</option>
              {allPlayers.map((p) => (
                <option key={p.player_id} value={p.player_id}>
                  {p.full_name}
                </option>
              ))}
            </select>
          </div>
          <label className="inline-flex items-center gap-2 text-sm font-medium text-slate-700">
            <input
              type="checkbox"
              checked={startForm.is_super_over}
              onChange={(e) => setStartForm({ ...startForm, is_super_over: e.target.checked })}
            />
            Super Over Innings (1 over, 2 wickets max)
          </label>
          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-npl-navy py-2.5 text-sm font-semibold text-white hover:bg-npl-deep"
          >
            Start Innings
          </button>
        </form>
      )}
    </div>
  )
}
