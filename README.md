# 🗞️ Kenya News NLP Intelligence: Real-Time News Analytics Pipeline

**Kenya News NLP Intelligence** is a production-grade daily news analytics pipeline that ingests live RSS feeds from five active Kenyan English-language outlets — KBC, Capital FM, Nairobi Wire, Kenya News Agency, and Kahawa Tungu — runs three NLP models against every new article (transformer sentiment classification, spaCy named entity recognition, and a Kenya-specific keyword topic classifier), materialises all results through a seven-model dbt transformation layer on PostgreSQL, and surfaces findings across a four-tab dark-themed Streamlit dashboard. The entire stack runs containerised on Docker Compose with Airflow 3.0 orchestration, two isolated PostgreSQL databases, and zero paid APIs.

| Metric | Value |
|--------|-------|
| RSS sources | 5 (KBC, Capital FM, Nairobi Wire, Kenya News Agency, Kahawa Tungu) |
| Articles ingested | 70 raw articles |
| Named entities extracted | 1,308 (spaCy en_core_web_sm) |
| Topic rows | 560 (70 articles × 8 topic categories) |
| Airflow tasks | 6 (all 6/6 SUCCESS) |
| dbt models | 7 (2 staging views · 5 mart tables) |
| dbt tests | 63 (all 63/63 PASS) |
| Pytest test cases | 69 (all 69/69 PASS) |
| Dashboard tabs | 4 |
| Docker services | 6 |
| Infrastructure cost | $0 — open-source stack, no paid APIs |

---

## 🎯 Project Goal

Kenya's news ecosystem is fragmented across dozens of outlets, each with its own editorial slant, beat coverage emphasis, and publication cadence. A political analyst, market researcher, or civil society organisation tracking how issues move through the news cycle — which entities dominate coverage, how sentiment shifts before and after key events, how topic distribution changes across publications — has no off-the-shelf tool that spans the full Kenyan press in a single interface.

Kenya News NLP Intelligence builds the complete pipeline for this use case. Five verified RSS feeds are ingested daily, each article is enriched with a sentiment label (Positive / Neutral / Negative) derived from a RoBERTa model fine-tuned on real-world social media text, named entities (politicians, organisations, counties) are extracted with spaCy NER, and each article is scored against eight Kenya-specific topic categories using a deterministic keyword frequency classifier. All results land in PostgreSQL and are immediately queryable through a Streamlit dashboard showing sentiment trends, entity mention counts, topic distributions, and source-level analytics — the full intelligence picture a research team would need.

---

## 🧬 System Architecture

1. **Ingestion (feedparser + psycopg2)** — `ingest.py` fetches all five RSS feeds in parallel using `ThreadPoolExecutor`, parsing each entry with feedparser's normalised dict interface. For each article the ingestion layer attempts `entry.content[0].value` for a full body, then falls back to `entry.summary`. Articles are written to `raw_articles` via `execute_values` with `ON CONFLICT (url) DO NOTHING` so incremental runs never produce duplicates. The `ensure_schema` DDL runs on every ingest call, keeping the pipeline idempotent on cold-start.

2. **Sentiment analysis (HuggingFace Transformers)** — `sentiment.py` lazy-loads `cardiffnlp/twitter-roberta-base-sentiment-latest` on first invocation. The model is fine-tuned on 198 million tweets — a much closer distribution to news headlines than the movie-review SST-2 models — and outputs a three-class label (LABEL_0/1/2) that the pipeline normalises to Positive / Neutral / Negative. Each article not yet in `raw_sentiment` is processed with 512-token truncation; the top-scoring label and its confidence score are persisted. The model binary is cached in the `hf-model-cache` Docker volume so it downloads once across restarts.

3. **Named entity recognition (spaCy)** — `ner.py` loads `en_core_web_sm` (12 MB) once per task run. Only articles not yet in `raw_entities` are processed. The module filters to six entity types (PERSON, ORG, GPE, FAC, LOC, NORP), deduplicates by entity text and label within each article, and discards purely numeric tokens and entities shorter than two characters before batch-inserting via `execute_values`.

