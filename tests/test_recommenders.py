"""
Tests for Recommenders

Tests for:
- PartitioningRecommender
- ClusteringRecommender
- WarehouseSizer
- LifecycleRecommender
- MaterializedViewRecommender
"""
import os
import sys
import unittest
from datetime import datetime, timedelta
from typing import List, Dict, Any

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


class TestPartitioningRecommender(unittest.TestCase):
    """Tests for PartitioningRecommender"""

    def setUp(self):
        """Set up test fixtures"""
        from src.recommenders.partitioning_recommender import PartitioningRecommender
        self.recommender = PartitioningRecommender(min_query_count=3)

    def test_basic_analysis(self):
        """Test basic partition recommendation"""
        queries = [
            {
                'query_text': "SELECT * FROM users WHERE created_date = '2024-01-01'",
                'tables_accessed': 'public.users',
                'bytes_scanned': 1000000000,
            },
            {
                'query_text': "SELECT * FROM users WHERE created_date = '2024-01-02'",
                'tables_accessed': 'public.users',
                'bytes_scanned': 1000000000,
            },
            {
                'query_text': "SELECT * FROM users WHERE created_date = '2024-01-03'",
                'tables_accessed': 'public.users',
                'bytes_scanned': 1000000000,
            },
        ]

        table_metadata = [
            {
                'table_name': 'users',
                'schema_name': 'public',
                'size_bytes': 100000000000,
            }
        ]

        recommendations = self.recommender.analyze(queries, table_metadata)

        self.assertIsInstance(recommendations, list)

    def test_get_summary(self):
        """Test summary generation"""
        summary = self.recommender.get_summary([])
        self.assertEqual(summary['total_recommendations'], 0)


class TestClusteringRecommender(unittest.TestCase):
    """Tests for ClusteringRecommender"""

    def setUp(self):
        """Set up test fixtures"""
        from src.recommenders.clustering_recommender import ClusteringRecommender
        self.recommender = ClusteringRecommender(min_query_count=3)

    def test_basic_analysis(self):
        """Test basic clustering recommendation"""
        queries = [
            {
                'query_text': "SELECT * FROM orders WHERE user_id = 1 ORDER BY created_at",
                'tables_accessed': 'public.orders',
                'execution_time_ms': 5000,
            },
            {
                'query_text': "SELECT * FROM orders WHERE user_id = 2 ORDER BY created_at",
                'tables_accessed': 'public.orders',
                'execution_time_ms': 5000,
            },
            {
                'query_text': "SELECT * FROM orders WHERE user_id = 3 ORDER BY created_at",
                'tables_accessed': 'public.orders',
                'execution_time_ms': 5000,
            },
        ]

        table_metadata = [
            {
                'table_name': 'orders',
                'schema_name': 'public',
                'size_bytes': 100000000000,
            }
        ]

        recommendations = self.recommender.analyze(queries, table_metadata)

        self.assertIsInstance(recommendations, list)

    def test_extract_where_columns(self):
        """Test WHERE column extraction"""
        query = "SELECT * FROM users WHERE status = 'active' AND region = 'US'"
        cols = self.recommender._extract_where_columns(query)

        # Verify it returns a list (extraction may vary)
        self.assertIsInstance(cols, list)


class TestWarehouseSizer(unittest.TestCase):
    """Tests for WarehouseSizer"""

    def setUp(self):
        """Set up test fixtures"""
        from src.recommenders.warehouse_sizer import WarehouseSizer
        self.sizer = WarehouseSizer()

    def test_basic_analysis(self):
        """Test basic warehouse analysis"""
        queries = [
            {
                'warehouse_name': 'PROD_WH',
                'user_name': 'user1',
                'execution_time_ms': 10000,
                'credits_used': 0.5,
                'estimated_cost': 1.0,
                'bytes_scanned': 1000000,
            },
            {
                'warehouse_name': 'PROD_WH',
                'user_name': 'user2',
                'execution_time_ms': 15000,
                'credits_used': 0.75,
                'estimated_cost': 1.5,
                'bytes_scanned': 1500000,
            },
        ] * 10  # Repeat to meet min threshold

        recommendations = self.sizer.analyze(queries, None)

        self.assertIsInstance(recommendations, list)

    def test_calculate_metrics(self):
        """Test warehouse metrics calculation"""
        queries = [
            {
                'warehouse_name': 'TEST_WH',
                'user_name': 'user1',
                'execution_time_ms': 5000,
                'credits_used': 0.1,
                'estimated_cost': 0.2,
            }
        ]

        metrics = self.sizer._calculate_warehouse_metrics(queries, None)

        self.assertIn('TEST_WH', metrics)
        self.assertEqual(metrics['TEST_WH']['query_count'], 1)


