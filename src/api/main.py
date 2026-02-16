"""
FastAPI Backend for Cost Optimization Engine

Provides REST API for costs, queries, recommendations, and analytics.

Usage:
    uvicorn src.api.main:app --reload
"""
from fastapi import FastAPI, HTTPException, Depends, status, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
import logging
import os
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import analyzers and recommenders
from src.analyzers.cost_analyzer import CostAnalyzer
from src.analyzers.pattern_analyzer import PatternAnalyzer
from src.recommenders.partitioning_recommender import PartitioningRecommender
from src.recommenders.clustering_recommender import ClusteringRecommender
from src.recommenders.warehouse_sizer import WarehouseSizer
from src.recommenders.lifecycle_recommender import LifecycleRecommender
from src.recommenders.materialized_view_recommender import MaterializedViewRecommender
from src.automators.policy_engine import PolicyEngine

# Try to import Redis for caching
try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False


# ============== Pydantic Models ==============

class CostSummaryResponse(BaseModel):
    """Cost summary response"""
    total_cost: float
    total_queries: int
    avg_cost_per_query: float
    cost_by_warehouse: Dict[str, float]
    cost_by_user: Dict[str, float]
    cost_by_day: Dict[str, float]
    period_days: int


class CostByTeamResponse(BaseModel):
    """Cost by team response"""
    teams: List[Dict[str, Any]]


class CostByWarehouseResponse(BaseModel):
    """Cost by warehouse response"""
    warehouses: List[Dict[str, Any]]


class ExpensiveQueryResponse(BaseModel):
    """Expensive query response"""
    queries: List[Dict[str, Any]]
    total: int


class FrequentQueryResponse(BaseModel):
    """Frequent query response"""
    queries: List[Dict[str, Any]]
    total: int


class RecommendationResponse(BaseModel):
    """Recommendation response"""
    id: str
    type: str
    table_name: Optional[str] = None
    warehouse_name: Optional[str] = None
    description: str
    estimated_savings: float
    priority_score: int
    risk: str
    effort: str
    status: str


class RecommendationListResponse(BaseModel):
    """Recommendation list response"""
    recommendations: List[RecommendationResponse]
    total: int


class ApprovalRequest(BaseModel):
    """Approval request"""
    user: str = Field(default="api_user")
    comment: Optional[str] = None


class ApprovalResponse(BaseModel):
    """Approval response"""
    recommendation_id: str
    status: str
    message: str


class LifecycleResponse(BaseModel):
    """Lifecycle response"""
    tables: List[Dict[str, Any]]
    total: int


class AnomalyResponse(BaseModel):
    """Anomaly response"""
    anomalies: List[Dict[str, Any]]
    total: int


class HealthResponse(BaseModel):
    """Health check response"""
    status: str
    timestamp: str
    cache_enabled: bool


# ============== Data Loading ==============

def load_sample_data() -> Dict[str, Any]:
    """Load sample data for the API"""
    data_dir = os.path.join(os.path.dirname(__file__), '..', '..')

    # Try to load from JSON files
    sample_file = os.path.join(data_dir, 'sample_data.json')
    if os.path.exists(sample_file):
        with open(sample_file, 'r') as f:
            return json.load(f)

    # Generate sample data if not available
    from src.models.generate_data import DataGenerator, Config
    config = Config(num_queries=1000, num_days=30)
    generator = DataGenerator(config)
    return generator.generate_all()


# ============== Cache ==============

class CacheManager:
    """Simple in-memory cache (can be replaced with Redis)"""

    def __init__(self):
        self._cache: Dict[str, tuple] = {}
        self._ttl = 300  # 5 minutes default

    def get(self, key: str) -> Optional[Any]:
        if key in self._cache:
            value, expiry = self._cache[key]
            if datetime.utcnow() < expiry:
                return value
            del self._cache[key]
        return None

    def set(self, key: str, value: Any, ttl: int = 300):
        expiry = datetime.utcnow() + timedelta(seconds=ttl)
        self._cache[key] = (value, expiry)

    def clear(self):
        self._cache.clear()


# Global cache
cache = CacheManager()


