"""
Pytest configuration and fixtures
"""
import pytest
import sys
import os
from datetime import datetime, timedelta
from typing import List, Dict, Any

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


@pytest.fixture
def sample_query_log() -> Dict[str, Any]:
    """Sample query log entry"""
    return {
        'QUERY_ID': 'test_001',
        'QUERY_TEXT': 'SELECT * FROM users WHERE created_at > \'2024-01-01\'',
        'USER_NAME': 'test_user',
        'WAREHOUSE_NAME': 'TEST_WH',
        'WAREHOUSE_SIZE': 'MEDIUM',
        'EXECUTION_TIME': 5000,
        'BYTES_SCANNED': 1000000000,
        'credits_used': 0.5,
        'estimated_cost': 1.0,
        'START_TIME': datetime.utcnow().isoformat(),
        'END_TIME': (datetime.utcnow() + timedelta(seconds=5)).isoformat(),
        'TEAM': 'Engineering',
        'PROJECT': 'test_project',
        'QUERY_TYPE': 'select'
    }


@pytest.fixture
def sample_query_logs(sample_query_log) -> List[Dict[str, Any]]:
    """List of sample query logs"""
    return [sample_query_log for _ in range(10)]


@pytest.fixture
def sample_table_metadata() -> Dict[str, Any]:
    """Sample table metadata"""
    return {
        'table_name': 'users',
        'schema_name': 'public',
        'row_count': 1000000,
        'size_bytes': 10000000000,
        'last_accessed': (datetime.utcnow() - timedelta(days=5)).isoformat(),
        'partition_key': None,
        'clustering_keys': 'id,created_at'
    }


@pytest.fixture
def sample_warehouse_metering() -> Dict[str, Any]:
    """Sample warehouse metering data"""
    return {
        'WAREHOUSE_NAME': 'TEST_WH',
        'START_TIME': datetime.utcnow().isoformat(),
        'CREDITS_USED': 10.0,
        'CREDITS_USED_COMPUTE': 9.0,
        'CREDITS_USED_CLOUD_SERVICES': 1.0
    }


@pytest.fixture
def sample_recommendation() -> Dict[str, Any]:
    """Sample recommendation"""
    return {
        'id': 'rec_001',
        'type': 'partitioning',
        'table_name': 'users',
        'schema_name': 'public',
        'current_state': 'No partition defined',
        'recommended_partition_key': 'created_at',
        'partition_type': 'range',
        'estimated_monthly_savings': 50.0,
        'priority_score': 80,
        'implementation_sql': 'ALTER TABLE users ADD CLUSTERING KEY (created_at);',
        'affected_queries': 100,
        'scan_reduction_percent': 90.0,
        'effort': 'low',
        'risk': 'low'
    }
