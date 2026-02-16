"""
Airflow DAG: Analyze Costs

Daily cost analysis from collected query logs.

Schedule: Daily at 6 AM UTC
"""
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.dummy import DummyOperator
from airflow.models import Variable
import logging
import sys
import os
import json

sys.path.insert(os.path.join(os.path.dirname(__file__), '..'))

logger = logging.getLogger(__name__)

default_args = {
    'owner': 'cost-engine',
    'depends_on_past': False,
    'email_on_failure': True,
    'email_on_retry': False,
    'retries': 2,
    'retry_delay': timedelta(minutes=5),
}


def load_query_logs(**context):
    """Load query logs from previous collection"""
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = (datetime.utcnow() - timedelta(days=1)).strftime('%Y%m%d')
    input_file = f"{output_dir}/query_logs_{date_str}.json"

    try:
        with open(input_file, 'r') as f:
            queries = json.load(f)
        logger.info(f"Loaded {len(queries)} queries")
        return {'queries': queries}
    except FileNotFoundError:
        logger.warning(f"No query logs found for {date_str}")
        return {'queries': []}


def analyze_costs(**context):
    """Analyze query costs"""
    from src.analyzers.cost_analyzer import CostAnalyzer

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_query_logs')
    queries = data.get('queries', [])

    if not queries:
        return {'status': 'no_data'}

    analyzer = CostAnalyzer()
    metrics = analyzer.analyze_costs(queries)

    # Get expensive queries
    expensive = analyzer.get_top_expensive_queries(queries, percentile=95)

    # Detect anomalies
    anomalies = analyzer.detect_cost_anomalies(queries)

    results = {
        'total_cost': metrics.total_cost,
        'total_queries': metrics.total_queries,
        'avg_cost_per_query': metrics.avg_cost_per_query,
        'cost_by_warehouse': metrics.cost_by_warehouse,
        'cost_by_user': dict(metrics.cost_by_user),
        'expensive_queries': [
            {
                'query_id': q.query_id,
                'cost': q.cost,
                'user': q.user_name
            }
            for q in expensive[:10]
        ],
        'anomalies': len(anomalies)
    }

    # Store results
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = datetime.utcnow().strftime('%Y%m%d')
    output_file = f"{output_dir}/cost_analysis_{date_str}.json"

    with open(output_file, 'w') as f:
        json.dump(results, f, default=str)

    logger.info(f"Cost analysis complete: ${metrics.total_cost:.2f} total")

    return results


def analyze_patterns(**context):
    """Analyze query patterns"""
    from src.analyzers.pattern_analyzer import PatternAnalyzer

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_query_logs')
    queries = data.get('queries', [])

    if not queries:
        return {'status': 'no_data'}

    analyzer = PatternAnalyzer(min_frequency=5)
    summary = analyzer.get_summary_report(queries)

    # Store results
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = datetime.utcnow().strftime('%Y%m%d')
    output_file = f"{output_dir}/pattern_analysis_{date_str}.json"

    with open(output_file, 'w') as f:
        json.dump(summary, f, default=str)

    logger.info(f"Pattern analysis complete: {summary['unique_queries']} unique queries")

    return summary


def generate_metrics(**context):
    """Generate monitoring metrics"""
    from src.analyzers.cost_analyzer import CostAnalyzer

    ti = context['ti']
    cost_data = ti.xcom_pull(task_ids='analyze_costs')

    if not cost_data or cost_data.get('status') == 'no_data':
        return {'status': 'no_data'}

    # Create metrics for monitoring
    metrics = {
        'timestamp': datetime.utcnow().isoformat(),
        'total_cost': cost_data.get('total_cost', 0),
        'total_queries': cost_data.get('total_queries', 0),
        'avg_cost': cost_data.get('avg_cost_per_query', 0),
        'anomaly_count': cost_data.get('anomalies', 0),
        'warehouse_count': len(cost_data.get('cost_by_warehouse', {})),
    }

    # Store for alerting
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    metrics_file = f"{output_dir}/metrics_latest.json"

    with open(metrics_file, 'w') as f:
        json.dump(metrics, f, indent=2)

    logger.info(f"Metrics generated: {metrics}")

    return metrics


# Define DAG
dag = DAG(
    'cost_engine_analyze_costs',
    default_args=default_args,
    description='Daily cost analysis from query logs',
    schedule_interval='0 6 * * *',  # Daily at 6 AM UTC
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['cost-engine', 'analysis'],
)

# Task definitions
start = DummyOperator(task_id='start', dag=dag)

load = PythonOperator(
    task_id='load_query_logs',
    python_callable=load_query_logs,
    provide_context=True,
    dag=dag,
)

analyze = PythonOperator(
    task_id='analyze_costs',
    python_callable=analyze_costs,
    provide_context=True,
    dag=dag,
)

patterns = PythonOperator(
    task_id='analyze_patterns',
    python_callable=analyze_patterns,
    provide_context=True,
    dag=dag,
)

metrics = PythonOperator(
    task_id='generate_metrics',
    python_callable=generate_metrics,
    provide_context=True,
    dag=dag,
)

end = DummyOperator(task_id='end', dag=dag)

# Dependencies
start >> load >> [analyze, patterns] >> metrics >> end
