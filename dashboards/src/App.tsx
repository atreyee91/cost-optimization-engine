import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';
import { CostTrendChart, CostBreakdownChart, CostBarChart } from './components/Charts';
import { ExpensiveQueriesTable, FrequentQueriesTable } from './components/QueryTable';
import { RecommendationsPanel, AnomalyAlerts, LifecyclePipeline } from './components/Panels';
import { useCostSummary, useCostsByTeam, useCostsByWarehouse, useExpensiveQueries, useFrequentQueries, useRecommendations, useLifecycleTables, useAnomalies } from './hooks/useData';
import { formatCurrency, formatNumber } from './lib/utils';
import { DollarSign, Activity, TrendingUp, AlertTriangle, RefreshCw, Download, Moon, Sun } from 'lucide-react';

const queryClient = new QueryClient();

function Dashboard() {
  const [days, setDays] = useState(30);
  const [darkMode, setDarkMode] = useState(false);

  // Data fetching
  const { data: costSummary, isLoading: costLoading } = useCostSummary(days);
  const { data: costsByTeam } = useCostsByTeam(days);
  const { data: costsByWarehouse } = useCostsByWarehouse(days);
  const { data: expensiveQueries } = useExpensiveQueries(20);
  const { data: frequentQueries } = useFrequentQueries(20);
  const { data: recommendations } = useRecommendations();
  const { data: lifecycleTables } = useLifecycleTables();
  const { data: anomalies } = useAnomalies();

  const toggleDarkMode = () => {
    setDarkMode(!darkMode);
    document.documentElement.classList.toggle('dark', !darkMode);
  };

  return (
    <div className="min-h-screen bg-background">
      {/* Header */}
      <header className="border-b bg-card">
        <div className="container mx-auto px-4 py-4">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold">Cost Optimization Dashboard</h1>
              <p className="text-sm text-muted-foreground">Cloud cost analytics and recommendations</p>
            </div>
            <div className="flex items-center gap-4">
              {/* Date Range Selector */}
              <select
                value={days}
                onChange={(e) => setDays(Number(e.target.value))}
                className="px-3 py-2 border rounded-lg bg-background"
              >
                <option value={7}>Last 7 days</option>
                <option value={30}>Last 30 days</option>
                <option value={90}>Last 90 days</option>
              </select>

              {/* Actions */}
              <button className="p-2 rounded-lg hover:bg-muted">
                <RefreshCw className="w-5 h-5" />
              </button>
              <button className="p-2 rounded-lg hover:bg-muted">
                <Download className="w-5 h-5" />
              </button>
              <button onClick={toggleDarkMode} className="p-2 rounded-lg hover:bg-muted">
                {darkMode ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="container mx-auto px-4 py-6">
        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="p-4 border rounded-lg bg-card">
            <div className="flex items-center gap-2 text-muted-foreground">
              <DollarSign className="w-4 h-4" />
              <span className="text-sm">Total Cost</span>
            </div>
            <div className="text-2xl font-bold mt-1">
              {costLoading ? '...' : formatCurrency(costSummary?.total_cost || 0)}
            </div>
            <div className="text-xs text-muted-foreground mt-1">
              Last {days} days
            </div>
          </div>

          <div className="p-4 border rounded-lg bg-card">
            <div className="flex items-center gap-2 text-muted-foreground">
              <Activity className="w-4 h-4" />
              <span className="text-sm">Total Queries</span>
            </div>
            <div className="text-2xl font-bold mt-1">
              {costLoading ? '...' : formatNumber(costSummary?.total_queries || 0)}
            </div>
            <div className="text-xs text-muted-foreground mt-1">
              Avg: {costSummary ? formatCurrency(costSummary.avg_cost_per_query) : '$0'}/query
            </div>
          </div>

          <div className="p-4 border rounded-lg bg-card">
            <div className="flex items-center gap-2 text-muted-foreground">
              <TrendingUp className="w-4 h-4" />
              <span className="text-sm">Potential Savings</span>
            </div>
            <div className="text-2xl font-bold mt-1">
              {recommendations ? formatCurrency(
                recommendations.recommendations.reduce((sum, r) => sum + r.estimated_savings, 0)
              ) : '$0'}
            </div>
            <div className="text-xs text-muted-foreground mt-1">
              {recommendations?.total || 0} recommendations
            </div>
          </div>

          <div className="p-4 border rounded-lg bg-card">
            <div className="flex items-center gap-2 text-muted-foreground">
              <AlertTriangle className="w-4 h-4" />
              <span className="text-sm">Anomalies</span>
            </div>
            <div className="text-2xl font-bold mt-1">
              {anomalies?.total || 0}
            </div>
            <div className="text-xs text-muted-foreground mt-1">
              This period
            </div>
          </div>
        </div>

        {/* Charts Row */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          <CostTrendChart
            data={costSummary?.cost_by_day || {}}
            title="Daily Cost Trend"
          />
          <CostBreakdownChart
            data={costSummary?.cost_by_warehouse || {}}
            title="Cost by Warehouse"
          />
        </div>

        {/* Second Row - Breakdown Charts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          <CostBarChart
            data={costsByTeam?.teams.map(t => ({ name: t.team, value: t.cost })) || []}
            title="Cost by Team"
          />
          <CostBarChart
            data={costsByWarehouse?.warehouses.map(w => ({ name: w.warehouse, value: w.cost })) || []}
            title="Cost by Warehouse"
          />
        </div>

        {/* Third Row - Tables */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
          <ExpensiveQueriesTable
            queries={expensiveQueries?.queries || []}
            isLoading={!expensiveQueries}
          />
          <RecommendationsPanel
            recommendations={recommendations?.recommendations || []}
            isLoading={!recommendations}
          />
        </div>

        {/* Fourth Row */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <AnomalyAlerts
            anomalies={anomalies?.anomalies || []}
            isLoading={!anomalies}
          />
          <LifecyclePipeline
            tables={lifecycleTables?.tables || []}
            isLoading={!lifecycleTables}
          />
          <FrequentQueriesTable
            queries={frequentQueries?.queries || []}
            isLoading={!frequentQueries}
          />
        </div>
      </main>
    </div>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Dashboard />
    </QueryClientProvider>
  );
}
