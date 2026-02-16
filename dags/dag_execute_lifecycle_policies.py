"""
Airflow DAG: Execute Lifecycle Policies

Daily execution of table lifecycle policies.

Schedule: Daily at 3 AM UTC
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


def load_table_metadata(**context):
    """Load latest table metadata"""
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = (datetime.utcnow() - timedelta(days=1)).strftime('%Y%m%d')
    metadata_file = f"{output_dir}/table_metadata_{date_str}.json"

    try:
        with open(metadata_file, 'r') as f:
            table_metadata = json.load(f)
        logger.info(f"Loaded {len(table_metadata)} tables")
        return {'table_metadata': table_metadata}
    except FileNotFoundError:
        logger.warning("No table metadata found")
        return {'table_metadata': []}


def execute_lifecycle_policies(**context):
    """Execute lifecycle policies"""
    from src.automators.lifecycle_automator import LifecycleAutomator, LifecyclePolicy, ActionType

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_metadata')
    table_metadata = data.get('table_metadata', [])

    if not table_metadata:
        return {'status': 'no_data', 'actions': 0}

    # Check if dry-run mode
    dry_run = Variable.get('lifecycle_dry_run', default_var='true').lower() == 'true'

    # Create automator
    automator = LifecycleAutomator(
        dry_run=dry_run,
        clone_before_archive=True
    )

    # Add policies
    policies = automator.get_default_policies()

    # Execute policies
    results = automator.execute_policies(
        table_metadata=table_metadata,
        policies=policies,
        alert_on_failure=True
    )

    # Get metrics
    metrics = automator.get_metrics()

    logger.info(f"Lifecycle execution complete: {metrics['completed']} completed, {metrics['failed']} failed")

    # Store results
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = datetime.utcnow().strftime('%Y%m%d')
    output_file = f"{output_dir}/lifecycle_execution_{date_str}.json"

    history = automator.get_history(limit=1000)
    with open(output_file, 'w') as f:
        json.dump({
            'executed_at': datetime.utcnow().isoformat(),
            'dry_run': dry_run,
            'metrics': metrics,
            'actions': history
        }, f, indent=2, default=str)

    return {
        'status': 'success',
        'dry_run': dry_run,
        'metrics': metrics
    }


def execute_low_risk_recommendations(**context):
    """Execute approved low-risk recommendations"""
    from src.automators.policy_engine import PolicyEngine

    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = (datetime.utcnow() - timedelta(days=1)).strftime('%Y%m%d')
    rec_file = f"{output_dir}/recommendations_{date_str}.json"

    try:
        with open(rec_file, 'r') as f:
            data = json.load(f)
            recommendations = data.get('recommendations', [])
    except FileNotFoundError:
        logger.warning("No recommendations found")
        return {'status': 'no_recommendations', 'executed': 0}

    if not recommendations:
        return {'status': 'no_recommendations', 'executed': 0}

    # Filter for auto-approvable (low risk, high savings)
    auto_approve = [
        r for r in recommendations
        if r.get('risk') == 'low' and
        r.get('priority_score', 0) >= 70 and
        r.get('effort') == 'low'
    ][:10]  # Limit to 10 per day

    if not auto_approve:
        return {'status': 'no_auto_approve', 'count': 0}

    # Check if dry-run
    dry_run = Variable.get('policy_dry_run', default_var='true').lower() == 'true'

    # Execute
    engine = PolicyEngine(dry_run=dry_run, auto_approve_low_risk=True)
    results = engine.execute_recommendations(auto_approve, user='airflow')

    # Get audit log
    audit = engine.get_audit_log(limit=100)

    # Store results
    output_file = f"{output_dir}/policy_execution_{date_str}.json"
    with open(output_file, 'w') as f:
        json.dump({
            'executed_at': datetime.utcnow().isoformat(),
            'dry_run': dry_run,
            'total_recommendations': len(auto_approve),
            'results': [
                {
                    'id': r.recommendation_id,
                    'status': r.status.value,
                    'changes_made': r.changes_made
                }
                for r in results
            ],
            'audit_log': audit
        }, f, indent=2)

    success_count = sum(1 for r in results if r.status.value == 'completed')

    logger.info(f"Policy execution complete: {success_count}/{len(auto_approve)} succeeded")

    return {
        'status': 'success',
        'dry_run': dry_run,
        'executed': len(auto_approve),
        'succeeded': success_count
    }


def send_alerts(**context):
    """Send alerts for failed actions"""
    from src.automators.lifecycle_automator import LifecycleAutomator

    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = datetime.utcnow().strftime('%Y%m%d')
    lifecycle_file = f"{output_dir}/lifecycle_execution_{date_str}.json"

    try:
        with open(lifecycle_file, 'r') as f:
            data = json.load(f)
            metrics = data.get('metrics', {})
    except FileNotFoundError:
        return {'status': 'no_data'}

    failed_count = metrics.get('failed', 0)

    if failed_count > 0:
        # In production, send to alerting system (PagerDuty, Slack, etc.)
        alert_message = f"Cost Engine: {failed_count} lifecycle actions failed"
        logger.warning(alert_message)

    return {
        'status': 'success',
        'failed_count': failed_count
    }


# Define DAG
dag = DAG(
    'cost_engine_execute_lifecycle_policies',
    default_args=default_args,
    description='Daily execution of lifecycle policies',
    schedule_interval='0 3 * * *',  # Daily at 3 AM UTC
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['cost-engine', 'lifecycle', 'automation'],
)

# Task definitions
start = DummyOperator(task_id='start', dag=dag)

load_metadata = PythonOperator(
    task_id='load_metadata',
    python_callable=load_table_metadata,
    provide_context=True,
    dag=dag,
)

lifecycle = PythonOperator(
    task_id='execute_lifecycle_policies',
    python_callable=execute_lifecycle_policies,
    provide_context=True,
    dag=dag,
)

policy = PythonOperator(
    task_id='execute_approved_recommendations',
    python_callable=execute_low_risk_recommendations,
    provide_context=True,
    dag=dag,
)

alerts = PythonOperator(
    task_id='send_alerts',
    python_callable=send_alerts,
    provide_context=True,
    dag=dag,
)

end = DummyOperator(task_id='end', dag=dag)

# Dependencies
start >> load_metadata >> [lifecycle, policy] >> alerts >> end
