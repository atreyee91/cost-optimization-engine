# Setup Guide

## Prerequisites

- Python 3.9+
- Node.js 18+ (for dashboard)
- Snowflake account with access to:
  - ACCOUNT_USAGE schema
  - Information Schema
- AWS credentials (for S3 export - optional)

## Quick Start

### 1. Clone and Setup

```bash
git clone <repository-url>
cd cost-optimization-engine
./scripts/setup.sh
```

Or manually:

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: venv\Scripts\activate  # Windows

# Install Python dependencies
pip install -r requirements.txt

# Install Node dependencies
cd dashboards
npm install
cd ..
```

### 2. Configure Snowflake

Edit `config/snowflake_config.yaml`:

```yaml
snowflake:
  account: your-account
  user: your-user
  password: your-password
  warehouse: COMPUTE_WH
  database: COST_OPT
  schema: PUBLIC
  role: ACCOUNTADMIN
```

### 3. Run Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html
```

### 4. Start the API

```bash
# Development
uvicorn src.api.main:app --reload

# Production
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

### 5. Start the Dashboard

```bash
cd dashboards
npm run dev
```

Open http://localhost:5173 in your browser.

## Docker Deployment

### Using Docker Compose

```bash
docker-compose up -d
```

This starts:
- API on port 8000
- Dashboard on port 3000
- PostgreSQL for audit storage

### Manual Docker Build

```bash
# Build API image
docker build -t cost-optimization-api -f Dockerfile.api .

# Build Dashboard image
docker build -t cost-optimization-dashboard -f Dockerfile.dashboard .

# Run
docker run -p 8000:8000 cost-optimization-api
```

## Airflow Setup

### Using Astro CLI

```bash
# Start Airflow
astro dev start

# Deploy DAGs
astro deploy
```

### Manual Setup

```bash
# Install Airflow
pip install apache-airflow

# Set Airflow home
export AIRFLOW_HOME=./airflow

# Initialize database
airflow db init

# Start webserver
airflow webserver -p 8080

# Start scheduler (in another terminal)
airflow scheduler
```

## Configuration Reference

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `SNOWFLAKE_ACCOUNT` | Snowflake account identifier | - |
| `SNOWFLAKE_USER` | Snowflake username | - |
| `SNOWFLAKE_PASSWORD` | Snowflake password | - |
| `DATABASE_URL` | PostgreSQL connection string | sqlite:///cost_opt.db |
| `API_SECRET_KEY` | Secret key for API | change-me |
| `LOG_LEVEL` | Logging level | INFO |

### Config File

See `config/snowflake_config.yaml` for all options.

## Verification

### Check API Health

```bash
curl http://localhost:8000/api/v1/health
```

### Check Dashboard

Open http://localhost:5173 and verify:
- Cost summary loads
- Recommendations display
- Charts render

### Run Integration Tests

```bash
pytest tests/test_integration.py -v
```
