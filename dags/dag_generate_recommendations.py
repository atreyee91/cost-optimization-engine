"""
Airflow DAG: Generate Recommendations

Weekly generation of optimization recommendations.

Schedule: Every Monday at 2 AM UTC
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
    'retry_delay': timedelta(minutes=10),
}


def load_data_for_recommendations(**context):
    """Load query logs and table metadata for recommendation generation"""
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')

    # Load last 7 days of query logs
    queries = []
    for i in range(7):
        date_str = (datetime.utcnow() - timedelta(days=i+1)).strftime('%Y%m%d')
        file_path = f"{output_dir}/query_logs_{date_str}.json"
        try:
            with open(file_path, 'r') as f:
                day_queries = json.load(f)
                queries.extend(day_queries)
        except FileNotFoundError:
            pass

    # Load latest table metadata
    metadata_file = f"{output_dir}/table_metadata_{(datetime.utcnow() - timedelta(days=1)).strftime('%Y%m%d')}.json"
    try:
        with open(metadata_file, 'r') as f:
            table_metadata = json.load(f)
    except FileNotFoundError:
        table_metadata = []

    logger.info(f"Loaded {len(queries)} queries and {len(table_metadata)} tables")

    return {
        'queries': queries,
        'table_metadata': table_metadata
    }


def generate_partitioning_recommendations(**context):
    """Generate partitioning recommendations"""
    from src.recommenders.partitioning_recommender import PartitioningRecommender

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_data')

    recommender = PartitioningRecommender(min_query_count=10)
    recommendations = recommender.analyze(
        queries=data['queries'],
        table_metadata=data['table_metadata']
    )

    logger.info(f"Generated {len(recommendations)} partitioning recommendations")

    return {
        'type': 'partitioning',
        'count': len(recommendations),
        'recommendations': recommendations
    }


def generate_clustering_recommendations(**context):
    """Generate clustering recommendations"""
    from src.recommenders.clustering_recommender import ClusteringRecommender

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_data')

    recommender = ClusteringRecommender(min_query_count=10)
    recommendations = recommender.analyze(
        queries=data['queries'],
        table_metadata=data['table_metadata']
    )

    logger.info(f"Generated {len(recommendations)} clustering recommendations")

    return {
        'type': 'clustering',
        'count': len(recommendations),
        'recommendations': recommendations
    }


def generate_warehouse_recommendations(**context):
    """Generate warehouse sizing recommendations"""
    from src.recommenders.warehouse_sizer import WarehouseSizer

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_data')

    sizer = WarehouseSizer()
    recommendations = sizer.analyze(queries=data['queries'])

    logger.info(f"Generated {len(recommendations)} warehouse recommendations")

    return {
        'type': 'warehouse_sizing',
        'count': len(recommendations),
        'recommendations': recommendations
    }


def generate_lifecycle_recommendations(**context):
    """Generate lifecycle recommendations"""
    from src.recommenders.lifecycle_recommender import LifecycleRecommender

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_data')

    recommender = LifecycleRecommender()
    recommendations = recommender.analyze(
        table_metadata=data['table_metadata'],
        query_logs=data['queries']
    )

    logger.info(f"Generated {len(recommendations)} lifecycle recommendations")

    return {
        'type': 'lifecycle',
        'count': len(recommendations),
        'recommendations': recommendations
    }


def generate_mv_recommendations(**context):
    """Generate materialized view recommendations"""
    from src.recommenders.materialized_view_recommender import MaterializedViewRecommender

    ti = context['ti']
    data = ti.xcom_pull(task_ids='load_data')

    recommender = MaterializedViewRecommender(min_frequency=10)
    recommendations = recommender.analyze(
        queries=data['queries'],
        table_metadata=data['table_metadata']
    )

    logger.info(f"Generated {len(recommendations)} MV recommendations")

    return {
        'type': 'materialized_view',
        'count': len(recommendations),
        'recommendations': recommendations
    }


def aggregate_recommendations(**context):
    """Aggregate all recommendations"""
    from src.recommenders.partitioning_recommender import PartitioningRecommender
    from src.recommenders.clustering_recommender import ClusteringRecommender
    from src.recommenders.warehouse_sizer import WarehouseSizer
    from src.recommenders.lifecycle_recommender import LifecycleRecommender
    from src.recommenders.materialized_view_recommender import MaterializedViewRecommender

    ti = context['ti']

    all_recommendations = []

    # Collect all recommendations
    partition_recs = ti.xcom_pull(task_ids='partitioning_recommendations')
    if partition_recs:
        all_recommendations.extend(partition_recs.get('recommendations', []))

    clustering_recs = ti.xcom_pull(task_ids='clustering_recommendations')
    if clustering_recs:
        all_recommendations.extend(clustering_recs.get('recommendations', []))

    warehouse_recs = ti.xcom_pull(task_ids='warehouse_recommendations')
    if warehouse_recs:
        all_recommendations.extend(warehouse_recs.get('recommendations', []))

    lifecycle_recs = ti.xcom_pull(task_ids='lifecycle_recommendations')
    if lifecycle_recs:
        all_recommendations.extend(lifecycle_recs.get('recommendations', []))

    mv_recs = ti.xcom_pull(task_ids='mv_recommendations')
    if mv_recs:
        all_recommendations.extend(mv_recs.get('recommendations', []))

    # Calculate totals
    total_savings = sum(
        r.get('estimated_monthly_savings', r.get('potential_monthly_savings', 0))
        for r in all_recommendations
    )

    # Sort by priority
    all_recommendations.sort(key=lambda x: x.get('priority_score', 0), reverse=True)

    # Store results
    output_dir = Variable.get('data_output_dir', default_var='/tmp/cost-engine')
    date_str = datetime.utcnow().strftime('%Y%m%d')
    output_file = f"{output_dir}/recommendations_{date_str}.json"

    with open(output_file, 'w') as f:
        json.dump({
            'generated_at': datetime.utcnow().isoformat(),
            'total_recommendations': len(all_recommendations),
            'total_potential_savings': total_savings,
            'recommendations': all_recommendations[:100]  # Top 100
        }, f, indent=2, default=str)

    logger.info(f"Aggregated {len(all_recommendations)} recommendations, potential savings: ${total_savings:.2f}")

    return {
        'total': len(all_recommendations),
        'savings': total_savings
    }


# Define DAG
dag = DAG(
    'cost_engine_generate_recommendations',
    default_args=default_args,
    description='Weekly generation of optimization recommendations',
    schedule_interval='0 2 * * 1',  # Every Monday at 2 AM UTC
    start_date=datetime(2024, 1, 1),
    catchup=False,
    tags=['cost-engine', 'recommendations'],
)

# Task definitions
start = DummyOperator(task_id='start', dag=dag)

load = PythonOperator(
    task_id='load_data',
    python_callable=load_data_for_recommendations,
    provide_context=True,
    dag=dag,
)

partitioning = PythonOperator(
    task_id='partitioning_recommendations',
    python_callable=generate_partitioning_recommendations,
    provide_context=True,
    dag=dag,
)

clustering = PythonOperator(
    task_id='clustering_recommendations',
    python_callable=generate_clustering_recommendations,
    provide_context=True,
    dag=dag,
)

warehouse = PythonOperator(
    task_id='warehouse_recommendations',
    python_callable=generate_warehouse_recommendations,
    provide_context=True,
    dag=dag,
)

lifecycle = PythonOperator(
    task_id='lifecycle_recommendations',
    python_callable=generate_lifecycle_recommendations,
    provide_context=True,
    dag=dag,
)

mv = PythonOperator(
    task_id='mv_recommendations',
    python_callable=generate_mv_recommendations,
    provide_context=True,
    dag=dag,
)

aggregate = PythonOperator(
    task_id='aggregate_recommendations',
    python_callable=aggregate_recommendations,
    provide_context=True,
    dag=dag,
)

end = DummyOperator(task_id='end', dag=dag)

# Dependencies
start >> load >> [partitioning, clustering, warehouse, lifecycle, mv] >> aggregate >> end
