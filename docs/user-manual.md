# User Manual

## Overview

The Cost Optimization Engine helps you analyze and reduce Snowflake costs through automated analysis, recommendations, and policy-based automation.

## Getting Started

### 1. Initial Setup

After installation, the first time you access the dashboard you'll see:
- Empty state with "No data yet" messages
- Prompt to run data collection

### 2. Data Collection

The system collects three types of data:

1. **Query History** - All queries executed in Snowflake
2. **Warehouse Metering** - Credit consumption per warehouse
3. **Table Metadata** - Storage and access patterns

Run collection via API:
```bash
curl -X POST http://localhost:8000/api/v1/collect/run
```

Or via Airflow DAGs (recommended for production).

### 3. Viewing Costs

Navigate to the Dashboard to see:

**Cost Summary**
- Total cost for the period
- Average cost per query
- Cost breakdown by warehouse, user, and day

**Top Expensive Queries**
- Queries consuming the most credits
- Click to see full query text

**Frequent Queries**
- Most frequently run queries
- Potential materialization candidates

## Understanding Recommendations

### Recommendation Types

| Type | Description | Typical Savings |
|------|-------------|----------------|
| Partitioning | Add partition keys to large tables | 30-70% |
| Clustering | Optimize clustering key order | 20-50% |
| Warehouse Sizing | Right-size warehouse resources | 15-40% |
| Lifecycle | Archive/tier cold data | 10-30% |
| Materialized View | Pre-compute frequent aggregations | 40-80% |

### Priority Score

Each recommendation has a priority score (0-100) based on:
- Estimated savings (higher = better)
- Query impact (more queries affected = better)
- Implementation effort (lower effort = better)
- Risk level (lower risk = better)

### Risk Levels

- **Low**: Safe changes, easily reversible
- **Medium**: May require testing, some risk
- **High**: Complex changes, careful planning needed

## Managing Recommendations

### Approving Recommendations

1. Go to the Recommendations panel
2. Click the checkmark icon on a recommendation
3. Optionally add notes
4. The recommendation moves to "Approved" status

### Rejecting Recommendations

1. Click the X icon
2. Provide a reason (helps improve future recommendations)
3. The recommendation is marked as "Rejected"

### Applying Recommendations

**Dry Run (Default)**
- Shows what would happen without making changes
- Use for testing

**Apply**
- Executes the recommended changes
- Requires approval for non-low-risk recommendations

## Anomaly Detection

### How It Works

The system uses Z-score analysis to detect unusual spending patterns:
- Anomalies are flagged when spending deviates >3 standard deviations
- Severity is based on Z-score magnitude

### Handling Anomalies

1. Review the anomaly in the Alerts panel
2. Check if the activity was expected (e.g., end-of-month reports)
3. Investigate the user's queries
4. Contact the user if the activity is unexpected

## Lifecycle Management

### Storage Tiers

| Tier | Access Time | Use Case |
|------|-------------|----------|
| HOT | Instant | Active data |
| WARM | < 1 hour | Recent data |
| COLD | < 24 hours | 90+ days old |
| ARCHIVE | < 7 days | 180+ days old |

### Policies

Define policies to automatically manage table lifecycles:

```python
policy = LifecyclePolicy(
    name="archive_old_logs",
    table_pattern="logs_*",
    min_age_days=180,
    action=ActionType.ARCHIVE
)
```

### Running Lifecycle

1. Create policies in the Lifecycle Automator
2. Review affected tables
3. Execute with dry-run first
4. Apply to move data to appropriate tiers

## Automation

### Policy Engine

The Policy Engine automatically:
- Evaluates recommendations against rules
- Approves low-risk changes (if enabled)
- Tracks all actions in audit log

### Airflow Integration

For production automation:

1. **Collection DAG**: Runs daily to collect fresh data
2. **Analysis DAG**: Runs hourly to detect anomalies
3. **Recommendations DAG**: Runs daily to generate recommendations
4. **Lifecycle DAG**: Runs daily to apply tiering policies

## Reports and Exports

### API Endpoints

```bash
# Get cost summary
curl http://localhost:8000/api/v1/costs/summary?days=30

# Get recommendations
curl http://localhost:8000/api/v1/recommendations

# Get audit log
curl http://localhost:8000/api/v1/audit/logs
```

### Dashboard Exports

- Click the "Export" button on any chart
- Download as CSV or PNG

## Troubleshooting

### No Data Showing

1. Check Snowflake credentials in config
2. Verify account has ACCESS to ACCOUNT_USAGE
3. Run collection manually: `POST /collect/run`

### Recommendations Not Appearing

1. Ensure sufficient query history (need at least 1000 queries)
2. Check that tables have metadata
3. Verify minimum thresholds in config

### API Errors

1. Check logs at `logs/app.log`
2. Verify database connection
3. Ensure all dependencies installed

### Dashboard Not Loading

1. Check browser console for errors
2. Verify API is running: `GET /health`
3. Check CORS settings in config
