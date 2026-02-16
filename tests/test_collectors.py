"""
Unit Tests for Cost Optimization Engine Collectors

Tests for:
- SnowflakeQueryCollector
- CostCollector
"""
import os
import sys
import json
import unittest
from unittest.mock import Mock, patch, MagicMock, mock_open
from datetime import datetime, date, timedelta
from decimal import Decimal

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


class TestWarehousePricing(unittest.TestCase):
    """Tests for WarehousePricing class"""

    def test_default_pricing(self):
        """Test default pricing values"""
        from src.collectors.cost_collector import WarehousePricing

        pricing = WarehousePricing()

        # Check default cost per credit
        self.assertEqual(pricing.cost_per_credit, 2.00)

        # Check warehouse sizes
        self.assertEqual(pricing.credits_per_second['XSMALL'], 1 / 3600)
        self.assertEqual(pricing.credits_per_second['SMALL'], 2 / 3600)
        self.assertEqual(pricing.credits_per_second['MEDIUM'], 4 / 3600)

    def test_get_credits_for_execution(self):
        """Test credit calculation from execution time"""
        from src.collectors.cost_collector import WarehousePricing

        pricing = WarehousePricing()

        # 1 hour on XSMALL = 1 credit
        credits = pricing.get_credits_for_execution('XSMALL', 3600 * 1000)
        self.assertAlmostEqual(credits, 1.0, places=5)

        # 1 hour on SMALL = 2 credits
        credits = pricing.get_credits_for_execution('SMALL', 3600 * 1000)
        self.assertAlmostEqual(credits, 2.0, places=5)

        # Case insensitive
        credits = pricing.get_credits_for_execution('small', 3600 * 1000)
        self.assertAlmostEqual(credits, 2.0, places=5)

    def test_calculate_cost(self):
        """Test cost calculation"""
        from src.collectors.cost_collector import WarehousePricing

        pricing = WarehousePricing()

        # 1 hour on XSMALL at $2/credit = $2
        cost = pricing.calculate_cost('XSMALL', 3600 * 1000)
        self.assertAlmostEqual(cost, 2.0, places=2)


