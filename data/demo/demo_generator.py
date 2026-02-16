"""
Demo data generator for Cost Optimization Engine
Creates realistic company scenarios with specific cost optimization opportunities
"""
import random
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Any
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../..'))


class DemoDataGenerator:
    """Generate demo data with specific cost optimization scenarios"""

    # Company structure
    TEAMS = [
        "Engineering",
        "Data Science",
        "Analytics",
        "Marketing",
        "Operations"
    ]

    USERS = [
        # Engineering (5 users)
        ("alice.smith", "Engineering"),
        ("bob.jones", "Engineering"),
        ("charlie.brown", "Engineering"),
        ("diana.lee", "Engineering"),
        ("evan.garcia", "Engineering"),
        # Data Science (4 users)
        ("fiona.wang", "Data Science"),
        ("george.kim", "Data Science"),
        ("hannah.chen", "Data Science"),
        ("ian.li", "Data Science"),
        # Analytics (4 users)
        ("julia.martinez", "Analytics"),
        ("kevin.taylor", "Analytics"),
        ("lisa.anderson", "Analytics"),
        ("mike.thomas", "Analytics"),
        # Marketing (4 users)
        ("nancy.white", "Marketing"),
        ("oliver.harris", "Marketing"),
        ("paula.clark", "Marketing"),
        ("quinn.lewis", "Marketing"),
        # Operations (3 users)
        ("rachel.walker", "Operations"),
        ("steve.hall", "Operations"),
        ("tina.young", "Operations"),
    ]

    WAREHOUSES = [
        {"name": "XS_ANALYTICS", "size": "XSMALL", "credits_per_hour": 0.0004},
        {"name": "MEDIUM_LOAD", "size": "MEDIUM", "credits_per_hour": 0.0014},
        {"name": "LARGE_COMPUTE", "size": "LARGE", "credits_per_hour": 0.0028},
    ]

    # Realistic table names for the company
    TABLES = [
        # Transactional tables (high cost - unpartitioned)
        {"name": "events", "schema": "public", "size_gb": 500, "partitioned": False},
        {"name": "clickstream", "schema": "public", "size_gb": 300, "partitioned": False},
        {"name": "transactions", "schema": "public", "size_gb": 200, "partitioned": False},
        {"name": "user_activity", "schema": "public", "size_gb": 150, "partitioned": False},
        {"name": "api_logs", "schema": "logs", "size_gb": 400, "partitioned": False},
        # Data warehouse tables
        {"name": "customers", "schema": "analytics", "size_gb": 50, "partitioned": True},
        {"name": "orders", "schema": "analytics", "size_gb": 80, "partitioned": True},
        {"name": "products", "schema": "analytics", "size_gb": 10, "partitioned": True},
        {"name": "inventory", "schema": "analytics", "size_gb": 25, "partitioned": True},
        {"name": "payments", "schema": "analytics", "size_gb": 60, "partitioned": True},
        # Small lookup tables
        {"name": "countries", "schema": "public", "size_gb": 0.01, "partitioned": True},
        {"name": "currencies", "schema": "public", "size_gb": 0.001, "partitioned": True},
        {"name": "time_zones", "schema": "public", "size_gb": 0.001, "partitioned": True},
        # Marketing tables
        {"name": "campaigns", "schema": "marketing", "size_gb": 5, "partitioned": True},
        {"name": "ad_impressions", "schema": "marketing", "size_gb": 100, "partitioned": False},
        {"name": "conversions", "schema": "marketing", "size_gb": 20, "partitioned": False},
        {"name": "email_sent", "schema": "marketing", "size_gb": 15, "partitioned": True},
        # Cold/archive tables
        {"name": "events_2023", "schema": "archive", "size_gb": 200, "partitioned": True, "last_accessed_days": 180},
        {"name": "events_2024_q1", "schema": "archive", "size_gb": 150, "partitioned": True, "last_accessed_days": 120},
        {"name": "transactions_2023", "schema": "archive", "size_gb": 100, "partitioned": True, "last_accessed_days": 150},
        {"name": "old_user_activity", "schema": "archive", "size_gb": 80, "partitioned": True, "last_accessed_days": 200},
        {"name": "legacy_logs", "schema": "archive", "size_gb": 500, "partitioned": False, "last_accessed_days": 250},
    ]

    # Query templates that are frequently run (candidates for materialized views)
    MATERIALIZE_CANDIDATE_QUERIES = [
        "SELECT DATE_TRUNC('day', created_at) as day, COUNT(*) as cnt FROM events GROUP BY 1",
        "SELECT user_id, COUNT(*) as visits FROM user_activity WHERE created_at > CURRENT_DATE - 7 GROUP BY user_id",
        "SELECT product_id, SUM(amount) as total FROM transactions WHERE status = 'completed' GROUP BY product_id",
        "SELECT campaign_id, COUNT(*) as impressions FROM ad_impressions GROUP BY campaign_id",
        "SELECT DATE_TRUNC('hour', created_at) as hour, COUNT(*) as events FROM clickstream GROUP BY 1",
    ]

    def __init__(self, seed: int = 42):
        random.seed(seed)
        self.base_date = datetime(2024, 1, 1)

    def generate_query_logs(self, num_queries: int = 10000) -> List[Dict[str, Any]]:
        """Generate query logs with specific cost scenarios"""
        queries = []

        # Scenario 1: Unpartitioned table causing $10K/month in extra costs
        # The "events" table is scanned on every query without partitions
        high_cost_queries = []
        for i in range(2500):
            day_offset = random.randint(0, 29)
            # Heavy scan on events table (unpartitioned)
            query_text = f"SELECT * FROM events WHERE created_at >= '{self.base_date + timedelta(days=day_offset)}'"
            queries.append({
                'query_id': f'q_high_{i:05d}',
                'query_text': query_text,
                'user_name': random.choice(self.USERS)[0],
                'warehouse_name': 'LARGE_COMPUTE',
                'warehouse_size': 'LARGE',
                'execution_time_ms': random.randint(30000, 120000),
                'bytes_scanned': random.randint(10_000_000_000, 50_000_000_000),
                'credits_used': random.uniform(0.8, 2.5),
                'estimated_cost': random.uniform(2.0, 8.0),
                'start_time': (self.base_date + timedelta(days=day_offset, hours=random.randint(0, 23))).isoformat(),
                'team': random.choice(self.TEAMS),
                'project': random.choice(['mobile-app', 'web-platform', 'data-pipeline']),
                'query_type': 'select'
            })

        # Scenario 2: Day 15 cost spike - 3x normal volume
        for i in range(1500):  # Extra queries on day 15
            queries.append({
                'query_id': f'q_spike_{i:05d}',
                'query_text': random.choice([
                    "SELECT * FROM events WHERE type = 'purchase'",
                    "SELECT * FROM transactions WHERE amount > 100",
                    "SELECT * FROM user_activity WHERE session_duration > 300"
                ]),
                'user_name': random.choice(self.USERS)[0],
                'warehouse_name': 'LARGE_COMPUTE',
                'warehouse_size': 'LARGE',
                'execution_time_ms': random.randint(10000, 60000),
                'bytes_scanned': random.randint(5_000_000_000, 20_000_000_000),
                'credits_used': random.uniform(0.3, 1.2),
                'estimated_cost': random.uniform(1.0, 4.0),
                'start_time': (self.base_date + timedelta(days=14, hours=random.randint(0, 23))).isoformat(),
                'team': random.choice(self.TEAMS),
                'project': random.choice(['mobile-app', 'web-platform', 'data-pipeline']),
                'query_type': 'select'
            })

        # Scenario 3: 100 similar queries that could be materialized
        for i in range(100):
            query_template = random.choice(self.MATERIALIZE_CANDIDATE_QUERIES)
            for _ in range(10):  # Each template repeated 10 times
                day_offset = random.randint(0, 29)
                queries.append({
                    'query_id': f'q_mv_{i:05d}',
                    'query_text': query_template,
                    'user_name': random.choice(self.USERS)[0],
                    'warehouse_name': 'MEDIUM_LOAD',
                    'warehouse_size': 'MEDIUM',
                    'execution_time_ms': random.randint(5000, 30000),
                    'bytes_scanned': random.randint(1_000_000_000, 5_000_000_000),
                    'credits_used': random.uniform(0.1, 0.5),
                    'estimated_cost': random.uniform(0.3, 1.5),
                    'start_time': (self.base_date + timedelta(days=day_offset, hours=random.randint(0, 23))).isoformat(),
                    'team': random.choice(self.TEAMS),
                    'project': random.choice(['analytics', 'reporting', 'dashboard']),
                    'query_type': 'select'
                })

        # Scenario 4: Oversized warehouse usage (X-Large when Large would suffice)
        # Users using LARGE_COMPUTE for simple queries
        for i in range(500):
            day_offset = random.randint(0, 29)
            queries.append({
                'query_id': f'q_oversized_{i:05d}',
                'query_text': "SELECT COUNT(*) FROM small_table WHERE id > 1000",
                'user_name': random.choice(self.USERS)[0],
                'warehouse_name': 'LARGE_COMPUTE',
                'warehouse_size': 'LARGE',
                'execution_time_ms': random.randint(1000, 5000),  # Fast but using large warehouse
                'bytes_scanned': random.randint(100_000, 1_000_000),  # Small scan
                'credits_used': random.uniform(0.05, 0.15),
                'estimated_cost': random.uniform(0.2, 0.5),
                'start_time': (self.base_date + timedelta(days=day_offset, hours=random.randint(0, 23))).isoformat(),
                'team': random.choice(self.TEAMS),
                'project': random.choice(['analytics', 'reporting']),
                'query_type': 'select'
            })

        # Regular queries to fill remaining quota
        remaining = num_queries - len(queries)
        regular_queries = []
        for i in range(remaining):
            day_offset = random.randint(0, 29)
            table = random.choice(self.TABLES)
            query_types = ['select', 'insert', 'update', 'delete']
            query_type = random.choices(query_types, weights=[80, 10, 5, 5])[0]

            query_text = self._generate_query_text(table['name'], table['schema'], query_type)

            warehouse = random.choice(self.WAREHOUSES)
            is_analytics = random.random() > 0.7
            if is_analytics:
                warehouse = self.WAREHOUSES[1]  # Use MEDIUM for analytics

            regular_queries.append({
                'query_id': f'q_reg_{i:05d}',
                'query_text': query_text,
                'user_name': random.choice(self.USERS)[0],
                'warehouse_name': warehouse['name'],
                'warehouse_size': warehouse['size'],
                'execution_time_ms': random.randint(100, 30000),
                'bytes_scanned': random.randint(100_000, 1_000_000_000),
                'credits_used': random.uniform(0.001, 0.5),
                'estimated_cost': random.uniform(0.01, 2.0),
                'start_time': (self.base_date + timedelta(days=day_offset, hours=random.randint(0, 23), minutes=random.randint(0, 59))).isoformat(),
                'team': random.choice(self.TEAMS),
                'project': random.choice(['mobile-app', 'web-platform', 'data-pipeline', 'analytics', 'reporting']),
                'query_type': query_type
            })

        queries.extend(regular_queries)

        # Sort by timestamp
        queries.sort(key=lambda x: x['start_time'])

        return queries[:num_queries]

    def _generate_query_text(self, table: str, schema: str, query_type: str) -> str:
        """Generate realistic query text"""
        if query_type == 'select':
            templates = [
                f"SELECT * FROM {schema}.{table} WHERE id = {random.randint(1, 10000)}",
                f"SELECT COUNT(*) FROM {schema}.{table}",
                f"SELECT * FROM {schema}.{table} ORDER BY created_at DESC LIMIT 100",
                f"SELECT user_id, COUNT(*) FROM {schema}.{table} GROUP BY user_id",
                f"SELECT * FROM {schema}.{table} WHERE status = 'active'",
            ]
            return random.choice(templates)
        elif query_type == 'insert':
            return f"INSERT INTO {schema}.{table} (col1, col2) VALUES ('val1', 'val2')"
        elif query_type == 'update':
            return f"UPDATE {schema}.{table} SET status = 'updated' WHERE id = {random.randint(1, 1000)}"
        else:
            return f"DELETE FROM {schema}.{table} WHERE created_at < '2023-01-01'"

    def generate_table_metadata(self) -> List[Dict[str, Any]]:
        """Generate table metadata with cold tables"""
        tables = []

        for table in self.TABLES:
            last_accessed = self.base_date - timedelta(days=random.randint(1, 60))

            # Override for cold tables (scenario 4)
            if 'last_accessed_days' in table:
                last_accessed = self.base_date - timedelta(days=table['last_accessed_days'])

            tables.append({
                'table_name': table['name'],
                'schema_name': table['schema'],
                'row_count': int(table['size_gb'] * 1_000_000),
                'size_bytes': table['size_gb'] * 1024 * 1024 * 1024,
                'size_gb': table['size_gb'],
                'last_accessed': last_accessed.isoformat(),
                'partition_key': 'created_at' if table.get('partitioned') else None,
                'clustering_keys': 'id,created_at' if table.get('partitioned') else None,
            })

        return tables

    def generate_daily_costs(self, queries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Generate daily cost summaries with Day 15 spike"""
        daily_costs = {}
        base_daily = 50000 / 30  # ~$1666/day baseline

        for query in queries:
            day = query['start_time'][:10]
            if day not in daily_costs:
                daily_costs[day] = {'date': day, 'total_cost': 0, 'total_queries': 0, 'credits_used': 0}

            daily_costs[day]['total_cost'] += query.get('estimated_cost', 0)
            daily_costs[day]['total_queries'] += 1
            daily_costs[day]['credits_used'] += query.get('credits_used', 0)

        # Add Day 15 spike
        for day, data in daily_costs.items():
            if '15' in day:
                data['total_cost'] *= 3  # Triple on Day 15
                data['credits_used'] *= 3

        return list(daily_costs.values())

    def generate_optimization_recommendations(self, queries: List[Dict], tables: List[Dict]) -> List[Dict[str, Any]]:
        """Generate recommendations based on the scenarios"""
        recommendations = []

        # Recommendation 1: Partition the high-cost events table
        recommendations.append({
            'id': 'rec_partition_001',
            'type': 'partitioning',
            'table_name': 'events',
            'schema_name': 'public',
            'current_state': 'No partition defined',
            'recommended_partition_key': 'created_at',
            'partition_type': 'range',
            'estimated_monthly_savings': 7000,  # 70% of $10K
            'priority_score': 95,
            'implementation_sql': "ALTER TABLE events ADD PARTITION BY RANGE (created_at);",
            'affected_queries': 2500,
            'scan_reduction_percent': 85,
            'effort': 'medium',
            'risk': 'low'
        })

        # Recommendation 2: Partition clickstream
        recommendations.append({
            'id': 'rec_partition_002',
            'type': 'partitioning',
            'table_name': 'clickstream',
            'schema_name': 'public',
            'current_state': 'No partition defined',
            'recommended_partition_key': 'created_at',
            'partition_type': 'range',
            'estimated_monthly_savings': 2000,
            'priority_score': 85,
            'implementation_sql': "ALTER TABLE clickstream ADD PARTITION BY RANGE (created_at);",
            'affected_queries': 800,
            'scan_reduction_percent': 70,
            'effort': 'low',
            'risk': 'low'
        })

        # Recommendation 3: Right-size warehouse
        recommendations.append({
            'id': 'rec_warehouse_001',
            'type': 'warehouse_sizing',
            'table_name': None,
            'schema_name': None,
            'current_state': 'Using LARGE_COMPUTE for simple queries',
            'recommended_warehouse': 'XS_ANALYTICS',
            'estimated_monthly_savings': 800,
            'priority_score': 75,
            'implementation_sql': "ALTER USER SET DEFAULT_WAREHOUSE = 'XS_ANALYTICS';",
            'affected_queries': 500,
            'effort': 'low',
            'risk': 'low'
        })

        # Recommendation 4: Materialized view for frequent queries
        recommendations.append({
            'id': 'rec_mv_001',
            'type': 'materialized_view',
            'table_name': 'events',
            'schema_name': 'public',
            'current_state': 'Query run 1000+ times without materialization',
            'recommended_sql': "CREATE MATERIALIZED VIEW mv_events_daily AS SELECT DATE_TRUNC('day', created_at) as day, COUNT(*) as cnt FROM events GROUP BY 1",
            'estimated_monthly_savings': 1500,
            'priority_score': 90,
            'implementation_sql': "CREATE MATERIALIZED VIEW mv_events_daily AS SELECT DATE_TRUNC('day', created_at) as day, COUNT(*) as cnt FROM events GROUP BY 1",
            'affected_queries': 1000,
            'effort': 'medium',
            'risk': 'low'
        })

        # Recommendation 5: Archive cold tables
        recommendations.append({
            'id': 'rec_lifecycle_001',
            'type': 'lifecycle',
            'table_name': 'events_2023',
            'schema_name': 'archive',
            'current_state': f"Last accessed 180 days ago, size 200GB",
            'recommended_action': 'ARCHIVE',
            'estimated_monthly_savings': 300,
            'priority_score': 70,
            'implementation_sql': "ALTER TABLE events_2023 SET TIER = 'COLD'",
            'effort': 'low',
            'risk': 'low'
        })

        recommendations.append({
            'id': 'rec_lifecycle_002',
            'type': 'lifecycle',
            'table_name': 'legacy_logs',
            'schema_name': 'archive',
            'current_state': f"Last accessed 250 days ago, size 500GB",
            'recommended_action': 'ARCHIVE',
            'estimated_monthly_savings': 750,
            'priority_score': 80,
            'implementation_sql': "ALTER TABLE legacy_logs SET TIER = 'COLD'",
            'effort': 'low',
            'risk': 'low'
        })

        return recommendations

    def generate_all(self) -> Dict[str, Any]:
        """Generate complete demo dataset"""
        print("Generating demo data...")
        print(f"  - 20 users across 5 teams")
        print(f"  - 3 warehouses (XS, MEDIUM, LARGE)")
        print(f"  - 30 days of query history")
        print(f"  - ~10,000 queries")
        print(f"  - ~$50K monthly spend")

        queries = self.generate_query_logs(10000)
        tables = self.generate_table_metadata()
        daily_costs = self.generate_daily_costs(queries)
        recommendations = self.generate_optimization_recommendations(queries, tables)

        total_cost = sum(q.get('estimated_cost', 0) for q in queries)
        print(f"\nGenerated data summary:")
        print(f"  - Total queries: {len(queries)}")
        print(f"  - Total cost: ${total_cost:.2f}")
        print(f"  - Tables: {len(tables)}")
        print(f"  - Daily cost records: {len(daily_costs)}")
        print(f"  - Recommendations: {len(recommendations)}")

        print("\nCost scenarios injected:")
        print("  1. Unpartitioned 'events' table - $10K/month extra cost")
        print("  2. Day 15 cost spike (3x normal)")
        print("  3. 100 similar queries (materialization candidates)")
        print("  4. Oversized warehouse usage")
        print("  5. 5 cold tables (120-250 days since access)")

        return {
            'query_logs': queries,
            'table_metadata': tables,
            'daily_costs': daily_costs,
            'optimization_recommendations': recommendations,
            'warehouses': self.WAREHOUSES,
            'teams': self.TEAMS,
        }


def save_demo_data(data: Dict[str, Any], output_dir: str):
    """Save demo data to JSON files"""
    import json

    output_dir = os.path.join(os.path.dirname(__file__), output_dir)
    os.makedirs(output_dir, exist_ok=True)

    for key, value in data.items():
        filename = os.path.join(output_dir, f"{key}.json")
        with open(filename, 'w') as f:
            json.dump(value, f, indent=2, default=str)
        print(f"Saved: {filename}")


if __name__ == '__main__':
    generator = DemoDataGenerator()
    data = generator.generate_all()
    save_demo_data(data, '.')
    print("\nDemo data generation complete!")
