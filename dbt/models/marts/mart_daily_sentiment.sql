-- mart_daily_sentiment: daily sentiment counts aggregated by source
-- Useful for the Sentiment Pulse stacked area chart

{{ config(materialized='table') }}

SELECT
    published_date,
    source,
    sentiment_label,
    COUNT(*)                                AS article_count,
    ROUND(AVG(sentiment_score)::NUMERIC, 4) AS avg_sentiment_score
FROM {{ ref('int_article_enriched') }}
WHERE
    published_date IS NOT NULL
    AND sentiment_label IS NOT NULL
GROUP BY 1, 2, 3
ORDER BY 1 DESC, 2, 3
