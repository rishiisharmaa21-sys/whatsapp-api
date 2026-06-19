-- ============================================================
-- PARIVESH AI Support Resolution Platform
-- Complete Database Schema
-- PostgreSQL 16 + PGVector Extension
-- ============================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "vector";

-- ============================================================
-- USERS
-- ============================================================
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_id     VARCHAR(100) UNIQUE,
    phone_number    VARCHAR(20) UNIQUE,
    email           VARCHAR(255) UNIQUE,
    full_name       VARCHAR(255),
    user_type       VARCHAR(30) CHECK (user_type IN (
                        'AUTHORITY','PROJECT_PROPONENT','CONSULTANT',
                        'SEIAA','MOEFCC','INTERNAL')),
    organization    VARCHAR(255),
    state_code      VARCHAR(5),
    parivesh_roles  JSONB DEFAULT '[]',
    preferred_lang  VARCHAR(5) DEFAULT 'en',
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_phone ON users(phone_number) WHERE phone_number IS NOT NULL;
CREATE INDEX idx_users_email ON users(email) WHERE email IS NOT NULL;
CREATE INDEX idx_users_external_id ON users(external_id) WHERE external_id IS NOT NULL;

-- ============================================================
-- SUPPORT AGENTS (Human agents)
-- ============================================================
CREATE TABLE support_agents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id     VARCHAR(50) UNIQUE NOT NULL,
    full_name       VARCHAR(255) NOT NULL,
    email           VARCHAR(255) UNIQUE NOT NULL,
    team            VARCHAR(50) CHECK (team IN (
                        'TECH_SUPPORT','FINANCE_TEAM','ADMIN_TEAM',
                        'DOMAIN_EXPERT','DATA_TEAM','SUPERVISOR')),
    skills          JSONB DEFAULT '[]',
    is_available    BOOLEAN DEFAULT TRUE,
    current_load    INTEGER DEFAULT 0,
    max_load        INTEGER DEFAULT 10,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- TICKETS
-- ============================================================
CREATE TABLE tickets (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_number       VARCHAR(25) UNIQUE NOT NULL,
    channel             VARCHAR(20) NOT NULL CHECK (channel IN (
                            'WHATSAPP','HELPDESK','EMAIL','API')),
    status              VARCHAR(20) NOT NULL DEFAULT 'OPEN'
                            CHECK (status IN (
                                'OPEN','IN_PROGRESS','AI_PROCESSING','RESOLVED',
                                'ESCALATED','CLOSED','REJECTED')),
    priority            VARCHAR(10) NOT NULL DEFAULT 'MEDIUM'
                            CHECK (priority IN ('CRITICAL','HIGH','MEDIUM','LOW')),
    category            VARCHAR(50) CHECK (category IN (
                            'TECHNICAL','PROCESS','PAYMENT','ACCESS',
                            'DATA','GUIDANCE','OTHER')),
    sub_category        VARCHAR(100),
    title               TEXT NOT NULL,
    description         TEXT NOT NULL,
    user_id             UUID REFERENCES users(id),
    user_type           VARCHAR(30),
    proposal_id         VARCHAR(50),
    assigned_agent_id   UUID REFERENCES support_agents(id),
    resolution_mode     VARCHAR(10) CHECK (resolution_mode IN ('AUTO','ASSISTED','HUMAN')),
    confidence_score    NUMERIC(5,4) CHECK (confidence_score BETWEEN 0 AND 1),
    sla_due_at          TIMESTAMPTZ,
    first_response_at   TIMESTAMPTZ,
    resolved_at         TIMESTAMPTZ,
    closed_at           TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata            JSONB DEFAULT '{}'
);

CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_user_id ON tickets(user_id);
CREATE INDEX idx_tickets_proposal_id ON tickets(proposal_id) WHERE proposal_id IS NOT NULL;
CREATE INDEX idx_tickets_channel ON tickets(channel);
CREATE INDEX idx_tickets_created_at ON tickets(created_at DESC);
CREATE INDEX idx_tickets_category ON tickets(category);
CREATE INDEX idx_tickets_sla_due ON tickets(sla_due_at) WHERE status NOT IN ('CLOSED','RESOLVED');

