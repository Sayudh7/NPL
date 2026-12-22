import { useCallback, useEffect, useState } from 'react'
import { Calendar, Megaphone, PlusCircle, Shield, Trophy, UserPlus, Users } from 'lucide-react'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { ErrorState, LoadingState } from '../../components/common/StatusStates'

const ADMIN_TABS = [
  { key: 'season', label: 'Create Season', icon: Trophy },
  { key: 'player', label: 'Add Player', icon: UserPlus },
  { key: 'match', label: 'Schedule Match', icon: Calendar },
  { key: 'announcement', label: 'Publish Announcement', icon: Megaphone },
  { key: 'users', label: 'Users & Scorers', icon: Users },
]

export function AdminDashboardPage() {
  const [summary, setSummary] = useState(null)
  const [seasons, setSeasons] = useState([])
  const [teams, setTeams] = useState([])
  const [venues, setVenues] = useState([])
  const [users, setUsers] = useState([])
  const [activeTab, setActiveTab] = useState('season')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [feedback, setFeedback] = useState(null)

  // Form states
  const [seasonForm, setSeasonForm] = useState({
    name: '',
    year: 2027,
    start_date: '2027-11-01',
    end_date: '2027-11-30',
    status: 'upcoming',
  })
  const [playerForm, setPlayerForm] = useState({
    full_name: '',
    nationality: 'Nepal',
    playing_role: 'batter',
    batting_style: 'right_hand',
    bowling_style: '',
  })
  const [matchForm, setMatchForm] = useState({
    season_id: '',
    match_number: 1,
    stage: 'league',
    venue_id: '',
    team1_id: '',
    team2_id: '',
    scheduled_start_utc: '2027-11-01T06:15',
  })
  const [annForm, setAnnForm] = useState({
    season_id: '',
    title: '',
    category: 'announcement',
    summary: '',
    content: '',
  })
  const [userForm, setUserForm] = useState({
    username: '',
    email: '',
    password: '',
    full_name: '',
    role: 'scorer',
  })

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [sumRes, sRes, tRes, vRes, uRes] = await Promise.all([
        apiClient.get('/admin/dashboard/summary'),
        apiClient.get('/seasons'),
        apiClient.get('/teams'),
        apiClient.get('/venues'),
        apiClient.get('/admin/users'),
      ])
      setSummary(sumRes.data)
      setSeasons(sRes.data)
      setTeams(tRes.data)
      setVenues(vRes.data)
      setUsers(uRes.data)
      setMatchForm((prev) => ({
        ...prev,
        season_id: prev.season_id || (sRes.data[0]?.season_id ?? ''),
        venue_id: prev.venue_id || (vRes.data[0]?.venue_id ?? ''),
        team1_id: prev.team1_id || (tRes.data[0]?.team_id ?? ''),
        team2_id: prev.team2_id || (tRes.data[1]?.team_id ?? ''),
      }))
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load Admin Dashboard.'))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const submitForm = async (fn, successMsg) => {
    setFeedback(null)
    try {
      await fn()
      setFeedback({ type: 'success', text: successMsg })
      await loadAll()
    } catch (err) {
      setFeedback({ type: 'error', text: extractApiErrorMessage(err) })
    }
  }

  if (loading) return <LoadingState message="Loading Admin Console..." />
  if (error) return <ErrorState message={error} onRetry={loadAll} />

  const kpis = [
    { label: 'Seasons', value: summary.seasons_count },
    { label: 'Teams', value: summary.teams_count },
    { label: 'Players', value: summary.players_count },
    { label: 'Completed Matches', value: summary.matches_completed },
    { label: 'Scheduled Matches', value: summary.matches_scheduled },
    { label: 'Official Accounts', value: summary.users_count },
  ]

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
      <div className="flex items-center gap-3">
        <div className="h-11 w-11 rounded-xl bg-npl-navy text-npl-gold flex items-center justify-center">
          <Shield className="h-6 w-6" />
        </div>
        <div>
          <h1 className="text-3xl font-extrabold text-slate-900">NPL Admin Dashboard</h1>
          <p className="text-sm text-slate-500">
            Role-protected tournament, squad, fixture, user, and announcement management
          </p>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        {kpis.map((k) => (
          <div key={k.label} className="rounded-xl bg-white border border-slate-200 p-4 shadow-sm">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              {k.label}
            </p>
            <p className="text-2xl font-display font-bold text-slate-900 mt-1">{k.value}</p>
          </div>
        ))}
      </div>

      {/* Tab Bar */}
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3">
        {ADMIN_TABS.map((t) => {
          const Icon = t.icon
          return (
            <button
              key={t.key}
              type="button"
              onClick={() => {
                setActiveTab(t.key)
                setFeedback(null)
              }}
              className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition ${
                activeTab === t.key
                  ? 'bg-npl-navy text-white'
                  : 'bg-white border border-slate-200 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <Icon className="h-4 w-4" /> {t.label}
            </button>
          )
        })}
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

      {/* Tab Panels */}
      <div className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm">
        {activeTab === 'season' && (
          <form
            className="grid grid-cols-1 md:grid-cols-2 gap-4 max-w-2xl"
            onSubmit={(e) => {
              e.preventDefault()
              submitForm(
                () =>
                  apiClient.post('/admin/seasons', {
                    ...seasonForm,
                    year: Number(seasonForm.year),
                  }),
                `Season "${seasonForm.name}" created successfully.`
              )
            }}
          >
            <h2 className="md:col-span-2 text-lg font-bold text-slate-900">Create New Season</h2>
            <input
              required
              placeholder="Season Name (e.g. NPL 2027)"
              value={seasonForm.name}
              onChange={(e) => setSeasonForm({ ...seasonForm, name: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="number"
              required
              value={seasonForm.year}
              onChange={(e) => setSeasonForm({ ...seasonForm, year: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="date"
              required
              value={seasonForm.start_date}
              onChange={(e) => setSeasonForm({ ...seasonForm, start_date: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              type="date"
              required
              value={seasonForm.end_date}
              onChange={(e) => setSeasonForm({ ...seasonForm, end_date: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="md:col-span-2 inline-flex items-center justify-center gap-2 rounded-lg bg-npl-blue px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
            >
              <PlusCircle className="h-4 w-4" /> Create Season
            </button>
          </form>
        )}

        {activeTab === 'player' && (
          <form
            className="grid grid-cols-1 md:grid-cols-2 gap-4 max-w-2xl"
            onSubmit={(e) => {
              e.preventDefault()
              submitForm(
                () =>
                  apiClient.post('/admin/players', {
                    ...playerForm,
                    bowling_style: playerForm.bowling_style || null,
                  }),
                `Player "${playerForm.full_name}" added successfully.`
              )
            }}
          >
            <h2 className="md:col-span-2 text-lg font-bold text-slate-900">Register Player</h2>
            <input
              required
              placeholder="Full Name"
              value={playerForm.full_name}
              onChange={(e) => setPlayerForm({ ...playerForm, full_name: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Nationality"
              value={playerForm.nationality}
              onChange={(e) => setPlayerForm({ ...playerForm, nationality: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <select
              value={playerForm.playing_role}
              onChange={(e) => setPlayerForm({ ...playerForm, playing_role: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="batter">Batter</option>
              <option value="bowler">Bowler</option>
              <option value="all_rounder">All-Rounder</option>
              <option value="wicketkeeper_batter">WK-Batter</option>
            </select>
            <select
              value={playerForm.batting_style}
              onChange={(e) => setPlayerForm({ ...playerForm, batting_style: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              <option value="right_hand">Right-Hand Bat</option>
              <option value="left_hand">Left-Hand Bat</option>
            </select>
            <input
              placeholder="Bowling Style (optional)"
              value={playerForm.bowling_style}
              onChange={(e) => setPlayerForm({ ...playerForm, bowling_style: e.target.value })}
              className="md:col-span-2 rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="md:col-span-2 inline-flex items-center justify-center gap-2 rounded-lg bg-npl-blue px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
            >
              <PlusCircle className="h-4 w-4" /> Register Player
            </button>
          </form>
        )}

        {activeTab === 'match' && (
          <form
            className="grid grid-cols-1 md:grid-cols-2 gap-4 max-w-2xl"
            onSubmit={(e) => {
              e.preventDefault()
              submitForm(
                () =>
                  apiClient.post('/admin/matches', {
                    season_id: Number(matchForm.season_id),
                    match_number: Number(matchForm.match_number),
                    stage: matchForm.stage,
                    venue_id: Number(matchForm.venue_id),
                    team1_id: Number(matchForm.team1_id),
                    team2_id: Number(matchForm.team2_id),
                    scheduled_start_utc: new Date(matchForm.scheduled_start_utc).toISOString(),
                  }),
                `Match #${matchForm.match_number} scheduled successfully.`
              )
            }}
          >
            <h2 className="md:col-span-2 text-lg font-bold text-slate-900">Schedule Fixture</h2>
            <select
              required
              value={matchForm.season_id}
              onChange={(e) => setMatchForm({ ...matchForm, season_id: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {seasons.map((s) => (
                <option key={s.season_id} value={s.season_id}>
                  {s.name}
                </option>
              ))}
            </select>
            <input
              type="number"
              min={1}
              required
              value={matchForm.match_number}
              onChange={(e) => setMatchForm({ ...matchForm, match_number: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              placeholder="Match Number"
            />
            <select
              required
              value={matchForm.team1_id}
              onChange={(e) => setMatchForm({ ...matchForm, team1_id: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {teams.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  Team 1: {t.name}
                </option>
              ))}
            </select>
            <select
              required
              value={matchForm.team2_id}
              onChange={(e) => setMatchForm({ ...matchForm, team2_id: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {teams.map((t) => (
                <option key={t.team_id} value={t.team_id}>
                  Team 2: {t.name}
                </option>
              ))}
            </select>
            <select
              required
              value={matchForm.venue_id}
              onChange={(e) => setMatchForm({ ...matchForm, venue_id: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            >
              {venues.map((v) => (
                <option key={v.venue_id} value={v.venue_id}>
                  {v.name}
                </option>
              ))}
            </select>
            <input
              type="datetime-local"
              required
              value={matchForm.scheduled_start_utc}
              onChange={(e) => setMatchForm({ ...matchForm, scheduled_start_utc: e.target.value })}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="md:col-span-2 inline-flex items-center justify-center gap-2 rounded-lg bg-npl-blue px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
            >
              <PlusCircle className="h-4 w-4" /> Schedule Match
            </button>
          </form>
        )}

        {activeTab === 'announcement' && (
          <form
            className="space-y-4 max-w-2xl"
            onSubmit={(e) => {
              e.preventDefault()
              submitForm(
                () =>
                  apiClient.post('/admin/announcements', {
                    ...annForm,
                    season_id: annForm.season_id ? Number(annForm.season_id) : null,
                    is_published: true,
                  }),
                'Announcement published to the homepage.'
              )
            }}
          >
            <h2 className="text-lg font-bold text-slate-900">Publish Announcement</h2>
            <input
              required
              placeholder="Headline"
              value={annForm.title}
              onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <textarea
              required
              rows={4}
              placeholder="Full announcement details..."
              value={annForm.content}
              onChange={(e) => setAnnForm({ ...annForm, content: e.target.value })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-2 rounded-lg bg-npl-blue px-5 py-2.5 text-sm font-semibold text-white hover:bg-blue-700"
            >
              <Megaphone className="h-4 w-4" /> Publish Announcement
            </button>
          </form>
        )}

        {activeTab === 'users' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
            <div>
              <h2 className="text-lg font-bold text-slate-900 mb-3">Existing Accounts</h2>
              <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
                {users.map((u) => (
                  <div key={u.user_id} className="p-3.5 flex items-center justify-between text-sm">
                    <div>
                      <p className="font-bold text-slate-900">{u.full_name}</p>
                      <p className="text-xs text-slate-500">
                        @{u.username} • {u.email}
                      </p>
                    </div>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-bold uppercase text-slate-700">
                      {u.role}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            <form
              className="space-y-3"
              onSubmit={(e) => {
                e.preventDefault()
                submitForm(
                  () => apiClient.post('/admin/users', userForm),
                  `User @${userForm.username} created.`
                )
              }}
            >
              <h2 className="text-lg font-bold text-slate-900">Create Scorer / Admin Account</h2>
              <input
                required
                placeholder="Username"
                value={userForm.username}
                onChange={(e) => setUserForm({ ...userForm, username: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                required
                placeholder="Full Name"
                value={userForm.full_name}
                onChange={(e) => setUserForm({ ...userForm, full_name: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="email"
                required
                placeholder="Email"
                value={userForm.email}
                onChange={(e) => setUserForm({ ...userForm, email: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <input
                type="password"
                required
                minLength={8}
                placeholder="Password (min 8 chars)"
                value={userForm.password}
                onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <select
                value={userForm.role}
                onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="scorer">Official Scorer</option>
                <option value="admin">Administrator</option>
              </select>
              <button
                type="submit"
                className="w-full rounded-lg bg-npl-navy px-4 py-2.5 text-sm font-semibold text-white hover:bg-npl-deep"
              >
                Create Account
              </button>
            </form>
          </div>
        )}
      </div>
    </div>
  )
}
