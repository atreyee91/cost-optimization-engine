#!/bin/bash
set -e

echo "=== Cost Optimization Engine Docker Setup ==="
echo ""

# Check prerequisites
command -v docker &> /dev/null || { echo "Error: Docker is required"; exit 1; }
command -v docker-compose &> /dev/null || { echo "Error: Docker Compose is required"; exit 1; }

# Create environment file from template
if [ ! -f .env ]; then
    echo "Creating .env file from template..."
    cp .env.example .env
    echo "Created .env file. Please update with your credentials."
    echo ""
    echo "Edit .env and add your Snowflake credentials:"
    echo "  - SNOWFLAKE_ACCOUNT"
    echo "  - SNOWFLAKE_USER"
    echo "  - SNOWFLAKE_PASSWORD"
    echo ""
    read -p "Press Enter to continue after updating .env file..."
fi

# Generate secure keys if not set
if grep -q "change_me" .env 2>/dev/null; then
    echo ""
    echo "Generating secure keys..."

    # Generate API secret key
    API_KEY=$(openssl rand -hex 32)
    sed -i "s/^API_SECRET_KEY=.*/API_SECRET_KEY=$API_KEY/" .env

    # Generate Airflow Fernet key
    FERNET_KEY=$(python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" 2>/dev/null || echo "manual_fernet_key_needed")
    sed -i "s/^AIRFLOW_FERNET_KEY=.*/AIRFLOW_FERNET_KEY=$FERNET_KEY/" .env

    # Generate Airflow secret key
    AIRFLOW_SECRET=$(openssl rand -hex 32)
    sed -i "s/^AIRFLOW_SECRET_KEY=.*/AIRFLOW_SECRET_KEY=$AIRFLOW_SECRET/" .env
fi

# Create necessary directories
echo ""
echo "Creating directories..."
mkdir -p logs
mkdir -p config

# Build Docker images
echo ""
echo "Building Docker images (this may take a few minutes)..."
docker-compose build

# Start services
echo ""
echo "Starting services..."
docker-compose up -d

# Wait for database to be ready
echo ""
echo "Waiting for database..."
sleep 10

# Initialize Airflow
echo ""
echo "Initializing Airflow database..."
docker-compose exec -T airflow-webserver airflow db init || true
docker-compose exec -T airflow-webserver airflow users create \
    --username admin \
    --firstname Admin \
    --lastname User \
    --role Admin \
    --email admin@costopt.local \
    --password admin 2>/dev/null || echo "Admin user already exists"

# Show status
echo ""
echo "=== Setup Complete ==="
echo ""
echo "Services:"
echo "  - API:        http://localhost:8000"
echo "  - Dashboard:  http://localhost:3000"
echo "  - Airflow:    http://localhost:8080 (admin/admin)"
echo ""
echo "Useful commands:"
echo "  docker-compose logs -f api       # View API logs"
echo "  docker-compose logs -f airflow  # View Airflow logs"
echo "  docker-compose restart          # Restart all services"
echo "  docker-compose down             # Stop all services"
echo ""