# ============== FastAPI App ==============

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    logger.info("Starting Cost Optimization Engine API")
    yield
    logger.info("Shutting down Cost Optimization Engine API")


app = FastAPI(
    title="Cost Optimization Engine API",
    description="REST API for cloud cost optimization",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============== Middleware ==============

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    """Add processing time header"""
    import time
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response


# ============== Dependencies ==============

def get_data() -> Dict[str, Any]:
    """Get data (cached)"""
    cache_key = "sample_data"
    data = cache.get(cache_key)
    if data is None:
        data = load_sample_data()
        cache.set(cache_key, data, ttl=600)  # 10 minutes
    return data


# ============== Endpoints ==============

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint"""
    return {
        "message": "Cost Optimization Engine API",
        "version": "1.0.0",
        "docs": "/docs"
    }


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health():
    """Health check endpoint"""
    return HealthResponse(
        status="healthy",
        timestamp=datetime.utcnow().isoformat(),
        cache_enabled=REDIS_AVAILABLE
    )


# ============== Cost Endpoints ==============

@app.get("/api/costs/summary", response_model=CostSummaryResponse, tags=["Costs"])
async def get_cost_summary(
    days: int = Query(30, ge=1, le=365),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get cost summary and trends"""
    queries = data.get('query_logs', [])

    # Filter by date range
    cutoff = datetime.utcnow() - timedelta(days=days)
    filtered_queries = []
    for q in queries:
        start_time = q.get('start_time')
        if start_time:
            if isinstance(start_time, str):
                q_date = datetime.fromisoformat(start_time.replace('Z', '+00:'))
            else:
                q_date = start_time
            if q_date >= cutoff:
                filtered_queries.append(q)

    analyzer = CostAnalyzer()
    metrics = analyzer.analyze_costs(filtered_queries)

    return CostSummaryResponse(
        total_cost=metrics.total_cost,
        total_queries=metrics.total_queries,
        avg_cost_per_query=metrics.avg_cost_per_query,
        cost_by_warehouse=metrics.cost_by_warehouse,
        cost_by_user=dict(metrics.cost_by_user),
        cost_by_day=metrics.cost_by_day,
        period_days=days
    )


@app.get("/api/costs/by-team", response_model=CostByTeamResponse, tags=["Costs"])
async def get_costs_by_team(
    days: int = Query(30, ge=1, le=365),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get cost breakdown by team"""
    queries = data.get('query_logs', [])

    team_costs: Dict[str, float] = {}
    for q in queries:
        team = q.get('team', 'Unknown')
        cost = q.get('estimated_cost', 0)
        team_costs[team] = team_costs.get(team, 0) + cost

    teams = [
        {"team": team, "cost": round(cost, 2)}
        for team, cost in sorted(team_costs.items(), key=lambda x: x[1], reverse=True)
    ]

    return CostByTeamResponse(teams=teams)


@app.get("/api/costs/by-warehouse", response_model=CostByWarehouseResponse, tags=["Costs"])
async def get_costs_by_warehouse(
    days: int = Query(30, ge=1, le=365),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get cost breakdown by warehouse"""
    queries = data.get('query_logs', [])

    wh_costs: Dict[str, Dict] = {}
    for q in queries:
        wh = q.get('warehouse_name', 'Unknown')
        cost = q.get('estimated_cost', 0)
        if wh not in wh_costs:
            wh_costs[wh] = {"warehouse": wh, "cost": 0, "queries": 0}
        wh_costs[wh]["cost"] += cost
        wh_costs[wh]["queries"] += 1

    warehouses = [
        {"warehouse": v["warehouse"], "cost": round(v["cost"], 2), "queries": v["queries"]}
        for v in sorted(wh_costs.values(), key=lambda x: x["cost"], reverse=True)
    ]

    return CostByWarehouseResponse(warehouses=warehouses)


# ============== Query Endpoints ==============

@app.get("/api/queries/expensive", response_model=ExpensiveQueryResponse, tags=["Queries"])
async def get_expensive_queries(
    limit: int = Query(50, ge=1, le=100),
    percentile: int = Query(95, ge=90, le=99),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get top expensive queries"""
    queries = data.get('query_logs', [])

    analyzer = CostAnalyzer()
    expensive = analyzer.get_top_expensive_queries(queries, percentile=percentile, limit=limit)

    query_list = [
        {
            "query_id": q.query_id,
            "query_text": q.query_text[:200],
            "user": q.user_name,
            "warehouse": q.warehouse_name,
            "cost": round(q.cost, 4),
            "credits": round(q.credits, 4),
            "execution_time_ms": q.execution_time_ms,
            "start_time": q.start_time.isoformat() if q.start_time else None
        }
        for q in expensive
    ]

    return ExpensiveQueryResponse(queries=query_list, total=len(query_list))


@app.get("/api/queries/frequent", response_model=FrequentQueryResponse, tags=["Queries"])
async def get_frequent_queries(
    limit: int = Query(50, ge=1, le=100),
    min_frequency: int = Query(5, ge=1, le=100),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get most frequent queries"""
    queries = data.get('query_logs', [])

    analyzer = CostAnalyzer()
    frequent = analyzer.get_frequently_run_expensive_queries(
        queries,
        min_frequency=min_frequency,
        percentile=80
    )

    query_list = [
        {
            "query_text": q["query_text"][:200],
            "frequency": q["frequency"],
            "total_cost": round(q["total_cost"], 2),
            "avg_cost": round(q["avg_cost"], 4),
            "unique_users": q["unique_users"]
        }
        for q in frequent[:limit]
    ]

    return FrequentQueryResponse(queries=query_list, total=len(query_list))


# ============== Recommendation Endpoints ==============

@app.get("/api/recommendations", response_model=RecommendationListResponse, tags=["Recommendations"])
async def get_recommendations(
    type: Optional[str] = Query(None),
    min_savings: float = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get all recommendations"""
    queries = data.get('query_logs', [])
    table_metadata = data.get('table_metadata', [])

    all_recs = []

    # Generate recommendations
    partition_recs = PartitioningRecommender().analyze(queries, table_metadata)
    for r in partition_recs:
        r["id"] = f"partition_{r['table_name']}"
        r["description"] = f"Add partition on {r['recommended_partition_key']}"
        all_recs.append(r)

    clustering_recs = ClusteringRecommender().analyze(queries, table_metadata)
    for r in clustering_recs:
        r["id"] = f"cluster_{r['table_name']}"
        r["description"] = f"Add clustering keys: {r['recommended_clustering_keys']}"
        all_recs.append(r)

    warehouse_recs = WarehouseSizer().analyze(queries, None)
    for r in warehouse_recs:
        r["id"] = f"warehouse_{r['warehouse_name']}"
        r["description"] = r.get("recommendation", "").upper()
        all_recs.append(r)

    lifecycle_recs = LifecycleRecommender().analyze(table_metadata, queries)
    for r in lifecycle_recs:
        r["id"] = f"lifecycle_{r['table_name']}"
        r["description"] = r.get("action", "")
        all_recs.append(r)

    mv_recs = MaterializedViewRecommender().analyze(queries, table_metadata)
    for r in mv_recs:
        r["id"] = f"mv_{r['materialized_view_name']}"
        r["description"] = f"Create materialized view"
        all_recs.append(r)

    # Filter
    if type:
        all_recs = [r for r in all_recs if r.get("type") == type]

    if min_savings > 0:
        all_recs = [
            r for r in all_recs
            if r.get("estimated_monthly_savings", r.get("potential_monthly_savings", 0)) >= min_savings
        ]

    # Sort by priority
    all_recs.sort(key=lambda x: x.get("priority_score", 0), reverse=True)

    # Convert to response model
    recommendations = [
        RecommendationResponse(
            id=r["id"],
            type=r.get("type", ""),
            table_name=r.get("table_name"),
            warehouse_name=r.get("warehouse_name"),
            description=r.get("description", ""),
            estimated_savings=r.get("estimated_monthly_savings", r.get("potential_monthly_savings", 0)),
            priority_score=r.get("priority_score", 0),
            risk=r.get("risk", "low"),
            effort=r.get("effort", "low"),
            status=r.get("status", "pending")
        )
        for r in all_recs[:limit]
    ]

    return RecommendationListResponse(
        recommendations=recommendations,
        total=len(all_recs)
    )


@app.get("/api/recommendations/{rec_id}", response_model=RecommendationResponse, tags=["Recommendations"])
async def get_recommendation(
    rec_id: str,
    data: Dict[str, Any] = Depends(get_data)
):
    """Get specific recommendation"""
    # This would fetch from database in production
    raise HTTPException(status_code=404, detail="Recommendation not found")


@app.post("/api/recommendations/{rec_id}/approve", response_model=ApprovalResponse, tags=["Recommendations"])
async def approve_recommendation(
    rec_id: str,
    request: ApprovalRequest,
    data: Dict[str, Any] = Depends(get_data)
):
    """Approve a recommendation"""
    engine = PolicyEngine(dry_run=False)
    results = engine.execute_recommendations(
        [{"id": rec_id, "risk": "low", "priority_score": 70, "type": "general"}],
        user=request.user
    )

    return ApprovalResponse(
        recommendation_id=rec_id,
        status="approved",
        message=f"Recommendation {rec_id} approved by {request.user}"
    )


@app.post("/api/recommendations/{rec_id}/reject", response_model=ApprovalResponse, tags=["Recommendations"])
async def reject_recommendation(
    rec_id: str,
    request: ApprovalRequest
):
    """Reject a recommendation"""
    return ApprovalResponse(
        recommendation_id=rec_id,
        status="rejected",
        message=f"Recommendation {rec_id} rejected by {request.user}"
    )


# ============== Table Endpoints ==============

@app.get("/api/tables/lifecycle", response_model=LifecycleResponse, tags=["Tables"])
async def get_tables_lifecycle(
    tier: Optional[str] = Query(None),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get tables by lifecycle tier"""
    table_metadata = data.get('table_metadata', [])
    queries = data.get('query_logs', [])

    recommender = LifecycleRecommender()
    recommendations = recommender.analyze(table_metadata=table_metadata, query_logs=queries)

    # Group by classification
    tables_by_tier: Dict[str, List[Dict]] = {
        "hot": [],
        "warm": [],
        "cold": [],
        "archive": []
    }

    for r in recommendations:
        tier = r.get("classification", "warm")
        if tier in tables_by_tier:
            tables_by_tier[tier].append({
                "table_name": r.get("table_name"),
                "schema_name": r.get("schema_name"),
                "size_gb": r.get("size_gb", 0),
                "days_since_access": r.get("days_since_access", 0),
                "recommendation": r.get("recommendation"),
                "potential_savings": r.get("potential_monthly_savings", 0)
            })

    if tier:
        if tier in tables_by_tier:
            return LifecycleResponse(tables=tables_by_tier[tier], total=len(tables_by_tier[tier]))
        return LifecycleResponse(tables=[], total=0)

    # Return all grouped
    all_tables = []
    for t in tables_by_tier.values():
        all_tables.extend(t)

    return LifecycleResponse(tables=all_tables, total=len(all_tables))


# ============== Analytics Endpoints ==============

@app.get("/api/analytics/anomalies", response_model=AnomalyResponse, tags=["Analytics"])
async def get_anomalies(
    threshold: float = Query(3.0, ge=1.0, le=10.0),
    data: Dict[str, Any] = Depends(get_data)
):
    """Get cost anomalies"""
    queries = data.get('query_logs', [])

    analyzer = CostAnalyzer(anomaly_threshold=threshold)
    anomalies = analyzer.detect_cost_anomalies(queries, group_by="user_name")

    anomaly_list = [
        {
            "query_id": a.query_id,
            "user": a.user_name,
            "expected_cost": round(a.expected_cost, 4),
            "actual_cost": round(a.actual_cost, 4),
            "z_score": round(a.z_score, 2),
            "severity": a.severity,
            "timestamp": a.timestamp.isoformat() if a.timestamp else None
        }
        for a in anomalies
    ]

    return AnomalyResponse(anomalies=anomaly_list, total=len(anomaly_list))


# ============== Error Handlers ==============

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions"""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.detail,
            "status_code": exc.status_code
        }
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions"""
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "status_code": 500
        }
    )


