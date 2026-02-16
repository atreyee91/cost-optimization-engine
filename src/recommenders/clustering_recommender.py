"""
Clustering Recommender

Recommends clustering keys for Snowflake tables based on query patterns.

Usage:
    from src.recommenders.clustering_recommender import ClusteringRecommender

    recommender = ClusteringRecommender()
    recommendations = recommender.analyze(
        queries=query_logs,
        table_metadata=table_metadata
    )

    for rec in recommendations:
        print(f"Table: {rec['table_name']}")
        print(f"Keys: {rec['recommended_clustering_keys']}")
"""
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from collections import defaultdict, Counter
import re
import logging

logger = logging.getLogger(__name__)


class ClusteringRecommender:
    """
    Recommends clustering keys for Snowflake tables.

    Analyzes WHERE and JOIN clauses to identify frequently used columns
    and recommends optimal clustering keys.
    """

    # Column usage patterns that benefit from clustering
    GOOD_CLUSTERING_PATTERNS = {
        # Equality filters
        '=': 10,
        # Range filters
        '>': 5,
        '<': 5,
        '>=': 5,
        '<=': 5,
        # Sorting
        'ORDER BY': 8,
        # Joins
        'JOIN': 7,
    }

    # Columns that are typically bad for clustering
    BAD_CLUSTERING_COLUMNS = {
        'id', 'uuid', 'guid', 'text', 'description', 'blob', 'json',
        'array', 'variant', 'object'
    }

    def __init__(self, min_query_count: int = 10):
        """
        Initialize Clustering Recommender.

        Args:
            min_query_count: Minimum queries using a table to consider
        """
        self.min_query_count = min_query_count
        logger.info(f"Initialized ClusteringRecommender (min_query_count={min_query_count})")

    def analyze(
        self,
        queries: List[Dict[str, Any]],
        table_metadata: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Analyze queries to generate clustering recommendations.

        Args:
            queries: List of query records
            table_metadata: List of table metadata records

        Returns:
            List of clustering recommendations
        """
        # Build metadata lookup
        metadata_lookup = {
            f"{t.get('schema_name', 'public')}.{t.get('table_name', '')}": t
            for t in table_metadata
        }

        # Analyze column usage per table
        column_usage = self._analyze_column_usage(queries)

        # Generate recommendations
        recommendations = []

        for table_key, usage in column_usage.items():
            if usage['query_count'] < self.min_query_count:
                continue

            table_meta = metadata_lookup.get(table_key, {})
            current_clustering = table_meta.get('clustering_keys')

            # Find best clustering keys
            keys = self._find_best_clustering_keys(usage, current_clustering)

            if keys:
                savings = self._estimate_improvement(usage, keys)

                if savings['estimated_improvement_percent'] > 10:
                    rec = self._build_recommendation(
                        table_key, usage, keys, savings, current_clustering
                    )
                    recommendations.append(rec)

        # Sort by improvement estimate
        recommendations.sort(
            key=lambda x: x['estimated_improvement_percent'],
            reverse=True
        )

        logger.info(f"Generated {len(recommendations)} clustering recommendations")
        return recommendations

    def _analyze_column_usage(self, queries: List[Dict[str, Any]]) -> Dict[str, Dict]:
        """Analyze column usage patterns per table"""
        table_usage: Dict[str, Dict] = defaultdict(lambda: {
            'where_columns': Counter(),
            'join_columns': Counter(),
            'order_by_columns': Counter(),
            'group_by_columns': Counter(),
            'query_count': 0,
            'total_execution_time': 0,
        })

        for query in queries:
            query_text = query.get('query_text', query.get('QUERY_TEXT', ''))
            tables_accessed = query.get('tables_accessed', query.get('TABLES_ACCESSED', ''))

            if not tables_accessed:
                continue

            tables = [t.strip() for t in tables_accessed.split(',')]

            # Extract WHERE columns
            where_cols = self._extract_where_columns(query_text)
            # Extract JOIN columns
            join_cols = self._extract_join_columns(query_text)
            # Extract ORDER BY columns
            order_cols = self._extract_order_by_columns(query_text)
            # Extract GROUP BY columns
            group_cols = self._extract_group_by_columns(query_text)

            for table in tables:
                if not table:
                    continue

                table_usage[table]['where_columns'].update(where_cols)
                table_usage[table]['join_columns'].update(join_cols)
                table_usage[table]['order_by_columns'].update(order_cols)
                table_usage[table]['group_by_columns'].update(group_cols)
                table_usage[table]['query_count'] += 1
                table_usage[table]['total_execution_time'] += (
                    query.get('execution_time_ms', query.get('EXECUTION_TIME', 0)) or 0
                )

        return dict(table_usage)

    def _extract_where_columns(self, query_text: str) -> List[str]:
        """Extract columns from WHERE clause"""
        columns = []

        where_match = re.search(
            r'WHERE\s+(.+?)(?:\s+GROUP|\s+ORDER|\s+LIMIT|\s+$)',
            query_text,
            re.IGNORECASE | re.DOTALL
        )

        if not where_match:
            return columns

        where_clause = where_match.group(1)

        # Extract column names
        pattern = r'(\w+)\s*(?:=|!=|<>|<=?|>=?|LIKE|IN|BETWEEN)'
        matches = re.findall(pattern, where_clause, re.IGNORECASE)

        return [m.lower() for m in matches if m.lower() not in self.BAD_CLUSTERING_COLUMNS]

    def _extract_join_columns(self, query_text: str) -> List[str]:
        """Extract columns from JOIN clauses"""
        columns = []

        # Find JOIN conditions
        pattern = r'JOIN\s+\w+\s+(?:AS\s+\w+\s+)?ON\s+(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)'
        matches = re.findall(pattern, query_text, re.IGNORECASE)

        for match in matches:
            # Add both sides of join
            columns.extend([m.lower() for m in match if m.lower()])

        return columns

    def _extract_order_by_columns(self, query_text: str) -> List[str]:
        """Extract columns from ORDER BY clause"""
        columns = []

        order_match = re.search(
            r'ORDER\s+BY\s+(.+?)(?:\s+LIMIT|\s+$)',
            query_text,
            re.IGNORECASE
        )

        if not order_match:
            return columns

        order_clause = order_match.group(1)

        # Extract column names (handle expressions like SUM(col))
        pattern = r'(?:SUM|COUNT|AVG|MIN|MAX|COALESCE)?\(?(\w+)\)?'
        matches = re.findall(pattern, order_clause, re.IGNORECASE)

        return [m.lower() for m in matches if m.lower() not in ('asc', 'desc', 'nulls')]

    def _extract_group_by_columns(self, query_text: str) -> List[str]:
        """Extract columns from GROUP BY clause"""
        columns = []

        group_match = re.search(
            r'GROUP\s+BY\s+(.+?)(?:\s+HAVING|\s+ORDER|\s+LIMIT|\s+$)',
            query_text,
            re.IGNORECASE
        )

        if not group_match:
            return columns

        group_clause = group_match.group(1)

        pattern = r'(\w+)'
        matches = re.findall(pattern, group_clause)

        return [m.lower() for m in matches if m.lower() not in ('asc', 'desc')]

    def _find_best_clustering_keys(
        self,
        usage: Dict,
        current_clustering: Optional[str]
    ) -> Optional[List[str]]:
        """Find the best clustering keys for a table"""
        if current_clustering:
            return None  # Already has clustering

        # Calculate score for each column
        column_scores = Counter()

        # Weight by usage pattern
        for col, count in usage['where_columns'].items():
            column_scores[col] += count * self.GOOD_CLUSTERING_PATTERNS['=']

        for col, count in usage['join_columns'].items():
            column_scores[col] += count * self.GOOD_CLUSTERING_PATTERNS['JOIN']

        for col, count in usage['order_by_columns'].items():
            column_scores[col] += count * self.GOOD_CLUSTERING_PATTERNS['ORDER BY']

        for col, count in usage['group_by_columns'].items():
            column_scores[col] += count * 5

        if not column_scores:
            return None

        # Get top 2-3 columns
        top_columns = [col for col, _ in column_scores.most_common(3)]

        # Filter out bad columns
        top_columns = [c for c in top_columns if c not in self.BAD_CLUSTERING_COLUMNS]

        if len(top_columns) >= 2:
            return top_columns[:3]  # Max 3 clustering keys

        return None

    def _estimate_improvement(
        self,
        usage: Dict,
        keys: List[str]
    ) -> Dict[str, float]:
        """Estimate performance improvement from clustering"""
        # Base improvement estimate
        improvement = 15.0  # Base 15%

        # Add improvement based on usage
        query_count = usage['query_count']

        if query_count > 100:
            improvement += 20
        elif query_count > 50:
            improvement += 10
        elif query_count > 20:
            improvement += 5

        # Check if keys are used in ORDER BY (big win)
        order_cols = usage['order_by_columns']
        for key in keys:
            if key in order_cols:
                improvement += 10
                break

        # Check if keys are used in JOINs
        join_cols = usage['join_columns']
        for key in keys:
            if key in join_cols:
                improvement += 5
                break

        # Cap at 70%
        improvement = min(70, improvement)

        return {
            'estimated_improvement_percent': improvement,
            'affected_queries': query_count
        }

    def _build_recommendation(
        self,
        table_key: str,
        usage: Dict,
        keys: List[str],
        savings: Dict,
        current_clustering: Optional[str]
    ) -> Dict[str, Any]:
        """Build recommendation object"""
        parts = table_key.split('.')
        schema_name = parts[0] if parts else 'public'
        table_name = parts[1] if len(parts) > 1 else table_key

        # Build implementation SQL
        keys_str = ', '.join(keys)
        sql = f"""-- Add clustering keys to {table_name}
ALTER TABLE {schema_name}.{table_name}
ADD CLUSTERING KEY ({keys_str});

-- Or for new table:
CREATE TABLE {schema_name}.{table_name}_clustered (
    LIKE {schema_name}.{table_name}
)
CLUSTER BY ({keys_str})
AS SELECT * FROM {schema_name}.{table_name};"""

        # Calculate priority
        priority = min(100, int(savings['estimated_improvement_percent'] + 20))

        return {
            'type': 'clustering',
            'table_name': table_name,
            'schema_name': schema_name,
            'current_state': current_clustering or 'No clustering defined',
            'recommended_clustering_keys': keys_str,
            'estimated_improvement_percent': savings['estimated_improvement_percent'],
            'priority_score': priority,
            'implementation_sql': sql,
            'affected_queries': usage['query_count'],
            'total_execution_time_ms': usage['total_execution_time'],
            'effort': 'medium',
            'risk': 'low',
            'rationale': f"Columns {keys} are frequently used in WHERE, JOIN, and ORDER BY clauses"
        }

    def get_summary(self, recommendations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Get summary of recommendations"""
        if not recommendations:
            return {
                'total_recommendations': 0,
                'total_affected_queries': 0
            }

        return {
            'total_recommendations': len(recommendations),
            'total_affected_queries': sum(r['affected_queries'] for r in recommendations),
            'avg_improvement': sum(r['estimated_improvement_percent'] for r in recommendations) / len(recommendations),
            'high_impact_count': sum(
                1 for r in recommendations
                if r['estimated_improvement_percent'] >= 30
            )
        }
