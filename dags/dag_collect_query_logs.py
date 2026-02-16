"""
Airflow DAG: Collect Query Logs

Daily collection of query logs from Snowflake.

Schedule: Daily at 1 AM UTC
"""
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.dummy import DummyOperator
from airflow.models import Variable
from airflow.utils.task_group import TaskGroup

import logging
import sys
import os

# Add src to path
sys.path.insert(os.path.join(os.path.dirname(__file__), '..'))

logger = logging.getLogger(__name__)

# Default arguments
default_args = {
    'owner': 'cost-engine',
    'depends_on_past': False,
    'email_on_failure': True,
    'email_on_retry': False,
    'retries': 3,
    'retry_delay': timedelta(minutes=5),
}


def collect_query_logs(**context):
    """Collect query logs from Snowflake"""
    from src.collectors.snowflake_collector import SnowflakeQueryCollector
    from src.collectors.cost_collector import CostCollector

    # Get configuration
    config = {
        'account': Variable.get('snowflake_account', default_var=''),
        'user': Variable.get('snowflake_user', default_var=''),
        'password': Variable.get('snowflake_password', default_var=''),
        'warehouse': Variable.get('snowflake_warehouse', default_var='COMPUTE_WH'),
    }

    # Skip if not configured
    if not config['account']:
        logger.warning("Snowflake not configured, skipping collection")
        return {'status': 'skipped', 'reason': 'not_configured'}

    try:
        # Initialize collector
        collector = SnowflakeQueryCollector(
            user=config['user'],
            account=config['account'],
            password=config['password'],
            warehouse=config['warehouse']
        )

        # Get last collection time
        last_collection = collector.get_last_collection_time()

        if last_collection is None:
            # First run - collect last 7 days
            from datetime import datetime, timedelta
            last_collection = datetime.utcnow() - timedelta(days=7)

        # Collect queries since last run
        queries = collector.fetch_query_history(since=last_collection)

        # Calculate costs
        cost_collector = CostCollector()
        enriched_queries = cost_collector.calculate_query_costs(queries)

        # Store results
        output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
        os.makedirs(output_dir, exist_ok=True)

        date_str = datetime.utcnow().strftime('%Y%m%d')
        output_file = f"{output_dir}/query_logs_{date_str}.json"

        import json
        with open(output_file, 'w') as f:
            json.dump(enriched_queries, f, default=str)

        collector.close()

        logger.info(f"Collected {len(enriched_queries)} queries")

        return {
            'status': 'success',
            'queries_collected': len(enriched_queries),
            'output_file': output_file
        }

    except Exception as e:
        logger.error(f"Collection failed: {e}")
        raise


def collect_warehouse_metering(**context):
    """Collect warehouse metering history"""
    from src.collectors.snowflake_collector import SnowflakeQueryCollector
    from datetime import datetime, timedelta

    config = {
        'account': Variable.get('snowflake_account', default_var=''),
        'user': Variable.get('snowflake_user', default_var=''),
        'password': Variable.get('snowflake_password', default_var=''),
    }

    if not config['account']:
        return {'status': 'skipped'}

    try:
        collector = SnowflakeQueryCollector(
            user=config['user'],
            account=config['account'],
            password=config['password']
        )

        # Get last 7 days of metering
        end_date = datetime.utcnow().date()
        start_date = end_date - timedelta(days=7)

        metering = collector.fetch_warehouse_metering(
            start_date=start_date,
            end_date=end_date
        )

        # Calculate costs
        from src.collectors.cost_collector import CostCollector
        cost_collector = CostCollector()
        warehouse_costs = cost_collector.calculate_warehouse_costs(metering)

        # Store results
        output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
        date_str = datetime.utcnow().strftime('%Y%m%d')
        output_file = f"{output_dir}/warehouse_metering_{date_str}.json"

        import json
        with open(output_file, 'w') as f:
            json.dump(warehouse_costs, f, default=str)

        collector.close()

        logger.info(f"Collected {len(warehouse_costs)} metering records")

        return {
            'status': 'success',
            'records_collected': len(warehouse_costs)
        }

    except Exception as e:
        logger.error(f"Collection failed: {e}")
        raise


def collect_table_metadata(**context):
    """Collect table metadata"""
    from src.collectors.snowflake_collector import SnowflakeQueryCollector
    from datetime import datetime

    config = {
        'account': Variable.get('snowflake_account', default_var=''),
        'user': Variable.get('snowflake_user', default_var=''),
        'password': Variable.get('snowflake_password', default_var=''),
    }

    if not config['account']:
        return {'status': 'skipped'}

    try:
        collector = SnowflakeQueryCollector(
            user=config['user'],
            account=config['account'],
            password=config['password']
        )

        # Get all tables from all databases
        metadata = collector.get_table_metadata()

        # Store results
        output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
        date_str = datetime.utcnow().strftime('%Y%m%d')
        output_file = f"{output_dir}/table_metadata_{date_str}.json"

        import json
        with open(output_file, 'w') as f:
            json.dump(metadata, f, default=str)

        collector.close()

        logger.info(f"Collected {len(metadata)} table metadata records")

        return {
            'status': 'success',
            'tables_collected': len(metadata)
        }

    except Exception as e:
        logger.error(f"Collection failed: {e}")
        raise


# Define DAG
dag = DAG(
    'cost_engine_collect_query_logs',
    default_args=default_args,
    description='Daily collection of query logs from Snowflake',
    schedule_interval='0 1 * * *',  # Daily at 1 AM UTC
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['cost-engine', 'collection'],
)

# Task definitions
start = DummyOperator(task_id='start', dag=dag)

with TaskGroup('collect_data') as collect_group:
    query_logs = PythonOperator(
        task_id='collect_query_logs',
        python_callable=collect_query_logs,
        provide_context=True,
        dag=dag,
    )

    warehouse_metering = PythonOperator(
        task_id='collect_warehouse_metering',
        python_callable=collect_warehouse_metering,
        provide_context=True,
        dag=dag,
    )

    table_metadata = PythonOperator(
        task_id='collect_table_metadata',
        python_callable=collect_table_metadata,
        provide_context=True,
        dag=dag,
    )

end = DummyOperator(task_id='end', dag=dag)

# Dependencies
start >> collect_group >> end
