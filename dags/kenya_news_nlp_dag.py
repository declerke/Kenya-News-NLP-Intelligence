"""
Kenya News NLP Intelligence — Airflow 3.0 DAG

Pipeline:
  ingest_rss_feeds
      → run_sentiment_analysis
      → run_ner_extraction
      → run_topic_classification
      → run_dbt_models
      → refresh_dashboard_cache
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator

logger = logging.getLogger(__name__)

# Add /opt/airflow/src to PYTHONPATH so we can import our modules
sys.path.insert(0, "/opt/airflow/src")

# ─── DAG defaults ────────────────────────────────────────────────────────────
default_args = {
    "owner": "data_engineer",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(hours=2),
    "email_on_failure": False,
    "email_on_retry": False,
}

# ─── Task callables ───────────────────────────────────────────────────────────

def task_ingest_rss_feeds(**context):
    """Fetch all RSS feeds and upsert into raw_articles."""
    from ingest import run_ingestion

    result = run_ingestion()
    logger.info("Ingestion result: %s", result)
    return result


def task_run_sentiment_analysis(**context):
    """Run HuggingFace sentiment on unprocessed articles."""
    from sentiment import run_sentiment_analysis

    result = run_sentiment_analysis()
    logger.info("Sentiment result: %s", result)
    return result


def task_run_ner_extraction(**context):
    """Run spaCy NER on unprocessed articles."""
    from ner import run_ner_extraction

    result = run_ner_extraction()
    logger.info("NER result: %s", result)
    return result


def task_run_topic_classification(**context):
    """Run zero-shot topic classification on unprocessed articles."""
    from topics import run_topic_classification

    result = run_topic_classification()
    logger.info("Topics result: %s", result)
    return result


def task_run_dbt_models(**context):
    """Execute dbt run + dbt test against the analytics schema."""
    dbt_dir = Path("/opt/airflow/dbt")
    profiles_dir = dbt_dir

    env = os.environ.copy()
    env["DBT_DB_HOST"] = os.environ.get("DBT_DB_HOST", "postgres-news")
    env["DBT_DB_PORT"] = os.environ.get("DBT_DB_PORT", "5432")
    env["DBT_DB_NAME"] = os.environ.get("DBT_DB_NAME", "news_nlp")
    env["DBT_DB_USER"] = os.environ.get("DBT_DB_USER", "newsuser")
    env["DBT_DB_PASSWORD"] = os.environ.get("DBT_DB_PASSWORD", "newspassword")
    env["DBT_SCHEMA"] = os.environ.get("DBT_SCHEMA", "analytics")

    # dbt run
    run_cmd = [
        "dbt", "run",
        "--project-dir", str(dbt_dir),
        "--profiles-dir", str(profiles_dir),
        "--no-use-colors",
    ]
    logger.info("Running: %s", " ".join(run_cmd))
    run_result = subprocess.run(run_cmd, capture_output=True, text=True, env=env)
    logger.info("dbt run stdout:\n%s", run_result.stdout)
    if run_result.returncode != 0:
        logger.error("dbt run stderr:\n%s", run_result.stderr)
        raise RuntimeError(f"dbt run failed with exit code {run_result.returncode}")

    # dbt test
    test_cmd = [
        "dbt", "test",
        "--project-dir", str(dbt_dir),
        "--profiles-dir", str(profiles_dir),
        "--no-use-colors",
    ]
    logger.info("Running: %s", " ".join(test_cmd))
    test_result = subprocess.run(test_cmd, capture_output=True, text=True, env=env)
    logger.info("dbt test stdout:\n%s", test_result.stdout)
    if test_result.returncode != 0:
        logger.error("dbt test stderr:\n%s", test_result.stderr)
        raise RuntimeError(f"dbt test failed with exit code {test_result.returncode}")

    return {"dbt_run_rc": run_result.returncode, "dbt_test_rc": test_result.returncode}


def task_refresh_dashboard_cache(**context):
    """
    Touch a cache file so Streamlit knows fresh data is available.

    Streamlit's @st.cache_data TTL handles the actual refresh;
    this just writes a timestamp for the dashboard to display.
    """
    cache_dir = Path("/opt/airflow/dashboard_cache")
    cache_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.utcnow().isoformat()
    cache_file = cache_dir / "last_pipeline_run.txt"
    cache_file.write_text(ts)

    logger.info("Dashboard cache refreshed at %s", ts)
    return {"refreshed_at": ts}


# ─── DAG definition ───────────────────────────────────────────────────────────

with DAG(
    dag_id="kenya_news_nlp_pipeline",
    description="Daily Kenya news NLP pipeline: ingest → sentiment → NER → topics → dbt → cache",
    schedule="@daily",
    start_date=datetime(2025, 1, 1),
    catchup=False,
    default_args=default_args,
    max_active_runs=1,
    tags=["kenya", "nlp", "news", "pipeline"],
) as dag:

    ingest = PythonOperator(
        task_id="ingest_rss_feeds",
        python_callable=task_ingest_rss_feeds,
        do_xcom_push=False,
    )

    sentiment = PythonOperator(
        task_id="run_sentiment_analysis",
        python_callable=task_run_sentiment_analysis,
        do_xcom_push=False,
    )

    ner = PythonOperator(
        task_id="run_ner_extraction",
        python_callable=task_run_ner_extraction,
        do_xcom_push=False,
    )

    topics = PythonOperator(
        task_id="run_topic_classification",
        python_callable=task_run_topic_classification,
        do_xcom_push=False,
    )

    dbt_models = PythonOperator(
        task_id="run_dbt_models",
        python_callable=task_run_dbt_models,
        do_xcom_push=False,
    )

    cache_refresh = PythonOperator(
        task_id="refresh_dashboard_cache",
        python_callable=task_refresh_dashboard_cache,
        do_xcom_push=False,
    )

    # ─── Task dependencies ───────────────────────────────────────────────────
    # Sentiment, NER, and topics are independent — run in parallel after ingest
    ingest >> [sentiment, ner, topics] >> dbt_models >> cache_refresh
