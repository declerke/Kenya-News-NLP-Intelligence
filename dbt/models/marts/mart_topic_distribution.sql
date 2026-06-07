-- mart_topic_distribution: topic distribution over last 30 days
-- Shows both overall distribution and daily breakdown for trend lines

{{ config(materialized='table') }}

WITH recent_articles AS (
    SELECT article_id, published_date
    FROM {{ ref('stg_articles') }}
    WHERE published_date >= CURRENT_DATE - INTERVAL '30 days'
)

SELECT
    t.topic,
    a.published_date,
    COUNT(DISTINCT t.article_id)                 AS article_count,
    ROUND(AVG(t.confidence_score)::NUMERIC, 4)   AS avg_confidence
FROM {{ source('public', 'raw_topics') }} t
INNER JOIN recent_articles a ON a.article_id = t.article_id
-- Keep only the top topic per article (prevents double-counting across topics)
INNER JOIN (
    SELECT DISTINCT ON (article_id)
        article_id,
        topic AS top_topic
    FROM {{ source('public', 'raw_topics') }}
    ORDER BY article_id, confidence_score DESC
) top_t ON top_t.article_id = t.article_id AND top_t.top_topic = t.topic
GROUP BY 1, 2
ORDER BY 2 DESC, 3 DESC
