# Operations Runbook

## Common Procedures

### Starting the System

**API Server:**
```bash
cd /opt/cost-optimization-engine
source venv/bin/activate
uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

**Dashboard:**
```bash
cd /opt/cost-optimization-engine/dashboards
npm run dev
```

**Airflow:**
```bash
cd /opt/cost-optimization-engine
astro dev start
```

### Stopping the System

**API Server:**
```bash
pkill -f "uvicorn src.api.main"
```

**Airflow:**
```bash
astro dev stop
```

### Viewing Logs

**API Logs:**
```bash
tail -f logs/app.log
```

**Airflow Logs:**
```bash
airflow logs <dag_id> <task_id>
```

### Database Maintenance

**Backup:**
```bash
sqlite3 cost_opt.db ".backup cost_opt_backup.db"
```

**Cleanup Old Data:**
```bash
# Delete queries older than 90 days
python -c "
from src.models.models import QueryLog, Session
session = Session()
session.query(QueryLog).filter(
    QueryLog.start_time < datetime.now() - timedelta(days=90)
).delete()
session.commit()
"
```

## Incident Response

### High CPU/Memory on API Server

1. Check running processes:
   ```bash
   top -c
   ```

2. Check API logs for errors:
   ```bash
   tail -100 logs/app.log
   ```

3. Restart API with fewer workers:
   ```bash
   pkill -f uvicorn
   uvicorn src.api.main:app --workers 2
   ```

### Dashboard Not Loading

1. Check API is running:
   ```bash
   curl http://localhost:8000/api/v1/health
   ```

2. Check browser network tab for failed requests

3. Clear browser cache

4. Rebuild dashboard:
   ```bash
   cd dashboards
   npm run build
   ```

### Snowflake Connection Failures

1. Test connection:
   ```bash
   python -c "
   from src.collectors.snowflake_collector import SnowflakeQueryCollector
   collector = SnowflakeQueryCollector()
   print(collector.test_connection())
   "
   ```

2. Check credentials in `config/snowflake_config.yaml`

3. Verify Snowflake account is accessible

4. Check for IP whitelisting requirements

### Data Collection Failures

1. Check Airflow DAG runs:
   ```bash
   airflow dags list-runs -d collection_dag
   ```

2. Check task logs in Airflow UI

3. Run collection manually:
   ```bash
   curl -X POST http://localhost:8000/api/v1/collect/run
   ```

4. Verify query history is not empty:
   ```bash
   curl http://localhost:8000/api/v1/costs/summary
   ```

## Monitoring

### Health Checks

**API Health:**
```bash
curl http://localhost:8000/api/v1/health
```

**Database:**
```bash
sqlite3 cost_opt.db "SELECT COUNT(*) FROM query_logs;"
```

### Metrics

Key metrics to monitor:
- `total_cost_24h` - Cost in last 24 hours
- `query_count_24h` - Queries in last 24 hours
- `recommendation_count` - Pending recommendations
- `anomaly_count` - Active anomalies

## Backup and Recovery

### Backup Procedure

1. Stop API server
2. Backup database:
   ```bash
   cp cost_opt.db cost_opt_$(date +%Y%m%d).db
   ```
3. Backup config:
   ```bash
   cp -r config config_backup
   ```
4. Start API server

### Recovery Procedure

1. Stop API server
2. Restore database:
   ```bash
   cp cost_opt_backup.db cost_opt.db
   ```
3. Verify data:
   ```bash
   sqlite3 cost_opt.db "SELECT COUNT(*) FROM query_logs;"
   ```
4. Start API server

## Scaling

### Adding More Workers

```bash
uvicorn src.api.main:app --workers 8
```

### Database Migration

For production, migrate from SQLite to PostgreSQL:

1. Create PostgreSQL database
2. Update `DATABASE_URL` environment variable
3. Run migrations:
   ```bash
   python -m alembic upgrade head
   ```

### Horizontal Scaling

For high load:
1. Use load balancer (nginx/haproxy)
2. Run multiple API instances
3. Use shared database (PostgreSQL)
4. Use Redis for caching
