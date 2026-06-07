-- Kenya News NLP Intelligence — initial database schema
-- Runs once on postgres-news container startup

CREATE TABLE IF NOT EXISTS raw_articles (
    id            SERIAL PRIMARY KEY,
    source        VARCHAR(100)  NOT NULL,
    title         TEXT          NOT NULL,
    url           TEXT          NOT NULL UNIQUE,
    published_at  TIMESTAMPTZ,
    full_text     TEXT,
    scraped_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_raw_articles_source      ON raw_articles(source);
CREATE INDEX IF NOT EXISTS idx_raw_articles_published_at ON raw_articles(published_at);
CREATE INDEX IF NOT EXISTS idx_raw_articles_scraped_at  ON raw_articles(scraped_at);

CREATE TABLE IF NOT EXISTS raw_entities (
    id            SERIAL PRIMARY KEY,
    article_id    INTEGER       NOT NULL REFERENCES raw_articles(id) ON DELETE CASCADE,
    entity_text   TEXT          NOT NULL,
    entity_label  VARCHAR(20)   NOT NULL,   -- PERSON, ORG, GPE, …
    start_char    INTEGER,
    end_char      INTEGER
);

CREATE INDEX IF NOT EXISTS idx_raw_entities_article_id   ON raw_entities(article_id);
CREATE INDEX IF NOT EXISTS idx_raw_entities_entity_label ON raw_entities(entity_label);

CREATE TABLE IF NOT EXISTS raw_sentiment (
    id            SERIAL PRIMARY KEY,
    article_id    INTEGER       NOT NULL REFERENCES raw_articles(id) ON DELETE CASCADE,
    label         VARCHAR(20)   NOT NULL,   -- Positive, Neutral, Negative
    score         NUMERIC(6, 5) NOT NULL,
    model_version VARCHAR(100)  NOT NULL DEFAULT 'cardiffnlp/twitter-roberta-base-sentiment-latest'
);

CREATE INDEX IF NOT EXISTS idx_raw_sentiment_article_id ON raw_sentiment(article_id);
CREATE INDEX IF NOT EXISTS idx_raw_sentiment_label      ON raw_sentiment(label);

CREATE TABLE IF NOT EXISTS raw_topics (
    id               SERIAL PRIMARY KEY,
    article_id       INTEGER       NOT NULL REFERENCES raw_articles(id) ON DELETE CASCADE,
    topic            VARCHAR(50)   NOT NULL,
    confidence_score NUMERIC(6, 5) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_raw_topics_article_id ON raw_topics(article_id);
CREATE INDEX IF NOT EXISTS idx_raw_topics_topic      ON raw_topics(topic);

-- Analytics schema used by dbt
CREATE SCHEMA IF NOT EXISTS analytics;
