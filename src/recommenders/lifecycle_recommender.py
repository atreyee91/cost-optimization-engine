"""
Lifecycle Recommender

Recommends table lifecycle policies based on access patterns.

Usage:
    from src.recommenders.lifecycle_recommender import LifecycleRecommender

    recommender = LifecycleRecommender()
    recommendations = recommender.analyze(
        table_metadata=table_metadata,
        query_logs=query_logs
    )

    for rec in recommendations:
        print(f"Table: {rec['table_name']}")
        print(f"Classification: {rec['classification']}")
        print(f"Recommendation: {rec['recommendation']}")
"""
from typing import List, Dict, Any, Optional
from collections import defaultdict
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class LifecycleRecommender:
    """
    Recommends table lifecycle policies based on access patterns.

    Classifies tables into:
    - Hot (0-30 days): Frequently accessed
    - Warm (30-90 days): Occasional access
    - Cold (90-180 days): Rare access
    - Archive (180+ days): No recent access
    """

    # Storage costs per TB/month (Snowflake)
    STORAGE_COSTS = {
        'hot': 23.0,      # Standard storage
        'warm': 18.0,     # Reduced redundancy
        'cold': 12.0,     # Bulk storage
        'archive': 6.0    # Archive storage
    }

    # Age thresholds in days
    AGE_THRESHOLDS = {
        'hot': 30,
        'warm': 90,
        'cold': 180,
    }

    def __init__(
        self,
        min_table_size_gb: float = 1.0,
        storage_cost_per_tb: float = 23.0
    ):
        """
        Initialize Lifecycle Recommender.

        Args:
            min_table_size_gb: Minimum table size to consider
            storage_cost_per_tb: Storage cost per TB/month
        """
        self.min_table_size_gb = min_table_size_gb
        self.storage_cost_per_tb = storage_cost_per_tb
        logger.info(f"Initialized LifecycleRecommender")

    def analyze(
        self,
        table_metadata: List[Dict[str, Any]],
        query_logs: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Analyze table metadata to generate lifecycle recommendations.

        Args:
            table_metadata: List of table metadata records
            query_logs: Optional query logs for access pattern analysis

        Returns:
            List of lifecycle recommendations
        """
        # Calculate access patterns from queries
        access_patterns = self._analyze_access_patterns(query_logs) if query_logs else {}

        # Analyze each table
        recommendations = []

        for table in table_metadata:
            table_name = table.get('table_name', '')
            schema_name = table.get('schema_name', 'public')
            size_bytes = table.get('size_bytes', 0)
            size_gb = size_bytes / (1024 ** 3)

            # Skip small tables
            if size_gb < self.min_table_size_gb:
                continue

            # Get last accessed time
            last_accessed = table.get('last_accessed')
            if not last_accessed:
                last_accessed = datetime.utcnow() - timedelta(days=365)  # Assume old

            if isinstance(last_accessed, str):
                last_accessed = datetime.fromisoformat(last_accessed.replace('Z', '+00:'))

            days_since_access = (datetime.utcnow() - last_accessed).days

            # Classify table
            classification = self._classify_table(days_since_access, access_patterns.get(f"{schema_name}.{table_name}", 0))

            # Generate recommendation
            rec = self._build_recommendation(
                table_name=table_name,
                schema_name=schema_name,
                size_gb=size_gb,
                days_since_access=days_since_access,
                classification=classification
            )

            recommendations.append(rec)

        # Sort by potential savings
        recommendations.sort(key=lambda x: x.get('potential_monthly_savings', 0), reverse=True)

        logger.info(f"Generated {len(recommendations)} lifecycle recommendations")
        return recommendations

    def _analyze_access_patterns(self, query_logs: List[Dict[str, Any]]) -> Dict[str, int]:
        """Analyze query access patterns per table"""
        access_counts: Dict[str, int] = defaultdict(int)

        for query in query_logs:
            tables_accessed = query.get('tables_accessed', query.get('TABLES_ACCESSED', ''))
            if not tables_accessed:
                continue

            for table in tables_accessed.split(','):
                table = table.strip()
                if table:
                    access_counts[table] += 1

        return dict(access_counts)

    def _classify_table(
        self,
        days_since_access: int,
        access_count: int
    ) -> str:
        """Classify table based on access patterns"""
        # If recently accessed, classify based on access frequency
        if days_since_access <= self.AGE_THRESHOLDS['hot']:
            if access_count > 100:
                return 'hot'
            elif access_count > 10:
                return 'warm'
            else:
                return 'warm'

        # Age-based classification
        if days_since_access <= self.AGE_THRESHOLDS['warm']:
            return 'warm'
        elif days_since_access <= self.AGE_THRESHOLDS['cold']:
            return 'cold'
        else:
            return 'archive'

    def _build_recommendation(
        self,
        table_name: str,
        schema_name: str,
        size_gb: float,
        days_since_access: int,
        classification: str
    ) -> Dict[str, Any]:
        """Build recommendation for a table"""
        current_tier = classification
        monthly_storage_cost = (size_gb / 1024) * self.STORAGE_COSTS[current_tier]

        # Determine recommendation based on classification
        if classification == 'hot':
            recommendation = 'retain'
            target_tier = 'hot'
            action = 'Keep in standard storage for optimal performance'
            potential_savings = 0
            risk = 'low'

        elif classification == 'warm':
            recommendation = 'tier_down'
            target_tier = 'warm'
            action = 'Move to reduced redundancy storage'
            potential_savings = size_gb / 1024 * (self.STORAGE_COSTS['hot'] - self.STORAGE_COSTS['warm'])
            risk = 'low'

        elif classification == 'cold':
            recommendation = 'tier_down'
            target_tier = 'cold'
            action = 'Move to bulk storage for cost savings'
            potential_savings = size_gb / 1024 * (self.STORAGE_COSTS['hot'] - self.STORAGE_COSTS['cold'])
            risk = 'medium'

        else:  # archive
            recommendation = 'archive_or_drop'
            target_tier = 'archive'
            action = 'Archive to cold storage or consider dropping if no longer needed'
            potential_savings = size_gb / 1024 * (self.STORAGE_COSTS['hot'] - self.STORAGE_COSTS['archive'])
            risk = 'high'

        # Build SQL
        sql = self._build_sql(schema_name, table_name, recommendation, target_tier)

        # Calculate priority
        priority = 30
        if classification == 'archive':
            priority = 80
        elif classification == 'cold':
            priority = 50

        return {
            'type': 'lifecycle',
            'table_name': table_name,
            'schema_name': schema_name,
            'classification': classification,
            'days_since_access': days_since_access,
            'size_gb': round(size_gb, 2),
            'recommendation': recommendation,
            'target_tier': target_tier,
            'priority_score': priority,
            'implementation_sql': sql,
            'action': action,
            'potential_monthly_savings': round(potential_savings, 2),
            'current_monthly_cost': round(monthly_storage_cost, 2),
            'effort': 'low',
            'risk': risk
        }

    def _build_sql(
        self,
        schema_name: str,
        table_name: str,
        recommendation: str,
        target_tier: str
    ) -> str:
        """Build implementation SQL"""
        full_name = f"{schema_name}.{table_name}"

        if recommendation == 'tier_down':
            return f"""-- Change storage tier for {full_name}
ALTER TABLE {full_name}
SET STORAGE_TIER = {target_tier.upper()};"""

        elif recommendation == 'archive_or_drop':
            return f"""-- Option 1: Archive table {full_name}
ALTER TABLE {full_name}
SET STORAGE_TIER = ARCHIVE;

-- Option 2: If no longer needed, drop
-- DROP TABLE {full_name};"""

        else:  # retain
            return f"""-- Table {full_name} is appropriately classified
-- No action required"""

    def get_summary(self, recommendations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Get summary of recommendations"""
        if not recommendations:
            return {'total_recommendations': 0}

        by_classification = defaultdict(int)
        total_savings = 0

        for rec in recommendations:
            by_classification[rec['classification']] += 1
            total_savings += rec.get('potential_monthly_savings', 0)

        return {
            'total_recommendations': len(recommendations),
            'total_potential_monthly_savings': round(total_savings, 2),
            'by_classification': dict(by_classification),
            'hot_tables': by_classification.get('hot', 0),
            'warm_tables': by_classification.get('warm', 0),
            'cold_tables': by_classification.get('cold', 0),
            'archive_tables': by_classification.get('archive', 0),
        }
