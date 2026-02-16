"""
Pattern Analyzer

Analyzes query patterns to identify optimization opportunities.

Usage:
    from src.analyzers.pattern_analyzer import PatternAnalyzer
    from src.analyzers.query_parser import QueryParser

    analyzer = PatternAnalyzer()
    parser = QueryParser()

    # Parse queries
    parsed = [parser.parse(q['query_text']) for q in queries]

    # Group similar queries
    groups = analyzer.group_similar_queries(parsed)

    # Find materialized view candidates
    candidates = analyzer.find_materialized_view_candidates(groups)

    # Analyze frequency patterns
    patterns = analyzer.analyze_frequency_patterns(queries)
"""
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict
import re
import hashlib
import logging

logger = logging.getLogger(__name__)


@dataclass
class QueryGroup:
    """Group of similar queries"""
    fingerprint: str
    query_template: str
    count: int = 0
    total_cost: float = 0
    avg_cost: float = 0
    queries: List[Dict[str, Any]] = field(default_factory=list)
    users: set = field(default_factory=set)
    tables: List[str] = field(default_factory=list)


@dataclass
class MaterializedViewCandidate:
    """Candidate for materialized view"""
    query_template: str
    tables: List[str]
    frequency: int
    total_cost: float
    avg_execution_time_ms: int
    recommended_action: str
    estimated_savings: float


@dataclass
class FrequencyPattern:
    """Query frequency pattern"""
    pattern_type: str  # hourly, daily, weekly,adhoc
    query_fingerprint: str
    frequency: int
    interval_hours: float
    next_expected: Optional[datetime]
    confidence: float


