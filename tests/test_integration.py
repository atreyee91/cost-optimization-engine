"""
Integration tests for the full cost optimization pipeline
"""
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


class TestFullPipeline(unittest.TestCase):
    """Integration tests for the full pipeline"""

    def test_data_generation_to_recommendations(self):
        """Test generating data and getting recommendations"""
        from src.models.generate_data import DataGenerator, Config
        from src.collectors.cost_collector import CostCollector
        from src.analyzers.cost_analyzer import CostAnalyzer
        from src.analyzers.pattern_analyzer import PatternAnalyzer
        from src.recommenders.partitioning_recommender import PartitioningRecommender
        from src.recommenders.clustering_recommender import ClusteringRecommender
        from src.recommenders.warehouse_sizer import WarehouseSizer
        from src.recommenders.lifecycle_recommender import LifecycleRecommender
        from src.recommenders.materialized_view_recommender import MaterializedViewRecommender

        # Generate sample data
        config = Config(num_queries=100, num_days=7)
        generator = DataGenerator(config)
        data = generator.generate_all()

        queries = data['query_logs']
        table_metadata = data['table_metadata']

        # Test cost collection
        cost_collector = CostCollector()
        enriched = cost_collector.calculate_query_costs(queries)
        self.assertGreater(len(enriched), 0)

        # Test cost analysis
        analyzer = CostAnalyzer()
        metrics = analyzer.analyze_costs(enriched)
        self.assertGreater(metrics.total_cost, 0)

        # Test pattern analysis
        pattern_analyzer = PatternAnalyzer()
        summary = pattern_analyzer.get_summary_report(queries)
        self.assertIn('total_queries', summary)

        # Test recommenders
        partition_recs = PartitioningRecommender(min_query_count=3).analyze(queries, table_metadata)
        clustering_recs = ClusteringRecommender(min_query_count=3).analyze(queries, table_metadata)
        warehouse_recs = WarehouseSizer().analyze(queries)
        lifecycle_recs = LifecycleRecommender().analyze(table_metadata, queries)
        mv_recs = MaterializedViewRecommender(min_frequency=5).analyze(queries, table_metadata)

        # All recommenders should return lists
        self.assertIsInstance(partition_recs, list)
        self.assertIsInstance(clustering_recs, list)
        self.assertIsInstance(warehouse_recs, list)
        self.assertIsInstance(lifecycle_recs, list)
        self.assertIsInstance(mv_recs, list)

    def test_policy_engine_integration(self):
        """Test policy engine with recommendations"""
        from src.automators.policy_engine import PolicyEngine

        engine = PolicyEngine(dry_run=True, auto_approve_low_risk=True)

        recommendations = [
            {
                'id': 'test_001',
                'type': 'partitioning',
                'risk': 'low',
                'priority_score': 80,
                'table_name': 'users',
                'implementation_sql': 'ALTER TABLE users ADD KEY (created_at);'
            }
        ]

        results = engine.execute_recommendations(recommendations)
        self.assertEqual(len(results), 1)

        # Check audit log
        audit = engine.get_audit_log()
        self.assertGreater(len(audit), 0)

    def test_lifecycle_automator_integration(self):
        """Test lifecycle automator"""
        from src.automators.lifecycle_automator import LifecycleAutomator, LifecyclePolicy, ActionType

        automator = LifecycleAutomator(dry_run=True)

        # Add custom policy
        policy = LifecyclePolicy(
            name="test_archive",
            table_pattern="test_*",
            min_age_days=30,
            action=ActionType.TIER_DOWN,
            target_tier="COLD",
            clone_before_action=False
        )
        automator.add_policy(policy)

        # Test with sample metadata
        table_metadata = [
            {
                'table_name': 'test_table',
                'schema_name': 'public',
                'size_bytes': 10000000000,
                'last_accessed': datetime.utcnow() - timedelta(days=60)
            }
        ]

        results = automator.execute_policies(table_metadata)
        self.assertIsInstance(results, list)

        # Check history
        history = automator.get_history()
        self.assertIsInstance(history, list)

    def test_query_parser_integration(self):
        """Test query parser with various SQL patterns"""
        from src.analyzers.query_parser import QueryParser

        parser = QueryParser()

        test_queries = [
            "SELECT * FROM users WHERE id = 1",
            "SELECT COUNT(*) FROM orders GROUP BY user_id",
            "SELECT u.name, o.amount FROM users u JOIN orders o ON u.id = o.user_id",
            "INSERT INTO logs SELECT * FROM events WHERE date > '2024-01-01'",
            "WITH cte AS (SELECT * FROM users) SELECT * FROM cte"
        ]

        for query in test_queries:
            result = parser.parse(query)
            self.assertIsNotNone(result.query_type.value)
            self.assertIsInstance(result.anti_patterns, list)


class TestDataQuality(unittest.TestCase):
    """Tests for data quality checks"""

    def test_generate_data_quality(self):
        """Test generated data meets quality standards"""
        from src.models.generate_data import DataGenerator, Config

        config = Config(num_queries=1000, num_days=30)
        generator = DataGenerator(config)
        data = generator.generate_all()

        queries = data['query_logs']
        table_metadata = data['table_metadata']
        daily_costs = data['daily_costs']
        recommendations = data['optimization_recommendations']

        # Check query logs
        self.assertGreater(len(queries), 0)
        for q in queries[:10]:
            self.assertIn('estimated_cost', q)
            self.assertIn('execution_time_ms', q)
            self.assertIn('user_name', q)
            self.assertIn('warehouse_name', q)

        # Check table metadata
        self.assertGreater(len(table_metadata), 0)
        for t in table_metadata[:5]:
            self.assertIn('table_name', t)
            self.assertIn('schema_name', t)
            self.assertIn('size_bytes', t)

        # Check daily costs
        self.assertGreater(len(daily_costs), 0)
        for c in daily_costs[:5]:
            self.assertIn('date', c)
            self.assertIn('total_cost', c)

        # Check recommendations
        self.assertGreater(len(recommendations), 0)
        for r in recommendations[:5]:
            self.assertIn('type', r)
            self.assertIn('priority_score', r)
            self.assertIn('estimated_monthly_savings', r)


class TestAPIMocking(unittest.TestCase):
    """Tests with mocked API calls"""

    def test_api_models_serialization(self):
        """Test Pydantic models serialization"""
        from src.api.main import (
            CostSummaryResponse,
            RecommendationResponse,
            ApprovalRequest
        )

        # Test CostSummaryResponse
        cost_response = CostSummaryResponse(
            total_cost=100.0,
            total_queries=50,
            avg_cost_per_query=2.0,
            cost_by_warehouse={"WH1": 50.0},
            cost_by_user={"user1": 30.0},
            cost_by_day={"2024-01-01": 10.0},
            period_days=30
        )
        self.assertEqual(cost_response.total_cost, 100.0)

        # Test RecommendationResponse
        rec_response = RecommendationResponse(
            id="rec_001",
            type="partitioning",
            table_name="users",
            description="Add partition",
            estimated_savings=50.0,
            priority_score=80,
            risk="low",
            effort="medium",
            status="pending"
        )
        self.assertEqual(rec_response.id, "rec_001")

        # Test ApprovalRequest
        approval = ApprovalRequest(user="admin")
        self.assertEqual(approval.user, "admin")


if __name__ == '__main__':
    unittest.main(verbosity=2)
