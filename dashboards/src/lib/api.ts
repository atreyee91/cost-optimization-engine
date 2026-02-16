const API_BASE = '/api';

async function fetchApi<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });

  if (!response.ok) {
    throw new Error(`API Error: ${response.statusText}`);
  }

  return response.json();
}

// Types
export interface CostSummary {
  total_cost: number;
  total_queries: number;
  avg_cost_per_query: number;
  cost_by_warehouse: Record<string, number>;
  cost_by_user: Record<string, number>;
  cost_by_day: Record<string, number>;
  period_days: number;
}

export interface TeamCost {
  team: string;
  cost: number;
}

export interface WarehouseCost {
  warehouse: string;
  cost: number;
  queries: number;
}

export interface ExpensiveQuery {
  query_id: string;
  query_text: string;
  user: string;
  warehouse: string;
  cost: number;
  credits: number;
  execution_time_ms: number;
  start_time: string;
}

export interface FrequentQuery {
  query_text: string;
  frequency: number;
  total_cost: number;
  avg_cost: number;
  unique_users: number;
}

export interface Recommendation {
  id: string;
  type: string;
  table_name?: string;
  warehouse_name?: string;
  description: string;
  estimated_savings: number;
  priority_score: number;
  risk: string;
  effort: string;
  status: string;
}

export interface LifecycleTable {
  table_name: string;
  schema_name: string;
  size_gb: number;
  days_since_access: number;
  recommendation: string;
  potential_savings: number;
}

export interface Anomaly {
  query_id: string;
  user: string;
  expected_cost: number;
  actual_cost: number;
  z_score: number;
  severity: string;
  timestamp: string;
}

// API Functions
export const api = {
  // Costs
  getCostSummary: (days = 30) =>
    fetchApi<CostSummary>(`/costs/summary?days=${days}`),

  getCostsByTeam: (days = 30) =>
    fetchApi<{ teams: TeamCost[] }>(`/costs/by-team?days=${days}`),

  getCostsByWarehouse: (days = 30) =>
    fetchApi<{ warehouses: WarehouseCost[] }>(`/costs/by-warehouse?days=${days}`),

  // Queries
  getExpensiveQueries: (limit = 20, percentile = 95) =>
    fetchApi<{ queries: ExpensiveQuery[]; total: number }>(
      `/queries/expensive?limit=${limit}&percentile=${percentile}`
    ),

  getFrequentQueries: (limit = 20, minFrequency = 5) =>
    fetchApi<{ queries: FrequentQuery[]; total: number }>(
      `/queries/frequent?limit=${limit}&min_frequency=${minFrequency}`
    ),

  // Recommendations
  getRecommendations: (type?: string, minSavings = 0, limit = 100) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (type) params.append('type', type);
    if (minSavings > 0) params.append('min_savings', String(minSavings));
    return fetchApi<{ recommendations: Recommendation[]; total: number }>(
      `/recommendations?${params}`
    );
  },

  approveRecommendation: (id: string, user: string) =>
    fetchApi<{ status: string }>(`/recommendations/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify({ user }),
    }),

  rejectRecommendation: (id: string, user: string) =>
    fetchApi<{ status: string }>(`/recommendations/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ user }),
    }),

  // Tables
  getLifecycleTables: (tier?: string) =>
    fetchApi<{ tables: LifecycleTable[]; total: number }>(
      tier ? `/tables/lifecycle?tier=${tier}` : '/tables/lifecycle'
    ),

  // Analytics
  getAnomalies: (threshold = 3.0) =>
    fetchApi<{ anomalies: Anomaly[]; total: number }>(
      `/analytics/anomalies?threshold=${threshold}`
    ),
};
