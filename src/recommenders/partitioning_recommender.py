"""
Partitioning Recommender

Analyzes query patterns to recommend partition keys for tables.

Usage:
    from src.recommenders.partitioning_recommender import PartitioningRecommender

    recommender = PartitioningRecommender()
    recommendations = recommender.analyze(
        queries=query_logs,
        table_metadata=table_metadata
    )

    for rec in recommendations:
        print(f"Table: {rec['table_name']}")
        print(f"Recommended Key: {rec['recommended_partition_key']}")
        print(f"Monthly Savings: ${rec['estimated_monthly_savings']}")
"""
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict, Counter
import re
import logging

logger = logging.getLogger(__name__)


@dataclass
class PartitionRecommendation:
    """Partition key recommendation"""
    table_name: str
    schema_name: str
    current_state: str
    recommended_partition_key: str
    partition_type: str  # range, list, hash
    estimated_monthly_savings: float
    priority_score: int
    implementation_sql: str
    affected_queries: int
    scan_reduction_percent: float
    effort: str  # low, medium, high
    risk: str  # low, medium, high


class PartitioningRecommender:
    """
    Recommends partition keys based on query patterns.

    Analyzes WHERE clauses to find frequently filtered columns and estimates
    the cost savings from implementing partitioning.

    Attributes:
        min_query_count: Minimum queries using a table to consider
        min_filter_frequency: Minimum filter frequency for recommendation
    """

    # Common partition column candidates
    PARTITION_CANDIDATES = {
        'date', 'dt', 'day', 'month', 'year', 'hour', 'timestamp',
        'created_date', 'updated_date', 'event_date', 'partition_date',
        'region', 'country', 'tenant_id', 'org_id', 'user_id',
        'status', 'category', 'type'
    }

    # High-cardinality columns (generally bad for partitioning)
    HIGH_CARDINALITY_COLUMNS = {
        'id', 'uuid', 'guid', 'token', 'hash', 'email', 'phone'
    }

    def __init__(
        self,
        min_query_count: int = 10,
        min_filter_frequency: int = 5,
        cost_per_gb_scan: float = 0.01
    ):
        """
        Initialize Partitioning Recommender.

        Args:
            min_query_count: Minimum queries using a table to consider
            min_filter_frequency: Minimum filter frequency for recommendation
            cost_per_gb_scan: Cost per GB scanned (default: $0.01)
        """
        self.min_query_count = min_query_count
        self.min_filter_frequency = min_filter_frequency
        self.cost_per_gb_scan = cost_per_gb_scan
        logger.info(
            f"Initialized PartitioningRecommender "
            f"(min_query_count={min_query_count}, min_filter_frequency={min_filter_frequency})"
        )

    def analyze(
        self,
        queries: List[Dict[str, Any]],
        table_metadata: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Analyze queries and table metadata to generate partition recommendations.

        Args:
            queries: List of query records
            table_metadata: List of table metadata records

        Returns:
            List of partition recommendations
        """
        # Build table metadata lookup
        metadata_lookup = {
            f"{t.get('schema_name', 'public')}.{t.get('table_name', '')}": t
            for t in table_metadata
        }

        # Analyze filter patterns per table
        table_filters = self._analyze_filter_patterns(queries)

        # Generate recommendations
        recommendations = []

        for table_key, filter_analysis in table_filters.items():
            if filter_analysis['query_count'] < self.min_query_count:
                continue

            # Get table metadata
            table_meta = metadata_lookup.get(table_key, {})

            # Check if already partitioned
            current_partition = table_meta.get('partition_key')

            # Find best partition candidate
            candidate = self._find_best_partition_candidate(
                filter_analysis,
                current_partition,
                table_meta
            )

            if candidate:
                # Calculate savings
                savings = self._calculate_savings(
                    filter_analysis,
                    candidate,
                    table_meta
                )

                if savings['estimated_monthly_savings'] > 0:
                    rec = self._build_recommendation(
                        table_key,
                        filter_analysis,
                        candidate,
                        savings,
                        current_partition
                    )
                    recommendations.append(rec)

        # Sort by priority score
        recommendations.sort(key=lambda x: x['priority_score'], reverse=True)

        logger.info(f"Generated {len(recommendations)} partition recommendations")
        return recommendations

    def _analyze_filter_patterns(
        self,
        queries: List[Dict[str, Any]]
    ) -> Dict[str, Dict[str, Any]]:
        """Analyze WHERE clause patterns per table"""
        table_filters: Dict[str, Dict] = defaultdict(lambda: {
            'filters': Counter(),
            'query_count': 0,
            'total_bytes_scanned': 0,
            'queries': []
        })

        for query in queries:
            query_text = query.get('query_text', query.get('QUERY_TEXT', ''))
            tables_accessed = query.get('tables_accessed', query.get('TABLES_ACCESSED', ''))

            if not tables_accessed:
                continue

            tables = [t.strip() for t in tables_accessed.split(',')]

            for table in tables:
                if not table:
                    continue

                # Extract filters for this table
                filters = self._extract_filters(query_text, table)

                table_filters[table]['filters'].update(filters)
                table_filters[table]['query_count'] += 1
                table_filters[table]['total_bytes_scanned'] += (
                    query.get('bytes_scanned', query.get('BYTES_SCANNED', 0)) or 0
                )
                table_filters[table]['queries'].append(query)

        return dict(table_filters)

    def _extract_filters(self, query_text: str, table: str) -> List[str]:
        """Extract WHERE clause filters for a specific table"""
        filters = []

        # Find WHERE clause
        where_match = re.search(
            r'WHERE\s+(.+?)(?:\s+GROUP|\s+ORDER|\s+LIMIT|\s+$)',
            query_text,
            re.IGNORECASE | re.DOTALL
        )

        if not where_match:
            return filters

        where_clause = where_match.group(1)

        # Extract column names from conditions
        # Pattern: column operator value
        pattern = r'(\w+)\s*(?:=|!=|<>|<=?|>=?|LIKE|IN|BETWEEN)'
        matches = re.findall(pattern, where_clause, re.IGNORECASE)

        for col in matches:
            col_lower = col.lower()
            # Skip high-cardinality columns
            if col_lower not in self.HIGH_CARDINALITY_COLUMNS:
                filters.append(col_lower)

        return filters

    def _find_best_partition_candidate(
        self,
        filter_analysis: Dict,
        current_partition: Optional[str],
        table_metadata: Dict
    ) -> Optional[Dict[str, Any]]:
        """Find the best partition candidate"""
        filters = filter_analysis['filters']

        if not filters:
            return None

        # Check if already partitioned
        if current_partition:
            return None  # Already has partition

        # Find candidate columns
        candidates = []
        for col, count in filters.most_common(20):
            # Check if it's a good partition candidate
            if col in self.PARTITION_CANDIDATES:
                candidates.append({
                    'column': col,
                    'frequency': count,
                    'is_date_based': col in {'date', 'dt', 'day', 'month', 'year', 'hour', 'timestamp'}
                })

        if not candidates:
            return None

        # Return the best candidate (most frequent date-based, then most frequent)
        best = candidates[0]

        # Determine partition type
        if best['is_date_based']:
            partition_type = 'range'
        elif len(candidates) <= 3:
            partition_type = 'list'
        else:
            partition_type = 'hash'

        return {
            'column': best['column'],
            'type': partition_type,
            'frequency': best['frequency']
        }

    def _calculate_savings(
        self,
        filter_analysis: Dict,
        candidate: Dict,
        table_metadata: Dict
    ) -> Dict[str, float]:
        """Calculate estimated savings from partitioning"""
        query_count = filter_analysis['query_count']
        total_bytes = filter_analysis['total_bytes_scanned']

        # Estimate partition selectivity
        # Date-based filters typically reduce scans by 90%+
        # Other columns by 50-70%
        if candidate['type'] == 'range':
            selectivity = 0.10  # 90% reduction
        elif candidate['type'] == 'list':
            selectivity = 0.30  # 70% reduction
        else:
            selectivity = 0.50  # 50% reduction

        # Current monthly scan cost (estimate)
        avg_bytes_per_query = total_bytes / query_count if query_count > 0 else 0
        avg_gb_per_query = avg_bytes_per_query / (1024 ** 3)
        cost_per_query = avg_gb_per_query * self.cost_per_gb_scan

        # Monthly cost before partitioning
        monthly_queries = query_count * 30  # Assume daily frequency
        current_monthly_cost = cost_per_query * monthly_queries

        # Monthly cost after partitioning
        reduced_cost = current_monthly_cost * selectivity
        estimated_savings = current_monthly_cost - reduced_cost

        return {
            'estimated_monthly_savings': max(0, estimated_savings),
            'scan_reduction_percent': selectivity * 100,
            'current_monthly_cost': current_monthly_cost,
            'projected_monthly_cost': reduced_cost
        }

    def _build_recommendation(
        self,
        table_key: str,
        filter_analysis: Dict,
        candidate: Dict,
        savings: Dict,
        current_partition: Optional[str]
    ) -> Dict[str, Any]:
        """Build recommendation object"""
        parts = table_key.split('.')
        schema_name = parts[0] if parts else 'public'
        table_name = parts[1] if len(parts) > 1 else table_key

        # Build implementation SQL
        if candidate['type'] == 'range':
            sql = f"""-- Add range partition by {candidate['column']}
ALTER TABLE {schema_name}.{table_name}
ADD CLUSTERING KEY ({candidate['column']});

-- Or for Snowflake:
ALTER TABLE {schema_name}.{table_name}
ALTER CLUSTERING KEY SET ({candidate['column']});"""
        elif candidate['type'] == 'list':
            sql = f"""-- Add list partition (example)
ALTER TABLE {schema_name}.{table_name}
ADD PARTITION BY LIST ({candidate['column']});"""
        else:
            sql = f"""-- Add hash partition (example)
ALTER TABLE {schema_name}.{table_name}
ADD PARTITION BY HASH ({candidate['column']})
PARTITIONS 4;"""

        # Calculate priority score (0-100)
        priority = min(100, int(
            (savings['scan_reduction_percent'] / 100) * 50 +
            (candidate['frequency'] / filter_analysis['query_count']) * 30 +
            20  # Base score
        ))

        # Determine effort
        if savings['estimated_monthly_savings'] > 100:
            effort = 'medium'
        elif savings['estimated_monthly_savings'] > 10:
            effort = 'low'
        else:
            effort = 'low'  # Low effort regardless

        return {
            'type': 'partitioning',
            'table_name': table_name,
            'schema_name': schema_name,
            'current_state': current_partition or 'No partition defined',
            'recommended_partition_key': candidate['column'],
            'partition_type': candidate['type'],
            'estimated_monthly_savings': round(savings['estimated_monthly_savings'], 2),
            'priority_score': priority,
            'implementation_sql': sql,
            'affected_queries': filter_analysis['query_count'],
            'scan_reduction_percent': round(savings['scan_reduction_percent'], 1),
            'effort': effort,
            'risk': 'low',
            'Rationale': f"Column '{candidate['column']}' is filtered in {candidate['frequency']} queries"
        }

    def get_summary(self, recommendations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Get summary of all recommendations"""
        if not recommendations:
            return {
                'total_recommendations': 0,
                'total_potential_savings': 0,
                'by_type': {}
            }

        total_savings = sum(r['estimated_monthly_savings'] for r in recommendations)

        return {
            'total_recommendations': len(recommendations),
            'total_potential_savings': round(total_savings, 2),
            'high_priority_count': sum(1 for r in recommendations if r['priority_score'] >= 70),
            'medium_priority_count': sum(1 for r in recommendations if 40 <= r['priority_score'] < 70),
            'low_priority_count': sum(1 for r in recommendations if r['priority_score'] < 40),
            'by_partition_type': {
                'range': sum(1 for r in recommendations if r['partition_type'] == 'range'),
                'list': sum(1 for r in recommendations if r['partition_type'] == 'list'),
                'hash': sum(1 for r in recommendations if r['partition_type'] == 'hash'),
            }
        }
