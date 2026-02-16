"""
Cost Collector

Calculates query costs based on Snowflake's pricing model and aggregates
daily costs by various dimensions.

Usage:
    from src.collectors.cost_collector import CostCollector
    from src.collectors.snowflake_collector import SnowflakeQueryCollector

    # Collect queries
    collector = SnowflakeQueryCollector(...)
    queries = collector.fetch_query_history(start_time=start, end_time=end)

    # Calculate costs
    cost_collector = CostCollector()
    costs = cost_collector.calculate_query_costs(queries)

    # Aggregate daily costs
    daily_costs = cost_collector.aggregate_daily_costs(costs)
"""
from datetime import datetime, date, timedelta
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from decimal import Decimal
import logging

logger = logging.getLogger(__name__)


def get_query_value(query: Dict[str, Any], key: str, default: Any = None) -> Any:
    """
    Get value from query dict, case-insensitively.

    Args:
        query: Query dictionary
        key: Key to look for
        default: Default value if not found

    Returns:
        Value from query or default
    """
    # Try exact match first
    if key in query:
        return query[key]

    # Try lowercase version of key
    key_lower = key.lower()
    for k, v in query.items():
        if k.lower() == key_lower:
            return v

    # Try with common variations
    # e.g., execution_time_ms -> EXECUTION_TIME
    key_variations = [
        key_lower.replace('_', ''),
        key_lower.replace('_ms', ''),
        key_lower.replace('ms', ''),
    ]

    for k, v in query.items():
        k_normalized = k.lower().replace('_', '').replace('ms', '')
        if k_normalized in key_variations:
            return v

    return default


@dataclass
class WarehousePricing:
    """Snowflake warehouse pricing configuration"""
    # Credits per second by warehouse size
    credits_per_second: Dict[str, float] = field(default_factory=lambda: {
        'XSMALL': 1 / 3600,
        'SMALL': 2 / 3600,
        'MEDIUM': 4 / 3600,
        'LARGE': 8 / 3600,
        'XLARGE': 16 / 3600,
        '2XLARGE': 32 / 3600,
        '3XLARGE': 64 / 3600,
        '4XLARGE': 128 / 3600,
        '5XLARGE': 256 / 3600,
        '6XLARGE': 512 / 3600,
    })

    # Cost per credit (USD)
    cost_per_credit: float = 2.00

    # On-demand vs storage pricing (bytes to USD per TB-month)
    storage_cost_per_tb: float = 23.00

    # Default credits per second (used when not provided)
    DEFAULT_CREDITS_PER_SECOND = {
        'XSMALL': 1 / 3600,
        'SMALL': 2 / 3600,
        'MEDIUM': 4 / 3600,
        'LARGE': 8 / 3600,
        'XLARGE': 16 / 3600,
        '2XLARGE': 32 / 3600,
        '3XLARGE': 64 / 3600,
        '4XLARGE': 128 / 3600,
    }

    def get_credits_for_execution(
        self,
        warehouse_size: str,
        execution_time_ms: int
    ) -> float:
        """
        Calculate credits used based on warehouse size and execution time.

        Args:
            warehouse_size: Warehouse size (XSMALL, SMALL, MEDIUM, etc.)
            execution_time_ms: Execution time in milliseconds

        Returns:
            Credits used
        """
        size = warehouse_size.upper() if warehouse_size else 'XSMALL'

        # Use provided values or fall back to defaults
        if size in self.credits_per_second:
            credits_per_sec = self.credits_per_second[size]
        elif self.credits_per_second:
            # If custom dict provided but key not found, use default XSMALL rate
            credits_per_sec = self.DEFAULT_CREDITS_PER_SECOND['XSMALL']
        else:
            # Use default dictionary
            credits_per_sec = self.DEFAULT_CREDITS_PER_SECOND.get(size, self.DEFAULT_CREDITS_PER_SECOND['XSMALL'])

        execution_seconds = execution_time_ms / 1000.0

        return credits_per_sec * execution_seconds

    def calculate_cost(
        self,
        warehouse_size: str,
        execution_time_ms: int,
        bytes_scanned: int = 0
    ) -> float:
        """
        Calculate cost in USD.

        Args:
            warehouse_size: Warehouse size
            execution_time_ms: Execution time in milliseconds
            bytes_scanned: Bytes scanned (for data transfer calculation)

        Returns:
            Cost in USD
        """
        credits = self.get_credits_for_execution(warehouse_size, execution_time_ms)
        compute_cost = credits * self.cost_per_credit

        # Data transfer cost (if bytes scanned is available)
        # Note: Snowflake doesn't charge for data scanned, only compute
        # This is provided for estimation purposes
        data_transfer_cost = 0

        return compute_cost + data_transfer_cost


