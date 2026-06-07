"""
Kenya News NLP Intelligence — Streamlit Dashboard
Dark-themed 4-tab analytics dashboard backed by PostgreSQL.

Tabs:
  1. Sentiment Pulse    — daily sentiment trends + breakdown by source
  2. Top Entities       — people, orgs, locations bar charts + trend
  3. Topic Intelligence — topic distribution + trend + top articles
  4. Source Analytics   — volume + sentiment per source + recent articles
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import psycopg2
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# ─── Page config ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Kenya News NLP Intelligence",
    page_icon="🗞️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── Dark theme CSS ───────────────────────────────────────────────────────────
st.markdown(
    """
    <style>
        :root {
            --bg-main: #0d1117;
            --bg-card: #161b22;
            --bg-input: #21262d;
            --border: #30363d;
            --text-primary: #e6edf3;
            --text-secondary: #8b949e;
            --accent-green: #3fb950;
            --accent-blue: #58a6ff;
            --accent-orange: #d29922;
            --accent-red: #f85149;
            --accent-purple: #bc8cff;
        }
        .stApp { background-color: var(--bg-main); color: var(--text-primary); }
        .block-container { padding-top: 1rem; }
        .metric-card {
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 8px;
            padding: 1rem 1.25rem;
            text-align: center;
        }
        .metric-card h3 { font-size: 2rem; margin: 0; color: var(--accent-blue); }
        .metric-card p  { font-size: 0.85rem; margin: 0.25rem 0 0; color: var(--text-secondary); }
        .sentiment-badge-Positive { background: #1b4332; color: #3fb950; padding: 2px 8px; border-radius: 12px; font-size: 0.78rem; }
        .sentiment-badge-Neutral  { background: #1c2a3a; color: #58a6ff; padding: 2px 8px; border-radius: 12px; font-size: 0.78rem; }
        .sentiment-badge-Negative { background: #3b1219; color: #f85149; padding: 2px 8px; border-radius: 12px; font-size: 0.78rem; }
        .stTabs [data-baseweb="tab"] { font-size: 0.9rem; color: var(--text-secondary); }
        .stTabs [aria-selected="true"] { color: var(--accent-blue) !important; }
        footer { visibility: hidden; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ─── Colour palettes ─────────────────────────────────────────────────────────
SENTIMENT_COLOURS = {
    "Positive": "#3fb950",
    "Neutral": "#58a6ff",
    "Negative": "#f85149",
}

TOPIC_COLOURS = {
    "Politics": "#bc8cff",
    "Business": "#58a6ff",
    "Health": "#3fb950",
    "Technology": "#d29922",
    "Sports": "#f78166",
    "Crime": "#f85149",
    "Environment": "#56d364",
    "Education": "#79c0ff",
}

SOURCE_COLOURS = {
    "KBC": "#58a6ff",
    "Capital FM": "#3fb950",
    "Nairobi Wire": "#d29922",
    "Kenya News Agency": "#bc8cff",
    "Kahawa Tungu": "#f78166",
}

PLOTLY_LAYOUT = dict(
    paper_bgcolor="#161b22",
    plot_bgcolor="#0d1117",
    font=dict(color="#e6edf3", family="Inter, sans-serif"),
    xaxis=dict(gridcolor="#21262d", linecolor="#30363d", tickcolor="#8b949e"),
    yaxis=dict(gridcolor="#21262d", linecolor="#30363d", tickcolor="#8b949e"),
    legend=dict(bgcolor="#161b22", bordercolor="#30363d", borderwidth=1),
    margin=dict(l=16, r=16, t=40, b=16),
)


def apply_layout(fig: go.Figure, **overrides) -> go.Figure:
    layout = {**PLOTLY_LAYOUT, **overrides}
    fig.update_layout(**layout)
    return fig


# ─── DB connection ────────────────────────────────────────────────────────────

def _get_conn() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host=os.environ.get("APP_DB_HOST", "localhost"),
        port=int(os.environ.get("APP_DB_PORT", 5432)),
        dbname=os.environ.get("APP_DB_NAME", "news_nlp"),
        user=os.environ.get("APP_DB_USER", "newsuser"),
        password=os.environ.get("APP_DB_PASSWORD", "newspassword"),
    )


def _run_query(sql: str, params=None) -> pd.DataFrame:
    """Execute a SQL query and return a DataFrame. Returns empty DF on error."""
    try:
        conn = _get_conn()
        df = pd.read_sql_query(sql, conn, params=params)
        conn.close()
        return df
    except Exception as exc:
        st.error(f"Database error: {exc}")
        return pd.DataFrame()


# ─── Cached data loaders ──────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def load_daily_sentiment(days: int = 30) -> pd.DataFrame:
    sql = """
        SELECT published_date, source, sentiment_label, article_count, avg_sentiment_score
        FROM analytics.mart_daily_sentiment
        WHERE published_date >= CURRENT_DATE - INTERVAL '%s days'
        ORDER BY published_date
    """
    df = _run_query(sql, params=(days,))
    if not df.empty and "published_date" in df.columns:
        df["published_date"] = pd.to_datetime(df["published_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_entity_mentions(label: str = "PERSON", top_n: int = 20) -> pd.DataFrame:
    sql = """
        SELECT entity_text, entity_label, mention_count, article_count, last_seen_date, first_seen_date
        FROM analytics.mart_entity_mentions
        WHERE entity_label = %s
        ORDER BY mention_count DESC
        LIMIT %s
    """
    return _run_query(sql, params=(label, top_n))


@st.cache_data(ttl=300, show_spinner=False)
def load_entity_trend(label: str = "PERSON", top_n: int = 5) -> pd.DataFrame:
    sql = """
        WITH top_entities AS (
            SELECT entity_text
            FROM analytics.mart_entity_mentions
            WHERE entity_label = %s
            ORDER BY mention_count DESC
            LIMIT %s
        ),
        daily_counts AS (
            SELECT
                DATE(a.published_at AT TIME ZONE 'Africa/Nairobi') AS published_date,
                e.entity_text,
                COUNT(*) AS mentions
            FROM public.raw_entities e
            INNER JOIN public.raw_articles a ON a.id = e.article_id
            WHERE e.entity_label = %s
              AND a.published_at >= CURRENT_DATE - INTERVAL '30 days'
            GROUP BY 1, 2
        )
        SELECT dc.*
        FROM daily_counts dc
        INNER JOIN top_entities te ON te.entity_text = dc.entity_text
        ORDER BY dc.published_date
    """
    df = _run_query(sql, params=(label, top_n, label))
    if not df.empty and "published_date" in df.columns:
        df["published_date"] = pd.to_datetime(df["published_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_topic_distribution() -> pd.DataFrame:
    sql = """
        SELECT topic, SUM(article_count) AS total_articles, AVG(avg_confidence) AS avg_confidence
        FROM analytics.mart_topic_distribution
        GROUP BY topic
        ORDER BY total_articles DESC
    """
    return _run_query(sql)


@st.cache_data(ttl=300, show_spinner=False)
def load_topic_trend(days: int = 30) -> pd.DataFrame:
    sql = """
        SELECT published_date, topic, article_count
        FROM analytics.mart_topic_distribution
        WHERE published_date >= CURRENT_DATE - INTERVAL '%s days'
        ORDER BY published_date, topic
    """
    df = _run_query(sql, params=(days,))
    if not df.empty and "published_date" in df.columns:
        df["published_date"] = pd.to_datetime(df["published_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_top_articles_by_topic(topic: str, limit: int = 10) -> pd.DataFrame:
    sql = """
        SELECT title, source, published_date, sentiment_label, url, top_topic_confidence
        FROM analytics.int_article_enriched
        WHERE top_topic = %s
        ORDER BY published_date DESC, top_topic_confidence DESC
        LIMIT %s
    """
    df = _run_query(sql, params=(topic, limit))
    if not df.empty and "published_date" in df.columns:
        df["published_date"] = pd.to_datetime(df["published_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_source_stats(days: int = 30) -> pd.DataFrame:
    sql = """
        SELECT source, published_date, total_articles, positive_count, neutral_count,
               negative_count, avg_sentiment_score, positive_pct
        FROM analytics.mart_source_stats
        WHERE published_date >= CURRENT_DATE - INTERVAL '%s days'
        ORDER BY published_date, source
    """
    df = _run_query(sql, params=(days,))
    if not df.empty and "published_date" in df.columns:
        df["published_date"] = pd.to_datetime(df["published_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_recent_articles(limit: int = 50) -> pd.DataFrame:
    sql = """
        SELECT title, source, published_date, sentiment_label, top_topic, url
        FROM analytics.int_article_enriched
        ORDER BY published_date DESC NULLS LAST, scraped_at DESC
        LIMIT %s
    """
    df = _run_query(sql, params=(limit,))
    if not df.empty and "published_date" in df.columns:
        df["published_date"] = pd.to_datetime(df["published_date"])
    return df


@st.cache_data(ttl=300, show_spinner=False)
def load_kpi_summary() -> dict:
    sql = """
        SELECT
            COUNT(*)                                                AS total_articles,
            COUNT(DISTINCT source)                                  AS source_count,
            COUNT(*) FILTER (WHERE published_date >= CURRENT_DATE - 1) AS articles_today,
            COUNT(*) FILTER (WHERE sentiment_label = 'Positive')   AS positive_total,
            COUNT(*) FILTER (WHERE sentiment_label = 'Negative')   AS negative_total,
            COUNT(*) FILTER (WHERE sentiment_label = 'Neutral')    AS neutral_total
        FROM analytics.int_article_enriched
    """
    df = _run_query(sql)
    if df.empty:
        return {
            "total_articles": 0, "source_count": 0, "articles_today": 0,
            "positive_total": 0, "negative_total": 0, "neutral_total": 0,
        }
    return df.iloc[0].to_dict()


@st.cache_data(ttl=300, show_spinner=False)
def load_top_entity_today() -> str:
    """Return the most-mentioned entity (any type) from articles published today."""
    sql = """
        SELECT e.entity_text, COUNT(*) AS cnt
        FROM public.raw_entities e
        INNER JOIN public.raw_articles a ON a.id = e.article_id
        WHERE a.published_at >= CURRENT_DATE
          AND e.entity_label IN ('PERSON', 'ORG', 'GPE')
        GROUP BY e.entity_text
        ORDER BY cnt DESC
        LIMIT 1
    """
    df = _run_query(sql)
    if df.empty:
        return "—"
    return str(df.iloc[0]["entity_text"])


@st.cache_data(ttl=300, show_spinner=False)
def load_most_active_source_today() -> str:
    """Return the source with the most articles published today."""
    sql = """
        SELECT source, COUNT(*) AS cnt
        FROM public.raw_articles
        WHERE published_at >= CURRENT_DATE
        GROUP BY source
        ORDER BY cnt DESC
        LIMIT 1
    """
    df = _run_query(sql)
    if df.empty:
        return "—"
    return str(df.iloc[0]["source"])


# ─── Sidebar ──────────────────────────────────────────────────────────────────

def render_sidebar() -> dict:
    st.sidebar.image(
        "https://upload.wikimedia.org/wikipedia/commons/4/49/Flag_of_Kenya.svg",
        width=60,
    )
    st.sidebar.title("Kenya News NLP")
    st.sidebar.markdown("---")

    days = st.sidebar.slider("Date range (days)", min_value=7, max_value=90, value=30, step=7)
    st.sidebar.markdown("---")

    # Last pipeline run
    cache_dir = Path(os.environ.get("DASHBOARD_CACHE_DIR", "dashboard_cache"))
    cache_file = cache_dir / "last_pipeline_run.txt"
    if cache_file.exists():
        last_run = cache_file.read_text().strip()
        st.sidebar.caption(f"Last pipeline run:  \n`{last_run}`")
    else:
        st.sidebar.caption("Pipeline not yet run")

    st.sidebar.markdown("---")
    st.sidebar.caption("Stack: RSS → HuggingFace + spaCy → PostgreSQL → dbt → Streamlit")

    return {"days": days}


# ─── Executive summary banner ─────────────────────────────────────────────────

def render_executive_summary(kpi: dict, top_entity: str, most_active_source: str) -> None:
    """4-card KPI banner — the first visible element on the dashboard."""
    total = int(kpi.get("total_articles", 0))
    pos = int(kpi.get("positive_total", 0))

    pos_pct = f"+{round(100 * pos / total, 1)}%" if total else "—"

    with st.container():
        cols = st.columns(4)
        cards = [
            (str(total), "Total Articles Ingested", "var(--accent-blue)"),
            (pos_pct, "Positive %", "var(--accent-green)"),
            (top_entity, "Top Entity Today", "var(--accent-purple)"),
            (most_active_source, "Most Active Source", "var(--accent-orange)"),
        ]
        for col, (val, label, colour) in zip(cols, cards):
            col.markdown(
                f"""
                <div class="metric-card">
                    <h3 style="color:{colour};">{val}</h3>
                    <p>{label}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
    st.markdown("<br>", unsafe_allow_html=True)


# ─── Tab 1: Sentiment Pulse ───────────────────────────────────────────────────

def render_sentiment_pulse(days: int) -> None:
    st.subheader("Sentiment Pulse")
    df = load_daily_sentiment(days)

    if df.empty:
        st.info("No sentiment data available yet. Run the pipeline first.")
        return

    # Aggregate across sources for the overall trend
    overall = (
        df.groupby(["published_date", "sentiment_label"])["article_count"]
        .sum()
        .reset_index()
    )
    pivot = overall.pivot(index="published_date", columns="sentiment_label", values="article_count").fillna(0).reset_index()
    for col in ["Positive", "Neutral", "Negative"]:
        if col not in pivot.columns:
            pivot[col] = 0

    col1, col2 = st.columns([2, 1])

    with col1:
        st.markdown("#### Daily Sentiment Trend")
        fig = go.Figure()
        for label in ["Positive", "Neutral", "Negative"]:
            fig.add_trace(go.Scatter(
                x=pivot["published_date"],
                y=pivot[label],
                name=label,
                mode="lines",
                stackgroup="one",
                line=dict(width=0),
                fillcolor=SENTIMENT_COLOURS[label],
            ))
        apply_layout(fig, title="Stacked Daily Article Count by Sentiment")
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.markdown("#### Overall Breakdown")
        totals = overall.groupby("sentiment_label")["article_count"].sum().reset_index()
        fig2 = px.pie(
            totals,
            values="article_count",
            names="sentiment_label",
            color="sentiment_label",
            color_discrete_map=SENTIMENT_COLOURS,
            hole=0.55,
        )
        apply_layout(fig2)
        fig2.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(fig2, use_container_width=True)

    st.markdown("#### Sentiment Breakdown by News Source")
    src_agg = (
        df.groupby(["source", "sentiment_label"])["article_count"]
        .sum()
        .reset_index()
    )
    fig3 = px.bar(
        src_agg,
        x="source",
        y="article_count",
        color="sentiment_label",
        barmode="group",
        color_discrete_map=SENTIMENT_COLOURS,
        labels={"article_count": "Articles", "source": "Source"},
    )
    apply_layout(fig3, title="Article Sentiment by Source")
    st.plotly_chart(fig3, use_container_width=True)

    st.markdown("#### Average Sentiment Score Trend")
    avg_df = (
        df.groupby(["published_date", "source"])["avg_sentiment_score"]
        .mean()
        .reset_index()
    )
    fig4 = px.line(
        avg_df,
        x="published_date",
        y="avg_sentiment_score",
        color="source",
        color_discrete_map=SOURCE_COLOURS,
        labels={"avg_sentiment_score": "Avg Score", "published_date": "Date"},
    )
    apply_layout(fig4, title="Average Sentiment Confidence Score Over Time")
    st.plotly_chart(fig4, use_container_width=True)


# ─── Tab 2: Top Entities ──────────────────────────────────────────────────────

def render_top_entities() -> None:
    st.subheader("Top Entities")

    label_map = {"People (PERSON)": "PERSON", "Organisations (ORG)": "ORG", "Locations (GPE)": "GPE"}
    col_tabs = st.columns(3)

    for idx, (display_name, label_code) in enumerate(label_map.items()):
        df = load_entity_mentions(label_code, top_n=20)
        with col_tabs[idx]:
            st.markdown(f"#### Top 20 {display_name}")
            if df.empty:
                st.info(f"No {display_name} data yet.")
                continue
            fig = px.bar(
                df.head(20),
                x="mention_count",
                y="entity_text",
                orientation="h",
                labels={"mention_count": "Mentions", "entity_text": ""},
                color_discrete_sequence=["#58a6ff"],
            )
            apply_layout(fig, height=500)
            fig.update_yaxes(autorange="reversed")
            st.plotly_chart(fig, use_container_width=True)

    st.markdown("---")
    st.markdown("#### Entity Mention Trend (Last 30 Days)")

    trend_label = st.selectbox(
        "Entity type",
        options=["PERSON", "ORG", "GPE"],
        key="entity_trend_label",
    )
    trend_df = load_entity_trend(trend_label, top_n=5)
    if trend_df.empty:
        st.info("No trend data available yet.")
        return

    fig5 = px.line(
        trend_df,
        x="published_date",
        y="mentions",
        color="entity_text",
        labels={"mentions": "Mentions", "published_date": "Date", "entity_text": "Entity"},
    )
    apply_layout(fig5, title=f"Top 5 {trend_label} Entities — Daily Mentions")
    st.plotly_chart(fig5, use_container_width=True)


# ─── Tab 3: Topic Intelligence ────────────────────────────────────────────────

def render_topic_intelligence() -> None:
    st.subheader("Topic Intelligence")

    dist_df = load_topic_distribution()
    trend_df = load_topic_trend(30)

    col1, col2 = st.columns([1, 2])

    with col1:
        st.markdown("#### Overall Topic Distribution")
        if not dist_df.empty:
            fig = px.pie(
                dist_df,
                values="total_articles",
                names="topic",
                color="topic",
                color_discrete_map=TOPIC_COLOURS,
                hole=0.5,
            )
            apply_layout(fig)
            fig.update_traces(textposition="inside", textinfo="percent+label")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No topic data available yet.")

    with col2:
        st.markdown("#### Topic Trend (Last 30 Days)")
        if not trend_df.empty:
            fig2 = px.line(
                trend_df,
                x="published_date",
                y="article_count",
                color="topic",
                color_discrete_map=TOPIC_COLOURS,
                labels={"article_count": "Articles", "published_date": "Date"},
            )
            apply_layout(fig2, title="Daily Article Count per Topic")
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("No trend data available yet.")

    st.markdown("---")
    st.markdown("#### Top Articles by Topic")
    selected_topic = st.selectbox(
        "Select topic",
        options=[
            "Politics", "Business", "Health", "Technology",
            "Sports", "Crime", "Environment", "Education",
        ],
        key="topic_selector",
    )
    articles_df = load_top_articles_by_topic(selected_topic, limit=10)
    if articles_df.empty:
        st.info(f"No articles found for topic: {selected_topic}")
        return

    for _, row in articles_df.iterrows():
        sentiment = row.get("sentiment_label", "Neutral")
        badge_class = f"sentiment-badge-{sentiment}"
        date_str = str(row.get("published_date", ""))[:10] if row.get("published_date") else "—"
        confidence = f"{row.get('top_topic_confidence', 0):.1%}"
        st.markdown(
            f"""
            <div style="background:#161b22;border:1px solid #30363d;border-radius:8px;
                        padding:0.75rem 1rem;margin-bottom:0.5rem;">
                <a href="{row['url']}" target="_blank" style="color:#58a6ff;font-weight:600;
                   text-decoration:none;">{row['title']}</a>
                <div style="margin-top:0.4rem;color:#8b949e;font-size:0.82rem;">
                    {row['source']} &nbsp;·&nbsp; {date_str} &nbsp;·&nbsp;
                    <span class="{badge_class}">{sentiment}</span>
                    &nbsp;·&nbsp; Topic confidence: {confidence}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


# ─── Tab 4: Source Analytics ──────────────────────────────────────────────────

def render_source_analytics(days: int) -> None:
    st.subheader("Source Analytics")

    src_df = load_source_stats(days)
    recent_df = load_recent_articles(limit=50)

    if src_df.empty:
        st.info("No source analytics data yet.")
    else:
        col1, col2 = st.columns(2)

        with col1:
            st.markdown("#### Article Volume by Source Over Time")
            fig = px.bar(
                src_df,
                x="published_date",
                y="total_articles",
                color="source",
                barmode="stack",
                color_discrete_map=SOURCE_COLOURS,
                labels={"total_articles": "Articles", "published_date": "Date"},
            )
            apply_layout(fig)
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            st.markdown("#### Average Sentiment Score per Source")
            fig2 = px.line(
                src_df,
                x="published_date",
                y="avg_sentiment_score",
                color="source",
                color_discrete_map=SOURCE_COLOURS,
                labels={"avg_sentiment_score": "Avg Sentiment Score", "published_date": "Date"},
            )
            apply_layout(fig2)
            st.plotly_chart(fig2, use_container_width=True)

        st.markdown("#### Positive Article % by Source")
        fig3 = px.line(
            src_df,
            x="published_date",
            y="positive_pct",
            color="source",
            color_discrete_map=SOURCE_COLOURS,
            labels={"positive_pct": "Positive %", "published_date": "Date"},
        )
        apply_layout(fig3)
        fig3.add_hline(y=50, line_dash="dot", line_color="#8b949e", annotation_text="50% baseline")
        st.plotly_chart(fig3, use_container_width=True)

    st.markdown("---")
    st.markdown("#### Recent Articles")

    if not recent_df.empty:
        for _, row in recent_df.iterrows():
            sentiment = row.get("sentiment_label", "Neutral")
            badge_class = f"sentiment-badge-{sentiment}"
            topic = row.get("top_topic", "—")
            date_str = str(row.get("published_date", ""))[:10] if row.get("published_date") else "—"
            source_colour = SOURCE_COLOURS.get(row["source"], "#58a6ff")
            st.markdown(
                f"""
                <div style="background:#161b22;border:1px solid #30363d;border-radius:8px;
                            padding:0.65rem 1rem;margin-bottom:0.4rem;display:flex;
                            justify-content:space-between;align-items:flex-start;gap:1rem;">
                    <div style="flex:1;min-width:0;">
                        <a href="{row['url']}" target="_blank"
                           style="color:#e6edf3;text-decoration:none;font-size:0.9rem;">{row['title']}</a>
                    </div>
                    <div style="white-space:nowrap;font-size:0.8rem;color:#8b949e;text-align:right;">
                        <span style="color:{source_colour};font-weight:600;">{row['source']}</span>
                        &nbsp;·&nbsp; {date_str} &nbsp;·&nbsp;
                        <span class="{badge_class}">{sentiment}</span>
                        &nbsp;·&nbsp; {topic}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    else:
        st.info("No articles available yet.")


# ─── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    params = render_sidebar()
    days = params["days"]

    st.title("🗞️ Kenya News NLP Intelligence")
    st.caption(
        "Real-time NLP analysis of Kenyan news — sentiment, named entities, and topic classification "
        "powered by HuggingFace Transformers and spaCy."
    )

    with st.spinner("Loading KPIs…"):
        kpi = load_kpi_summary()
        top_entity = load_top_entity_today()
        most_active_source = load_most_active_source_today()
    render_executive_summary(kpi, top_entity, most_active_source)

    tab1, tab2, tab3, tab4 = st.tabs([
        "📊 Sentiment Pulse",
        "👤 Top Entities",
        "🏷️ Topic Intelligence",
        "📰 Source Analytics",
    ])

    with tab1:
        render_sentiment_pulse(days)

    with tab2:
        render_top_entities()

    with tab3:
        render_topic_intelligence()

    with tab4:
        render_source_analytics(days)


if __name__ == "__main__":
    main()