class PatternAnalyzer:
    """
    Analyzes query patterns to identify optimization opportunities.

    Attributes:
        similarity_threshold: Threshold for considering queries similar
        min_frequency: Minimum frequency for pattern detection
    """

    def __init__(
        self,
        similarity_threshold: float = 0.8,
        min_frequency: int = 3
    ):
        """
        Initialize Pattern Analyzer.

        Args:
            similarity_threshold: Threshold for query similarity (0-1)
            min_frequency: Minimum frequency for pattern detection
        """
        self.similarity_threshold = similarity_threshold
        self.min_frequency = min_frequency
        logger.info(
            f"Initialized PatternAnalyzer "
            f"(threshold={similarity_threshold}, min_freq={min_frequency})"
        )

    def group_similar_queries(
        self,
        parsed_queries: List,
        use_fingerprint: bool = True
    ) -> Dict[str, QueryGroup]:
        """
        Group similar queries together.

        Args:
            parsed_queries: List of ParsedQuery objects
            use_fingerprint: Whether to use query fingerprint

        Returns:
            Dictionary mapping group key to QueryGroup
        """
        groups: Dict[str, QueryGroup] = defaultdict(lambda: QueryGroup(
            fingerprint='',
            query_template=''
        ))

        for pq in parsed_queries:
            if use_fingerprint:
                key = pq.query_fingerprint
                template = pq.query_fingerprint
            else:
                # Use hash of normalized query
                key = pq.query_hash
                template = pq.query_fingerprint

            if key not in groups:
                groups[key] = QueryGroup(
                    fingerprint=key,
                    query_template=template
                )

            group = groups[key]
            group.count += 1
            group.tables = list(set(group.tables) | set(pq.tables))

        # Calculate statistics
        for key, group in groups.items():
            if group.queries:
                group.total_cost = sum(
                    q.get('estimated_cost', 0) for q in group.queries
                )
                group.avg_cost = group.total_cost / group.count

        logger.info(f"Grouped {len(parsed_queries)} queries into {len(groups)} groups")
        return dict(groups)

    def group_queries_by_tables(
        self,
        queries: List[Dict[str, Any]]
    ) -> Dict[Tuple[str, ...], List[Dict[str, Any]]]:
        """
        Group queries by tables they access.

        Args:
            queries: List of query records

        Returns:
            Dictionary mapping table tuple to query list
        """
        table_groups: Dict[Tuple[str, ...], List[Dict[str, Any]]] = defaultdict(list)

        for q in queries:
            tables_str = q.get('tables_accessed', '')
            if not tables_str:
                # Try to parse from query text
                tables_str = self._extract_tables_from_query(
                    q.get('QUERY_TEXT', q.get('query_text', ''))
                )

            # Convert to tuple for hashing
            if tables_str:
                tables = tuple(sorted(tables_str.split(',')))
                table_groups[tables].append(q)
            else:
                table_groups[()].append(q)

        # Filter to groups with multiple queries
        result = {k: v for k, v in table_groups.items() if len(v) >= self.min_frequency}

        logger.info(f"Grouped queries by {len(result)} table combinations")
        return result

    def _extract_tables_from_query(self, query_text: str) -> str:
        """Extract table names from query text"""
        tables = []

        # Simple regex to find table names (FROM clause)
        from_pattern = r'FROM\s+([a-zA-Z_][a-zA-Z0-9_]*)'
        for match in re.finditer(from_pattern, query_text, re.IGNORECASE):
            tables.append(match.group(1))

        return ','.join(tables)

    def find_materialized_view_candidates(
        self,
        query_groups: Optional[Dict[str, QueryGroup]] = None,
        queries: Optional[List[Dict[str, Any]]] = None,
        min_savings_threshold: float = 10.0
    ) -> List[MaterializedViewCandidate]:
        """
        Find queries that are candidates for materialized views.

        Args:
            query_groups: Pre-computed query groups
            queries: Raw query list (if groups not provided)
            min_savings_threshold: Minimum monthly savings to recommend

        Returns:
            List of MaterializedViewCandidate objects
        """
        candidates = []

        # Get query groups
        if query_groups is None and queries:
            from src.analyzers.query_parser import QueryParser
            parser = QueryParser()
            parsed = [parser.parse(q.get('QUERY_TEXT', q.get('query_text', ''))) for q in queries]
            query_groups = self.group_similar_queries(parsed)

        if not query_groups:
            return []

        # Analyze each group
        for fingerprint, group in query_groups.items():
            if group.count < self.min_frequency:
                continue

            # Calculate total execution time
            total_time = 0
            for q in group.queries:
                total_time += q.get('EXECUTION_TIME', q.get('execution_time_ms', 0)) or 0

            avg_time = total_time / group.count if group.count > 0 else 0

            # Estimate savings (assume 80% improvement with materialized view)
            # and run frequency (assume daily)
            monthly_runs = group.count * 30  # Approximate
            estimated_savings = group.avg_cost * monthly_runs * 0.8

            if estimated_savings >= min_savings_threshold:
                # Determine recommended action
                if avg_time > 60000:  # > 1 minute
                    action = "CREATE MATERIALIZED VIEW"
                elif avg_time > 10000:  # > 10 seconds
                    action = "CREATE MATERIALIZED VIEW or CACHE"
                else:
                    action = "Consider CACHE or query optimization"

                candidate = MaterializedViewCandidate(
                    query_template=group.query_template[:200],
                    tables=group.tables,
                    frequency=group.count,
                    total_cost=group.total_cost,
                    avg_execution_time_ms=int(avg_time),
                    recommended_action=action,
                    estimated_savings=estimated_savings
                )
                candidates.append(candidate)

        # Sort by savings
        candidates.sort(key=lambda c: c.estimated_savings, reverse=True)

        logger.info(f"Found {len(candidates)} materialized view candidates")
        return candidates

    def analyze_frequency_patterns(
        self,
        queries: List[Dict[str, Any]]
    ) -> Dict[str, FrequencyPattern]:
        """
        Analyze query frequency patterns.

        Args:
            queries: List of query records

        Returns:
            Dictionary of frequency patterns
        """
        if not queries:
            return {}

        # Group queries by fingerprint
        query_times: Dict[str, List[datetime]] = defaultdict(list)

        for q in queries:
            query_text = q.get('QUERY_TEXT', q.get('query_text', ''))
            fingerprint = hash(query_text) % 1000000

            start_time = q.get('START_TIME')
            if start_time:
                if isinstance(start_time, str):
                    dt = datetime.fromisoformat(start_time.replace('Z', '+00:'))
                else:
                    dt = start_time
                query_times[str(fingerprint)].append(dt)

        patterns = {}

        for fingerprint, times in query_times.items():
            if len(times) < self.min_frequency:
                continue

            times.sort()

            # Calculate intervals between executions
            intervals = []
            for i in range(1, len(times)):
                interval = (times[i] - times[i-1]).total_seconds() / 3600  # hours
                intervals.append(interval)

            if not intervals:
                continue

            # Determine pattern type
            avg_interval = sum(intervals) / len(intervals)

            if avg_interval < 1:
                pattern_type = 'hourly'
            elif avg_interval < 24:
                pattern_type = 'daily'
            elif avg_interval < 168:  # 7 days
                pattern_type = 'weekly'
            else:
                pattern_type = 'adhoc'

            # Calculate confidence based on interval variance
            variance = sum((i - avg_interval) ** 2 for i in intervals) / len(intervals)
            std_dev = variance ** 0.5
            cv = std_dev / avg_interval if avg_interval > 0 else 1  # Coefficient of variation
            confidence = max(0, 1 - cv)

            # Calculate next expected execution
            if times:
                next_expected = times[-1] + timedelta(hours=avg_interval)
            else:
                next_expected = None

            patterns[fingerprint] = FrequencyPattern(
                pattern_type=pattern_type,
                query_fingerprint=fingerprint,
                frequency=len(times),
                interval_hours=avg_interval,
                next_expected=next_expected,
                confidence=confidence
            )

        logger.info(f"Found {len(patterns)} frequency patterns")
        return patterns

    def find_redundant_queries(
        self,
        queries: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Find redundant queries (nearly identical with small parameter differences).

        Args:
            queries: List of query records

        Returns:
            List of redundant query groups
        """
        redundant_groups = []

        # Group by query type and tables
        table_groups = self.group_queries_by_tables(queries)

        for tables, group_queries in table_groups.items():
            if len(group_queries) < 2:
                continue

            # Further group by exact query text
            exact_groups: Dict[str, List[Dict]] = defaultdict(list)

            for q in group_queries:
                query_text = q.get('QUERY_TEXT', q.get('query_text', ''))
                # Normalize query (remove whitespace)
                normalized = ' '.join(query_text.split())
                exact_groups[normalized].append(q)

            # Find groups with similar queries
            for normalized, same_queries in exact_groups.items():
                if len(same_queries) >= self.min_frequency:
                    total_cost = sum(
                        q.get('estimated_cost', 0) for q in same_queries
                    )

                    redundant_groups.append({
                        'query_prefix': normalized[:100],
                        'count': len(same_queries),
                        'total_cost': total_cost,
                        'potential_savings': total_cost * 0.5,  # Assume 50% can be optimized
                        'recommendation': 'Use parameterized queries or caching'
                    })

        redundant_groups.sort(key=lambda x: x['potential_savings'], reverse=True)

        logger.info(f"Found {len(redundant_groups)} redundant query groups")
        return redundant_groups

    def analyze_query_complexity(
        self,
        queries: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Analyze query complexity metrics.

        Args:
            queries: List of query records

        Returns:
            Dictionary with complexity analysis
        """
        if not queries:
            return {}

        complexity_metrics = {
            'total_queries': len(queries),
            'simple_queries': 0,      # No joins, no aggregations
            'medium_queries': 0,      # Either joins or aggregations
            'complex_queries': 0,    # Both joins and aggregations
            'very_complex_queries': 0,  # Subqueries + joins + aggregations
            'avg_tables_per_query': 0,
            'avg_joins_per_query': 0,
            'queries_with_subqueries': 0,
            'queries_with_cte': 0,
        }

        total_tables = 0
        total_joins = 0

        for q in queries:
            query_text = q.get('QUERY_TEXT', q.get('query_text', '')).upper()

            # Count tables
            tables = len(re.findall(r'FROM\s+\w+|JOIN\s+\w+', query_text))
            total_tables += tables

            # Count joins
            joins = len(re.findall(r'\bJOIN\b', query_text))
            total_joins += joins

            # Check for subqueries
            has_subquery = 'SELECT' in query_text and '(' in query_text
            has_cte = 'WITH' in query_text

            if has_subquery:
                complexity_metrics['queries_with_subqueries'] += 1
            if has_cte:
                complexity_metrics['queries_with_cte'] += 1

            # Classify complexity
            has_aggregation = any(kw in query_text for kw in ['GROUP BY', 'HAVING', 'SUM', 'COUNT', 'AVG'])

            if joins == 0 and not has_aggregation:
                complexity_metrics['simple_queries'] += 1
            elif (joins > 0) != has_aggregation:
                complexity_metrics['medium_queries'] += 1
            elif joins > 0 and has_aggregation:
                if has_subquery:
                    complexity_metrics['very_complex_queries'] += 1
                else:
                    complexity_metrics['complex_queries'] += 1

        if queries:
            complexity_metrics['avg_tables_per_query'] = total_tables / len(queries)
            complexity_metrics['avg_joins_per_query'] = total_joins / len(queries)

        logger.info(f"Analyzed complexity for {len(queries)} queries")
        return complexity_metrics

    def get_summary_report(
        self,
        queries: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Get a comprehensive summary report.

        Args:
            queries: List of query records

        Returns:
            Dictionary with summary statistics
        """
        from src.analyzers.query_parser import QueryParser
        from src.analyzers.cost_analyzer import CostAnalyzer

        # Parse queries
        parser = QueryParser()
        parsed = [
            parser.parse(q.get('QUERY_TEXT', q.get('query_text', '')))
            for q in queries
        ]

        # Get groups
        groups = self.group_similar_queries(parsed)

        # Get materialized view candidates
        mv_candidates = self.find_materialized_view_candidates(groups)

        # Get frequency patterns
        freq_patterns = self.analyze_frequency_patterns(queries)

        # Get redundant queries
        redundant = self.find_redundant_queries(queries)

        # Get complexity analysis
        complexity = self.analyze_query_complexity(queries)

        # Get cost analysis
        cost_analyzer = CostAnalyzer()
        cost_metrics = cost_analyzer.analyze_costs(queries)

        return {
            'total_queries': len(queries),
            'unique_queries': len(groups),
            'query_groups': len(groups),
            'materialized_view_candidates': len(mv_candidates),
            'estimated_mv_savings': sum(c.estimated_savings for c in mv_candidates),
            'frequency_patterns': len(freq_patterns),
            'redundant_groups': len(redundant),
            'redundant_savings': sum(r['potential_savings'] for r in redundant),
            'complexity': complexity,
            'cost_metrics': {
                'total_cost': cost_metrics.total_cost,
                'avg_cost_per_query': cost_metrics.avg_cost_per_query,
                'cost_by_warehouse': cost_metrics.cost_by_warehouse,
                'cost_by_user': dict(sorted(
                    cost_metrics.cost_by_user.items(),
                    key=lambda x: x[1],
                    reverse=True
                )[:10])
            }
        }