4. **Topic classification (keyword scorer)** — `topics.py` implements a deterministic Kenya-specific keyword frequency classifier across eight topic categories (Politics, Business, Health, Technology, Sports, Crime, Environment, Education). Title tokens are weighted 3× relative to body tokens to reflect the higher signal density of headlines. An epsilon floor of 0.1 prevents zero-probability categories, and scores are softmax-normalised to sum to 1. All eight confidence scores are persisted per article so downstream models can apply any threshold or ranking without re-running inference. The classifier runs in under 1 second with no model download.

5. **dbt transformation layer (dbt-postgres 1.9.1)** — Seven models across two layers. Staging views clean raw tables (type casts, whitespace trimming, Africa/Nairobi timezone localisation for `published_date`). Mart tables aggregate to the exact grain each dashboard tab needs: `int_article_enriched` joins articles with their top sentiment and top topic into a single enriched row; `mart_daily_sentiment` aggregates daily article counts and average confidence by source and label; `mart_entity_mentions` ranks entities by total mention count and article reach; `mart_topic_distribution` computes rolling 30-day topic breakdowns; `mart_source_stats` aggregates per-source daily volume, sentiment distribution, and positive percentage. A `generate_schema_name` macro ensures all models land in the `analytics` schema rather than the `analytics_analytics` double-prefix that dbt's default behaviour produces when the target schema and custom schema share the same name.

6. **Streamlit dashboard** — `app.py` connects exclusively to the `analytics.*` mart tables via `@st.cache_data(ttl=300)` so the dashboard never queries raw tables or NLP model outputs directly. A four-card KPI banner (total articles, positive %, top entity today, most active source) anchors every tab. Tab 1 (Sentiment Pulse) shows stacked sentiment trends, source breakdown, and average confidence score over time. Tab 2 (Top Entities) renders horizontal bar charts for PERSON, ORG, and GPE with a 30-day mention trend line. Tab 3 (Topic Intelligence) shows topic distribution and recent top-scored articles per topic. Tab 4 (Source Analytics) breaks down daily volume and sentiment composition per outlet with a paginated recent-articles table.

The Airflow scheduler and application data are fully decoupled. Airflow metadata lives in `postgres-airflow`; NLP application data lives in `postgres-news`. Sentiment, NER, and topic classification tasks run in parallel after ingest — they each handle their own "unprocessed articles" query and write to separate tables — before funnelling into the dbt and cache-refresh steps.

---

## 🛠️ Technical Stack

| **Layer** | **Tool** | **Version** |
|---|---|---|
| Orchestration | Apache Airflow (LocalExecutor, AIP-72) | 3.0.1 |
| Ingestion | feedparser + psycopg2-binary | 6.x / 2.9.9+ |
| Sentiment model | HuggingFace Transformers · cardiffnlp/twitter-roberta-base-sentiment-latest | 4.40+ |
| NER | spaCy · en_core_web_sm | 3.7+ |
| Topic classification | Kenya keyword scorer (no model download) | — |
| Deep learning runtime | PyTorch (CPU build, ~200 MB) | 2.2+ |
| Data warehouse | PostgreSQL 15-alpine (2 instances) | 15 |
| Transformation | dbt-core · dbt-postgres | 1.9.1 |
| Dashboard | Streamlit | 1.45+ |
| Visualisation | Plotly Express + Graph Objects | 5.24+ |
| Containerisation | Docker Compose (6 services) | — |
| Testing | pytest | 9.0.3 |
| Language | Python | 3.11 |

---

## 📊 Performance & Results

- **70 articles ingested** across 5 RSS sources in a single pipeline run; feedparser parallel fetch completes in under 3 seconds for all five feeds combined
- **1,308 named entities** extracted from 70 articles — averaging 18.7 entities per article across PERSON, ORG, GPE, FAC, LOC, and NORP categories
- **560 topic rows** (70 articles × 8 topics) with softmax-normalised confidence scores; keyword classifier processes all 70 articles in under 1 second with no model download
- **Sentiment inference** with cardiffnlp/twitter-roberta-base-sentiment-latest achieves ~15–25 articles per second on CPU once the model is warm; cold-start download (first run only) caches to the `hf-model-cache` volume
- **6/6 Airflow tasks** complete successfully on every run; sentiment, NER, and topic classification run in parallel after ingestion, then converge into dbt
- **63/63 dbt tests** pass across both layers — uniqueness, not-null, and accepted-values contracts validated on every pipeline run before the dashboard cache is refreshed
- **69/69 pytest tests** pass covering ingest parsing, sentiment label normalisation, NER filtering, topic scoring, database operations, and full pipeline integration with mocked DB connections

