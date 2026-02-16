#!/bin/bash
set -e

echo "=== Cost Optimization Engine Setup ==="
echo ""

# Check Python version
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is required"
    exit 1
fi

PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
echo "Python version: $PYTHON_VERSION"

# Check Node.js
if ! command -v node &> /dev/null; then
    echo "Warning: Node.js not found, dashboard setup will be skipped"
    NODE_AVAILABLE=false
else
    NODE_AVAILABLE=true
fi

# Create virtual environment
echo ""
echo "Creating virtual environment..."
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
echo "Upgrading pip..."
pip install --upgrade pip

# Install Python dependencies
echo "Installing Python dependencies..."
pip install \
    snowflake-connector-python \
    sqlalchemy \
    pandas \
    numpy \
    pydantic \
    fastapi \
    uvicorn \
    pyyaml \
    pytest \
    pytest-cov \
    httpx \
    python-dotenv \
    alembic

# Install boto3 if not already installed
pip install boto3 botocore 2>/dev/null || true

# Initialize database
echo ""
echo "Initializing database..."
python3 -c "
from src.models.models import Base, engine
Base.metadata.create_all(engine)
print('Database initialized successfully')
" 2>/dev/null || echo "Database initialization skipped (run after config)"

# Setup Node.js dependencies for dashboard
if [ "$NODE_AVAILABLE" = true ]; then
    echo ""
    echo "Installing dashboard dependencies..."
    cd dashboards
    npm install
    cd ..
else
    echo ""
    echo "Skipping dashboard setup (Node.js not available)"
fi

# Create logs directory
echo ""
echo "Creating logs directory..."
mkdir -p logs

# Create config from template if needed
if [ ! -f config/snowflake_config.yaml ]; then
    echo ""
    echo "Creating config file..."
    cat > config/snowflake_config.yaml << 'EOF'
snowflake:
  account: "your-account"
  user: "your-user"
  password: "your-password"
  warehouse: "COMPUTE_WH"
  database: "COST_OPT"
  schema: "PUBLIC"
  role: "ACCOUNTADMIN"

cost:
  warehouse_pricing:
    XSMALL: 0.0004
    SMALL: 0.0007
    MEDIUM: 0.0014
    LARGE: 0.0028
    XLARGE: 0.0056
    XXLARGE: 0.0112
  cloud_services_rate: 0.00006
EOF
    echo "Config file created at config/snowflake_config.yaml"
    echo "Please update with your Snowflake credentials"
fi

# Run tests
echo ""
echo "Running tests..."
pytest tests/ -v --tb=short 2>/dev/null || echo "Tests skipped (run after config)"

echo ""
echo "=== Setup Complete ==="
echo ""
echo "Next steps:"
echo "1. Update config/snowflake_config.yaml with your Snowflake credentials"
echo "2. Start the API: uvicorn src.api.main:app --reload"
echo "3. Start the dashboard: cd dashboards && npm run dev"
echo ""
