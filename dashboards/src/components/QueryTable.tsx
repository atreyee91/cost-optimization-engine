import { Card, CardContent, CardHeader, CardTitle } from './ui';
import { formatCurrency } from '../lib/utils';
import { ExpensiveQuery, FrequentQuery } from '../lib/api';

interface ExpensiveQueriesTableProps {
  queries: ExpensiveQuery[];
  isLoading?: boolean;
}

export function ExpensiveQueriesTable({ queries, isLoading }: ExpensiveQueriesTableProps) {
  if (isLoading) {
    return <Card><CardContent className="p-6">Loading...</CardContent></Card>;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Top Expensive Queries</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th className="text-left py-2 px-2">User</th>
                <th className="text-left py-2 px-2">Warehouse</th>
                <th className="text-left py-2 px-2">Query</th>
                <th className="text-right py-2 px-2">Cost</th>
                <th className="text-right py-2 px-2">Time (ms)</th>
              </tr>
            </thead>
            <tbody>
              {queries.slice(0, 20).map((q, i) => (
                <tr key={i} className="border-b hover:bg-muted/50">
                  <td className="py-2 px-2">{q.user}</td>
                  <td className="py-2 px-2">{q.warehouse}</td>
                  <td className="py-2 px-2 max-w-xs truncate" title={q.query_text}>
                    {q.query_text.slice(0, 50)}...
                  </td>
                  <td className="py-2 px-2 text-right font-mono">
                    {formatCurrency(q.cost)}
                  </td>
                  <td className="py-2 px-2 text-right">{q.execution_time_ms.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

interface FrequentQueriesTableProps {
  queries: FrequentQuery[];
  isLoading?: boolean;
}

export function FrequentQueriesTable({ queries, isLoading }: FrequentQueriesTableProps) {
  if (isLoading) {
    return <Card><CardContent className="p-6">Loading...</CardContent></Card>;
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Frequently Run Queries</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b">
                <th className="text-left py-2 px-2">Query</th>
                <th className="text-right py-2 px-2">Frequency</th>
                <th className="text-right py-2 px-2">Total Cost</th>
                <th className="text-right py-2 px-2">Avg Cost</th>
                <th className="text-right py-2 px-2">Users</th>
              </tr>
            </thead>
            <tbody>
              {queries.slice(0, 20).map((q, i) => (
                <tr key={i} className="border-b hover:bg-muted/50">
                  <td className="py-2 px-2 max-w-xs truncate" title={q.query_text}>
                    {q.query_text.slice(0, 50)}...
                  </td>
                  <td className="py-2 px-2 text-right">{q.frequency}</td>
                  <td className="py-2 px-2 text-right font-mono">
                    {formatCurrency(q.total_cost)}
                  </td>
                  <td className="py-2 px-2 text-right font-mono">
                    {formatCurrency(q.avg_cost)}
                  </td>
                  <td className="py-2 px-2 text-right">{q.unique_users}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