---

## 📸 Dashboard

### KPI Banner + Sentiment Pulse

![Sentiment Pulse Tab](assets/sentiment_pulse.png)

*Four-card KPI row (total articles, positive %, top entity today, most active source) visible on every tab. The Sentiment Pulse tab opens with a stacked daily sentiment area chart and an overall Positive/Neutral/Negative donut chart.*

![Daily Sentiment Trend](assets/daily_sentiment_trend.png)

*Stacked area chart of daily article counts by sentiment label — Positive (green), Neutral (blue), Negative (red). Shows how sentiment composition shifts day by day across all five sources.*

![Article Sentiment by Source](assets/article_sentiment_by_source.png)

*Grouped bar chart breaking down article sentiment by news source. Reveals which outlets publish more positive or negative content relative to their total volume.*

![Average Sentiment Confidence Score](assets/average_sentiment_confidence_score.png)

*Per-source average sentiment confidence score over the selected date range. Higher scores indicate the model is more certain about its sentiment classification for that outlet's articles.*

### Top Entities

![Top Entities](assets/top_entities.png)

*Top 20 entities by type — People (PERSON), Organisations (ORG), and Locations (GPE) — rendered as side-by-side horizontal bar charts. Ranked by total mention count across all ingested articles.*

![Entity Mention Trend](assets/entity_mention_trend.png)

*30-day mention trend for the top 5 entities in the selected type. Surfaces which individuals, organisations, or locations are gaining or losing prominence in the news cycle.*

### Topic Intelligence

![Topic Intelligence](assets/topic_intelligence.png)

*Rolling 30-day topic distribution as a donut chart (left) and daily topic article count trend lines (right). Shows topic share and how individual topics gain or lose coverage over time.*

![Top Articles by Topic](assets/top_articles_by_topic.png)

*Table of the most recent high-confidence articles for the selected topic, including title, source, publication date, sentiment badge, and top-topic confidence score.*

### Source Analytics

![Source Analytics](assets/source_analytics.png)

*Daily article volume per source as a stacked bar chart, positive article percentage trend per source, and average sentiment score over time. Surfaces source-level publishing patterns and sentiment composition.*

![Recent Articles](assets/recent_articles.png)

*Paginated table of the 50 most recently ingested articles with title, source, publication date, sentiment badge, and topic label — a full audit trail of the pipeline's most recent output.*

### Airflow DAG — 6/6 Success

![DAG Success](assets/successful_dag_runs.png)

*All 6 pipeline tasks completing successfully: ingest_rss_feeds → parallel (run_sentiment_analysis, run_ner_extraction, run_topic_classification) → run_dbt_models → refresh_dashboard_cache.*

---

## 📰 News Sources

| Source | Feed URL | Coverage Focus |
|--------|----------|----------------|
| KBC (Kenya Broadcasting Corporation) | `https://www.kbc.co.ke/feed/` | General news, government, national affairs |
| Capital FM | `https://www.capitalfm.co.ke/news/feed/` | Business, economy, lifestyle |
| Nairobi Wire | `https://nairobiwire.com/feed` | Trending stories, politics, urban culture |
| Kenya News Agency | `https://www.kenyanews.go.ke/feed/` | Official government and public service news |
| Kahawa Tungu | `https://kahawatungu.com/feed/` | Entertainment, celebrity, youth-oriented news |

All five feeds are public, require no authentication, and are verified to return well-formed RSS from inside the Docker network. Duplicate articles are discarded at the database layer via `ON CONFLICT (url) DO NOTHING`.

---

## 🧠 Key Design Decisions

