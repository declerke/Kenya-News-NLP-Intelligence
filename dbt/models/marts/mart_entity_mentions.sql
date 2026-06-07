-- mart_entity_mentions: entity mention frequency + recency
-- Used for the Top Entities tab bar charts and trend analysis

{{ config(materialized='table') }}

SELECT
    e.entity_text,
    e.entity_label,
    COUNT(*)                    AS mention_count,
    COUNT(DISTINCT e.article_id) AS article_count,
    MAX(a.published_date)       AS last_seen_date,
    MIN(a.published_date)       AS first_seen_date
FROM {{ ref('stg_entities') }} e
INNER JOIN {{ ref('stg_articles') }} a
    ON a.article_id = e.article_id
GROUP BY 1, 2
ORDER BY mention_count DESC
