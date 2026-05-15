from airflow import DAG
from airflow.operators.bash import BashOperator
from datetime import datetime, timedelta

default_args = {
    'owner': 'antigravity',
    'depends_on_past': False,
    'start_date': datetime(2026, 5, 14),
    'email_on_failure': False,
    'email_on_retry': False,
    'retries': 1,
    'retry_delay': timedelta(minutes=5),
}

with DAG(
    'music_big_data_pipeline',
    default_args=default_args,
    description='A proper S3-based pipeline to collect and analyze music data',
    schedule='0 12 * * *', 
    catchup=False,
) as dag:

    # Task 1: Collect data (One batch per run)
    collect_data = BashOperator(
        task_id='collect_music_data',
        bash_command='python3 -u /app/collector/collector.py --once',
        retries=2,
        retry_delay=timedelta(minutes=5),
    )

    # Task 2: Analyze data with Spark
    analyze_task = BashOperator(
        task_id='analyze_with_spark',
        bash_command='python3 -u /app/collector/spark_processor.py',
    )

    collect_data >> analyze_task
