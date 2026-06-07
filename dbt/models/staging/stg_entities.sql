-- stg_entities: clean staging view of raw_entities
-- Normalises entity labels and strips whitespace from entity text

{{ config(materialized='view') }}

SELECT
    e.id                        AS entity_id,
    e.article_id,
    TRIM(e.entity_text)         AS entity_text,
    UPPER(TRIM(e.entity_label)) AS entity_label,
    e.start_char,
    e.end_char
FROM {{ source('public', 'raw_entities') }} e
INNER JOIN {{ source('public', 'raw_articles') }} a
    ON a.id = e.article_id
WHERE
    TRIM(e.entity_text) <> ''
    AND LENGTH(TRIM(e.entity_text)) >= 2
    AND entity_label IN ('PERSON', 'ORG', 'GPE', 'FAC', 'LOC', 'NORP')