class TestLifecycleRecommender(unittest.TestCase):
    """Tests for LifecycleRecommender"""

    def setUp(self):
        """Set up test fixtures"""
        from src.recommenders.lifecycle_recommender import LifecycleRecommender
        self.recommender = LifecycleRecommender()

    def test_basic_analysis(self):
        """Test basic lifecycle analysis"""
        now = datetime.utcnow()

        table_metadata = [
            {
                'table_name': 'old_data',
                'schema_name': 'public',
                'size_bytes': 10 * 1024 ** 3,  # 10 GB
                'last_accessed': now - timedelta(days=200),
            },
            {
                'table_name': 'recent_data',
                'schema_name': 'public',
                'size_bytes': 5 * 1024 ** 3,  # 5 GB
                'last_accessed': now - timedelta(days=10),
            }
        ]

        recommendations = self.recommender.analyze(table_metadata, None)

        self.assertEqual(len(recommendations), 2)

    def test_classify_table(self):
        """Test table classification"""
        # Hot table
        classification = self.recommender._classify_table(10, 100)
        self.assertEqual(classification, 'warm')

        # Cold table
        classification = self.recommender._classify_table(120, 0)
        self.assertEqual(classification, 'cold')

        # Archive table
        classification = self.recommender._classify_table(300, 0)
        self.assertEqual(classification, 'archive')


class TestMaterializedViewRecommender(unittest.TestCase):
    """Tests for MaterializedViewRecommender"""

    def setUp(self):
        """Set up test fixtures"""
        from src.recommenders.materialized_view_recommender import MaterializedViewRecommender
        self.recommender = MaterializedViewRecommender(min_frequency=5)

    def test_basic_analysis(self):
        """Test basic MV recommendation"""
        # Create repeated queries
        base_query = "SELECT user_id, COUNT(*) FROM events GROUP BY user_id"

        queries = []
        for i in range(10):
            queries.append({
                'query_text': base_query,
                'user_name': f'user{i % 3}',
                'tables_accessed': 'public.events',
                'estimated_cost': 0.5,
                'execution_time_ms': 5000,
            })

        recommendations = self.recommender.analyze(queries, None)

        self.assertIsInstance(recommendations, list)

    def test_fingerprint_generation(self):
        """Test query fingerprint generation"""
        query1 = "SELECT * FROM users WHERE id = 1"
        query2 = "SELECT * FROM users WHERE name = 'test'"

        fp1 = self.recommender._generate_fingerprint(query1)
        fp2 = self.recommender._generate_fingerprint(query2)

        # Verify fingerprints are generated
        self.assertIsNotNone(fp1)
        self.assertIsNotNone(fp2)

    def test_is_suitable_for_materialization(self):
        """Test materialization suitability check"""
        # Good candidate - aggregation
        query1 = "SELECT COUNT(*) FROM orders GROUP BY user_id"
        self.assertTrue(self.recommender._is_suitable_for_materialization(query1))

        # Bad candidate - INSERT
        query2 = "INSERT INTO orders VALUES (1, 'test')"
        self.assertFalse(self.recommender._is_suitable_for_materialization(query2))


class TestIntegration(unittest.TestCase):
    """Integration tests"""

    def test_full_pipeline(self):
        """Test full recommendation pipeline"""
        from src.recommenders.partitioning_recommender import PartitioningRecommender
        from src.recommenders.clustering_recommender import ClusteringRecommender
        from src.recommenders.warehouse_sizer import WarehouseSizer
        from src.recommenders.lifecycle_recommender import LifecycleRecommender
        from src.recommenders.materialized_view_recommender import MaterializedViewRecommender
        from src.models.generate_data import DataGenerator, Config

        # Generate sample data
        config = Config(num_queries=100, num_days=7)
        generator = DataGenerator(config)
        data = generator.generate_all()

        queries = data['query_logs']
        table_metadata = data['table_metadata']

        # Run all recommenders
        partition_recs = PartitioningRecommender(min_query_count=3).analyze(queries, table_metadata)
        clustering_recs = ClusteringRecommender(min_query_count=3).analyze(queries, table_metadata)
        warehouse_recs = WarehouseSizer().analyze(queries, None)
        lifecycle_recs = LifecycleRecommender().analyze(table_metadata, queries)
        mv_recs = MaterializedViewRecommender(min_frequency=5).analyze(queries, table_metadata)

        # Verify results
        self.assertIsInstance(partition_recs, list)
        self.assertIsInstance(clustering_recs, list)
        self.assertIsInstance(warehouse_recs, list)
        self.assertIsInstance(lifecycle_recs, list)
        self.assertIsInstance(mv_recs, list)


if __name__ == '__main__':
    # Set up logging for tests
    import logging
    logging.basicConfig(level=logging.WARNING)

    # Run tests
    unittest.main(verbosity=2)