class CostCollector:
    """
    Collects and calculates costs from query execution data.

    Supports Snowflake's pricing model with:
    - Compute credits based on warehouse size and execution time
    - Storage costs
    - Cloud services usage

    Attributes:
        pricing: WarehousePricing configuration
    """

    def __init__(
        self,
        cost_per_credit: float = 2.00,
        warehouse_credits_per_second: Optional[Dict[str, float]] = None
    ):
        """
        Initialize Cost Collector.

        Args:
            cost_per_credit: Cost per credit in USD (default: $2.00 for Snowflake)
            warehouse_credits_per_second: Custom credits per second mapping
        """
        self.pricing = WarehousePricing(
            cost_per_credit=cost_per_credit,
            credits_per_second=warehouse_credits_per_second or {}
        )
        logger.info(f"Initialized CostCollector with cost_per_credit=${cost_per_credit}")

    def calculate_query_costs(
        self,
        queries: List[Dict[str, Any]],
        use_credits_from_query: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Calculate costs for query executions.

        Args:
            queries: List of query records from Snowflake
            use_credits_from_query: If True, use CREDITS_USED from query;
                                  if False, calculate from execution time

        Returns:
            List of queries with cost calculations added:
            - credits_used: Credits consumed
            - estimated_cost: Cost in USD
            - compute_cost: Compute cost component
            - cloud_services_cost: Cloud services cost component

        Raises:
            ValueError: If queries list is empty
        """
        if not queries:
            logger.warning("No queries provided for cost calculation")
            return []

        results = []
        total_cost = 0
        total_credits = 0

        for query in queries:
            # Get execution details (case-insensitive)
            execution_time_ms = get_query_value(query, 'execution_time_ms', 0) or 0
            warehouse_size = get_query_value(query, 'warehouse_size', 'XSMALL') or 'XSMALL'
            credits_used = get_query_value(query, 'credits_used', 0) or 0

            if use_credits_from_query and credits_used > 0:
                # Use actual credits from query history
                calculated_credits = float(credits_used)
            else:
                # Calculate from execution time
                calculated_credits = self.pricing.get_credits_for_execution(
                    warehouse_size,
                    execution_time_ms
                )

            # Calculate costs
            compute_cost = calculated_credits * self.pricing.cost_per_credit

            # Estimate cloud services cost (typically 10-20% of compute)
            # Note: CREDITS_USED from query history includes cloud services
            cloud_services_cost = 0
            if use_credits_from_query and credits_used > 0:
                # If using actual credits, we can't easily split
                # Assume cloud services is ~10% of total
                cloud_services_cost = compute_cost * 0.1
                compute_cost = compute_cost - cloud_services_cost

            estimated_cost = compute_cost + cloud_services_cost

            # Add cost fields to query record
            enriched_query = dict(query)
            enriched_query['credits_used'] = round(calculated_credits, 6)
            enriched_query['estimated_cost'] = round(estimated_cost, 6)
            enriched_query['compute_cost'] = round(compute_cost, 6)
            enriched_query['cloud_services_cost'] = round(cloud_services_cost, 6)

            results.append(enriched_query)
            total_cost += estimated_cost
            total_credits += calculated_credits

        logger.info(
            f"Calculated costs for {len(queries)} queries: "
            f"total_credits={total_credits:.2f}, total_cost=${total_cost:.2f}"
        )

        return results

    def aggregate_daily_costs(
        self,
        queries: List[Dict[str, Any]],
        group_by: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Aggregate costs by day and specified dimensions.

        Args:
            queries: List of queries with cost calculations
            group_by: List of fields to group by. Options:
                      - user_name (USER_NAME)
                      - warehouse_name (WAREHOUSE_NAME)
                      - warehouse_size (WAREHOUSE_SIZE)
                      - team (requires team field)
                      - project (requires project field)
                      - query_type (QUERY_TYPE)
                      - database_name (DATABASE_NAME)
                      - schema_name (SCHEMA_NAME)

        Returns:
            List of aggregated daily cost records with:
            - date: Date
            - platform: 'Snowflake'
            - cost_category: 'compute' or 'storage'
            - Group by fields as provided
            - total_cost: Sum of costs
            - credits_used: Sum of credits
            - query_count: Number of queries
            - avg_execution_time_ms: Average execution time
            - avg_bytes_scanned: Average bytes scanned

        Raises:
            ValueError: If queries list is empty
        """
        if not queries:
            logger.warning("No queries provided for aggregation")
            return []

        # Default group by
        if group_by is None:
            group_by = ['warehouse_name']

        # Validate group_by fields
        valid_fields = {
            'user_name': 'USER_NAME',
            'warehouse_name': 'WAREHOUSE_NAME',
            'warehouse_size': 'WAREHOUSE_SIZE',
            'team': 'TEAM',
            'project': 'PROJECT',
            'query_type': 'QUERY_TYPE',
            'database_name': 'DATABASE_NAME',
            'schema_name': 'SCHEMA_NAME',
        }

        # Map group_by to actual query fields
        group_fields = []
        for gb in group_by:
            if gb in valid_fields:
                group_fields.append(valid_fields[gb])
            else:
                logger.warning(f"Invalid group_by field: {gb}, skipping")

        # Aggregation
        aggregated: Dict[tuple, Dict[str, Any]] = {}

        for query in queries:
            # Get date from start_time (case-insensitive)
            start_time = get_query_value(query, 'start_time')
            if isinstance(start_time, str):
                query_date = datetime.fromisoformat(start_time.replace('Z', '+00:00')).date()
            elif isinstance(start_time, datetime):
                query_date = start_time.date()
            else:
                query_date = date.today()

            # Build group key
            group_key_parts = [query_date]
            for field in group_fields:
                value = get_query_value(query, field.lower()) or 'UNKNOWN'
                group_key_parts.append(str(value))

            group_key = tuple(group_key_parts)

            # Initialize if not exists
            if group_key not in aggregated:
                # Build initial record
                record = {
                    'date': query_date,
                    'platform': 'Snowflake',
                    'cost_category': 'compute',
                }

                # Add group by fields
                for gb, field in zip(group_by, group_fields):
                    query_val = get_query_value(query, field.lower()) or 'UNKNOWN'
                    record[gb] = query_val

                # Initialize aggregates
                record.update({
                    'total_cost': 0.0,
                    'credits_used': 0.0,
                    'query_count': 0,
                    'total_execution_time_ms': 0,
                    'total_bytes_scanned': 0,
                })

                aggregated[group_key] = record

            # Update aggregates
            record = aggregated[group_key]
            record['total_cost'] += get_query_value(query, 'estimated_cost', 0) or 0
            record['credits_used'] += get_query_value(query, 'credits_used', 0) or 0
            record['query_count'] += 1
            record['total_execution_time_ms'] += get_query_value(query, 'execution_time_ms', 0) or 0
            record['total_bytes_scanned'] += get_query_value(query, 'bytes_scanned', 0) or 0

        # Finalize aggregates
        results = []
        for record in aggregated.values():
            # Calculate averages
            if record['query_count'] > 0:
                record['avg_execution_time_ms'] = (
                    record['total_execution_time_ms'] / record['query_count']
                )
                record['avg_bytes_scanned'] = (
                    record['total_bytes_scanned'] / record['query_count']
                )
            else:
                record['avg_execution_time_ms'] = 0
                record['avg_bytes_scanned'] = 0

            # Round values
            record['total_cost'] = round(record['total_cost'], 6)
            record['credits_used'] = round(record['credits_used'], 6)
            record['avg_execution_time_ms'] = round(record['avg_execution_time_ms'], 2)
            record['avg_bytes_scanned'] = round(record['avg_bytes_scanned'], 2)

            # Remove intermediate fields
            del record['total_execution_time_ms']
            del record['total_bytes_scanned']

            results.append(record)

        # Sort by date and cost
        results.sort(key=lambda x: (x['date'], -x['total_cost']))

        logger.info(
            f"Aggregated {len(queries)} queries into {len(results)} daily cost records"
        )

        return results

    def calculate_warehouse_costs(
        self,
        metering: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Calculate costs from warehouse metering data.

        Args:
            metering: List of metering records from WAREHOUSE_METERING_HISTORY

        Returns:
            List of warehouse cost records with:
            - warehouse_name
            - date
            - credits_used
            - credits_used_compute
            - credits_used_cloud_services
            - compute_cost
            - cloud_services_cost
            - total_cost

        Raises:
            ValueError: If metering list is empty
        """
        if not metering:
            logger.warning("No metering data provided")
            return []

        results = []
        total_cost = 0

        for record in metering:
            start_time = record.get('START_TIME')
            if isinstance(start_time, str):
                record_date = datetime.fromisoformat(start_time.replace('Z', '+00:00')).date()
            elif isinstance(start_time, datetime):
                record_date = start_time.date()
            else:
                record_date = date.today()

            credits_used = float(record.get('CREDITS_USED', 0) or 0)
            credits_compute = float(record.get('CREDITS_USED_COMPUTE', 0) or 0)
            credits_cloud = float(record.get('CREDITS_USED_CLOUD_SERVICES', 0) or 0)

            # If detailed breakdown not available, estimate
            if credits_compute == 0 and credits_used > 0:
                credits_compute = credits_used * 0.9
                credits_cloud = credits_used * 0.1

            compute_cost = credits_compute * self.pricing.cost_per_credit
            cloud_cost = credits_cloud * self.pricing.cost_per_credit

            result = {
                'warehouse_name': record.get('WAREHOUSE_NAME', 'UNKNOWN'),
                'date': record_date,
                'credits_used': round(credits_used, 6),
                'credits_used_compute': round(credits_compute, 6),
                'credits_used_cloud_services': round(credits_cloud, 6),
                'compute_cost': round(compute_cost, 6),
                'cloud_services_cost': round(cloud_cost, 6),
                'total_cost': round(compute_cost + cloud_cost, 6),
            }

            results.append(result)
            total_cost += compute_cost + cloud_cost

        logger.info(
            f"Calculated costs for {len(metering)} metering records: "
            f"total_cost=${total_cost:.2f}"
        )

        return results

    def get_cost_summary(
        self,
        queries: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Get overall cost summary for a set of queries.

        Args:
            queries: List of queries with cost calculations

        Returns:
            Dictionary with summary statistics:
            - total_cost
            - total_credits
            - query_count
            - avg_cost_per_query
            - avg_cost_per_second
            - cost_by_warehouse
            - cost_by_user
            - cost_by_day
        """
        if not queries:
            return {
                'total_cost': 0,
                'total_credits': 0,
                'query_count': 0,
                'avg_cost_per_query': 0,
                'avg_cost_per_second': 0,
                'cost_by_warehouse': {},
                'cost_by_user': {},
                'cost_by_day': {},
            }

        total_cost = sum(get_query_value(q, 'estimated_cost', 0) or 0 for q in queries)
        total_credits = sum(get_query_value(q, 'credits_used', 0) or 0 for q in queries)
        total_time_ms = sum(get_query_value(q, 'execution_time_ms', 0) or 0 for q in queries)
        query_count = len(queries)

        # Cost by warehouse
        cost_by_warehouse: Dict[str, float] = {}
        for q in queries:
            wh = get_query_value(q, 'warehouse_name', 'UNKNOWN')
            cost_by_warehouse[wh] = cost_by_warehouse.get(wh, 0) + (get_query_value(q, 'estimated_cost', 0) or 0)

        # Cost by user
        cost_by_user: Dict[str, float] = {}
        for q in queries:
            user = get_query_value(q, 'user_name', 'UNKNOWN')
            cost_by_user[user] = cost_by_user.get(user, 0) + (get_query_value(q, 'estimated_cost', 0) or 0)

        # Cost by day
        cost_by_day: Dict[str, float] = {}
        for q in queries:
            start_time = get_query_value(q, 'start_time')
            if isinstance(start_time, str):
                day = datetime.fromisoformat(start_time.replace('Z', '+00:00')).date().isoformat()
            elif isinstance(start_time, datetime):
                day = start_time.date().isoformat()
            else:
                day = 'UNKNOWN'
            cost_by_day[day] = cost_by_day.get(day, 0) + (get_query_value(q, 'estimated_cost', 0) or 0)

        return {
            'total_cost': round(total_cost, 2),
            'total_credits': round(total_credits, 2),
            'query_count': query_count,
            'avg_cost_per_query': round(total_cost / query_count, 4),
            'avg_cost_per_second': round(total_cost / (total_time_ms / 1000), 4) if total_time_ms > 0 else 0,
            'cost_by_warehouse': {k: round(v, 2) for k, v in cost_by_warehouse.items()},
            'cost_by_user': {k: round(v, 2) for k, v in cost_by_user.items()},
            'cost_by_day': {k: round(v, 2) for k, v in cost_by_day.items()},
        }