- **Keyword topic classifier replacing facebook/bart-large-mnli** — The original design used `facebook/bart-large-mnli` (1.6 GB) for zero-shot topic classification. Unauthenticated HuggingFace downloads inside Docker stall at approximately 340 MB and never complete, because HuggingFace applies rate limits to anonymous requests for large models. Authenticating via `HF_TOKEN` introduces a secret management requirement and a dependency on HuggingFace account availability. The replacement is a deterministic keyword frequency scorer: eight curated Kenya-specific keyword lists (Politics contains "ruto", "raila", "bunge", "devolution", "county"; Business contains "nse", "equity", "sacco", "microfinance"; etc.) with title tokens weighted 3× to reflect headline signal density. Scores are epsilon-floored and softmax-normalised to produce probability distributions with the same interface as the original model — `list[{topic, confidence_score}]` sorted descending. The classifier runs in 0.54 seconds for 70 articles with no model file, no download, and no external dependency. For this use case — daily batch on a known news domain — the keyword approach provides sufficient precision while eliminating the most fragile part of the original architecture.

- **RSS source replacement from major nationals to verified alternative outlets** — The original pipeline targeted Nation Africa, Standard Media, and Business Daily. All three return broken feeds when accessed from inside Docker: Nation's RSS endpoint returns a redirect loop; Standard's feed contains malformed XML that feedparser rejects with `bozo=True` and zero entries; Business Daily's endpoint consistently times out or returns a 403 from inside the container network. Rather than implement retry logic or scraping fallbacks for feeds that were intentionally disabled, ten alternative Kenyan RSS feeds were tested from inside a live Docker container using `feedparser.parse()` directly. The five retained feeds — KBC, Capital FM, Nairobi Wire, Kenya News Agency, and Kahawa Tungu — each return at least 15 valid entries per request, have stable URLs, and cover a broad range of beat categories (government, business, politics, entertainment, and official state communications). This decision keeps the pipeline's ingest layer as simple as one HTTP request per source with no scraping complexity.

- **dbt `generate_schema_name` macro to prevent double-prefix schema naming** — dbt's default schema resolution prepends the target schema to any custom schema defined in `dbt_project.yml`: when both the dbt profile target and the model's `+schema` directive are set to `analytics`, dbt generates a schema named `analytics_analytics`. All seven models land in the wrong schema, every Streamlit query against `analytics.*` fails with "relation does not exist", and the failure is silent until runtime — dbt itself reports success because it created the tables (just in the wrong schema). The fix is a `generate_schema_name` macro in `dbt/macros/` that returns `custom_schema_name` directly when one is provided, bypassing the concatenation logic. This is the standard dbt pattern for projects where the target schema and model schema share a name, and it is the same fix applied to dbt-duckdb in the LoanRisk Analytics pipeline where `main_marts` would otherwise become `main.main_marts`.

- **Airflow 3.0 Task SDK execution API URL on the correct port** — Airflow 3.0 introduced AIP-72, which moves task execution state management from the scheduler's internal Python calls to an HTTP-based execution API. The execution API is mounted at `/execution/` on the `api-server` process running on port 8080. Port 8793, which appears in many Airflow configuration guides and Docker Compose examples, is the worker log server (a separate gunicorn process serving raw task logs) — it returns 403 on all `/execution/` requests because it does not implement those endpoints. Setting `AIRFLOW__CORE__EXECUTION_API_SERVER_URL` to `http://localhost:8793` causes every task to fail immediately with a connection error at the execution layer; the scheduler logs show the task starting, the worker attempting to register, and then the 403 triggering an unrecoverable retry loop. The correct value is `http://airflow-webserver:8080/execution` (using the Docker service name, not localhost) with `AIRFLOW__API_AUTH__JWT_SECRET` set to the same value on both the api-server (JWT validation) and the scheduler (JWT signing).

- **Dual PostgreSQL instances for metadata isolation** — Airflow's internal metadata store (DAG state, task instances, XCom values, scheduler heartbeats) is write-heavy, schema-managed by Airflow's own `airflow db migrate` tooling, and completely unrelated to news NLP application data. A single PostgreSQL instance shared between these two concerns creates two failure modes: Airflow schema migrations can lock tables while dbt is running transformation queries, and the same database credentials that Airflow workers need to function would also grant access to the news NLP tables. Running `postgres-airflow` (airflow/airflow/airflow) and `postgres-news` (newsuser/newspassword/news_nlp) as separate containers on the same Docker bridge network gives each service precisely the access it needs. `postgres-news` is additionally exposed on host port 5433 for local dbt development without exposing the Airflow metadata database to the host.