-- Auto-update updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_tickets_updated_at
    BEFORE UPDATE ON tickets
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================================
-- TICKET MESSAGES (Conversation thread)
-- ============================================================
CREATE TABLE ticket_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id       UUID NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    sender_type     VARCHAR(10) NOT NULL CHECK (sender_type IN ('USER','AGENT','AI','SYSTEM')),
    sender_id       VARCHAR(100),
    content         TEXT NOT NULL,
    content_type    VARCHAR(20) DEFAULT 'TEXT' CHECK (content_type IN ('TEXT','HTML','MARKDOWN')),
    attachments     JSONB DEFAULT '[]',
    channel_msg_id  VARCHAR(200),
    is_internal     BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_ticket_messages_ticket_id ON ticket_messages(ticket_id);
CREATE INDEX idx_ticket_messages_created_at ON ticket_messages(created_at DESC);

-- ============================================================
-- TICKET ATTACHMENTS
-- ============================================================
CREATE TABLE ticket_attachments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id       UUID NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    message_id      UUID REFERENCES ticket_messages(id),
    filename        VARCHAR(255) NOT NULL,
    storage_key     VARCHAR(500) NOT NULL,
    mime_type       VARCHAR(100),
    file_size_bytes BIGINT,
    uploaded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_ticket_attachments_ticket_id ON ticket_attachments(ticket_id);

-- ============================================================
-- AGENT RUNS
-- ============================================================
CREATE TABLE agent_runs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id           UUID NOT NULL REFERENCES tickets(id),
    run_status          VARCHAR(20) NOT NULL DEFAULT 'RUNNING'
                            CHECK (run_status IN ('RUNNING','COMPLETED','FAILED','ESCALATED')),
    graph_state         JSONB,
    confidence_score    NUMERIC(5,4),
    resolution_mode     VARCHAR(10) CHECK (resolution_mode IN ('AUTO','ASSISTED','HUMAN')),
    total_tokens_used   INTEGER,
    llm_model           VARCHAR(100),
    started_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at        TIMESTAMPTZ,
    error_message       TEXT,
    retry_count         INTEGER DEFAULT 0,
    run_metadata        JSONB DEFAULT '{}'
);

CREATE INDEX idx_agent_runs_ticket_id ON agent_runs(ticket_id);
CREATE INDEX idx_agent_runs_run_status ON agent_runs(run_status);
CREATE INDEX idx_agent_runs_started_at ON agent_runs(started_at DESC);

-- ============================================================
-- AGENT DECISIONS (Per node execution)
-- ============================================================
CREATE TABLE agent_decisions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          UUID NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
    agent_name      VARCHAR(50) NOT NULL,
    node_name       VARCHAR(100) NOT NULL,
    input_snapshot  JSONB NOT NULL,
    output_snapshot JSONB NOT NULL,
    reasoning       TEXT,
    confidence      NUMERIC(5,4),
    tokens_used     INTEGER,
    latency_ms      INTEGER,
    executed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_agent_decisions_run_id ON agent_decisions(run_id);
CREATE INDEX idx_agent_decisions_agent_name ON agent_decisions(agent_name);

-- ============================================================
-- TOOL EXECUTIONS
-- ============================================================
CREATE TABLE tool_executions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          UUID NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
    tool_name       VARCHAR(100) NOT NULL,
    tool_input      JSONB NOT NULL,
    tool_output     JSONB,
    status          VARCHAR(10) NOT NULL CHECK (status IN ('SUCCESS','FAILED','TIMEOUT')),
    error_message   TEXT,
    latency_ms      INTEGER,
    executed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_tool_executions_run_id ON tool_executions(run_id);
CREATE INDEX idx_tool_executions_tool_name ON tool_executions(tool_name);
CREATE INDEX idx_tool_executions_executed_at ON tool_executions(executed_at DESC);

-- ============================================================
-- KNOWLEDGE DOCUMENTS
-- ============================================================
CREATE TABLE knowledge_documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doc_type        VARCHAR(20) NOT NULL CHECK (doc_type IN (
                        'TICKET','RCA','SOP','FAQ','MANUAL','CIRCULAR')),
    title           VARCHAR(500),
    source_ref      VARCHAR(200),
    content         TEXT NOT NULL,
    content_hash    VARCHAR(64) UNIQUE,
    tags            JSONB DEFAULT '[]',
    category        VARCHAR(100),
    sub_category    VARCHAR(100),
    language        VARCHAR(5) DEFAULT 'en',
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata        JSONB DEFAULT '{}'
);

