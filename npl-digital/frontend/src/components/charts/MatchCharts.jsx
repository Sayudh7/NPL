import { useCallback, useEffect, useState } from 'react'
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
} from 'chart.js'
import { Bar, Line } from 'react-chartjs-2'
import { apiClient, extractApiErrorMessage } from '../../services/apiClient'
import { EmptyState, ErrorState, LoadingState } from '../common/StatusStates'

ChartJS.register(
  CategoryScale,
  LinearScale,
  BarElement,
  LineElement,
  PointElement,
  Title,
  Tooltip,
  Legend
)

const FALLBACK_COLORS = ['#1D4ED8', '#C81E3A', '#F59E0B', '#10B981']

export function MatchCharts({ matchId }) {
  const [charts, setCharts] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadCharts = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const { data } = await apiClient.get(`/matches/${matchId}/charts`)
      setCharts(data)
    } catch (err) {
      setError(extractApiErrorMessage(err, 'Failed to load match analytics charts.'))
    } finally {
      setLoading(false)
    }
  }, [matchId])

  useEffect(() => {
    loadCharts()
  }, [loadCharts])

  if (loading) return <LoadingState message="Calculating over-by-over progression..." />
  if (error) return <ErrorState message={error} onRetry={loadCharts} />
  if (!charts || charts.innings_series.length === 0) {
    return (
      <EmptyState
        title="No Chart Data Yet"
        description="Runs-per-over and Worm graphs appear automatically once deliveries are recorded."
      />
    )
  }

  const maxOver = Math.max(
    ...charts.innings_series.flatMap((s) => s.overs.map((o) => o.over_number)),
    1
  )
  const overLabels = Array.from({ length: maxOver }, (_, idx) => `Ov ${idx + 1}`)

  const manhattanData = {
    labels: overLabels,
    datasets: charts.innings_series.map((s, idx) => {
      const overMap = Object.fromEntries(s.overs.map((o) => [o.over_number, o.runs_in_over]))
      return {
        label: `${s.batting_team_short_name} (Inn ${s.innings_number})`,
        data: overLabels.map((_, i) => overMap[i + 1] ?? null),
        backgroundColor: FALLBACK_COLORS[idx % FALLBACK_COLORS.length],
        borderRadius: 4,
      }
    }),
  }

  const wormData = {
    labels: overLabels,
    datasets: charts.innings_series.map((s, idx) => {
      const overMap = Object.fromEntries(s.overs.map((o) => [o.over_number, o]))
      const color = FALLBACK_COLORS[idx % FALLBACK_COLORS.length]
      return {
        label: `${s.batting_team_name} (Inn ${s.innings_number})`,
        data: overLabels.map((_, i) => overMap[i + 1]?.cumulative_runs ?? null),
        borderColor: color,
        backgroundColor: color,
        tension: 0.25,
        pointRadius: overLabels.map((_, i) => (overMap[i + 1]?.wickets_in_over > 0 ? 6 : 2.5)),
        pointBackgroundColor: overLabels.map((_, i) =>
          overMap[i + 1]?.wickets_in_over > 0 ? '#DC2626' : color
        ),
      }
    }),
  }

  const breakdownData = {
    labels: ['Running (1s-3s)', 'Fours (4s)', 'Sixes (6s)', 'Extras'],
    datasets: charts.innings_series.map((s, idx) => ({
      label: s.batting_team_short_name,
      data: [
        s.run_breakdown.running_runs,
        s.run_breakdown.fours_runs,
        s.run_breakdown.sixes_runs,
        s.run_breakdown.extras,
      ],
      backgroundColor: FALLBACK_COLORS[idx % FALLBACK_COLORS.length],
      borderRadius: 4,
    })),
  }

  const commonOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { position: 'top' } },
  }

  return (
    <div className="space-y-6">
      <div className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm">
        <h3 className="text-base font-bold text-slate-900 mb-1">
          Worm Graph — Cumulative Scoring Progression
        </h3>
        <p className="text-xs text-slate-500 mb-4">
          Red enlarged markers indicate overs in which wickets fell.
        </p>
        <div className="h-72">
          <Line data={wormData} options={commonOptions} />
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm">
          <h3 className="text-base font-bold text-slate-900 mb-4">
            Manhattan Chart — Runs per Over
          </h3>
          <div className="h-64">
            <Bar data={manhattanData} options={commonOptions} />
          </div>
        </div>

        <div className="rounded-xl bg-white border border-slate-200 p-6 shadow-sm">
          <h3 className="text-base font-bold text-slate-900 mb-4">
            Run Source Breakdown (Boundaries vs Running vs Extras)
          </h3>
          <div className="h-64">
            <Bar data={breakdownData} options={commonOptions} />
          </div>
        </div>
      </div>
    </div>
  )
}
