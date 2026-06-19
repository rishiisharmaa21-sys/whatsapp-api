CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS historical_tickets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_ref VARCHAR(40) UNIQUE NOT NULL,
    ticket_text TEXT NOT NULL,
    classification VARCHAR(40) NOT NULL,
    module VARCHAR(60),
    issue_category VARCHAR(80),
    severity VARCHAR(20),
    rca TEXT NOT NULL,
    resolution TEXT NOT NULL,
    keywords TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', coalesce(ticket_text, ''))) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS historical_ticket_embeddings (
    ticket_id UUID PRIMARY KEY REFERENCES historical_tickets(id) ON DELETE CASCADE,
    embedding vector(768) NOT NULL,
    embedding_model VARCHAR(100) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_historical_tickets_keywords
    ON historical_tickets USING GIN (keywords);

CREATE INDEX IF NOT EXISTS idx_historical_tickets_module
    ON historical_tickets(module);

CREATE INDEX IF NOT EXISTS idx_historical_tickets_category
    ON historical_tickets(issue_category);

CREATE INDEX IF NOT EXISTS idx_historical_ticket_embedding_hnsw
    ON historical_ticket_embeddings USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);
