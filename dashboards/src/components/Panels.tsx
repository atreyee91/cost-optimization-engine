import { Card, CardContent, CardHeader, CardTitle } from './ui';
import { formatCurrency } from '../lib/utils';
import { Recommendation, Anomaly, LifecycleTable } from '../lib/api';
import { Check, X, AlertTriangle, TrendingUp, Database, HardDrive, Layers } from 'lucide-react';

interface RecommendationsPanelProps {
  recommendations: Recommendation[];
  isLoading?: boolean;
  onApprove?: (id: string) => void;
  onReject?: (id: string) => void;
}

export function RecommendationsPanel({ recommendations, isLoading, onApprove, onReject }: RecommendationsPanelProps) {
  if (isLoading) {
    return <Card><CardContent className="p-6">Loading...</CardContent></Card>;
  }

  const getTypeIcon = (type: string) => {
    switch (type) {
      case 'partitioning': return <Database className="w-4 h-4" />;
      case 'clustering': return <Layers className="w-4 h-4" />;
      case 'materialized_view': return <TrendingUp className="w-4 h-4" />;
      case 'lifecycle': return <HardDrive className="w-4 h-4" />;
      default: return <AlertTriangle className="w-4 h-4" />;
    }
  };

  const getPriorityColor = (score: number) => {
    if (score >= 70) return 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-100';
    if (score >= 40) return 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-100';
    return 'bg-gray-100 text-gray-800 dark:bg-gray-800 dark:text-gray-100';
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Recommendations</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="space-y-3">
          {recommendations.slice(0, 15).map((rec) => (
            <div key={rec.id} className="flex items-center justify-between p-3 border rounded-lg hover:bg-muted/50">
              <div className="flex items-start gap-3">
                <div className="mt-1">{getTypeIcon(rec.type)}</div>
                <div>
                  <div className="font-medium text-sm">{rec.type.replace('_', ' ').toUpperCase()}</div>
                  <div className="text-xs text-muted-foreground">{rec.description}</div>
                  <div className="flex items-center gap-2 mt-1">
                    <span className={`text-xs px-2 py-0.5 rounded ${getPriorityColor(rec.priority_score)}`}>
                      Score: {rec.priority_score}
                    </span>
                    <span className="text-xs text-muted-foreground">Risk: {rec.risk}</span>
                  </div>
                </div>
              </div>
              <div className="text-right">
                <div className="font-mono font-medium">{formatCurrency(rec.estimated_savings)}</div>
                <div className="text-xs text-muted-foreground">/month</div>
                {onApprove && onReject && (
                  <div className="flex gap-1 mt-2">
                    <button
                      onClick={() => onApprove(rec.id)}
                      className="p-1 rounded hover:bg-green-100 dark:hover:bg-green-900"
                    >
                      <Check className="w-4 h-4 text-green-600" />
                    </button>
                    <button
                      onClick={() => onReject(rec.id)}
                      className="p-1 rounded hover:bg-red-100 dark:hover:bg-red-900"
                    >
                      <X className="w-4 h-4 text-red-600" />
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

interface AnomalyAlertsProps {
  anomalies: Anomaly[];
  isLoading?: boolean;
}

export function AnomalyAlerts({ anomalies, isLoading }: AnomalyAlertsProps) {
  if (isLoading) {
    return <Card><CardContent className="p-6">Loading...</CardContent></Card>;
  }

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'critical': return 'border-l-red-500 bg-red-50 dark:bg-red-950';
      case 'high': return 'border-l-orange-500 bg-orange-50 dark:bg-orange-950';
      case 'medium': return 'border-l-yellow-500 bg-yellow-50 dark:bg-yellow-950';
      default: return 'border-l-gray-500';
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Cost Anomalies</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="space-y-2">
          {anomalies.slice(0, 10).map((a, i) => (
            <div key={i} className={`p-3 border-l-4 rounded-r ${getSeverityColor(a.severity)}`}>
              <div className="flex justify-between items-start">
                <div>
                  <div className="font-medium text-sm">{a.user}</div>
                  <div className="text-xs text-muted-foreground">
                    Expected: {formatCurrency(a.expected_cost)} | Actual: {formatCurrency(a.actual_cost)}
                  </div>
                </div>
                <div className="text-right">
                  <div className="font-mono text-sm">{a.z_score.toFixed(1)}σ</div>
                  <div className="text-xs text-muted-foreground">{a.severity}</div>
                </div>
              </div>
            </div>
          ))}
          {anomalies.length === 0 && (
            <div className="text-center text-muted-foreground py-4">No anomalies detected</div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

interface LifecyclePipelineProps {
  tables: LifecycleTable[];
  isLoading?: boolean;
}

export function LifecyclePipeline({ tables, isLoading }: LifecyclePipelineProps) {
  if (isLoading) {
    return <Card><CardContent className="p-6">Loading...</CardContent></Card>;
  }

  const getTierColor = (days: number) => {
    if (days <= 30) return 'bg-green-500';
    if (days <= 90) return 'bg-blue-500';
    if (days <= 180) return 'bg-yellow-500';
    return 'bg-red-500';
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Table Lifecycle</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="space-y-2">
          {tables.slice(0, 15).map((t, i) => (
            <div key={i} className="flex items-center justify-between p-2 border rounded">
              <div className="flex items-center gap-2">
                <div className={`w-2 h-2 rounded-full ${getTierColor(t.days_since_access)}`} />
                <div>
                  <div className="text-sm font-medium">{t.table_name}</div>
                  <div className="text-xs text-muted-foreground">{t.schema_name}</div>
                </div>
              </div>
              <div className="text-right">
                <div className="text-sm">{t.size_gb.toFixed(1)} GB</div>
                <div className="text-xs text-muted-foreground">{t.days_since_access} days</div>
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
