# Cost Optimization Engine

A comprehensive solution for analyzing, monitoring, and optimizing Snowflake database costs through intelligent recommendations and automated policy enforcement.

## Features

- **Cost Analysis**: Track and analyze Snowflake costs by warehouse, user, and time period
- **Query Analysis**: Identify expensive and frequently run queries
- **Anomaly Detection**: Detect unusual spending patterns using Z-score analysis
- **Optimization Recommendations**:
  - Table partitioning strategies
  - Clustering key optimization
  - Warehouse right-sizing
  - Data lifecycle management
  - Materialized view opportunities
- **Policy Engine**: Automated approval and execution of low-risk optimizations
- **Lifecycle Automation**: Automated storage tiering based on access patterns
- **REST API**: Full programmatic access to all features
- **Interactive Dashboard**: React-based UI with real-time visualizations

## Quick Start

### Prerequisites

- Python 3.9+
- Node.js 18+
- Snowflake account with access to ACCOUNT_USAGE schema

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd cost-optimization-engine

# Run setup script
./scripts/setup.sh
```

### Configuration

Edit `config/snowflake_config.yaml` with your Snowflake credentials:

```yaml
snowflake:
  account: your-account
  user: your-user
  password: your-password
  warehouse: COMPUTE_WH
```

### Run the Application

```bash
# Start API (in one terminal)
uvicorn src.api.main:app --reload

# Start Dashboard (in another terminal)
cd dashboards && npm run dev
```

Open http://localhost:5173 to view the dashboard.

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌──────────────┐
│  Snowflake │────▶│  Collectors │────▶│   Analyzers  │
└─────────────┘     └─────────────┘     └──────────────┘
                                                │
                    ┌─────────────┐             ▼
                    │  Recommend- │     ┌──────────────┐
                    │    ers      │────▶│  Policy Eng. │
                    └─────────────┘     └──────────────┘
                                                 │
                    ┌─────────────┐              ▼
                    │  Lifecycle  │      ┌──────────────┐
                    │  Automator │────▶│  FastAPI API │
                    └─────────────┘      └──────────────┘
                                                 │
                                                ▼
                                        ┌──────────────┐
                                        │  Dashboard   │
                                        └──────────────┘
```

## Components

### Backend (Python)

| Module | Description |
|--------|-------------|
| `src/models/` | Data models and schema |
| `src/collectors/` | Snowflake data collectors |
| `src/analyzers/` | Query and cost analysis |
| `src/recommenders/` | Optimization recommenders |
| `src/automators/` | Policy engine and lifecycle |
| `src/api/` | FastAPI REST endpoints |

### Frontend (React + TypeScript)

| Module | Description |
|--------|-------------|
| `dashboards/src/components/` | UI components |
| `dashboards/src/lib/` | API client and utilities |
| `dashboards/src/pages/` | Dashboard pages |

## API Endpoints

- `GET /api/v1/costs/summary` - Cost summary
- `GET /api/v1/costs/queries/expensive` - Top expensive queries
- `GET /api/v1/recommendations` - All recommendations
- `POST /api/v1/recommendations/{id}/approve` - Approve recommendation
- `GET /api/v1/anomalies` - Detected anomalies
- `GET /api/v1/lifecycle/tables` - Table lifecycle info
- `GET /api/v1/audit/logs` - Audit trail

See [API Documentation](docs/api.md) for full details.

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run specific test file
pytest tests/test_integration.py -v
```

## Deployment

### Docker

```bash
docker-compose up -d
```

### Airflow

```bash
# Deploy DAGs
astro deploy
```

See [Setup Guide](docs/setup.md) for detailed deployment instructions.

## Documentation

- [Architecture](docs/architecture.md) - System design
- [API Documentation](docs/api.md) - REST API reference
- [Setup Guide](docs/setup.md) - Installation instructions
- [Configuration](docs/configuration.md) - Configuration options
- [User Manual](docs/user-manual.md) - Usage guide
- [Operations Runbook](docs/runbook.md) - Operational procedures

## License

MIT License
