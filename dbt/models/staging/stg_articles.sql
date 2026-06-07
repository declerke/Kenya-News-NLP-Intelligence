-- stg_articles: clean staging view of raw_articles
-- Trims whitespace, casts timestamps, filters out rows with empty titles

{{ config(materialized='view') }}

SELECT
    id                                          AS article_id,
    TRIM(source)                                AS source,
    TRIM(title)                                 AS title,
    url,
    published_at::TIMESTAMPTZ                   AS published_at,
    DATE(published_at AT TIME ZONE 'Africa/Nairobi') AS published_date,
    NULLIF(TRIM(full_text), '')                 AS full_text,
    scraped_at::TIMESTAMPTZ                     AS scraped_at
FROM {{ source('public', 'raw_articles') }}
WHERE
    TRIM(title) <> ''
    AND url IS NOT NULL