class TestCostCollector(unittest.TestCase):
    """Tests for CostCollector class"""

    def setUp(self):
        """Set up test fixtures"""
        from src.collectors.cost_collector import CostCollector

        self.collector = CostCollector(cost_per_credit=2.00)

    def test_calculate_query_costs(self):
        """Test query cost calculation"""
        queries = [
            {
                'query_id': '1',
                'execution_time_ms': 60000,  # 1 minute
                'warehouse_size': 'XSMALL',
                'bytes_scanned': 1000000,
                'user_name': 'test_user',
            },
            {
                'query_id': '2',
                'execution_time_ms': 120000,  # 2 minutes
                'warehouse_size': 'SMALL',
                'bytes_scanned': 5000000,
                'user_name': 'test_user',
            }
        ]

        results = self.collector.calculate_query_costs(queries, use_credits_from_query=False)

        # Check we got results
        self.assertEqual(len(results), 2)

        # First query: 1 min * (1/3600) credits/min = 1/60 credits * $2 = ~$0.033
        self.assertGreater(results[0]['credits_used'], 0)
        self.assertGreater(results[0]['estimated_cost'], 0)

        # Second query: 2 min * (2/3600) credits/min = 4/60 credits * $2 = ~$0.133
        self.assertGreater(results[1]['credits_used'], results[0]['credits_used'])

    def test_calculate_query_costs_with_credits(self):
        """Test cost calculation using provided credits"""
        queries = [
            {
                'QUERY_ID': '1',
                'EXECUTION_TIME': 60000,
                'WAREHOUSE_SIZE': 'XSMALL',
                'CREDITS_USED': 1.5,
            }
        ]

        results = self.collector.calculate_query_costs(queries, use_credits_from_query=True)

        self.assertEqual(results[0]['credits_used'], 1.5)
        self.assertAlmostEqual(results[0]['estimated_cost'], 1.5 * 2.0, places=2)

    def test_aggregate_daily_costs_by_warehouse(self):
        """Test daily cost aggregation by warehouse"""
        queries = [
            {
                'QUERY_ID': '1',
                'START_TIME': datetime(2024, 1, 1, 10, 0),
                'WAREHOUSE_NAME': 'PROD_WH',
                'USER_NAME': 'user1',
                'EXECUTION_TIME': 60000,
                'BYTES_SCANNED': 1000000,
                'credits_used': 0.5,
                'estimated_cost': 1.0,
            },
            {
                'QUERY_ID': '2',
                'START_TIME': datetime(2024, 1, 1, 11, 0),
                'WAREHOUSE_NAME': 'PROD_WH',
                'USER_NAME': 'user1',
                'EXECUTION_TIME': 60000,
                'BYTES_SCANNED': 1000000,
                'credits_used': 0.5,
                'estimated_cost': 1.0,
            },
            {
                'QUERY_ID': '3',
                'START_TIME': datetime(2024, 1, 1, 12, 0),
                'WAREHOUSE_NAME': 'DEV_WH',
                'USER_NAME': 'user2',
                'EXECUTION_TIME': 30000,
                'BYTES_SCANNED': 500000,
                'credits_used': 0.1,
                'estimated_cost': 0.2,
            }
        ]

        results = self.collector.aggregate_daily_costs(queries, group_by=['warehouse_name'])

        # Should have 2 groups
        self.assertEqual(len(results), 2)

        # Find PROD_WH
        prod_wh = next(r for r in results if r['warehouse_name'] == 'PROD_WH')
        self.assertEqual(prod_wh['query_count'], 2)
        self.assertAlmostEqual(prod_wh['total_cost'], 2.0, places=2)
        self.assertAlmostEqual(prod_wh['credits_used'], 1.0, places=2)

        # Find DEV_WH
        dev_wh = next(r for r in results if r['warehouse_name'] == 'DEV_WH')
        self.assertEqual(dev_wh['query_count'], 1)

    def test_aggregate_daily_costs_by_user(self):
        """Test daily cost aggregation by user"""
        queries = [
            {
                'QUERY_ID': '1',
                'START_TIME': datetime(2024, 1, 1),
                'USER_NAME': 'alice',
                'WAREHOUSE_NAME': 'PROD_WH',
                'EXECUTION_TIME': 60000,
                'credits_used': 0.5,
                'estimated_cost': 1.0,
            },
            {
                'QUERY_ID': '2',
                'START_TIME': datetime(2024, 1, 1),
                'USER_NAME': 'bob',
                'WAREHOUSE_NAME': 'PROD_WH',
                'EXECUTION_TIME': 30000,
                'credits_used': 0.25,
                'estimated_cost': 0.5,
            }
        ]

        results = self.collector.aggregate_daily_costs(queries, group_by=['user_name'])

        self.assertEqual(len(results), 2)

        alice = next(r for r in results if r['user_name'] == 'alice')
        self.assertAlmostEqual(alice['total_cost'], 1.0, places=2)

        bob = next(r for r in results if r['user_name'] == 'bob')
        self.assertAlmostEqual(bob['total_cost'], 0.5, places=2)

    def test_calculate_warehouse_costs(self):
        """Test warehouse metering cost calculation"""
        metering = [
            {
                'WAREHOUSE_NAME': 'PROD_WH',
                'START_TIME': datetime(2024, 1, 1, 1, 0),
                'CREDITS_USED': 10.0,
                'CREDITS_USED_COMPUTE': 9.0,
                'CREDITS_USED_CLOUD_SERVICES': 1.0,
            }
        ]

        results = self.collector.calculate_warehouse_costs(metering)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['warehouse_name'], 'PROD_WH')
        self.assertAlmostEqual(results[0]['compute_cost'], 9.0 * 2.0, places=2)
        self.assertAlmostEqual(results[0]['total_cost'], 20.0, places=2)

    def test_get_cost_summary(self):
        """Test cost summary generation"""
        queries = [
            {
                'QUERY_ID': '1',
                'START_TIME': datetime(2024, 1, 1),
                'USER_NAME': 'alice',
                'WAREHOUSE_NAME': 'PROD_WH',
                'EXECUTION_TIME': 60000,
                'credits_used': 0.5,
                'estimated_cost': 1.0,
            },
            {
                'QUERY_ID': '2',
                'START_TIME': datetime(2024, 1, 1),
                'USER_NAME': 'bob',
                'WAREHOUSE_NAME': 'PROD_WH',
                'EXECUTION_TIME': 120000,
                'credits_used': 1.0,
                'estimated_cost': 2.0,
            }
        ]

        summary = self.collector.get_cost_summary(queries)

        self.assertAlmostEqual(summary['total_cost'], 3.0, places=2)
        self.assertAlmostEqual(summary['total_credits'], 1.5, places=2)
        self.assertEqual(summary['query_count'], 2)
        self.assertAlmostEqual(summary['avg_cost_per_query'], 1.5, places=2)
        self.assertIn('PROD_WH', summary['cost_by_warehouse'])
        self.assertIn('alice', summary['cost_by_user'])

    def test_empty_queries(self):
        """Test handling of empty queries list"""
        results = self.collector.calculate_query_costs([])
        self.assertEqual(results, [])

        aggregated = self.collector.aggregate_daily_costs([])
        self.assertEqual(aggregated, [])

        summary = self.collector.get_cost_summary([])
        self.assertEqual(summary['query_count'], 0)


