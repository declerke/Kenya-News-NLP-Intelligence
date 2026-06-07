-- mart_source_stats: per-source aggregate metrics
-- Article volume, sentiment distribution, avg sentiment score per source

{{ config(materialized='table') }}

SELECT
    source,
    published_date,
    COUNT(*)                                            AS total_articles,
    COUNT(*) FILTER (WHERE sentiment_label = 'Positive') AS positive_count,
    COUNT(*) FILTER (WHERE sentiment_label = 'Neutral')  AS neutral_count,
    COUNT(*) FILTER (WHERE sentiment_label = 'Negative') AS negative_count,
    ROUND(AVG(sentiment_score)::NUMERIC, 4)             AS avg_sentiment_score,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE sentiment_label = 'Positive')
        / NULLIF(COUNT(*), 0), 2
    )                                                   AS positive_pct
FROM {{ ref('int_article_enriched') }}
WHERE published_date IS NOT NULL
GROUP BY 1, 2
ORDER BY 2 DESC, 1
