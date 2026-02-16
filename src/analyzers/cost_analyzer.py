"""
Cost Analyzer

Analyzes query costs and identifies optimization opportunities.

Usage:
    from src.analyzers.cost_analyzer import CostAnalyzer
    from src.analyzers.query_parser import QueryParser

    analyzer = CostAnalyzer()

    # Analyze costs
    results = analyzer.analyze_costs(queries)

    # Get top expensive queries
    top_expensive = analyzer.get_top_expensive_queries(queries, percentile=99)

    # Detect anomalies
    anomalies = analyzer.detect_cost_anomalies(queries)
"""
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta
from collections import defaultdict
import logging

logger = logging.getLogger(__name__)


@dataclass
class CostMetrics:
    """Cost metrics for a set of queries"""
    total_cost: float = 0
    total_credits: float = 0
    total_queries: int = 0
    avg_cost_per_query: float = 0
    median_cost: float = 0
    p95_cost: float = 0
    p99_cost: float = 0

    # By dimension
    cost_by_warehouse: Dict[str, float] = field(default_factory=dict)
    cost_by_user: Dict[str, float] = field(default_factory=dict)
    cost_by_team: Dict[str, float] = field(default_factory=dict)
    cost_by_query_type: Dict[str, float] = field(default_factory=dict)
    cost_by_day: Dict[str, float] = field(default_factory=dict)

    # Statistics
    total_execution_time_ms: int = 0
    total_bytes_scanned: int = 0


@dataclass
class ExpensiveQuery:
    """Information about an expensive query"""
    query_id: str
    query_text: str
    user_name: str
    warehouse_name: str
    cost: float
    credits: float
    execution_time_ms: int
    bytes_scanned: int
    start_time: datetime
    frequency: int = 1
    total_cost: float = 0


@dataclass
class CostAnomaly:
    """Cost anomaly detection result"""
    query_id: str
    query_text: str
    user_name: str
    expected_cost: float
    actual_cost: float
    z_score: float
    severity: str
    timestamp: datetime