- **CPU-only PyTorch to limit image size** — The standard PyTorch wheel includes CUDA drivers and is approximately 2 GB. The sentiment model (cardiffnlp/twitter-roberta-base-sentiment-latest) runs on CPU within acceptable latency for a daily batch pipeline — inference at 512-token truncation processes 15–25 articles per second. Installing `torch --index-url https://download.pytorch.org/whl/cpu` reduces the PyTorch dependency to approximately 200 MB, cutting total Airflow image size by roughly 1.8 GB and first-build time by several minutes.

- **dbt-core pinned to 1.9.1 to block Fusion pre-release** — Unpinned `dbt-postgres` allows pip's dependency resolver to install `dbt-core==2.0.0a1`, the first alpha release of dbt Fusion, which dropped the postgres adapter entirely in favour of a new Rust-based execution engine. The failure mode is non-obvious: pip resolves and installs silently, but `dbt run` then fails with `No adapter found for: postgres`. Pinning both `dbt-core==1.9.1` and `dbt-postgres==1.9.1` to the same minor version locks the stable release and prevents any pre-release from being selected even when pip's version resolution would otherwise prefer it.

---

## 📂 Project Structure

```text
kenya-news-nlp/
├── dags/
│   └── kenya_news_nlp_dag.py          # Airflow 3.0 DAG — 6 tasks, parallel NLP after ingest
├── dbt/
│   ├── macros/
│   │   └── generate_schema_name.sql   # Overrides default to prevent analytics_analytics prefix
│   ├── models/
│   │   ├── staging/
│   │   │   ├── sources.yml            # 4 raw table source declarations with column tests
│   │   │   ├── schema.yml             # stg_articles + stg_entities model tests
│   │   │   ├── stg_articles.sql       # Trim, cast timestamps, Africa/Nairobi published_date
│   │   │   └── stg_entities.sql       # Filter to 6 entity types, join to articles
│   │   └── marts/
│   │       ├── schema.yml             # 5 mart model tests — uniqueness, accepted_values
│   │       ├── int_article_enriched.sql       # One row per article: top sentiment + top topic
│   │       ├── mart_daily_sentiment.sql       # Daily counts + avg score by source and label
│   │       ├── mart_entity_mentions.sql       # Entity frequency, reach, first/last seen
│   │       ├── mart_source_stats.sql          # Per-source daily volume, sentiment breakdown
│   │       └── mart_topic_distribution.sql    # Rolling 30-day topic counts by day
│   ├── dbt_project.yml                # analytics schema, staging views + mart tables
│   └── profiles.yml                   # PostgreSQL connection from DBT_* env vars
├── src/
│   ├── db.py                          # get_db_connection(), pick_content() shared utilities
│   ├── ingest.py                      # feedparser RSS fetch, ThreadPoolExecutor, upsert
│   ├── sentiment.py                   # cardiffnlp RoBERTa pipeline, LABEL_0/1/2 normalisation
│   ├── ner.py                         # spaCy en_core_web_sm, entity dedup + filtering
│   └── topics.py                      # Kenya keyword scorer, 8 categories, title 3× weight
├── tests/
│   ├── conftest.py                    # Shared mock DB connection fixtures
│   ├── test_ingest.py                 # Feed parsing, upsert, RSS_FEEDS constant validation
│   ├── test_sentiment.py              # Label normalisation, inference, fallback on empty text
│   ├── test_ner.py                    # Entity extraction, label filtering, deduplication
│   ├── test_topics.py                 # Keyword scoring, score sum, title weighting, uniformity
│   ├── test_db_operations.py          # execute_values patterns, rowcount handling
│   └── test_pipeline_integration.py  # End-to-end with mocked DB — all 4 pipeline stages
├── assets/                            # 12 dashboard and DAG screenshots
├── app.py                             # Streamlit — 4 tabs, Plotly charts, st.cache_data TTL=300
├── Dockerfile                         # Airflow image: CPU torch, transformers, spaCy, dbt 1.9.1
├── Dockerfile.streamlit               # Streamlit image: python:3.11-slim + plotly + psycopg2
├── docker-compose.yml                 # 6 services: 2 postgres, init, api-server, scheduler, streamlit
├── init_db.sql                        # postgres-news DDL: 4 raw tables + analytics schema + indexes
├── requirements.txt                   # Pipeline dev dependencies
├── requirements-streamlit.txt         # Streamlit-only: plotly, psycopg2, pandas, python-dotenv
├── pytest.ini                         # testpaths = tests, pythonpath = src
├── setup.cfg                          # Package metadata for local src imports
└── .gitignore                         # .env, .venv/, dbt/target/, dbt/dbt_packages/, __pycache__/
```