class TestSnowflakeConfig(unittest.TestCase):
    """Tests for SnowflakeConfig"""

    def test_from_dict(self):
        """Test creating config from dictionary"""
        from src.collectors.snowflake_collector import SnowflakeConfig

        config_dict = {
            'user': 'test_user',
            'account': 'test_account',
            'password': 'test_password',
            'warehouse': 'TEST_WH',
        }

        config = SnowflakeConfig.from_dict(config_dict)

        self.assertEqual(config.user, 'test_user')
        self.assertEqual(config.account, 'test_account')
        self.assertEqual(config.password, 'test_password')
        self.assertEqual(config.warehouse, 'TEST_WH')

    def test_ignores_extra_fields(self):
        """Test that extra fields are ignored"""
        from src.collectors.snowflake_collector import SnowflakeConfig

        config_dict = {
            'user': 'test_user',
            'account': 'test_account',
            'extra_field': 'should_be_ignored',
        }

        config = SnowflakeConfig.from_dict(config_dict)

        self.assertEqual(config.user, 'test_user')
        self.assertFalse(hasattr(config, 'extra_field'))


class TestSnowflakeQueryCollector(unittest.TestCase):
    """Tests for SnowflakeQueryCollector class"""

    @patch('src.collectors.snowflake_collector.snowflake.connector')
    def test_init(self, mock_connector):
        """Test collector initialization"""
        from src.collectors.snowflake_collector import SnowflakeQueryCollector

        collector = SnowflakeQueryCollector(
            user='test_user',
            account='test_account',
            warehouse='TEST_WH',
            cost_per_credit=2.50
        )

        self.assertEqual(collector.config.user, 'test_user')
        self.assertEqual(collector.config.account, 'test_account')
        self.assertEqual(collector.cost_per_credit, 2.50)
        self.assertEqual(collector.retry_count, 3)

    @patch('src.collectors.snowflake_collector.snowflake.connector')
    def test_create_connection(self, mock_connector):
        """Test connection creation"""
        from src.collectors.snowflake_collector import SnowflakeQueryCollector

        mock_conn = MagicMock()
        mock_connector.connect.return_value = mock_conn

        collector = SnowflakeQueryCollector(
            user='test_user',
            account='test_account'
        )

        conn = collector._create_connection()

        mock_connector.connect.assert_called_once()
        call_kwargs = mock_connector.connect.call_args[1]
        self.assertEqual(call_kwargs['user'], 'test_user')
        self.assertEqual(call_kwargs['account'], 'test_account')


