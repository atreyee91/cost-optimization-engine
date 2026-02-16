"""
Data Generation Script for Cost Optimization Engine

Generates realistic sample data including:
- 10,000+ query log entries spanning 30 days
- Mix of expensive and cheap queries
- Different users, teams, warehouses
- Various query patterns (full scans, partitioned queries, joins)

Usage:
    python generate_data.py --count 10000 --days 30 --output data.json

Or import and use programmatically:
    from generate_data import DataGenerator
    generator = DataGenerator(num_queries=10000, num_days=30)
    data = generator.generate_all()
    generator.save_to_file(data, 'output.json')
"""
import argparse
import json
import random
import string
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict


# Configuration defaults
DEFAULT_NUM_QUERIES = 10000
DEFAULT_NUM_DAYS = 30
DEFAULT_OUTPUT_FILE = 'sample_data.json'


@dataclass
class Config:
    """Configuration for data generation"""
    num_queries: int = DEFAULT_NUM_QUERIES
    num_days: int = DEFAULT_NUM_DAYS
    platforms: List[str] = None
    warehouses: List[str] = None
    teams: List[str] = None
    users_per_team: int = 5
    tables_per_schema: int = 20
    schemas: List[str] = None

    def __post_init__(self):
        if self.platforms is None:
            self.platforms = ['Snowflake', 'Redshift', 'BigQuery', 'Databricks']
        if self.warehouses is None:
            self.warehouses = ['prod_warehouse', 'dev_warehouse', 'analytics_warehouse', 'ml_warehouse', 'etl_warehouse']
        if self.teams is None:
            self.teams = ['Engineering', 'Data Science', 'Analytics', 'ML Ops', 'Platform', 'Finance', 'Marketing']
        if self.schemas is None:
            self.schemas = ['public', 'analytics', 'staging', 'raw', 'ml', 'reporting']