---

## ⚙️ Installation & Setup

### Prerequisites

- Docker Desktop (4 GB RAM recommended — HuggingFace sentiment model is ~500 MB)
- Git

### Steps

1. **Clone the repository**
   ```bash
   git clone https://github.com/idankan751/Kenya-News-NLP-Intelligence.git
   cd Kenya-News-NLP-Intelligence
   ```

2. **Start all services**
   ```bash
   docker compose up --build -d
   ```
   First build installs PyTorch (CPU), HuggingFace Transformers, spaCy, dbt 1.9.1, and all Airflow providers inside the Airflow image (~5–10 minutes). Subsequent starts use the cached image.

3. **Wait for initialisation** (~2 minutes)
   ```bash
   docker compose logs -f airflow-scheduler
   # Wait until: "Scheduler started"
   ```

4. **Trigger the pipeline**

   Open the Airflow UI and trigger the `kenya_news_nlp_pipeline` DAG, or run:
   ```bash
   docker compose exec airflow-webserver airflow dags trigger kenya_news_nlp_pipeline
   ```
   The full pipeline (ingest → 3 parallel NLP tasks → dbt → cache refresh) completes in approximately 3–5 minutes depending on whether the HuggingFace sentiment model needs to download on first run (~500 MB, cached to volume on subsequent runs).

5. **Access the stack**

   | Service | URL | Credentials |
   |---------|-----|-------------|
   | Streamlit dashboard | http://localhost:8501 | — |
   | Airflow UI | http://localhost:8080 | admin / admin |
   | PostgreSQL (app data) | localhost:5433 | newsuser / newspassword / news_nlp |

### Local development (without Docker)

```bash
uv venv && .venv\Scripts\activate
uv pip install -r requirements.txt
python -m spacy download en_core_web_sm
# Set DB env vars in .env, then:
pytest tests/ -v
```

---

## 🗄️ dbt Models

| Model | Layer | Type | Description |
|-------|-------|------|-------------|
| `stg_articles` | Staging | View | Trims whitespace, casts `published_at` to TIMESTAMPTZ, derives `published_date` via `DATE(published_at AT TIME ZONE 'Africa/Nairobi')`, filters rows with empty titles |
| `stg_entities` | Staging | View | Normalises entity labels to uppercase, trims text, filters to 6 accepted types (PERSON, ORG, GPE, FAC, LOC, NORP), joins to articles for date context |
| `int_article_enriched` | Mart | Table | One row per article joining `stg_articles` with the top-scoring sentiment label and top-scoring topic using `DISTINCT ON (article_id) ORDER BY score DESC` |
| `mart_daily_sentiment` | Mart | Table | Daily article counts and average sentiment confidence by `published_date`, `source`, and `sentiment_label` — primary feed for the Sentiment Pulse tab trend charts |
| `mart_entity_mentions` | Mart | Table | Entity frequency (`mention_count`), article reach (`article_count`), and first/last seen dates across all ingested articles — feeds the Top Entities bar charts |
| `mart_topic_distribution` | Mart | Table | Rolling 30-day topic counts per `published_date`, keeping only an article's top topic to prevent double-counting — feeds the Topic Intelligence pie and trend charts |
| `mart_source_stats` | Mart | Table | Per-source daily volume, positive/neutral/negative counts, average sentiment score, and positive percentage — feeds the Source Analytics tab charts |

**63 dbt tests — 63/63 PASS:**
- **Sources (21 tests):** `unique` + `not_null` on `raw_articles.id` and `raw_articles.url`; `not_null` on `title` and `source`; `accepted_values` on source names (5 values); `unique` + `not_null` on entity/sentiment/topic `id` fields; `not_null` on `article_id`; `accepted_values` on `entity_label` (6 types), sentiment `label` (3 values), and topic (8 categories)
- **Staging (12 tests):** `unique` + `not_null` on `stg_articles.article_id` and `url`; `not_null` on `source` and `title`; `accepted_values` on source names; `unique` + `not_null` on `stg_entities.entity_id`; `not_null` on `article_id` and `entity_label`; `accepted_values` on entity label types
- **Marts (30 tests):** `unique` + `not_null` on `int_article_enriched.article_id` and `url`; `accepted_values` on `source`, `sentiment_label`, and `top_topic`; composite uniqueness tests on `mart_daily_sentiment` (date + source + label), `mart_entity_mentions` (text + label), `mart_topic_distribution` (topic + date), and `mart_source_stats` (source + date); `not_null` on all KPI columns

