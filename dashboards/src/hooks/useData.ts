import { useQuery } from '@tanstack/react-query';
import { api, CostSummary, TeamCost, WarehouseCost, ExpensiveQuery, FrequentQuery, Recommendation, LifecycleTable, Anomaly } from '../lib/api';

export function useCostSummary(days = 30) {
  return useQuery<CostSummary>({
    queryKey: ['costSummary', days],
    queryFn: () => api.getCostSummary(days),
    refetchInterval: 60000,
  });
}

export function useCostsByTeam(days = 30) {
  return useQuery<{ teams: TeamCost[] }>({
    queryKey: ['costsByTeam', days],
    queryFn: () => api.getCostsByTeam(days),
  });
}

export function useCostsByWarehouse(days = 30) {
  return useQuery<{ warehouses: WarehouseCost[] }>({
    queryKey: ['costsByWarehouse', days],
    queryFn: () => api.getCostsByWarehouse(days),
  });
}

export function useExpensiveQueries(limit = 20) {
  return useQuery<{ queries: ExpensiveQuery[]; total: number }>({
    queryKey: ['expensiveQueries', limit],
    queryFn: () => api.getExpensiveQueries(limit),
  });
}

export function useFrequentQueries(limit = 20) {
  return useQuery<{ queries: FrequentQuery[]; total: number }>({
    queryKey: ['frequentQueries', limit],
    queryFn: () => api.getFrequentQueries(limit),
  });
}

export function useRecommendations(type?: string, minSavings = 0, limit = 50) {
  return useQuery<{ recommendations: Recommendation[]; total: number }>({
    queryKey: ['recommendations', type, minSavings, limit],
    queryFn: () => api.getRecommendations(type, minSavings, limit),
  });
}

export function useLifecycleTables(tier?: string) {
  return useQuery<{ tables: LifecycleTable[]; total: number }>({
    queryKey: ['lifecycleTables', tier],
    queryFn: () => api.getLifecycleTables(tier),
  });
}

export function useAnomalies(threshold = 3.0) {
  return useQuery<{ anomalies: Anomaly[]; total: number }>({
    queryKey: ['anomalies', threshold],
    queryFn: () => api.getAnomalies(threshold),
  });
}