class TestDataGenerator(unittest.TestCase):
    """Tests for data generation"""

    def test_generate_query_logs(self):
        """Test query log generation"""
        from src.models.generate_data import DataGenerator, Config

        config = Config(num_queries=100, num_days=7)
        generator = DataGenerator(config)

        query_logs = generator.generate_query_logs()

        self.assertEqual(len(query_logs), 100)

        # Check required fields
        first_query = query_logs[0]
        self.assertIn('platform', first_query)
        self.assertIn('user_name', first_query)
        self.assertIn('query_text', first_query)
        self.assertIn('execution_time_ms', first_query)
        self.assertIn('estimated_cost', first_query)

    def test_generate_table_metadata(self):
        """Test table metadata generation"""
        from src.models.generate_data import DataGenerator, Config

        config = Config(num_queries=100, num_days=7)
        generator = DataGenerator(config)

        metadata = generator.generate_table_metadata()

        self.assertGreater(len(metadata), 0)

        first_table = metadata[0]
        self.assertIn('table_name', first_table)
        self.assertIn('schema_name', first_table)
        self.assertIn('row_count', first_table)
        self.assertIn('size_bytes', first_table)

    def test_generate_daily_costs(self):
        """Test daily costs generation"""
        from src.models.generate_data import DataGenerator, Config

        config = Config(num_queries=100, num_days=7)
        generator = DataGenerator(config)

        query_logs = generator.generate_query_logs()
        daily_costs = generator.generate_daily_costs(query_logs)

        self.assertGreater(len(daily_costs), 0)

        first_cost = daily_costs[0]
        self.assertIn('date', first_cost)
        self.assertIn('platform', first_cost)
        self.assertIn('total_cost', first_cost)
        self.assertIn('credits_used', first_cost)

    def test_generate_recommendations(self):
        """Test recommendations generation"""
        from src.models.generate_data import DataGenerator, Config

        config = Config(num_queries=100, num_days=7)
        generator = DataGenerator(config)

        query_logs = generator.generate_query_logs()
        table_metadata = generator.generate_table_metadata()
        recommendations = generator.generate_recommendations(query_logs, table_metadata)

        self.assertGreater(len(recommendations), 0)

        first_rec = recommendations[0]
        self.assertIn('type', first_rec)
        self.assertIn('target_object', first_rec)
        self.assertIn('estimated_monthly_savings', first_rec)
        self.assertIn('priority_score', first_rec)


class TestIntegration(unittest.TestCase):
    """Integration tests"""

    def test_full_pipeline(self):
        """Test full data collection and cost calculation pipeline"""
        from src.models.generate_data import DataGenerator, Config
        from src.collectors.cost_collector import CostCollector

        # Generate sample data
        config = Config(num_queries=50, num_days=7)
        generator = DataGenerator(config)
        data = generator.generate_all()

        # Calculate costs (use credits from generated data)
        cost_collector = CostCollector(cost_per_credit=2.00)
        enriched_queries = cost_collector.calculate_query_costs(
            data['query_logs'],
            use_credits_from_query=True
        )

        # Aggregate daily costs
        daily_costs = cost_collector.aggregate_daily_costs(
            enriched_queries,
            group_by=['warehouse_name', 'user_name']
        )

        # Get summary
        summary = cost_collector.get_cost_summary(enriched_queries)

        # Verify results
        self.assertEqual(len(enriched_queries), 50)
        self.assertGreater(len(daily_costs), 0)
        self.assertGreater(summary['total_cost'], 0)
        self.assertGreater(summary['query_count'], 0)


if __name__ == '__main__':
    # Set up logging for tests
    import logging
    logging.basicConfig(level=logging.DEBUG)

    # Run tests
    unittest.main(verbosity=2)