CREATE INDEX idx_knowledge_documents_doc_type ON knowledge_documents(doc_type);
CREATE INDEX idx_knowledge_documents_category ON knowledge_documents(category);
CREATE INDEX idx_knowledge_documents_content_hash ON knowledge_documents(content_hash);

-- ============================================================
-- DOCUMENT CHUNKS + EMBEDDINGS (PGVector)
-- ============================================================
CREATE TABLE document_chunks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    chunk_index     INTEGER NOT NULL,
    chunk_text      TEXT NOT NULL,
    embedding       vector(768),
    token_count     INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, chunk_index)
);

-- HNSW index for approximate nearest neighbor search (cosine distance)
CREATE INDEX idx_document_chunks_embedding_hnsw
    ON document_chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- IVFFlat for exact search on smaller datasets
-- CREATE INDEX idx_document_chunks_embedding_ivf
--     ON document_chunks USING ivfflat (embedding vector_cosine_ops)
--     WITH (lists = 100);

CREATE INDEX idx_document_chunks_document_id ON document_chunks(document_id);

-- ============================================================
-- RCA PATTERNS (Known root cause patterns)
-- ============================================================
CREATE TABLE rca_patterns (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pattern_name        VARCHAR(200) NOT NULL,
    category            VARCHAR(50),
    symptoms            JSONB NOT NULL,
    root_cause          TEXT NOT NULL,
    affected_components JSONB DEFAULT '[]',
    resolution_steps    JSONB NOT NULL,
    occurrence_count    INTEGER DEFAULT 1,
    last_seen_at        TIMESTAMPTZ,
    confidence          NUMERIC(5,4),
    is_verified         BOOLEAN DEFAULT FALSE,
    verified_by         UUID REFERENCES support_agents(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_rca_patterns_category ON rca_patterns(category);
CREATE INDEX idx_rca_patterns_occurrence_count ON rca_patterns(occurrence_count DESC);

-- ============================================================
-- RESOLUTIONS
-- ============================================================
CREATE TABLE resolutions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id           UUID UNIQUE NOT NULL REFERENCES tickets(id),
    run_id              UUID REFERENCES agent_runs(id),
    resolution_type     VARCHAR(10) NOT NULL CHECK (resolution_type IN ('AUTO','ASSISTED','HUMAN')),
    resolution_summary  TEXT NOT NULL,
    steps_taken         JSONB NOT NULL,
    tools_used          JSONB DEFAULT '[]',
    rca_pattern_id      UUID REFERENCES rca_patterns(id),
    response_sent       TEXT,
    feedback_score      INTEGER CHECK (feedback_score BETWEEN 1 AND 5),
    feedback_comment    TEXT,
    feedback_at         TIMESTAMPTZ,
    resolved_by         UUID REFERENCES support_agents(id),
    resolved_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_resolutions_ticket_id ON resolutions(ticket_id);
CREATE INDEX idx_resolutions_resolution_type ON resolutions(resolution_type);
CREATE INDEX idx_resolutions_rca_pattern_id ON resolutions(rca_pattern_id);

-- ============================================================
-- ESCALATIONS
-- ============================================================
CREATE TABLE escalations (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id           UUID NOT NULL REFERENCES tickets(id),
    run_id              UUID REFERENCES agent_runs(id),
    escalation_reason   TEXT NOT NULL,
    confidence_at_esc   NUMERIC(5,4),
    assigned_team       VARCHAR(50),
    assigned_agent_id   UUID REFERENCES support_agents(id),
    context_bundle      JSONB NOT NULL,
    status              VARCHAR(20) DEFAULT 'PENDING'
                            CHECK (status IN ('PENDING','ACCEPTED','RESOLVED')),
    escalated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    accepted_at         TIMESTAMPTZ,
    resolved_at         TIMESTAMPTZ
);

CREATE INDEX idx_escalations_ticket_id ON escalations(ticket_id);
CREATE INDEX idx_escalations_status ON escalations(status);
CREATE INDEX idx_escalations_assigned_agent ON escalations(assigned_agent_id);

-- ============================================================
-- AUDIT LOG (Immutable, partitioned by month)
-- ============================================================
CREATE TABLE audit_log (
    id              BIGSERIAL,
    event_type      VARCHAR(100) NOT NULL,
    entity_type     VARCHAR(50),
    entity_id       UUID,
    actor_type      VARCHAR(10) CHECK (actor_type IN ('USER','AI','SYSTEM','AGENT')),
    actor_id        VARCHAR(100),
    action          TEXT NOT NULL,
    details         JSONB DEFAULT '{}',
    ip_address      INET,
    session_id      VARCHAR(200),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, created_at)
) PARTITION BY RANGE (created_at);

-- Create monthly partitions (automate with pg_partman in production)
CREATE TABLE audit_log_2026_06 PARTITION OF audit_log
    FOR VALUES FROM ('2026-06-01') TO ('2026-07-01');
CREATE TABLE audit_log_2026_07 PARTITION OF audit_log
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');

CREATE INDEX idx_audit_log_entity ON audit_log(entity_type, entity_id);
CREATE INDEX idx_audit_log_created_at ON audit_log(created_at DESC);
CREATE INDEX idx_audit_log_actor ON audit_log(actor_type, actor_id);

-- Prevent updates and deletes on audit_log
CREATE OR REPLACE RULE audit_log_no_update AS ON UPDATE TO audit_log DO INSTEAD NOTHING;
CREATE OR REPLACE RULE audit_log_no_delete AS ON DELETE TO audit_log DO INSTEAD NOTHING;

-- ============================================================
-- CONFIDENCE METRICS (Time-series for monitoring)
-- ============================================================
CREATE TABLE confidence_metrics (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id       UUID REFERENCES tickets(id),
    run_id          UUID REFERENCES agent_runs(id),
    agent_name      VARCHAR(50),
    confidence      NUMERIC(5,4) NOT NULL,
    resolution_mode VARCHAR(10),
    category        VARCHAR(100),
    resolved        BOOLEAN,
    recorded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_confidence_metrics_recorded_at ON confidence_metrics(recorded_at DESC);
CREATE INDEX idx_confidence_metrics_category ON confidence_metrics(category);

-- ============================================================
-- SLA CONFIGURATIONS
-- ============================================================
CREATE TABLE sla_configs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_category VARCHAR(50) NOT NULL,
    priority        VARCHAR(10) NOT NULL,
    first_response_hours INTEGER NOT NULL,
    resolution_hours     INTEGER NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    effective_from  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Seed SLA defaults
INSERT INTO sla_configs (ticket_category, priority, first_response_hours, resolution_hours) VALUES
    ('TECHNICAL', 'CRITICAL', 1, 4),
    ('TECHNICAL', 'HIGH', 2, 8),
    ('TECHNICAL', 'MEDIUM', 4, 24),
    ('TECHNICAL', 'LOW', 8, 72),
    ('PAYMENT', 'CRITICAL', 1, 4),
    ('PAYMENT', 'HIGH', 2, 8),
    ('PAYMENT', 'MEDIUM', 4, 24),
    ('PAYMENT', 'LOW', 8, 72),
    ('PROCESS', 'HIGH', 4, 24),
    ('PROCESS', 'MEDIUM', 8, 48),
    ('PROCESS', 'LOW', 24, 120),
    ('ACCESS', 'CRITICAL', 1, 2),
    ('ACCESS', 'HIGH', 2, 8),
    ('ACCESS', 'MEDIUM', 4, 24);

-- ============================================================
-- NAMED QUERY LIBRARY (Approved read-only queries for DatabaseQueryTool)
-- ============================================================
CREATE TABLE named_queries (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    query_name      VARCHAR(100) UNIQUE NOT NULL,
    description     TEXT,
    sql_template    TEXT NOT NULL,
    allowed_params  JSONB NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO named_queries (query_name, description, sql_template, allowed_params) VALUES
(
    'GET_PROPOSAL_BY_ID',
    'Fetch proposal details by proposal ID',
    'SELECT id, title, category, status, applicant_name, submitted_at FROM proposals WHERE proposal_id = $1',
    '["proposal_id"]'
),
(
    'GET_TICKETS_BY_PROPOSAL',
    'Get all tickets for a proposal',
    'SELECT id, ticket_number, status, category, created_at FROM tickets WHERE proposal_id = $1 ORDER BY created_at DESC LIMIT 20',
    '["proposal_id"]'
),
(
    'GET_SIMILAR_RESOLVED_TICKETS',
    'Find resolved tickets in same category',
    'SELECT t.id, t.ticket_number, t.title, r.resolution_summary FROM tickets t JOIN resolutions r ON t.id = r.ticket_id WHERE t.category = $1 AND t.status = ''RESOLVED'' ORDER BY t.created_at DESC LIMIT 10',
    '["category"]'
);
