-- int_article_enriched: articles joined with their top sentiment and top topic
-- One row per article. Top topic is the label with the highest confidence_score.

{{ config(materialized='table') }}

WITH top_sentiment AS (
    SELECT DISTINCT ON (article_id)
        article_id,
        label  AS sentiment_label,
        score  AS sentiment_score
    FROM {{ source('public', 'raw_sentiment') }}
    ORDER BY article_id, score DESC
),

top_topic AS (
    SELECT DISTINCT ON (article_id)
        article_id,
        topic,
        confidence_score AS topic_confidence
    FROM {{ source('public', 'raw_topics') }}
    ORDER BY article_id, confidence_score DESC
)

SELECT
    a.article_id,
    a.source,
    a.title,
    a.url,
    a.published_at,
    a.published_date,
    a.full_text,
    a.scraped_at,
    s.sentiment_label,
    s.sentiment_score,
    t.topic            AS top_topic,
    t.topic_confidence AS top_topic_confidence
FROM {{ ref('stg_articles') }} a
LEFT JOIN top_sentiment s ON s.article_id = a.article_id
LEFT JOIN top_topic     t ON t.article_id = a.article_id
