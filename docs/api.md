# API Documentation

## Base URL

```
http://localhost:8000/api/v1
```

## Authentication

Currently uses API keys passed in the `X-API-Key` header.

## Endpoints

### Cost Analysis

#### GET /costs/summary

Get cost summary for a time period.

**Query Parameters:**
- `days` (int, optional): Number of days to analyze (default: 30)
- `warehouse` (str, optional): Filter by warehouse name

**Response:**
```json
{
  "total_cost": 1250.50,
  "total_queries": 15420,
  "avg_cost_per_query": 0.081,
  "cost_by_warehouse": {
    "COMPUTE_WH": 800.00,
    "ANALYTICS_WH": 450.50
  },
  "cost_by_user": {
    "user1": 300.00,
    "user2": 250.00
  },
  "cost_by_day": {
    "2024-01-01": 45.00,
    "2024-01-02": 52.00
  },
  "period_days": 30
}
```

#### GET /costs/queries/expensive

Get top expensive queries.

**Query Parameters:**
- `limit` (int, optional): Number of results (default: 20)
- `days` (int, optional): Days to analyze (default: 30)

**Response:**
```json
{
  "queries": [
    {
      "query_id": "q_001",
      "query_text": "SELECT * FROM large_table WHERE...",
      "user": "user1",
      "warehouse": "COMPUTE_WH",
      "cost": 45.50,
      "execution_time_ms": 120000,
      "bytes_scanned": 5000000000
    }
  ]
}
```

#### GET /costs/queries/frequent

Get most frequently run queries.

**Query Parameters:**
- `limit` (int, optional): Number of results (default: 20)
- `days` (int, optional): Days to analyze (default: 30)

**Response:**
```json
{
  "queries": [
    {
      "query_text": "SELECT * FROM users WHERE active = true",
      "frequency": 1542,
      "total_cost": 75.00,
      "avg_cost": 0.049,
      "unique_users": 12
    }
  ]
}
```

### Recommendations

#### GET /recommendations

Get all recommendations.

**Query Parameters:**
- `type` (str, optional): Filter by type (partitioning, clustering, etc.)
- `status` (str, optional): Filter by status (pending, approved, rejected, applied)
- `min_savings` (float, optional): Minimum estimated savings

**Response:**
```json
{
  "recommendations": [
    {
      "id": "rec_001",
      "type": "partitioning",
      "table_name": "orders",
      "schema_name": "public",
      "description": "Add partition on created_at",
      "estimated_savings": 150.00,
      "priority_score": 85,
      "risk": "low",
      "effort": "low",
      "status": "pending",
      "implementation_sql": "ALTER TABLE orders ADD PARTITION (created_at)"
    }
  ]
}
```

#### POST /recommendations/{id}/approve

Approve a recommendation.

**Response:**
```json
{
  "id": "rec_001",
  "status": "approved",
  "approved_by": "admin",
  "approved_at": "2024-01-15T10:30:00Z"
}
```

#### POST /recommendations/{id}/reject

Reject a recommendation.

**Request Body:**
```json
{
  "reason": "Not suitable for our use case"
}
```

#### POST /recommendations/{id}/apply

Apply a recommendation (dry-run by default).

**Request Body:**
```json
{
  "dry_run": false
}
```

### Anomalies

#### GET /anomalies

Get detected cost anomalies.

**Query Parameters:**
- `severity` (str, optional): Filter by severity (critical, high, medium, low)
- `days` (int, optional): Days to analyze (default: 30)

**Response:**
```json
{
  "anomalies": [
    {
      "user": "user1",
      "expected_cost": 100.00,
      "actual_cost": 450.00,
      "z_score": 4.2,
      "severity": "critical",
      "date": "2024-01-15"
    }
  ]
}
```

### Lifecycle Management

#### GET /lifecycle/tables

Get table lifecycle information.

**Response:**
```json
{
  "tables": [
    {
      "table_name": "logs_2023",
      "schema_name": "analytics",
      "size_gb": 50.0,
      "days_since_access": 180,
      "tier": "COLD",
      "recommended_action": "ARCHIVE"
    }
  ]
}
```

#### POST /lifecycle/apply

Apply lifecycle policy to tables.

**Request Body:**
```json
{
  "tables": ["logs_2023", "archive_old"],
  "action": "ARCHIVE",
  "dry_run": true
}
```

### Audit

#### GET /audit/logs

Get audit log of all actions.

**Query Parameters:**
- `user` (str, optional): Filter by user
- `action` (str, optional): Filter by action type
- `limit` (int, optional): Number of results (default: 100)

**Response:**
```json
{
  "logs": [
    {
      "id": "audit_001",
      "timestamp": "2024-01-15T10:30:00Z",
      "user": "admin",
      "action": "APPROVE_RECOMMENDATION",
      "resource_id": "rec_001",
      "details": {}
    }
  ]
}
```

### Health

#### GET /health

Check API health status.

**Response:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "timestamp": "2024-01-15T10:30:00Z"
}
```

## Error Responses

All endpoints may return:

```json
{
  "detail": "Error message description"
}
```

Common HTTP status codes:
- `200`: Success
- `400`: Bad Request
- `401`: Unauthorized
- `404`: Not Found
- `500`: Internal Server Error
