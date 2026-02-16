"""
Tests for FastAPI Backend

Tests for API endpoints.
"""
import os
import sys
import unittest
from fastapi.testclient import TestClient

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


class TestAPIEndpoints(unittest.TestCase):
    """Tests for API endpoints"""

    @classmethod
    def setUpClass(cls):
        """Set up test client"""
        from src.api.main import app
        cls.client = TestClient(app)

    def test_root(self):
        """Test root endpoint"""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("message", data)

    def test_health(self):
        """Test health endpoint"""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("status", data)
        self.assertEqual(data["status"], "healthy")

    def test_cost_summary(self):
        """Test cost summary endpoint"""
        response = self.client.get("/api/costs/summary?days=30")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("total_cost", data)
        self.assertIn("total_queries", data)

    def test_cost_by_team(self):
        """Test cost by team endpoint"""
        response = self.client.get("/api/costs/by-team")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("teams", data)

    def test_cost_by_warehouse(self):
        """Test cost by warehouse endpoint"""
        response = self.client.get("/api/costs/by-warehouse")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("warehouses", data)

    def test_expensive_queries(self):
        """Test expensive queries endpoint"""
        response = self.client.get("/api/queries/expensive?limit=10")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("queries", data)
        self.assertIn("total", data)

    def test_frequent_queries(self):
        """Test frequent queries endpoint"""
        response = self.client.get("/api/queries/frequent?min_frequency=3")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("queries", data)

    def test_recommendations(self):
        """Test recommendations endpoint"""
        response = self.client.get("/api/recommendations")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("recommendations", data)
        self.assertIn("total", data)

    def test_recommendations_by_type(self):
        """Test recommendations by type"""
        response = self.client.get("/api/recommendations?type=partitioning")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("recommendations", data)

    def test_lifecycle_tables(self):
        """Test lifecycle tables endpoint"""
        response = self.client.get("/api/tables/lifecycle")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("tables", data)
        self.assertIn("total", data)

    def test_anomalies(self):
        """Test anomalies endpoint"""
        response = self.client.get("/api/analytics/anomalies")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("anomalies", data)
        self.assertIn("total", data)

    def test_approve_recommendation(self):
        """Test approve recommendation endpoint"""
        response = self.client.post(
            "/api/recommendations/rec_123/approve",
            json={"user": "test_user", "comment": "Approved"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("status", data)

    def test_reject_recommendation(self):
        """Test reject recommendation endpoint"""
        response = self.client.post(
            "/api/recommendations/rec_123/reject",
            json={"user": "test_user", "comment": "Not needed"}
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("status", data)


class TestAPIModels(unittest.TestCase):
    """Tests for Pydantic models"""

    def test_cost_summary_response(self):
        """Test CostSummaryResponse model"""
        from src.api.main import CostSummaryResponse

        response = CostSummaryResponse(
            total_cost=100.0,
            total_queries=50,
            avg_cost_per_query=2.0,
            cost_by_warehouse={"WH1": 50.0},
            cost_by_user={"user1": 30.0},
            cost_by_day={"2024-01-01": 10.0},
            period_days=30
        )

        self.assertEqual(response.total_cost, 100.0)
        self.assertEqual(response.total_queries, 50)

    def test_recommendation_response(self):
        """Test RecommendationResponse model"""
        from src.api.main import RecommendationResponse

        response = RecommendationResponse(
            id="rec_1",
            type="partitioning",
            table_name="users",
            description="Add partition",
            estimated_savings=50.0,
            priority_score=80,
            risk="low",
            effort="medium",
            status="pending"
        )

        self.assertEqual(response.id, "rec_1")
        self.assertEqual(response.type, "partitioning")


class TestCache(unittest.TestCase):
    """Tests for cache functionality"""

    def test_cache_manager(self):
        """Test cache manager"""
        from src.api.main import CacheManager
        from datetime import datetime, timedelta

        cache = CacheManager()

        # Test set and get
        cache.set("test_key", {"data": "value"}, ttl=60)
        result = cache.get("test_key")

        self.assertIsNotNone(result)
        self.assertEqual(result["data"], "value")

        # Test expiry
        old_expiry = datetime.utcnow() - timedelta(seconds=61)
        cache._cache["expired_key"] = ({"data": "expired"}, old_expiry)
        result = cache.get("expired_key")

        self.assertIsNone(result)

        # Test clear
        cache.clear()
        self.assertIsNone(cache.get("test_key"))


if __name__ == '__main__':
    unittest.main(verbosity=2)
