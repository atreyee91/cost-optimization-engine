"""
Materialized View Recommender

Recommends materialized views based on repeated expensive queries.

Usage:
    from src.recommenders.materialized_view_recommender import MaterializedViewRecommender

    recommender = MaterializedViewRecommender()
    recommendations = recommender.analyze(
        queries=query_logs,
        table_metadata=table_metadata
    )

    for rec in recommendations:
        print(f"Query: {rec['query_template']}")
        print(f"Frequency: {rec['frequency']}")
        print(f"Monthly Savings: ${rec['estimated_monthly_savings']}")
"""
from typing import List, Dict, Any, Optional
from collections import defaultdict
from datetime import datetime, timedelta
import hashlib
import re
import logging

logger = logging.getLogger(__name__)


class MaterializedViewRecommender:
    """
    Recommends materialized views for repeated expensive queries.

    Identifies:
    - Repeated queries that could benefit from materialized views
    - Query patterns suitable for caching
    - Cost-benefit analysis for materialized views
    """

    def __init__(
        self,
        min_frequency: int = 10,
        min_monthly_savings: float = 10.0,
        cost_per_credit: float = 2.0
    ):
        """
        Initialize Materialized View Recommender.

        Args:
            min_frequency: Minimum query frequency to consider
            min_monthly_savings: Minimum monthly savings threshold
            cost_per_credit: Cost per credit in USD
        """
        self.min_frequency = min_frequency
        self.min_monthly_savings = min_monthly_savings
        self.cost_per_credit = cost_per_credit
        logger.info(
            f"Initialized MaterializedViewRecommender "
            f"(min_frequency={min_frequency}, min_monthly_savings={min_monthly_savings})"
        )

    def analyze(
        self,
        queries: List[Dict[str, Any]],
        table_metadata: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Analyze queries to find materialized view candidates.

        Args:
            queries: List of query records
            table_metadata: Optional table metadata

        Returns:
            List of materialized view recommendations
        """
        # Group similar queries
        query_groups = self._group_similar_queries(queries)

        # Filter to frequent expensive queries
        candidates = self._find_candidates(query_groups)

        # Generate recommendations
        recommendations = []

        for candidate in candidates:
            rec = self._build_recommendation(candidate)
            if rec and rec['estimated_monthly_savings'] >= self.min_monthly_savings:
                recommendations.append(rec)

        # Sort by savings
        recommendations.sort(key=lambda x: x['estimated_monthly_savings'], reverse=True)

        logger.info(f"Generated {len(recommendations)} materialized view recommendations")
        return recommendations

    def _group_similar_queries(self, queries: List[Dict[str, Any]]) -> Dict[str, Dict]:
        """Group similar queries by fingerprint"""
        groups: Dict[str, Dict] = defaultdict(lambda: {
            'queries': [],
            'total_cost': 0,
            'total_execution_time': 0,
            'users': set(),
            'tables': set()
        })

        for query in queries:
            query_text = query.get('query_text', query.get('QUERY_TEXT', ''))

            # Generate fingerprint
            fingerprint = self._generate_fingerprint(query_text)

            # Get metrics
            cost = query.get('estimated_cost', query.get('ESTIMATED_COST', 0)) or 0
            exec_time = query.get('execution_time_ms', query.get('EXECUTION_TIME', 0)) or 0

            groups[fingerprint]['queries'].append(query)
            groups[fingerprint]['total_cost'] += cost
            groups[fingerprint]['total_execution_time'] += exec_time
            groups[fingerprint]['users'].add(query.get('user_name', query.get('USER_NAME', '')))

            tables = query.get('tables_accessed', query.get('TABLES_ACCESSED', ''))
            if tables:
                groups[fingerprint]['tables'].update(t.strip() for t in tables.split(','))

        return dict(groups)

    def _generate_fingerprint(self, query: str) -> str:
        """Generate query fingerprint by normalizing"""
        # Normalize: remove comments, normalize whitespace, replace literals
        normalized = re.sub(r'--.*$', '', query, flags=re.MULTILINE)
        normalized = re.sub(r'/\*.*?\*/', '', normalized, flags=re.DOTALL)
        normalized = ' '.join(normalized.split())

        # Replace string literals
        normalized = re.sub(r"'[^']*'", "'?'", normalized)

        # Replace numbers
        normalized = re.sub(r'\b\d+\b', '?', normalized)

        return hashlib.md5(normalized.encode()).hexdigest()[:16]

    def _find_candidates(self, query_groups: Dict[str, Dict]) -> List[Dict]:
        """Find queries that are candidates for materialized views"""
        candidates = []

        for fingerprint, group in query_groups.items():
            frequency = len(group['queries'])
            total_cost = group['total_cost']
            avg_cost = total_cost / frequency if frequency > 0 else 0
            avg_execution_time = group['total_execution_time'] / frequency if frequency > 0 else 0

            # Skip if not frequent enough
            if frequency < self.min_frequency:
                continue

            # Get sample query
            sample_query = group['queries'][0]['query_text'] if group['queries'] else ''

            # Check if it's suitable for materialized view
            if self._is_suitable_for_materialization(sample_query):
                candidates.append({
                    'fingerprint': fingerprint,
                    'frequency': frequency,
                    'total_cost': total_cost,
                    'avg_cost': avg_cost,
                    'avg_execution_time': avg_execution_time,
                    'users': list(group['users']),
                    'tables': list(group['tables']),
                    'sample_query': sample_query[:200]
                })

        return candidates

    def _is_suitable_for_materialization(self, query: str) -> bool:
        """Check if query is suitable for materialized view"""
        query_upper = query.upper()

        # Must be SELECT
        if not query_upper.strip().startswith('SELECT'):
            return False

        # Should not have volatile functions
        volatile_keywords = ['NOW()', 'CURRENT_TIMESTAMP', 'RANDOM()', 'GETDATE()']
        if any(kw in query_upper for kw in volatile_keywords):
            return False

        # Should have aggregations or expensive operations
        expensive_patterns = [
            'GROUP BY', 'HAVING', 'ORDER BY',
            'COUNT(*)', 'SUM(', 'AVG(',
            'DISTINCT', 'JOIN'
        ]

        return any(pattern in query_upper for pattern in expensive_patterns)

    def _build_recommendation(self, candidate: Dict) -> Optional[Dict[str, Any]]:
        """Build materialized view recommendation"""
        frequency = candidate['frequency']
        avg_cost = candidate['avg_cost']
        avg_execution_time = candidate['avg_execution_time']

        # Estimate monthly savings
        # Assume materialized view improves performance by 80%
        monthly_runs = frequency * 30
        current_monthly_cost = avg_cost * monthly_runs
        estimated_savings = current_monthly_cost * 0.8

        # Estimate refresh cost
        # Assume materialized view refresh takes 20% of original query time
        refresh_cost = avg_cost * 0.2

        # Net savings
        net_savings = estimated_savings - refresh_cost

        # Skip if no net savings
        if net_savings <= 0:
            return None

        # Generate materialized view name
        mv_name = f"MV_{hashlib.md5(candidate['sample_query'].encode()).hexdigest()[:8]}"

        # Build SQL
        sql = self._build_materialized_view_sql(mv_name, candidate['sample_query'])

        # Determine effort
        if avg_execution_time > 60000:  # > 1 minute
            effort = 'high'
        elif avg_execution_time > 10000:  # > 10 seconds
            effort = 'medium'
        else:
            effort = 'low'

        # Calculate priority
        priority = min(100, int(
            (net_savings / 100) * 30 +  # Up to 30 points for savings
            (frequency / 100) * 30 +     # Up to 30 points for frequency
            40  # Base
        ))

        return {
            'type': 'materialized_view',
            'query_template': candidate['sample_query'][:200],
            'materialized_view_name': mv_name,
            'frequency': frequency,
            'avg_execution_time_ms': round(avg_execution_time, 2),
            'estimated_monthly_savings': round(net_savings, 2),
            'refresh_cost': round(refresh_cost, 2),
            'priority_score': priority,
            'implementation_sql': sql,
            'affected_tables': list(candidate['tables']),
            'unique_users': len(candidate['users']),
            'effort': effort,
            'risk': 'low',
            'rationale': f"Query runs {frequency} times/month with avg cost ${avg_cost:.4f}"
        }

    def _build_materialized_view_sql(self, mv_name: str, query: str) -> str:
        """Build CREATE MATERIALIZED VIEW statement"""
        # Clean up query for MV (remove ORDER BY for base)
        mv_query = query
        if 'ORDER BY' in mv_query.upper():
            # Remove ORDER BY from materialized view definition
            mv_query = re.sub(r'\s+ORDER\s+BY\s+.*$', '', mv_query, flags=re.IGNORECASE)

        return f"""-- Create materialized view
CREATE MATERIALIZED VIEW {mv_name}
AS
{mv_query};

-- Create index on frequently filtered columns
-- ALTER MATERIALIZED VIEW {mv_name} ADD CLUSTERING KEY (column_name);

-- Set refresh schedule (example: daily at 2 AM)
-- ALTER MATERIALIZED VIEW {mv_name}
-- SET SCHEDULE = 'USING CRON 0 2 * * * America/New_York');"""

    def get_summary(self, recommendations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Get summary of recommendations"""
        if not recommendations:
            return {'total_recommendations': 0}

        total_savings = sum(r['estimated_monthly_savings'] for r in recommendations)

        return {
            'total_recommendations': len(recommendations),
            'total_potential_monthly_savings': round(total_savings, 2),
            'high_priority_count': sum(1 for r in recommendations if r['priority_score'] >= 70),
            'avg_frequency': sum(r['frequency'] for r in recommendations) / len(recommendations),
            'total_affected_tables': len(set(
                t for r in recommendations for t in r.get('affected_tables', [])
            ))
        }
