# Configuration Reference

## Snowflake Configuration

File: `config/snowflake_config.yaml`

```yaml
snowflake:
  # Connection settings
  account: "your-account"
  user: "your-user"
  password: "your-password"
  warehouse: "COMPUTE_WH"
  database: "COST_OPT"
  schema: "PUBLIC"
  role: "ACCOUNTADMIN"

  # Connection pool settings
  pool_size: 5
  timeout: 30

  # Collection settings
  collection:
    query_history_days: 30
    incremental: true
    batch_size: 1000

# Cost calculation settings
cost:
  # Warehouse pricing (credits per hour)
  warehouse_pricing:
    XSMALL: 0.0004
    SMALL: 0.0007
    MEDIUM: 0.0014
    LARGE: 0.0028
    XLARGE: 0.0056
    XXLARGE: 0.0112

  # Cloud service credit rate
  cloud_services_rate: 0.00006

# Analysis settings
analysis:
  # Anomaly detection
  anomaly:
    z_threshold: 3.0
    min_samples: 10

  # Pattern detection
  pattern:
    min_query_count: 5
    fingerprint_similarity: 0.9

# Recommendation thresholds
recommendations:
  partitioning:
    min_query_count: 10
    min_scan_reduction: 30

  clustering:
    min_query_count: 10
    min_selectivity: 0.1

  materialized_view:
    min_frequency: 5
    min_cost: 0.01

  lifecycle:
    cold_threshold_days: 90
    archive_threshold_days: 180

# Automation settings
automation:
  # Policy engine
  policy:
    auto_approve_low_risk: true
    low_risk_threshold: 0.3

  # Lifecycle
  lifecycle:
    dry_run: true
    backup_before_action: true
```

## API Configuration

File: `config/api_config.yaml`

```yaml
api:
  host: "0.0.0.0"
  port: 8000
  workers: 4
  reload: false

  # CORS settings
  cors:
    enabled: true
    origins:
      - "http://localhost:5173"
      - "http://localhost:3000"

  # Authentication
  auth:
    enabled: false  # Set to true to enable
    api_keys:
      - "your-api-key-here"

  # Rate limiting
  rate_limit:
    enabled: true
    requests_per_minute: 60

# Dashboard settings
dashboard:
  title: "Cost Optimization Engine"
  refresh_interval: 300  # seconds

  # Chart preferences
  charts:
    default_days: 30
    top_queries_limit: 20

  # Feature flags
  features:
    anomaly_detection: true
    recommendations: true
    lifecycle: true
```

## Dashboard Configuration

File: `dashboards/src/lib/config.ts`

```typescript
export const config = {
  apiUrl: import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1',
  refreshInterval: 300000, // 5 minutes
  theme: 'system', // 'light' | 'dark' | 'system'
  charts: {
    defaultDays: 30,
    topQueriesLimit: 20,
  },
};
```

## Airflow Configuration

File: `dags/config.py`

```python
DAG_CONFIG = {
    # Collection DAG
    'collection': {
        'schedule_interval': '@daily',
        'catchup': False,
        'max_active_runs': 1,
    },
    # Analysis DAG
    'analysis': {
        'schedule_interval': '@hourly',
        'catchup': False,
    },
    # Recommendations DAG
    'recommendations': {
        'schedule_interval': '0 6 * * *',  # Daily at 6 AM
        'catchup': False,
    },
    # Lifecycle DAG
    'lifecycle': {
        'schedule_interval': '0 2 * * *',  # Daily at 2 AM
        'catchup': False,
    },
}

# Default arguments for all DAGs
DEFAULT_DAG_ARGS = {
    'owner': 'cost-optimization',
    'depends_on_past': False,
    'email_on_failure': False,
    'email_on_retry': False,
    'retries': 2,
    'retry_delay': timedelta(minutes=5),
}
```