class DataGenerator:
    """Generates realistic sample data for cost optimization engine"""

    # Query patterns with different cost profiles
    QUERY_PATTERNS = {
        'full_scan': {
            'weight': 0.15,
            'time_ms': (5000, 60000),
            'bytes_scanned': (1000000000, 100000000000),  # 1GB to 100GB
            'credits': (0.5, 5.0),
            'cost_factor': 1.0
        },
        'partitioned': {
            'weight': 0.35,
            'time_ms': (100, 5000),
            'bytes_scanned': (1000000, 1000000000),  # 1MB to 1GB
            'credits': (0.01, 0.3),
            'cost_factor': 0.1
        },
        'indexed': {
            'weight': 0.30,
            'time_ms': (50, 1000),
            'bytes_scanned': (10000, 10000000),  # 10KB to 10MB
            'credits': (0.001, 0.05),
            'cost_factor': 0.02
        },
        'aggregation': {
            'weight': 0.15,
            'time_ms': (200, 3000),
            'bytes_scanned': (1000000, 100000000),  # 1MB to 100MB
            'credits': (0.02, 0.15),
            'cost_factor': 0.05
        },
        'join_small': {
            'weight': 0.05,
            'time_ms': (100, 2000),
            'bytes_scanned': (500000, 50000000),  # 500KB to 50MB
            'credits': (0.01, 0.1),
            'cost_factor': 0.03
        }
    }

    # Sample table names for realistic queries
    TABLE_NAMES = [
        'users', 'orders', 'products', 'transactions', 'events', 'sessions',
        'pageviews', 'clicks', 'conversions', 'revenue', 'inventory', 'customers',
        'logs', 'metrics', 'forecasts', 'recommendations', 'models', 'predictions',
        'features', 'embeddings', 'training_data', 'test_data', 'datasets'
    ]

    # Common SQL operations for query generation
    SQL_OPS = ['SELECT', 'SELECT', 'SELECT', 'SELECT', 'WITH', 'INSERT', 'UPDATE', 'MERGE']

    # Query type descriptions
    QUERY_TYPE_MAP = {
        'full_scan': 'Full table scan without filter',
        'partitioned': 'Partition pruning applied',
        'indexed': 'Index-based query',
        'aggregation': 'Group by/Aggregation query',
        'join_small': 'Multi-table join'
    }

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        self.rng = random.Random(42)  # Seed for reproducibility
        self._users_cache: Dict[str, List[str]] = {}
        self._tables_cache: List[Dict[str, str]] = []

    def _generate_username(self, team: str) -> str:
        """Generate a username for a team"""
        if team not in self._users_cache:
            first_names = ['john', 'jane', 'alex', 'sam', 'chris', 'maria', 'david', 'emma',
                          'olivia', 'liam', 'sophia', 'noah', 'ava', 'mason', 'ella']
            last_names = ['smith', 'johnson', 'williams', 'brown', 'jones', 'garcia',
                          'miller', 'davis', 'rodriguez', 'martinez', 'wilson', 'anderson']

            users = []
            for i in range(self.config.users_per_team):
                users.append(f"{random.choice(first_names)}.{random.choice(last_names)}{i}")

            self._users_cache[team] = users

        return self.rng.choice(self._users_cache[team])

    def _generate_tables(self) -> List[Dict[str, str]]:
        """Generate table metadata"""
        if self._tables_cache:
            return self._tables_cache

        tables = []
        for schema in self.config.schemas:
            for i in range(self.config.tables_per_schema):
                table_name = f"{self.rng.choice(self.TABLE_NAMES)}_{i}"
                row_count = self.rng.randint(1000, 1000000000)
                size_bytes = row_count * self.rng.randint(100, 1000)

                tables.append({
                    'table_name': table_name,
                    'schema_name': schema,
                    'row_count': row_count,
                    'size_bytes': size_bytes,
                    'partition_key': self.rng.choice(['date', 'user_id', 'region', 'category', None]),
                    'clustering_keys': ','.join(self.rng.sample(['id', 'date', 'region', 'status'], k=self.rng.randint(1, 3)))
                })

        self._tables_cache = tables
        return tables

    def _generate_query_text(self, pattern: str, tables: List[Dict]) -> str:
        """Generate realistic SQL query text"""
        num_tables = self.rng.randint(1, 4)
        selected_tables = self.rng.sample(tables, min(num_tables, len(tables)))
        t = selected_tables[0]

        query_patterns = [
            f"SELECT * FROM {t['schema_name']}.{t['table_name']} WHERE created_at > '2024-01-01'",
            f"SELECT user_id, COUNT(*) FROM {t['schema_name']}.{t['table_name']} GROUP BY user_id",
            f"SELECT * FROM {t['schema_name']}.{t['table_name']} ORDER BY id LIMIT 1000",
            f"WITH cte AS (SELECT * FROM {t['schema_name']}.{t['table_name']}) SELECT * FROM cte",
        ]

        if pattern == 'join_small' and len(selected_tables) > 1:
            t1, t2 = selected_tables[:2]
            query = f"""
SELECT t1.*, t2.*
FROM {t1['schema_name']}.{t1['table_name']} t1
JOIN {t2['schema_name']}.{t2['table_name']} t2 ON t1.id = t2.ref_id
WHERE t1.created_at > '2024-01-01'
"""
        else:
            query = self.rng.choice(query_patterns)

        return query

    def _select_pattern(self) -> str:
        """Select a query pattern based on weights"""
        weights = [self.QUERY_PATTERNS[p]['weight'] for p in self.QUERY_PATTERNS]
        patterns = list(self.QUERY_PATTERNS.keys())
        return self.rng.choices(patterns, weights=weights, k=1)[0]

    def _generate_query_log(self, start_date: datetime, end_date: datetime) -> Dict[str, Any]:
        """Generate a single query log entry"""
        team = self.rng.choice(self.config.teams)
        user = self._generate_username(team)
        platform = self.rng.choice(self.config.platforms)
        warehouse = self.rng.choice(self.config.warehouses)

        pattern = self._select_pattern()
        pattern_config = self.QUERY_PATTERNS[pattern]

        # Generate values based on pattern
        execution_time_ms = self.rng.randint(*pattern_config['time_ms'])
        bytes_scanned = self.rng.randint(*pattern_config['bytes_scanned'])
        credits = round(self.rng.uniform(*pattern_config['credits']), 6)

        # Calculate estimated cost (simplified model)
        estimated_cost = round(credits * 0.001 * (bytes_scanned / 1e9), 6)

        # Generate timestamps
        start_time = self.rng.uniform_time(start_date, end_date)
        end_time = start_time + timedelta(milliseconds=execution_time_ms)

        # Get table info
        tables = self._generate_tables()
        accessed_tables = self.rng.sample(tables, self.rng.randint(1, min(5, len(tables))))
        tables_accessed = ','.join([f"{t['schema_name']}.{t['table_name']}" for t in accessed_tables])

        return {
            'platform': platform,
            'user_name': user,
            'query_text': self._generate_query_text(pattern, accessed_tables),
            'execution_time_ms': execution_time_ms,
            'bytes_scanned': bytes_scanned,
            'credits_used': credits,
            'estimated_cost': estimated_cost,
            'start_time': start_time.isoformat(),
            'end_time': end_time.isoformat(),
            'warehouse_name': warehouse,
            'tables_accessed': tables_accessed,
            'team': team,
            'project': f"{team.lower().replace(' ', '_')}_project",
            'query_type': pattern
        }

    def _uniform_time(self, start: datetime, end: datetime) -> datetime:
        """Generate a random time between start and end"""
        delta = end - start
        random_seconds = self.rng.uniform(0, delta.total_seconds())
        return start + timedelta(seconds=random_seconds)

    # Patch the method to use the instance's rng
    def _rng_uniform_time(self, start_date: datetime, end_date: datetime) -> datetime:
        """Generate a random time between start and end using instance rng"""
        delta = end_date - start_date
        random_seconds = self.rng.uniform(0, delta.total_seconds())
        return start_date + timedelta(seconds=random_seconds)

    def generate_query_logs(self) -> List[Dict[str, Any]]:
        """Generate query log entries"""
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=self.config.num_days)

        # First, generate all tables
        tables = self._generate_tables()

        # Patch the method to use instance rng
        original_method = self._generate_query_log.__func__ if hasattr(self._generate_query_log, '__func__') else self._generate_query_log

        query_logs = []
        for _ in range(self.config.num_queries):
            # Create a modified generator that uses our rng for time
            team = self.rng.choice(self.config.teams)
            user = self._generate_username(team)
            platform = self.rng.choice(self.config.platforms)
            warehouse = self.rng.choice(self.config.warehouses)

            pattern = self._select_pattern()
            pattern_config = self.QUERY_PATTERNS[pattern]

            execution_time_ms = self.rng.randint(*pattern_config['time_ms'])
            bytes_scanned = self.rng.randint(*pattern_config['bytes_scanned'])
            credits = round(self.rng.uniform(*pattern_config['credits']), 6)
            estimated_cost = round(credits * 0.001 * (bytes_scanned / 1e9), 6)

            start_time = self._rng_uniform_time(start_date, end_date)
            end_time = start_time + timedelta(milliseconds=execution_time_ms)

            accessed_tables = self.rng.sample(tables, self.rng.randint(1, min(5, len(tables))))
            tables_accessed = ','.join([f"{t['schema_name']}.{t['table_name']}" for t in accessed_tables])

            query_logs.append({
                'platform': platform,
                'user_name': user,
                'query_text': self._generate_query_text(pattern, accessed_tables),
                'execution_time_ms': execution_time_ms,
                'bytes_scanned': bytes_scanned,
                'credits_used': credits,
                'estimated_cost': estimated_cost,
                'start_time': start_time.isoformat(),
                'end_time': end_time.isoformat(),
                'warehouse_name': warehouse,
                'tables_accessed': tables_accessed,
                'team': team,
                'project': f"{team.lower().replace(' ', '_')}_project",
                'query_type': pattern
            })

        return query_logs

    def generate_table_metadata(self) -> List[Dict[str, Any]]:
        """Generate table metadata"""
        tables = self._generate_tables()
        last_accessed_base = datetime.utcnow() - timedelta(days=self.config.num_days)

        metadata = []
        for table in tables:
            metadata.append({
                'table_name': table['table_name'],
                'schema_name': table['schema_name'],
                'row_count': table['row_count'],
                'size_bytes': table['size_bytes'],
                'last_accessed': (last_accessed_base + timedelta(
                    days=self.rng.randint(0, self.config.num_days),
                    hours=self.rng.randint(0, 23),
                    minutes=self.rng.randint(0, 59)
                )).isoformat(),
                'partition_key': table['partition_key'],
                'clustering_keys': table['clustering_keys']
            })

        return metadata

    def generate_daily_costs(self, query_logs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Generate aggregated daily costs from query logs"""
        daily_costs_map: Dict[tuple, Dict] = {}

        for log in query_logs:
            start_time = datetime.fromisoformat(log['start_time'])
            date = start_time.date()
            key = (
                date,
                log['platform'],
                log['warehouse_name'],
                log['team'],
                log['project']
            )

            if key not in daily_costs_map:
                daily_costs_map[key] = {
                    'date': date.isoformat(),
                    'platform': log['platform'],
                    'cost_category': 'compute',
                    'warehouse_name': log['warehouse_name'],
                    'team': log['team'],
                    'project': log['project'],
                    'total_cost': 0,
                    'credits_used': 0,
                    'query_count': 0
                }

            daily_costs_map[key]['total_cost'] += log['estimated_cost']
            daily_costs_map[key]['credits_used'] += log['credits_used']
            daily_costs_map[key]['query_count'] += 1

        return list(daily_costs_map.values())

    def generate_recommendations(self, query_logs: List[Dict], table_metadata: List[Dict]) -> List[Dict[str, Any]]:
        """Generate optimization recommendations based on query patterns"""
        recommendations = []
        recommendation_id = 1

        # Analyze query logs for recommendations
        full_scan_queries = [q for q in query_logs if q['query_type'] == 'full_scan']
        high_cost_queries = [q for q in query_logs if q['estimated_cost'] > 1.0]

        # Group by tables
        table_costs: Dict[str, float] = {}
        for log in query_logs:
            for table in log['tables_accessed'].split(','):
                table = table.strip()
                if table not in table_costs:
                    table_costs[table] = 0
                table_costs[table] += log['estimated_cost']

        # Top expensive tables
        top_tables = sorted(table_costs.items(), key=lambda x: x[1], reverse=True)[:10]

        # Generate recommendations
        for table, total_cost in top_tables:
            if total_cost > 100:  # Significant cost
                schema, name = table.split('.') if '.' in table else ('public', table)

                # Partition recommendation
                recommendations.append({
                    'type': 'add_partition',
                    'target_object': table,
                    'current_state': 'No partition key defined',
                    'recommended_state': f'Partition by date or {self.rng.choice(["region", "category", "user_id"])}',
                    'estimated_monthly_savings': round(total_cost * 0.4, 2),
                    'priority_score': self.rng.randint(70, 100),
                    'status': 'pending'
                })
                recommendation_id += 1

        # Full scan recommendations
        for query in full_scan_queries[:50]:
            recommendations.append({
                'type': 'optimize_query',
                'target_object': query['tables_accessed'].split(',')[0].strip(),
                'current_state': 'Full table scan detected',
                'recommended_state': 'Add WHERE clause filter or use partition key',
                'estimated_monthly_savings': round(query['estimated_cost'] * 30, 2),
                'priority_score': self.rng.randint(50, 90),
                'status': self.rng.choice(['pending', 'pending', 'pending', 'investigating'])
            })
            recommendation_id += 1

        # Unused table recommendations
        unused_tables = [t for t in table_metadata
                        if t['last_accessed'] and
                        datetime.fromisoformat(t['last_accessed']) < datetime.utcnow() - timedelta(days=7)]

        for table in unused_tables[:20]:
            recommendations.append({
                'type': 'drop_unused_table',
                'target_object': f"{table['schema_name']}.{table['table_name']}",
                'current_state': f"Table not accessed in 7 days, {table['size_bytes']} bytes",
                'recommended_state': 'Archive or drop table to reduce storage costs',
                'estimated_monthly_savings': round(table['size_bytes'] / 1e9 * 0.02, 2),
                'priority_score': self.rng.randint(40, 80),
                'status': self.rng.choice(['pending', 'pending', 'dismissed'])
            })
            recommendation_id += 1

        # Warehouse size recommendations
        for warehouse in self.config.warehouses:
            warehouse_queries = [q for q in query_logs if q['warehouse_name'] == warehouse]
            if warehouse_queries:
                avg_cost = sum(q['estimated_cost'] for q in warehouse_queries) / len(warehouse_queries)
                if avg_cost < 0.1:
                    recommendations.append({
                        'type': 'downsize_warehouse',
                        'target_object': warehouse,
                        'current_state': f'Warehouse running with low utilization',
                        'recommended_state': 'Downsize to smaller warehouse size',
                        'estimated_monthly_savings': round(avg_cost * 500, 2),
                        'priority_score': self.rng.randint(30, 60),
                        'status': 'pending'
                    })

        return recommendations

    def generate_all(self) -> Dict[str, List[Dict[str, Any]]]:
        """Generate all sample data"""
        print(f"Generating {self.config.num_queries} query logs over {self.config.num_days} days...")

        query_logs = self.generate_query_logs()
        print(f"  - Generated {len(query_logs)} query logs")

        table_metadata = self.generate_table_metadata()
        print(f"  - Generated {len(table_metadata)} table metadata entries")

        daily_costs = self.generate_daily_costs(query_logs)
        print(f"  - Generated {len(daily_costs)} daily cost entries")

        recommendations = self.generate_recommendations(query_logs, table_metadata)
        print(f"  - Generated {len(recommendations)} optimization recommendations")

        return {
            'query_logs': query_logs,
            'table_metadata': table_metadata,
            'daily_costs': daily_costs,
            'optimization_recommendations': recommendations,
            'metadata': {
                'generated_at': datetime.utcnow().isoformat(),
                'num_queries': self.config.num_queries,
                'num_days': self.config.num_days,
                'platforms': self.config.platforms,
                'warehouses': self.config.warehouses,
                'teams': self.config.teams
            }
        }

    def save_to_file(self, data: Dict[str, Any], filename: str):
        """Save generated data to JSON file"""
        with open(filename, 'w') as f:
            json.dump(data, f, indent=2, default=str)
        print(f"Data saved to {filename}")

    def print_summary(self, data: Dict[str, Any]):
        """Print summary statistics"""
        print("\n" + "=" * 60)
        print("DATA GENERATION SUMMARY")
        print("=" * 60)

        query_logs = data['query_logs']
        total_cost = sum(q['estimated_cost'] for q in query_logs)
        total_credits = sum(q['credits_used'] for q in query_logs)
        total_time = sum(q['execution_time_ms'] for q in query_logs)

        print(f"\nQuery Logs: {len(query_logs):,}")
        print(f"  - Total estimated cost: ${total_cost:.2f}")
        print(f"  - Total credits used: {total_credits:.2f}")
        print(f"  - Total execution time: {total_time/1000/60:.1f} minutes")
        print(f"  - Avg cost per query: ${total_cost/len(query_logs):.4f}")

        # Query type distribution
        type_counts = {}
        for q in query_logs:
            qt = q['query_type']
            type_counts[qt] = type_counts.get(qt, 0) + 1

        print(f"\nQuery Type Distribution:")
        for qt, count in sorted(type_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"  - {qt}: {count:,} ({count/len(query_logs)*100:.1f}%)")

        # Team distribution
        team_counts = {}
        for q in query_logs:
            team = q['team']
            team_counts[team] = team_counts.get(team, 0) + 1

        print(f"\nTeam Distribution:")
        for team, count in sorted(team_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"  - {team}: {count:,}")

        print(f"\nTable Metadata: {len(data['table_metadata']):,}")
        print(f"Daily Costs: {len(data['daily_costs']):,}")
        print(f"Optimization Recommendations: {len(data['optimization_recommendations']):,}")

        total_savings = sum(r['estimated_monthly_savings'] for r in data['optimization_recommendations'])
        print(f"  - Total estimated monthly savings: ${total_savings:.2f}")

        print("=" * 60 + "\n")


# Monkey patch for uniform_time to use instance rng
DataGenerator._rng_uniform_time = DataGenerator._uniform_time
del DataGenerator._uniform_time


def main():
    """Main entry point for CLI usage"""
    parser = argparse.ArgumentParser(
        description='Generate realistic sample data for cost optimization engine'
    )
    parser.add_argument(
        '--count', '-c',
        type=int,
        default=DEFAULT_NUM_QUERIES,
        help=f'Number of query logs to generate (default: {DEFAULT_NUM_QUERIES})'
    )
    parser.add_argument(
        '--days', '-d',
        type=int,
        default=DEFAULT_NUM_DAYS,
        help=f'Number of days to span (default: {DEFAULT_NUM_DAYS})'
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        default=DEFAULT_OUTPUT_FILE,
        help=f'Output file (default: {DEFAULT_OUTPUT_FILE})'
    )
    parser.add_argument(
        '--no-save',
        action='store_true',
        help='Only print summary, do not save to file'
    )

    args = parser.parse_args()

    config = Config(
        num_queries=args.count,
        num_days=args.days
    )

    generator = DataGenerator(config)
    data = generator.generate_all()
    generator.print_summary(data)

    if not args.no_save:
        generator.save_to_file(data, args.output)


if __name__ == '__main__':
    main()