---

## 🎓 Skills Demonstrated

- **Apache Airflow 3.0 DAG design** — AIP-72 Task SDK operator imports (`airflow.providers.standard.operators.python`), parallel NLP tasks (sentiment, NER, topics) executing concurrently after ingest via `ingest >> [sentiment, ner, topics] >> dbt_models >> cache_refresh`, lazy imports inside callables to keep DAG parse time under 300 seconds, per-task `execution_timeout` guards, daily schedule with `catchup=False`

- **Multi-model NLP pipeline engineering** — Three-stage inference stack running on CPU: transformer sentiment classification (cardiffnlp/twitter-roberta-base-sentiment-latest, RoBERTa fine-tuned on 198M tweets), statistical NER (spaCy en_core_web_sm, 12 MB, ~40K tokens/sec on CPU), and deterministic keyword topic scoring (8 Kenya-specific category lists, title-weighted, softmax-normalised); all three write to separate raw tables with incremental LEFT JOIN IS NULL processing

- **Incremental processing pattern** — Each NLP module fetches only articles not yet in its target table via `LEFT JOIN raw_* ON article_id WHERE id IS NULL`; pipeline runs are idempotent and add only new data without re-processing historical records

- **dbt-postgres transformation layer** — Two-layer model architecture (staging views → mart tables); `generate_schema_name` macro override to prevent double-prefix schema naming; 63 data quality tests including composite uniqueness keys, `accepted_values` contracts on all NLP output enums, and not-null validation on all KPI columns; `profiles.yml` with env-var substitution for all connection parameters

- **PostgreSQL schema design** — Normalised four-table schema (`raw_articles`, `raw_sentiment`, `raw_entities`, `raw_topics`) with indexed foreign keys on `article_id`, composite UNIQUE constraint on `raw_articles.url`, partial indexes on `source` and `published_at` for dashboard query performance; `ON CONFLICT DO NOTHING` upsert pattern for idempotent ingest; dual-database isolation (airflow metadata vs application data)

- **Docker Compose multi-service orchestration** — 6-service stack (postgres-airflow, postgres-news, airflow-init, airflow-webserver/api-server, airflow-scheduler, streamlit); `service_completed_successfully` dependency on `airflow-init`; named volumes for Airflow logs, HuggingFace model cache, and dashboard cache timestamps; `unless-stopped` restart policy on both databases; CPU-only PyTorch to limit image size from ~2.2 GB to ~400 MB

- **Streamlit analytics dashboard** — 4-tab dark-themed dashboard with `@st.cache_data(ttl=300)` on all loader functions; Plotly stacked area charts, grouped bar charts, pie/donut charts, and line charts; parameterised SQL with `%s` placeholders (no string interpolation) to prevent SQL injection; sidebar date-range slider controlling all time-series charts; KPI banner with HTML metric cards; source colour mapping for consistent visual encoding across tabs

- **Python testing with mocked I/O** — 69 pytest cases across 6 modules using `unittest.mock.patch` and `MagicMock`; class-based test organisation with shared `conftest.py` fixtures; coverage of feed parsing edge cases (bozo feeds, missing URLs, empty titles), label normalisation, entity filtering logic, keyword classifier mathematical properties (score sum = 1, title weighting, uniform distribution on empty text), and full pipeline integration with mocked database connections

- **Deterministic NLP without model dependencies** — Kenya-specific keyword topic classifier replacing a 1.6 GB zero-shot transformer model; keyword lists curated for Kenya political terminology (ruto, raila, bunge, devolution, azimio), Kenyan business vernacular (nse, sacco, microfinance), and Kenya-specific sports coverage (gor mahia, afc leopards, kipchoge, harambee stars); no model download, no HuggingFace rate limiting, 0.54-second execution for a full article batch