class CostAnalyzer:
    """
    Analyzes query costs and identifies expensive queries and anomalies.

    Attributes:
        cost_per_credit: Cost per credit in USD
        anomaly_threshold: Z-score threshold for anomaly detection
    """

    def __init__(
        self,
        cost_per_credit: float = 2.00,
        anomaly_threshold: float = 3.0
    ):
        """
        Initialize Cost Analyzer.

        Args:
            cost_per_credit: Cost per credit in USD
            anomaly_threshold: Z-score threshold for anomaly detection
        """
        self.cost_per_credit = cost_per_credit
        self.anomaly_threshold = anomaly_threshold
        logger.info(f"Initialized CostAnalyzer (cost_per_credit=${cost_per_credit})")

    def analyze_costs(
        self,
        queries: List[Dict[str, Any]]
    ) -> CostMetrics:
        """
        Calculate comprehensive cost metrics.

        Args:
            queries: List of query records with cost information

        Returns:
            CostMetrics with aggregated statistics
        """
        if not queries:
            return CostMetrics()

        costs = []
        metrics = CostMetrics()

        for q in queries:
            cost = float(q.get('estimated_cost', 0) or 0)
            credits = float(q.get('credits_used', 0) or 0)
            exec_time = q.get('execution_time_ms', 0) or 0
            bytes_scanned = q.get('BYTES_SCANNED', 0) or 0

            costs.append(cost)

            # Aggregate totals
            metrics.total_cost += cost
            metrics.total_credits += credits
            metrics.total_execution_time_ms += exec_time
            metrics.total_bytes_scanned += bytes_scanned

            # Group by warehouse
            wh = q.get('WAREHOUSE_NAME', 'UNKNOWN')
            metrics.cost_by_warehouse[wh] = metrics.cost_by_warehouse.get(wh, 0) + cost

            # Group by user
            user = q.get('USER_NAME', 'UNKNOWN')
            metrics.cost_by_user[user] = metrics.cost_by_user.get(user, 0) + cost

            # Group by team
            team = q.get('TEAM', 'UNKNOWN')
            metrics.cost_by_team[team] = metrics.cost_by_team.get(team, 0) + cost

            # Group by query type
            qt = q.get('query_type', 'UNKNOWN')
            metrics.cost_by_query_type[qt] = metrics.cost_by_query_type.get(qt, 0) + cost

            # Group by day
            start_time = q.get('START_TIME')
            if start_time:
                if isinstance(start_time, str):
                    day = datetime.fromisoformat(start_time.replace('Z', '+00:00')).date().isoformat()
                elif isinstance(start_time, datetime):
                    day = start_time.date().isoformat()
                else:
                    day = 'UNKNOWN'
            else:
                day = 'UNKNOWN'
            metrics.cost_by_day[day] = metrics.cost_by_day.get(day, 0) + cost

        metrics.total_queries = len(queries)

        # Calculate averages and percentiles
        if costs:
            costs.sort()
            n = len(costs)
            metrics.avg_cost_per_query = sum(costs) / n
            metrics.median_cost = costs[n // 2]
            metrics.p95_cost = costs[int(n * 0.95)] if n > 0 else 0
            metrics.p99_cost = costs[int(n * 0.99)] if n > 0 else 0

        logger.info(
            f"Analyzed {len(queries)} queries: "
            f"total_cost=${metrics.total_cost:.2f}, "
            f"avg=${metrics.avg_cost_per_query:.4f}"
        )

        return metrics

    def get_top_expensive_queries(
        self,
        queries: List[Dict[str, Any]],
        percentile: int = 99,
        limit: int = 100
    ) -> List[ExpensiveQuery]:
        """
        Get top expensive queries by cost.

        Args:
            queries: List of query records
            percentile: Percentile threshold (default: 99 = top 1%)
            limit: Maximum number of queries to return

        Returns:
            List of ExpensiveQuery objects sorted by cost descending
        """
        if not queries:
            return []

        # Sort by cost
        sorted_queries = sorted(
            queries,
            key=lambda q: float(q.get('estimated_cost', 0) or 0),
            reverse=True
        )

        # Calculate threshold
        costs = [float(q.get('estimated_cost', 0) or 0) for q in sorted_queries]
        if not costs:
            return []

        threshold_idx = max(0, int(len(costs) * (100 - percentile) / 100))
        threshold = costs[threshold_idx] if threshold_idx < len(costs) else 0

        # Get top queries
        expensive_queries = []
        for q in sorted_queries[:limit]:
            cost = float(q.get('estimated_cost', 0) or 0)
            if cost >= threshold:
                start_time = q.get('START_TIME')
                if isinstance(start_time, str):
                    start_time = datetime.fromisoformat(start_time.replace('Z', '+00:'))

                exp_query = ExpensiveQuery(
                    query_id=str(q.get('QUERY_ID', q.get('query_id', 'unknown'))),
                    query_text=q.get('QUERY_TEXT', q.get('query_text', ''))[:200],
                    user_name=q.get('USER_NAME', q.get('user_name', 'unknown')),
                    warehouse_name=q.get('WAREHOUSE_NAME', q.get('warehouse_name', 'unknown')),
                    cost=cost,
                    credits=float(q.get('credits_used', 0) or 0),
                    execution_time_ms=q.get('EXECUTION_TIME', q.get('execution_time_ms', 0)) or 0,
                    bytes_scanned=q.get('BYTES_SCANNED', q.get('bytes_scanned', 0)) or 0,
                    start_time=start_time or datetime.now()
                )
                expensive_queries.append(exp_query)

        logger.info(f"Found {len(expensive_queries)} expensive queries (top {percentile}%)")
        return expensive_queries

    def get_frequently_run_expensive_queries(
        self,
        queries: List[Dict[str, Any]],
        min_frequency: int = 5,
        percentile: int = 90
    ) -> List[Dict[str, Any]]:
        """
        Find frequently-run expensive queries.

        Args:
            queries: List of query records
            min_frequency: Minimum number of times query must run
            percentile: Cost percentile threshold for "expensive"

        Returns:
            List of grouped queries with frequency and total cost
        """
        if not queries:
            return []

        # Group by query hash/fingerprint
        query_groups: Dict[str, Dict] = defaultdict(lambda: {
            'count': 0,
            'total_cost': 0,
            'queries': [],
            'users': set(),
            'warehouses': set()
        })

        # Calculate cost threshold
        costs = sorted([float(q.get('estimated_cost', 0) or 0) for q in queries])
        if costs:
            threshold_idx = int(len(costs) * (100 - percentile) / 100)
            threshold = costs[threshold_idx] if threshold_idx < len(costs) else 0
        else:
            threshold = 0

        # Group queries
        for q in queries:
            cost = float(q.get('estimated_cost', 0) or 0)

            # Use query text hash as key
            query_text = q.get('QUERY_TEXT', q.get('query_text', ''))
            key = hash(query_text) % 1000000

            group = query_groups[str(key)]
            group['count'] += 1
            group['total_cost'] += cost
            group['queries'].append(q)
            group['users'].add(q.get('USER_NAME', q.get('user_name', 'unknown')))
            group['warehouses'].add(q.get('WAREHOUSE_NAME', q.get('warehouse_name', 'unknown')))

        # Filter and sort
        results = []
        for key, group in query_groups.items():
            if group['count'] >= min_frequency:
                avg_cost = group['total_cost'] / group['count']
                if avg_cost >= threshold or group['total_cost'] > threshold:
                    results.append({
                        'query_text': group['queries'][0].get('QUERY_TEXT', '')[:200],
                        'frequency': group['count'],
                        'total_cost': group['total_cost'],
                        'avg_cost': avg_cost,
                        'unique_users': len(group['users']),
                        'warehouses': list(group['warehouses'])
                    })

        # Sort by total cost
        results.sort(key=lambda x: x['total_cost'], reverse=True)

        logger.info(
            f"Found {len(results)} frequently-run expensive queries "
            f"(min_freq={min_frequency}, percentile={percentile})"
        )
        return results

    def detect_cost_anomalies(
        self,
        queries: List[Dict[str, Any]],
        group_by: str = 'user_name'
    ) -> List[CostAnomaly]:
        """
        Detect cost anomalies using Z-score method.

        Args:
            queries: List of query records
            group_by: Field to group by (user_name, warehouse_name, etc.)

        Returns:
            List of CostAnomaly objects
        """
        if not queries:
            return []

        # Group costs by dimension
        cost_groups: Dict[str, List[float]] = defaultdict(list)

        for q in queries:
            key = q.get(group_by.upper(), q.get(group_by, 'UNKNOWN'))
            cost = float(q.get('estimated_cost', 0) or 0)
            cost_groups[key].append(cost)

        # Calculate statistics and find anomalies
        anomalies = []
        all_costs = []

        for key, costs in cost_groups.items():
            if len(costs) < 3:
                continue

            all_costs.extend(costs)

            # Calculate mean and std
            mean_cost = sum(costs) / len(costs)
            variance = sum((c - mean_cost) ** 2 for c in costs) / len(costs)
            std_cost = variance ** 0.5

            if std_cost == 0:
                continue

            # Find individual anomalies
            for q in queries:
                q_key = q.get(group_by.upper(), q.get(group_by, 'UNKNOWN'))
                if q_key != key:
                    continue

                cost = float(q.get('estimated_cost', 0) or 0)
                z_score = (cost - mean_cost) / std_cost

                if abs(z_score) > self.anomaly_threshold:
                    start_time = q.get('START_TIME')
                    if isinstance(start_time, str):
                        start_time = datetime.fromisoformat(start_time.replace('Z', '+00:'))

                    # Determine severity
                    if abs(z_score) > 5:
                        severity = 'critical'
                    elif abs(z_score) > 4:
                        severity = 'high'
                    elif abs(z_score) > 3:
                        severity = 'medium'
                    else:
                        severity = 'low'

                    anomaly = CostAnomaly(
                        query_id=str(q.get('QUERY_ID', q.get('query_id', 'unknown'))),
                        query_text=q.get('QUERY_TEXT', q.get('query_text', ''))[:200],
                        user_name=q.get('USER_NAME', q.get('user_name', 'unknown')),
                        expected_cost=mean_cost,
                        actual_cost=cost,
                        z_score=z_score,
                        severity=severity,
                        timestamp=start_time or datetime.now()
                    )
                    anomalies.append(anomaly)

        # Sort by absolute z-score
        anomalies.sort(key=lambda a: abs(a.z_score), reverse=True)

        logger.info(f"Detected {len(anomalies)} cost anomalies")
        return anomalies

    def calculate_cost_trend(
        self,
        queries: List[Dict[str, Any]],
        period: str = 'day'
    ) -> Dict[str, Dict[str, float]]:
        """
        Calculate cost trends over time.

        Args:
            queries: List of query records
            period: Time period (day, week, month)

        Returns:
            Dictionary mapping time period to cost statistics
        """
        if not queries:
            return {}

        trends = defaultdict(lambda: {'cost': 0, 'credits': 0, 'queries': 0})

        for q in queries:
            start_time = q.get('START_TIME')
            if not start_time:
                continue

            if isinstance(start_time, str):
                dt = datetime.fromisoformat(start_time.replace('Z', '+00:'))
            else:
                dt = start_time

            # Determine period key
            if period == 'day':
                period_key = dt.date().isoformat()
            elif period == 'week':
                # Get week start (Monday)
                week_start = dt.date() - timedelta(days=dt.weekday())
                period_key = week_start.isoformat()
            elif period == 'month':
                period_key = f"{dt.year}-{dt.month:02d}"
            else:
                period_key = dt.date().isoformat()

            trends[period_key]['cost'] += float(q.get('estimated_cost', 0) or 0)
            trends[period_key]['credits'] += float(q.get('credits_used', 0) or 0)
            trends[period_key]['queries'] += 1

        # Calculate moving average
        sorted_periods = sorted(trends.keys())
        for i, period_key in enumerate(sorted_periods):
            if i >= 7:
                # Calculate 7-period moving average
                recent = [trends[p]['cost'] for p in sorted_periods[i-7:i]]
                trends[period_key]['moving_avg_7'] = sum(recent) / len(recent)

        logger.info(f"Calculated cost trends for {len(trends)} periods")
        return dict(trends)

    def get_optimization_opportunities(
        self,
        queries: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Identify cost optimization opportunities.

        Args:
            queries: List of query records

        Returns:
            Dictionary with optimization recommendations
        """
        opportunities = {
            'high_cost_users': [],
            'high_cost_warehouses': [],
            'frequently_run_expensive': [],
            'anomalies': [],
            'total_potential_savings': 0
        }

        # Get expensive queries
        expensive = self.get_top_expensive_queries(queries, percentile=95, limit=50)

        # Group by user
        user_costs = defaultdict(float)
        for q in expensive:
            user_costs[q.user_name] += q.cost

        opportunities['high_cost_users'] = [
            {'user': user, 'total_cost': cost}
            for user, cost in sorted(user_costs.items(), key=lambda x: x[1], reverse=True)[:10]
        ]

        # Group by warehouse
        wh_costs = defaultdict(float)
        for q in expensive:
            wh_costs[q.warehouse_name] += q.cost

        opportunities['high_cost_warehouses'] = [
            {'warehouse': wh, 'total_cost': cost}
            for wh, cost in sorted(wh_costs.items(), key=lambda x: x[1], reverse=True)[:10]
        ]

        # Get frequently-run expensive queries
        freq_expensive = self.get_frequently_run_expensive_queries(
            queries,
            min_frequency=10,
            percentile=80
        )
        opportunities['frequently_run_expensive'] = freq_expensive[:20]

        # Calculate potential savings
        for q in freq_expensive:
            # Estimate 30% savings from optimization
            opportunities['total_potential_savings'] += q['total_cost'] * 0.3

        # Get anomalies
        anomalies = self.detect_cost_anomalies(queries)
        opportunities['anomalies'] = [
            {
                'query_id': a.query_id,
                'user_name': a.user_name,
                'expected_cost': a.expected_cost,
                'actual_cost': a.actual_cost,
                'z_score': a.z_score,
                'severity': a.severity
            }
            for a in anomalies[:20]
        ]

        logger.info(f"Found {len(opportunities['frequently_run_expensive'])} optimization opportunities")
        return opportunities
