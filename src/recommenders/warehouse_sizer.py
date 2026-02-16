"""
Warehouse Sizer

Analyzes warehouse utilization and recommends optimal sizing.

Usage:
    from src.recommenders.warehouse_sizer import WarehouseSizer

    sizer = WarehouseSizer()
    recommendations = sizer.analyze(
        queries=query_logs,
        warehouse_metering=metering_data
    )

    for rec in recommendations:
        print(f"Warehouse: {rec['warehouse_name']}")
        print(f"Current Size: {rec['current_size']}")
        print(f"Recommendation: {rec['recommendation']}")
"""
from typing import List, Dict, Any, Optional
from collections import defaultdict
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class WarehouseSizer:
    """
    Recommends optimal warehouse sizing based on utilization metrics.

    Analyzes:
    - Query queue time
    - Warehouse usage percentage
    - Concurrency patterns
    - Cost-performance ratio
    """

    # Warehouse sizes and their costs (credits/hour)
    WAREHOUSE_SIZES = {
        'XSMALL': {'credits': 1, 'cost': 2.0},
        'SMALL': {'credits': 2, 'cost': 4.0},
        'MEDIUM': {'credits': 4, 'cost': 8.0},
        'LARGE': {'credits': 8, 'cost': 16.0},
        'XLARGE': {'credits': 16, 'cost': 32.0},
        '2XLARGE': {'credits': 32, 'cost': 64.0},
        '3XLARGE': {'credits': 64, 'cost': 128.0},
        '4XLARGE': {'credits': 128, 'cost': 256.0},
    }

    # Size order for upsizing/downsizing
    SIZE_ORDER = ['XSMALL', 'SMALL', 'MEDIUM', 'LARGE', 'XLARGE', '2XLARGE', '3XLARGE', '4XLARGE']

    def __init__(
        self,
        avg_query_duration_threshold_sec: int = 300,
        min_monthly_cost: float = 100.0
    ):
        """
        Initialize Warehouse Sizer.

        Args:
            avg_query_duration_threshold_sec: Threshold for long-running queries
            min_monthly_cost: Minimum monthly cost to consider optimization
        """
        self.avg_query_duration_threshold_sec = avg_query_duration_threshold_sec
        self.min_monthly_cost = min_monthly_cost
        logger.info(f"Initialized WarehouseSizer")

    def analyze(
        self,
        queries: List[Dict[str, Any]],
        warehouse_metering: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Analyze warehouse utilization and generate recommendations.

        Args:
            queries: List of query records
            warehouse_metering: Optional warehouse metering data

        Returns:
            List of warehouse sizing recommendations
        """
        # Analyze per-warehouse metrics
        warehouse_metrics = self._calculate_warehouse_metrics(queries, warehouse_metering)

        # Generate recommendations
        recommendations = []

        for wh_name, metrics in warehouse_metrics.items():
            rec = self._generate_recommendation(wh_name, metrics)
            if rec:
                recommendations.append(rec)

        # Sort by potential savings
        recommendations.sort(key=lambda x: x.get('potential_monthly_savings', 0), reverse=True)

        logger.info(f"Generated {len(recommendations)} warehouse recommendations")
        return recommendations

    def _calculate_warehouse_metrics(
        self,
        queries: List[Dict[str, Any]],
        warehouse_metering: Optional[List[Dict[str, Any]]]
    ) -> Dict[str, Dict]:
        """Calculate metrics per warehouse"""
        metrics: Dict[str, Dict] = defaultdict(lambda: {
            'query_count': 0,
            'total_execution_time_ms': 0,
            'total_credits': 0,
            'total_cost': 0,
            'query_durations': [],
            'bytes_scanned': 0,
            'unique_users': set(),
        })

        # Analyze queries
        for query in queries:
            wh = query.get('warehouse_name', query.get('WAREHOUSE_NAME', 'UNKNOWN'))
            if not wh or wh == 'UNKNOWN':
                continue

            execution_time = query.get('execution_time_ms', query.get('EXECUTION_TIME', 0)) or 0
            credits = query.get('credits_used', query.get('CREDITS_USED', 0)) or 0
            cost = query.get('estimated_cost', query.get('ESTIMATED_COST', 0)) or 0

            metrics[wh]['query_count'] += 1
            metrics[wh]['total_execution_time_ms'] += execution_time
            metrics[wh]['total_credits'] += credits
            metrics[wh]['total_cost'] += cost
            metrics[wh]['query_durations'].append(execution_time)
            metrics[wh]['bytes_scanned'] += query.get('bytes_scanned', query.get('BYTES_SCANNED', 0)) or 0
            metrics[wh]['unique_users'].add(query.get('user_name', query.get('USER_NAME', '')))

        # Analyze metering if available
        if warehouse_metering:
            for meter in warehouse_metering:
                wh = meter.get('warehouse_name', meter.get('WAREHOUSE_NAME'))
                if not wh:
                    continue

                credits = meter.get('credits_used', meter.get('CREDITS_USED', 0)) or 0
                cost = credits * 2.0  # Assume $2/credit

                metrics[wh]['total_credits'] += credits
                metrics[wh]['total_cost'] += cost

        # Calculate derived metrics
        for wh, m in metrics.items():
            if m['query_count'] > 0:
                m['avg_execution_time_ms'] = m['total_execution_time_ms'] / m['query_count']
                m['avg_execution_time_sec'] = m['avg_execution_time_ms'] / 1000

                # Sort durations and get percentiles
                durations = sorted(m['query_durations'])
                if durations:
                    n = len(durations)
                    m['p95_duration_ms'] = durations[int(n * 0.95)] if n > 0 else 0
                    m['p99_duration_ms'] = durations[int(n * 0.99)] if n > 0 else 0
            else:
                m['avg_execution_time_ms'] = 0
                m['avg_execution_time_sec'] = 0
                m['p95_duration_ms'] = 0
                m['p99_duration_ms'] = 0

            m['unique_user_count'] = len(m['unique_users'])
            m['queries_per_user'] = m['query_count'] / m['unique_user_count'] if m['unique_user_count'] > 0 else 0

            # Monthly cost estimate
            m['estimated_monthly_cost'] = m['total_cost'] * 30  # Assuming 30 days of data

        return dict(metrics)

    def _generate_recommendation(
        self,
        warehouse_name: str,
        metrics: Dict
    ) -> Optional[Dict[str, Any]]:
        """Generate recommendation for a warehouse"""
        current_size = 'MEDIUM'  # Default - would be from metadata in real scenario
        avg_duration_sec = metrics.get('avg_execution_time_sec', 0)
        query_count = metrics['query_count']
        monthly_cost = metrics.get('estimated_monthly_cost', 0)

        # Skip if not enough data
        if query_count < 10:
            return None

        # Analyze usage patterns
        avg_duration = avg_duration_sec
        p95_duration = (metrics.get('p95_duration_ms', 0) or 0) / 1000

        # Determine recommendation
        recommendation = None
        rationale = []
        potential_savings = 0

        # Check for upsizing opportunity (long-running queries)
        if avg_duration > self.avg_query_duration_threshold_sec:
            recommendation = 'upsize'
            rationale.append(f"Average query duration ({avg_duration:.0f}s) exceeds threshold")
            if p95_duration > 600:  # 10 minutes
                rationale.append(f"P95 duration ({p95_duration:.0f}s) is very high")

        # Check for downsizing opportunity (low utilization)
        elif query_count < 100 and monthly_cost < self.min_monthly_cost:
            recommendation = 'downsize'
            rationale.append(f"Low query count ({query_count}) and cost (${monthly_cost:.0f})")
            potential_savings = monthly_cost * 0.3

        # Check for auto-suspend opportunity
        elif query_count < 50:
            if not recommendation:
                recommendation = 'optimize'
            rationale.append("Low query volume - consider auto-suspend")

        # Check for scaling opportunity
        if query_count > 500:
            if not recommendation:
                recommendation = 'scale'
            rationale.append(f"High query volume ({query_count}) - consider larger warehouse")

        if not recommendation:
            return None  # No recommendation needed

        # Build recommendation
        sql = self._build_implementation_sql(warehouse_name, recommendation, current_size)

        # Calculate priority
        priority = 50
        if recommendation == 'upsize':
            priority = 70
        elif recommendation == 'downsize':
            priority = 60

        return {
            'type': 'warehouse_sizing',
            'warehouse_name': warehouse_name,
            'current_size': current_size,
            'recommendation': recommendation,
            'priority_score': priority,
            'implementation_sql': sql,
            'rationale': '; '.join(rationale),
            'metrics': {
                'query_count': query_count,
                'avg_execution_time_sec': round(avg_duration, 2),
                'p95_duration_sec': round(p95_duration, 2),
                'unique_users': metrics['unique_user_count'],
                'estimated_monthly_cost': round(monthly_cost, 2),
            },
            'potential_monthly_savings': round(potential_savings, 2),
            'effort': 'medium',
            'risk': 'medium' if recommendation == 'upsize' else 'low'
        }

    def _build_implementation_sql(
        self,
        warehouse_name: str,
        recommendation: str,
        current_size: str
    ) -> str:
        """Build implementation SQL"""
        if recommendation == 'upsize':
            # Find next size up
            current_idx = self.SIZE_ORDER.index(current_size) if current_size in self.SIZE_ORDER else 2
            next_idx = min(current_idx + 1, len(self.SIZE_ORDER) - 1)
            new_size = self.SIZE_ORDER[next_idx]

            return f"""-- Upsize warehouse {warehouse_name}
ALTER WAREHOUSE {warehouse_name}
SET WAREHOUSE_SIZE = {new_size};"""

        elif recommendation == 'downsize':
            # Find next size down
            current_idx = self.SIZE_ORDER.index(current_size) if current_size in self.SIZE_ORDER else 2
            next_idx = max(current_idx - 1, 0)
            new_size = self.SIZE_ORDER[next_idx]

            return f"""-- Downsize warehouse {warehouse_name}
ALTER WAREHOUSE {warehouse_name}
SET WAREHOUSE_SIZE = {new_size};"""

        elif recommendation == 'optimize':
            return f"""-- Add auto-suspend to {warehouse_name}
ALTER WAREHOUSE {warehouse_name}
SET AUTO_SUSPEND = 300  -- 5 minutes
AUTO_RESUME = TRUE;"""

        else:  # scale
            return f"""-- Enable scaling for {warehouse_name}
ALTER WAREHOUSE {warehouse_name}
SET MIN_CLUSTERS = 2
MAX_CLUSTERS = 4;"""

    def get_summary(self, recommendations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Get summary of recommendations"""
        if not recommendations:
            return {'total_recommendations': 0}

        upsize_count = sum(1 for r in recommendations if r['recommendation'] == 'upsize')
        downsize_count = sum(1 for r in recommendations if r['recommendation'] == 'downsize')

        return {
            'total_recommendations': len(recommendations),
            'upsize_recommendations': upsize_count,
            'downsize_recommendations': downsize_count,
            'total_potential_savings': sum(r.get('potential_monthly_savings', 0) for r in recommendations)
        }
