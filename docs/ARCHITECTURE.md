# PARIVESH AI-Powered Support Resolution Platform
## Enterprise Architecture Document
### Version 1.0 | June 2026

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [High-Level Architecture Diagram](#2-high-level-architecture-diagram)
3. [Detailed Component Diagram](#3-detailed-component-diagram)
4. [Sequence Diagrams](#4-sequence-diagrams)
5. [Database Schema](#5-database-schema)
6. [Microservice Breakdown](#6-microservice-breakdown)
7. [API Contracts](#7-api-contracts)
8. [Agent Design](#8-agent-design)
9. [Tool Design](#9-tool-design)
10. [RAG Architecture](#10-rag-architecture)
11. [Deployment Architecture](#11-deployment-architecture)
12. [Security Architecture](#12-security-architecture)
13. [Development Roadmap](#13-development-roadmap)
14. [MVP Scope](#14-mvp-scope)
15. [POC Scope](#15-poc-scope)
16. [Production Rollout Strategy](#16-production-rollout-strategy)

---

## 1. Executive Summary

The **PARIVESH AI Support Resolution Platform** is an enterprise-grade, multi-channel, multi-agent AI system designed to automate and augment the support lifecycle for the PARIVESH environmental clearance ecosystem. It serves Authorities, Project Proponents, Consultants, SEIAA users, MoEFCC users, and internal support teams.

### Key Capabilities

| Capability | Description |
|---|---|
| Multi-Channel Ingestion | WhatsApp, Helpdesk Portal, Email, REST API |
| Autonomous Ticket Analysis | NLP-based classification, priority scoring, intent detection |
| Root Cause Analysis | Pattern matching against historical incidents + LLM reasoning |
| Agentic Resolution | LangGraph-orchestrated multi-agent pipeline with tool invocation |
| Human Escalation | Confidence-gated escalation with full context handoff |
| Omnichannel Response | Reply through originating channel automatically |
| Full Auditability | Every agent decision, tool call, and confidence score is logged |

### Technology Stack

| Layer | Technology |
|---|---|
| Backend Services | Spring Boot 3.3 (Java 21) |
| AI Services | Python 3.12, FastAPI 0.115 |
| Orchestration | LangGraph 0.3, LangChain 0.3 |
| Primary LLM | Google Gemini 2.0 Flash |
| Database | MongoDB 7.0 |
| Vector Search | MongoDB Atlas Vector Search (768-dim, cosine) |
| Message Queue | Apache Kafka 3.7 |
| Cache | Redis 7.2 |
| API Gateway | Spring Cloud Gateway |
| Container Runtime | Docker + Kubernetes (K8s) |

---

## 2. High-Level Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                          PARIVESH AI SUPPORT RESOLUTION PLATFORM                         │
└─────────────────────────────────────────────────────────────────────────────────────────┘

╔══════════════════════════════════════════════════════════════════════════════════════════╗
║  A. CHANNEL LAYER                                                                        ║
║  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                   ║
║  │  WhatsApp   │  │  Helpdesk   │  │    Email    │  │  REST API   │                   ║
║  │  Business   │  │   Portal    │  │  (SMTP/IMAP)│  │  (OpenAPI)  │                   ║
║  │    API      │  │  (Angular)  │  │             │  │             │                   ║
║  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘                   ║
╚═════════╪════════════════╪════════════════╪════════════════╪═════════════════════════════╝
          │                │                │                │
          ▼                ▼                ▼                ▼
╔═════════════════════════════════════════════════════════════════════════════════════════╗
║  SPRING CLOUD GATEWAY  (Auth, Rate Limiting, TLS Termination, Routing)                  ║
╚═════════════════════════════════════════════════════════════════════════════════════════╝
          │
          ▼
╔═════════════════════════════════════════════════════════════════════════════════════════╗
║  B. CHANNEL ADAPTER SERVICES (Spring Boot)                                               ║
║  ┌─────────────────┐  ┌──────────────────┐  ┌────────────────────┐                    ║
║  │ WhatsApp Adapter│  │ Helpdesk Adapter │  │   Email Adapter    │                    ║
║  │    Service      │  │    Service       │  │     Service        │                    ║
║  └────────┬────────┘  └────────┬─────────┘  └─────────┬──────────┘                    ║
║           └───────────────────┼────────────────────────┘                               ║
║                               ▼                                                         ║
║                    ┌──────────────────────┐                                             ║
║                    │  Ticket Ingestion    │   ──▶  Kafka Topic: tickets.incoming        ║
║                    │      Service         │                                              ║
║                    └──────────────────────┘                                             ║
╚═════════════════════════════════════════════════════════════════════════════════════════╝
          │  (Kafka)
          ▼
╔═════════════════════════════════════════════════════════════════════════════════════════╗
║  C. AI AGENT LAYER (Python FastAPI + LangGraph)                                          ║
║                                                                                          ║
║   ┌──────────────────────────────────────────────────────────────────────────────────┐  ║
║   │                     LANGGRAPH AGENT ORCHESTRATOR                                 │  ║
║   │                                                                                  │  ║
║   │  ┌─────────────┐   ┌───────────┐   ┌──────────────┐   ┌──────────┐             │  ║
║   │  │   Ticket    │──▶│   RCA     │──▶│  Resolution  │──▶│Validation│             │  ║
║   │  │  Analysis   │   │   Agent   │   │    Agent     │   │  Agent   │             │  ║
║   │  │   Agent     │   │           │   │              │   │          │             │  ║
║   │  └─────────────┘   └───────────┘   └──────────────┘   └────┬─────┘             │  ║
║   │         ▲                                                    │                  │  ║
║   │         │                                           ┌────────▼────────┐        │  ║
║   │         │                                           │  Escalation     │        │  ║
║   │         │                                           │    Agent        │        │  ║
║   │         └───────────── State Machine ───────────────┘                 │        │  ║
║   └──────────────────────────────────────────────────────────────────────────────────┘  ║
╚═════════════════════════════════════════════════════════════════════════════════════════╝
          │
          ▼
╔═════════════════════════════════════════════════════════════════════════════════════════╗
║  D. TOOL LAYER (Python Tool Services + Spring Boot Integration APIs)                     ║
║  ┌──────────────┐ ┌───────────────┐ ┌──────────────────┐ ┌─────────────────┐          ║
║  │Proposal      │ │Workflow Status│ │Authority Mapping │ │  User Role Tool │          ║
║  │Lookup Tool   │ │     Tool      │ │      Tool        │ │                 │          ║
║  └──────────────┘ └───────────────┘ └──────────────────┘ └─────────────────┘          ║
║  ┌──────────────┐ ┌───────────────┐ ┌──────────────────┐ ┌─────────────────┐          ║
║  │Payment Status│ │PDF Generation │ │ Notification     │ │  Log Analysis   │          ║
║  │     Tool     │ │     Tool      │ │   Status Tool    │ │      Tool       │          ║
║  └──────────────┘ └───────────────┘ └──────────────────┘ └─────────────────┘          ║
║                              ┌──────────────────┐                                      ║
║                              │Database Query    │                                      ║
║                              │    Tool          │                                      ║
║                              └──────────────────┘                                      ║
╚═════════════════════════════════════════════════════════════════════════════════════════╝
          │
          ▼
╔═════════════════════════════════════════════════════════════════════════════════════════╗
║  E. KNOWLEDGE LAYER (PGVector + PostgreSQL)                                              ║
║  ┌──────────────────┐ ┌──────────────┐ ┌──────────────┐ ┌────────────────────┐        ║
║  │Historical Tickets│ │RCA Repository│ │SOP Repository│ │  FAQ Repository    │        ║
║  │   + Embeddings   │ │ + Embeddings │ │ + Embeddings │ │   + Embeddings     │        ║
║  └──────────────────┘ └──────────────┘ └──────────────┘ └────────────────────┘        ║
║                    ▲                                                                     ║
║                    │  Vector Search (cosine similarity)                                 ║
║                    └──────────────────────────────────────                              ║
╚═════════════════════════════════════════════════════════════════════════════════════════╝
          │
          ▼
╔═════════════════════════════════════════════════════════════════════════════════════════╗
║  F. RESOLUTION LAYER                                                                     ║
║  ┌─────────────────┐     ┌──────────────────┐     ┌──────────────────────┐             ║
║  │  Auto Resolution│     │Assisted Resolution│     │   Human Escalation  │             ║
║  │  (conf > 0.85)  │     │ (conf 0.60-0.85) │     │   (conf < 0.60)     │             ║
║  └─────────────────┘     └──────────────────┘     └──────────────────────┘             ║
╚═════════════════════════════════════════════════════════════════════════════════════════╝
          │
          ▼
╔═════════════════════════════════════════════════════════════════════════════════════════╗
║  G. MONITORING LAYER                                                                     ║
║  ┌────────────────┐  ┌─────────────────┐  ┌──────────────────┐  ┌──────────────────┐  ║
║  │  Audit Logs    │  │ Agent Decisions  │  │Confidence Tracking│  │Tool Exec Tracking│  ║
║  │ (Immutable)    │  │   (Explainable)  │  │  (Time-series)   │  │   (Latency/Error)│  ║
║  └────────────────┘  └─────────────────┘  └──────────────────┘  └──────────────────┘  ║
╚═════════════════════════════════════════════════════════════════════════════════════════╝
```

---

## 3. Detailed Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                        CHANNEL ADAPTERS (Spring Boot)                            │
│                                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────────────┐ │
│  │ WhatsApp Adapter Service                                                     │ │
│  │   ├── WebhookController     (POST /webhook/whatsapp)                        │ │
│  │   ├── MessageVerifier       (HMAC-SHA256 signature validation)              │ │
│  │   ├── MediaDownloader       (Images, PDFs, Voice notes)                     │ │
│  │   ├── TemplateMessageSender (HSM Template responses)                        │ │
│  │   └── SessionManager        (Conversation context, Redis-backed)            │ │
│  └─────────────────────────────────────────────────────────────────────────────┘ │
│                                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────────────┐ │
│  │ Helpdesk Adapter Service                                                     │ │
│  │   ├── TicketController      (REST + WebSocket for real-time updates)        │ │
│  │   ├── AttachmentProcessor   (File upload handling)                          │ │
│  │   └── SLAManager            (Priority-based SLA enforcement)                │ │
│  └─────────────────────────────────────────────────────────────────────────────┘ │
│                                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────────────┐ │
│  │ Email Adapter Service                                                        │ │
│  │   ├── IMAPPoller            (Fetch new emails, parse headers/body)          │ │
│  │   ├── EmailParser           (Extract ticket data from email content)        │ │
│  │   ├── SMTPSender            (Send resolution emails)                        │ │
│  │   └── SpamFilter            (Basic spam/irrelevant email filter)            │ │
│  └─────────────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ (Kafka: tickets.incoming)
┌─────────────────────────────────────────────────────────────────────────────────┐
│                      TICKET MANAGEMENT SERVICE (Spring Boot)                     │
│   ├── TicketRouter             (Channel normalization → unified TicketDTO)      │
│   ├── TicketRepository         (PostgreSQL CRUD with JPA)                       │
│   ├── AttachmentService        (MinIO/S3 object storage)                        │
│   ├── PriorityCalculator       (Rule-based initial priority scoring)            │
│   └── TicketPublisher          (Publishes to Kafka: tickets.ai-ready)           │
└─────────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼ (Kafka: tickets.ai-ready)
┌─────────────────────────────────────────────────────────────────────────────────┐
│                     AI ORCHESTRATION SERVICE (Python FastAPI)                    │
│                                                                                   │
│   ┌────────────────────────────────────────────────────────────────────────┐    │
│   │                    LangGraph State Machine                              │    │
│   │                                                                         │    │
│   │   AgentState (TypedDict):                                               │    │
│   │     - ticket_id: str                                                    │    │
│   │     - raw_ticket: TicketDTO                                             │    │
│   │     - classification: TicketClassification                              │    │
│   │     - rca_result: RCAResult                                             │    │
│   │     - resolution_plan: ResolutionPlan                                   │    │
│   │     - validation_result: ValidationResult                               │    │
│   │     - confidence_score: float                                           │    │
│   │     - escalation_flag: bool                                             │    │
│   │     - tool_calls: List[ToolCall]                                        │    │
│   │     - audit_trail: List[AuditEntry]                                     │    │
│   │     - channel: ChannelType                                              │    │
│   │     - messages: List[BaseMessage]                                       │    │
│   │                                                                         │    │
│   │   Graph Nodes:                                                          │    │
│   │     analyze_ticket ──▶ perform_rca ──▶ resolve ──▶ validate            │    │
│   │            │                                          │                 │    │
│   │            └─────────── escalate ◀────────────────────┘                │    │
│   └────────────────────────────────────────────────────────────────────────┘    │
│                                                                                   │
│   Agents:                                                                         │
│   ├── TicketAnalysisAgent      (classify, extract entities, detect intent)      │
│   ├── RCAAgent                 (pattern match, vector search, causal chain)     │
│   ├── ResolutionAgent          (tool-using agent, draft resolution steps)       │
│   ├── ValidationAgent          (verify resolution completeness, safe actions)   │
│   └── EscalationAgent          (route to human, package context bundle)         │
└─────────────────────────────────────────────────────────────────────────────────┘
                                      │
                     ┌────────────────┼────────────────┐
                     ▼                ▼                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                        TOOL EXECUTION LAYER (Python)                          │
│                                                                               │
│  Each tool is a @tool decorated LangChain function with:                     │
│  - Input schema (Pydantic BaseModel)                                         │
│  - Output schema (Pydantic BaseModel)                                        │
│  - Timeout handling                                                           │
│  - Retry logic (exponential backoff)                                         │
│  - Execution logging to audit trail                                          │
│                                                                               │
│  Tools calling Spring Boot APIs:                                             │
│  ├── ProposalLookupTool        →  GET /api/proposals/{id}                   │
│  ├── WorkflowStatusTool        →  GET /api/workflow/status/{proposalId}     │
│  ├── AuthorityMappingTool      →  GET /api/authority/mapping/{category}     │
│  ├── UserRoleTool              →  GET /api/users/{userId}/roles             │
│  ├── PaymentStatusTool         →  GET /api/payments/{proposalId}/status     │
│  ├── PDFGenerationTool         →  POST /api/documents/generate              │
│  ├── NotificationStatusTool    →  GET /api/notifications/{ticketId}/status  │
│  ├── LogAnalysisTool           →  POST /api/logs/analyze                    │
│  └── DatabaseQueryTool         →  POST /api/data/query (read-only, sandboxed)│
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Sequence Diagrams

### 4.1 WhatsApp Ticket Ingestion → Auto Resolution Flow

```
User (WhatsApp)   WA Adapter   Kafka      Ticket Svc   AI Orchestrator   Tool Layer   Resolution Svc
      │               │           │            │               │               │              │
      │──send msg────▶│           │            │               │               │              │
      │               │─verify──▶ │            │               │               │              │
      │               │─publish──▶│            │               │               │              │
      │               │           │─consume───▶│               │               │              │
      │               │           │            │─normalize─────│               │              │
      │               │           │            │─publish──────▶│               │              │
      │               │           │            │               │               │              │
      │               │           │            │        [analyze_ticket]        │              │
      │               │           │            │               │─LLM classify──│              │
      │               │           │            │               │─vector search─│              │
      │               │           │            │               │               │              │
      │               │           │            │        [perform_rca]           │              │
      │               │           │            │               │─match patterns│              │
      │               │           │            │               │─fetch history─│              │
      │               │           │            │               │               │              │
      │               │           │            │        [resolve]               │              │
      │               │           │            │               │─invoke tools──▶              │
      │               │           │            │               │◀──tool result─┤              │
      │               │           │            │               │─draft response│              │
      │               │           │            │               │               │              │
      │               │           │            │        [validate]              │              │
      │               │           │            │               │─conf > 0.85?──│              │
      │               │           │            │               │               │              │
      │               │           │            │               │─publish result─────────────▶ │
      │               │           │            │               │               │              │─send WA reply
      │◀──────────────────────────────────────────────────────────────────────────────────── │
      │               │           │            │               │               │              │
```

### 4.2 Low Confidence Escalation Flow

```
AI Orchestrator    Escalation Agent    Human Agent Portal    Notification Svc    Channel Adapter
       │                  │                    │                    │                   │
       │─conf < 0.60─────▶│                    │                    │                   │
       │                  │─package context───▶│                    │                   │
       │                  │─assign to team─────│                    │                   │
       │                  │                    │─notify human──────▶│                   │
       │                  │                    │                    │─WhatsApp/Email────▶│
       │                  │                    │                    │                   │─inform user
       │                  │─update ticket──────│                    │                   │
       │                  │  (status=ESCALATED)│                    │                   │
       │                  │                    │                    │                   │
       │                  │         [Human reviews context bundle]  │                   │
       │                  │                    │─post resolution────│                   │
       │                  │◀──resolution result┤                    │                   │
       │─learn from────── │                    │                    │                   │
       │  resolution       │                    │                    │                   │
       │  (feedback loop)  │                    │                    │                   │
```

### 4.3 RAG Knowledge Retrieval Flow

```
ResolutionAgent     RAG Service      PGVector (PostgreSQL)     Embedding Model
      │                  │                    │                      │
      │─query(text)─────▶│                    │                      │
      │                  │─embed(text)────────│──────────────────────▶
      │                  │◀──vector──────────────────────────────────┤
      │                  │─similarity search──▶                      │
      │                  │  (cosine, top-k=5)  │                     │
      │                  │◀──chunks + metadata─┤                     │
      │                  │─rerank results──────│                     │
      │                  │─build context───────│                     │
      │◀──context bundle─┤                    │                      │
      │─augment prompt───│                    │                      │
      │─call LLM─────────│                    │                      │
      │◀──response───────│                    │                      │
```

---

## 5. Database Schema

### 5.1 Core Ticket Tables (PostgreSQL)

```sql
-- ============================================================
-- TICKETS
-- ============================================================
CREATE TABLE tickets (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_number       VARCHAR(20) UNIQUE NOT NULL,  -- e.g., TKT-2026-001234
    channel             VARCHAR(20) NOT NULL CHECK (channel IN ('WHATSAPP','HELPDESK','EMAIL','API')),
    status              VARCHAR(20) NOT NULL DEFAULT 'OPEN'
                            CHECK (status IN ('OPEN','IN_PROGRESS','AI_PROCESSING','RESOLVED',
                                              'ESCALATED','CLOSED','REJECTED')),
    priority            VARCHAR(10) NOT NULL DEFAULT 'MEDIUM'
                            CHECK (priority IN ('CRITICAL','HIGH','MEDIUM','LOW')),
    category            VARCHAR(50),
    sub_category        VARCHAR(100),
    title               TEXT NOT NULL,
    description         TEXT NOT NULL,
    user_id             UUID REFERENCES users(id),
    user_type           VARCHAR(30) CHECK (user_type IN ('AUTHORITY','PROJECT_PROPONENT',
                                            'CONSULTANT','SEIAA','MOEFCC','INTERNAL')),
    proposal_id         VARCHAR(50),
    assigned_agent_id   UUID REFERENCES support_agents(id),
    resolution_mode     VARCHAR(20) CHECK (resolution_mode IN ('AUTO','ASSISTED','HUMAN')),
    confidence_score    NUMERIC(5,4),
    resolved_at         TIMESTAMPTZ,
    sla_due_at          TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata            JSONB DEFAULT '{}'
);

CREATE INDEX idx_tickets_status ON tickets(status);
CREATE INDEX idx_tickets_user_id ON tickets(user_id);
CREATE INDEX idx_tickets_proposal_id ON tickets(proposal_id);
CREATE INDEX idx_tickets_channel ON tickets(channel);
CREATE INDEX idx_tickets_created_at ON tickets(created_at DESC);

-- ============================================================
-- TICKET MESSAGES (Conversation Thread)
-- ============================================================
CREATE TABLE ticket_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id       UUID NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    sender_type     VARCHAR(10) NOT NULL CHECK (sender_type IN ('USER','AGENT','AI','SYSTEM')),
    sender_id       VARCHAR(100),
    content         TEXT NOT NULL,
    content_type    VARCHAR(20) DEFAULT 'TEXT' CHECK (content_type IN ('TEXT','HTML','MARKDOWN')),
    attachments     JSONB DEFAULT '[]',
    channel_msg_id  VARCHAR(200),   -- Original message ID from WhatsApp/Email
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_ticket_messages_ticket_id ON ticket_messages(ticket_id);

-- ============================================================
-- USERS
-- ============================================================
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    external_id     VARCHAR(100) UNIQUE,   -- PARIVESH user ID
    phone_number    VARCHAR(20) UNIQUE,    -- WhatsApp identifier
    email           VARCHAR(255) UNIQUE,
    full_name       VARCHAR(255),
    user_type       VARCHAR(30),
    organization    VARCHAR(255),
    parivesh_roles  JSONB DEFAULT '[]',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- SUPPORT AGENTS (Human)
-- ============================================================
CREATE TABLE support_agents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    employee_id     VARCHAR(50) UNIQUE NOT NULL,
    full_name       VARCHAR(255) NOT NULL,
    email           VARCHAR(255) UNIQUE NOT NULL,
    team            VARCHAR(50),
    skills          JSONB DEFAULT '[]',
    is_available    BOOLEAN DEFAULT TRUE,
    current_load    INTEGER DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### 5.2 AI Agent Tables

```sql
-- ============================================================
-- AGENT RUNS (One per ticket processing attempt)
-- ============================================================
CREATE TABLE agent_runs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id           UUID NOT NULL REFERENCES tickets(id),
    run_status          VARCHAR(20) NOT NULL CHECK (run_status IN ('RUNNING','COMPLETED',
                                                    'FAILED','ESCALATED')),
    graph_state         JSONB,          -- Full LangGraph state snapshot
    confidence_score    NUMERIC(5,4),
    total_tokens_used   INTEGER,
    llm_model           VARCHAR(100),
    started_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at        TIMESTAMPTZ,
    error_message       TEXT,
    run_metadata        JSONB DEFAULT '{}'
);

CREATE INDEX idx_agent_runs_ticket_id ON agent_runs(ticket_id);
CREATE INDEX idx_agent_runs_run_status ON agent_runs(run_status);

-- ============================================================
-- AGENT DECISIONS (One per agent node execution)
-- ============================================================
CREATE TABLE agent_decisions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          UUID NOT NULL REFERENCES agent_runs(id),
    agent_name      VARCHAR(50) NOT NULL,
    node_name       VARCHAR(100) NOT NULL,
    input_state     JSONB NOT NULL,
    output_state    JSONB NOT NULL,
    reasoning       TEXT,               -- LLM chain-of-thought or explanation
    confidence      NUMERIC(5,4),
    tokens_used     INTEGER,
    latency_ms      INTEGER,
    executed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_agent_decisions_run_id ON agent_decisions(run_id);

-- ============================================================
-- TOOL EXECUTIONS
-- ============================================================
CREATE TABLE tool_executions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id          UUID NOT NULL REFERENCES agent_runs(id),
    tool_name       VARCHAR(100) NOT NULL,
    tool_input      JSONB NOT NULL,
    tool_output     JSONB,
    status          VARCHAR(20) CHECK (status IN ('SUCCESS','FAILED','TIMEOUT')),
    error_message   TEXT,
    latency_ms      INTEGER,
    executed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_tool_executions_run_id ON tool_executions(run_id);
CREATE INDEX idx_tool_executions_tool_name ON tool_executions(tool_name);
```

### 5.3 Knowledge Base Tables with PGVector

```sql
-- Enable PGVector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================================
-- KNOWLEDGE DOCUMENTS (Base table for all knowledge types)
-- ============================================================
CREATE TABLE knowledge_documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    doc_type        VARCHAR(20) NOT NULL CHECK (doc_type IN ('TICKET','RCA','SOP','FAQ','MANUAL')),
    title           VARCHAR(500),
    source_ref      VARCHAR(200),       -- Original ticket ID, SOP number, etc.
    content         TEXT NOT NULL,
    content_hash    VARCHAR(64),        -- SHA-256 for dedup
    tags            JSONB DEFAULT '[]',
    category        VARCHAR(100),
    sub_category    VARCHAR(100),
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metadata        JSONB DEFAULT '{}'
);

-- ============================================================
-- DOCUMENT CHUNKS + EMBEDDINGS (PGVector)
-- ============================================================
CREATE TABLE document_chunks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    chunk_index     INTEGER NOT NULL,
    chunk_text      TEXT NOT NULL,
    embedding       vector(768),        -- Gemini text-embedding-004 dimension
    token_count     INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- HNSW index for approximate nearest neighbor search
CREATE INDEX idx_document_chunks_embedding
    ON document_chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX idx_document_chunks_document_id ON document_chunks(document_id);

-- ============================================================
-- RCA PATTERNS
-- ============================================================
CREATE TABLE rca_patterns (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    pattern_name    VARCHAR(200) NOT NULL,
    symptoms        JSONB NOT NULL,         -- Array of symptom descriptors
    root_cause      TEXT NOT NULL,
    resolution_steps JSONB NOT NULL,        -- Ordered array of steps
    category        VARCHAR(100),
    occurrence_count INTEGER DEFAULT 1,
    last_seen_at    TIMESTAMPTZ,
    confidence      NUMERIC(5,4),
    is_verified     BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ============================================================
-- RESOLUTIONS (Outcome of resolved tickets)
-- ============================================================
CREATE TABLE resolutions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id           UUID UNIQUE NOT NULL REFERENCES tickets(id),
    run_id              UUID REFERENCES agent_runs(id),
    resolution_type     VARCHAR(20) NOT NULL CHECK (resolution_type IN ('AUTO','ASSISTED','HUMAN')),
    resolution_summary  TEXT NOT NULL,
    steps_taken         JSONB NOT NULL,
    tools_used          JSONB DEFAULT '[]',
    rca_pattern_id      UUID REFERENCES rca_patterns(id),
    feedback_score      INTEGER CHECK (feedback_score BETWEEN 1 AND 5),
    feedback_comment    TEXT,
    resolved_by         UUID,           -- NULL = AI, else support_agents.id
    resolved_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### 5.4 Audit and Monitoring Tables

```sql
-- ============================================================
-- AUDIT LOG (Immutable append-only)
-- ============================================================
CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    event_type      VARCHAR(100) NOT NULL,
    entity_type     VARCHAR(50),
    entity_id       UUID,
    actor_type      VARCHAR(20) CHECK (actor_type IN ('USER','AI','SYSTEM','AGENT')),
    actor_id        VARCHAR(100),
    action          TEXT NOT NULL,
    details         JSONB DEFAULT '{}',
    ip_address      INET,
    session_id      VARCHAR(200),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Partitioned by month for performance
CREATE TABLE audit_log_2026_06 PARTITION OF audit_log
    FOR VALUES FROM ('2026-06-01') TO ('2026-07-01');

CREATE INDEX idx_audit_log_entity ON audit_log(entity_type, entity_id);
CREATE INDEX idx_audit_log_created_at ON audit_log(created_at DESC);

-- ============================================================
-- CONFIDENCE METRICS (Time-series for monitoring)
-- ============================================================
CREATE TABLE confidence_metrics (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_id       UUID REFERENCES tickets(id),
    agent_name      VARCHAR(50),
    confidence      NUMERIC(5,4),
    resolution_mode VARCHAR(20),
    category        VARCHAR(100),
    recorded_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_confidence_metrics_recorded_at ON confidence_metrics(recorded_at DESC);
```

---

## 6. Microservice Breakdown

| Service | Technology | Responsibility | Port |
|---|---|---|---|
| `api-gateway` | Spring Cloud Gateway | Routing, Auth, Rate limiting, TLS | 8080 |
| `whatsapp-adapter` | Spring Boot | WA webhook, message normalization | 8081 |
| `helpdesk-adapter` | Spring Boot | Portal REST API, WebSocket | 8082 |
| `email-adapter` | Spring Boot | IMAP polling, SMTP sending | 8083 |
| `ticket-service` | Spring Boot | Ticket CRUD, SLA, assignment | 8084 |
| `parivesh-integration` | Spring Boot | Proxy to PARIVESH backend APIs | 8085 |
| `notification-service` | Spring Boot | Multi-channel notification dispatch | 8086 |
| `document-service` | Spring Boot | Attachment storage, PDF generation | 8087 |
| `ai-orchestrator` | Python FastAPI | LangGraph execution engine | 8100 |
| `rag-service` | Python FastAPI | Embedding, vector search, reranking | 8101 |
| `tool-service` | Python FastAPI | Tool registry and execution proxy | 8102 |
| `knowledge-ingestion` | Python FastAPI | Document ingestion pipeline | 8103 |
| `monitoring-service` | Spring Boot | Audit, metrics, dashboards | 8090 |

### Service Communication Matrix

```
                    ┌─────────────┬─────────────┬─────────────┬─────────────┐
                    │ Synchronous │  Asynchronous│   Events    │  Database   │
                    │   (REST)    │   (Kafka)    │             │   Access    │
┌───────────────────┼─────────────┼─────────────┼─────────────┼─────────────┤
│ api-gateway       │ routes all  │             │             │ none        │
│ whatsapp-adapter  │ ticket-svc  │ publish     │             │ none        │
│ helpdesk-adapter  │ ticket-svc  │ publish     │             │ none        │
│ email-adapter     │ ticket-svc  │ publish     │             │ none        │
│ ticket-service    │ parivesh-   │ subscribe + │ SLA breach  │ tickets DB  │
│                   │ integration │ publish     │             │             │
│ ai-orchestrator   │ tool-svc,   │ subscribe + │             │ agent_runs  │
│                   │ rag-service │ publish     │             │ decisions   │
│ rag-service       │             │             │             │ pgvector    │
│ tool-service      │ parivesh-   │             │             │ tool_exec   │
│                   │ integration │             │             │             │
│ notification-svc  │ WA/email    │ subscribe   │             │ none        │
│                   │ adapters    │             │             │             │
└───────────────────┴─────────────┴─────────────┴─────────────┴─────────────┘
```

---

## 7. API Contracts

### 7.1 Ticket Ingestion API (ticket-service)

```yaml
# POST /api/v1/tickets
Request:
  Content-Type: application/json
  Authorization: Bearer {jwt_token}
  Body:
    channel: "WHATSAPP" | "HELPDESK" | "EMAIL" | "API"
    userPhone: "+91XXXXXXXXXX"   # for WhatsApp
    userEmail: "user@example.com"
    title: "Unable to submit Form-1 for proposal EC/2026/12345"
    description: "Full description text"
    proposalId: "EC/2026/12345"   # optional
    priority: "HIGH"              # optional, default MEDIUM
    attachments:
      - filename: "screenshot.png"
        base64Content: "..."
        mimeType: "image/png"

Response 201:
  ticketId: "uuid"
  ticketNumber: "TKT-2026-001234"
  status: "OPEN"
  estimatedResolutionTime: "PT4H"
  message: "Ticket created successfully"
```

### 7.2 AI Orchestrator API (ai-orchestrator)

```yaml
# POST /api/v1/agent/process
Request:
  Content-Type: application/json
  X-Internal-Key: {service_api_key}
  Body:
    ticketId: "uuid"
    ticketData:
      title: "..."
      description: "..."
      channel: "WHATSAPP"
      userType: "PROJECT_PROPONENT"
      proposalId: "EC/2026/12345"

Response 200:
  runId: "uuid"
  status: "COMPLETED" | "ESCALATED" | "FAILED"
  confidenceScore: 0.92
  resolutionMode: "AUTO" | "ASSISTED" | "HUMAN"
  resolution:
    summary: "The issue was caused by..."
    steps:
      - step: 1
        action: "Verified proposal status via WorkflowStatusTool"
        result: "Proposal in PENDING_CORRECTION state"
      - step: 2
        action: "Identified required correction field"
        result: "EIA report attachment missing"
    responseMessage: "Dear user, your proposal EC/2026/12345 requires..."
  toolsUsed:
    - toolName: "WorkflowStatusTool"
      latencyMs: 245
      status: "SUCCESS"
  escalationReason: null

# GET /api/v1/agent/runs/{runId}
Response 200:
  runId: "uuid"
  ticketId: "uuid"
  status: "COMPLETED"
  graphStateSnapshot: {...}
  agentDecisions: [...]
  auditTrail: [...]
```

### 7.3 Tool Service API (tool-service)

```yaml
# POST /api/v1/tools/execute
Request:
  toolName: "ProposalLookupTool"
  parameters:
    proposalId: "EC/2026/12345"

Response 200:
  toolName: "ProposalLookupTool"
  status: "SUCCESS"
  result:
    proposalId: "EC/2026/12345"
    title: "Coal Mining Project - Jharkhand"
    category: "B1"
    currentStage: "SCOPING"
    applicantName: "XYZ Mining Ltd"
    submittedAt: "2026-01-15T10:30:00Z"
  latencyMs: 178
  executedAt: "2026-06-01T14:22:00Z"
```

### 7.4 WhatsApp Webhook Contract

```yaml
# POST /webhook/whatsapp (inbound from Meta)
# Signature: X-Hub-Signature-256: sha256={hmac}
Body (Meta Cloud API format):
  object: "whatsapp_business_account"
  entry:
    - id: "WABA_ID"
      changes:
        - value:
            messaging_product: "whatsapp"
            metadata:
              display_phone_number: "91XXXXXXXXXX"
              phone_number_id: "PHONE_ID"
            contacts:
              - wa_id: "91XXXXXXXXXX"
                profile:
                  name: "User Name"
            messages:
              - id: "wamid.xxx"
                from: "91XXXXXXXXXX"
                timestamp: "1717228800"
                type: "text"
                text:
                  body: "I am unable to submit my proposal..."
```

---

## 8. Agent Design

### 8.1 Ticket Analysis Agent

```python
# Responsibilities:
# 1. Classify ticket category (TECHNICAL, PROCESS, PAYMENT, ACCESS, DATA)
# 2. Extract entities (proposalId, userId, formName, error codes)
# 3. Detect intent (INFORMATION_REQUEST, BUG_REPORT, ACCESS_ISSUE, etc.)
# 4. Assign initial confidence score
# 5. Detect language and translate if needed

class TicketAnalysisAgent:
    SYSTEM_PROMPT = """
    You are a PARIVESH support ticket analyzer. 
    PARIVESH is India's environmental clearance platform for project proposals.
    
    Analyze the given support ticket and extract:
    1. Category: TECHNICAL | PROCESS | PAYMENT | ACCESS | DATA | OTHER
    2. Sub-category: Specific area (e.g., FORM_SUBMISSION, PAYMENT_FAILURE, etc.)
    3. Entities: {proposalId, userId, formType, errorCode, module, feature}
    4. Intent: INFORMATION_REQUEST | BUG_REPORT | ACCESS_ISSUE | DATA_CORRECTION | GUIDANCE
    5. Urgency: CRITICAL | HIGH | MEDIUM | LOW (based on business impact)
    6. Affected users: AUTHORITY | PROJECT_PROPONENT | CONSULTANT | SEIAA | MOEFCC
    7. Similar ticket keywords: 3-5 search terms for RAG lookup
    
    Output structured JSON only.
    """
    
    def analyze(self, state: AgentState) -> AgentState:
        # 1. Build prompt with ticket content
        # 2. Call Gemini Flash with structured output
        # 3. Validate output with Pydantic
        # 4. Update state.classification
        # 5. Log decision to audit trail
        # 6. Return updated state
```

### 8.2 RCA Agent

```python
# Responsibilities:
# 1. Perform vector search on historical tickets (top-5 similar)
# 2. Perform vector search on RCA repository
# 3. Match against known RCA patterns (structured patterns)
# 4. Build causal chain using LLM reasoning
# 5. Score confidence on root cause identification

class RCAAgent:
    SYSTEM_PROMPT = """
    You are a Root Cause Analysis expert for the PARIVESH environmental clearance system.
    
    Given:
    - Current ticket classification
    - Similar historical tickets (from vector search)
    - Known RCA patterns
    - PARIVESH system context
    
    Identify:
    1. Most likely root cause (primary and contributing factors)
    2. Causal chain (step-by-step reasoning)
    3. Affected components (DB, API, UI, Integration, Configuration)
    4. Confidence score (0.0 to 1.0) with justification
    5. Recommended investigation steps
    6. Required tool calls to confirm root cause
    
    Be specific. Reference actual PARIVESH modules and workflows.
    """
```

### 8.3 Resolution Agent (Tool-Using)

```python
# Responsibilities:
# 1. Select relevant tools based on RCA result
# 2. Execute tools in logical sequence
# 3. Synthesize tool results into resolution steps
# 4. Draft user-facing response message
# 5. For safe actions: execute resolution automatically
# 6. For risky actions: prepare resolution plan for validation

class ResolutionAgent:
    SYSTEM_PROMPT = """
    You are a PARIVESH AI Support Engineer. You have access to tools to 
    investigate and resolve support tickets.
    
    Available tools: {tool_list}
    
    Process:
    1. Based on the RCA, identify which tools to call
    2. Call tools to gather evidence and perform safe actions
    3. Synthesize findings into a clear resolution
    4. Draft a response in the user's preferred language (Hindi/English)
    5. Mark actions that require human approval
    
    SAFETY RULES:
    - NEVER modify proposal data without explicit human approval
    - NEVER reveal internal system details to external users
    - NEVER execute payment transactions
    - ALWAYS log every action taken
    """
    
    # Tools bound to this agent:
    tools = [
        proposal_lookup_tool,
        workflow_status_tool,
        authority_mapping_tool,
        user_role_tool,
        payment_status_tool,
        notification_status_tool,
        log_analysis_tool,
        database_query_tool,
        # pdf_generation_tool - requires validation approval
    ]
```

### 8.4 Validation Agent

```python
# Responsibilities:
# 1. Verify resolution completeness (does it address all issues?)
# 2. Check safety of proposed actions (no harmful side effects)
# 3. Validate response quality (accurate, clear, actionable)
# 4. Final confidence scoring
# 5. Decide: AUTO_RESOLVE | ASSISTED | ESCALATE

class ValidationAgent:
    CONFIDENCE_THRESHOLDS = {
        "AUTO_RESOLVE": 0.85,
        "ASSISTED": 0.60,
        "ESCALATE": 0.0
    }
    
    SYSTEM_PROMPT = """
    You are a quality assurance validator for AI-generated support resolutions.
    
    Evaluate:
    1. Completeness: Does the resolution address the root cause fully?
    2. Accuracy: Are the facts correct based on tool outputs?
    3. Safety: Could this resolution cause harm or data loss?
    4. Clarity: Is the user response clear and actionable?
    5. Compliance: Does it follow PARIVESH support SOPs?
    
    Output:
    - Overall confidence score (0.0-1.0)
    - Resolution mode: AUTO | ASSISTED | HUMAN
    - Validation issues (if any)
    - Approved steps vs steps requiring human review
    """
```

### 8.5 Escalation Agent

```python
# Responsibilities:
# 1. Package complete context bundle for human agent
# 2. Route to appropriate team based on category
# 3. Set escalation priority
# 4. Notify user about escalation with ETA
# 5. Create structured briefing for human agent

class EscalationAgent:
    TEAM_ROUTING = {
        "TECHNICAL": "tech-support-team",
        "PAYMENT": "finance-team",
        "ACCESS": "admin-team",
        "PROCESS": "domain-expert-team",
        "DATA": "data-team"
    }
    
    def create_context_bundle(self, state: AgentState) -> ContextBundle:
        return ContextBundle(
            ticket_summary=state.raw_ticket,
            classification=state.classification,
            rca_result=state.rca_result,
            resolution_attempts=state.resolution_plan,
            confidence_score=state.confidence_score,
            validation_issues=state.validation_result.issues,
            tool_outputs=state.tool_calls,
            similar_tickets=state.similar_tickets,
            recommended_next_steps=self._suggest_steps(state),
            urgency=self._calculate_urgency(state)
        )
```

### 8.6 LangGraph State Machine Definition

```python
from langgraph.graph import StateGraph, END
from typing import Literal

def route_after_validation(state: AgentState) -> Literal["auto_resolve", "assisted", "escalate"]:
    if state.confidence_score >= 0.85 and not state.validation_result.has_unsafe_actions:
        return "auto_resolve"
    elif state.confidence_score >= 0.60:
        return "assisted"
    else:
        return "escalate"

def route_after_analysis(state: AgentState) -> Literal["perform_rca", "escalate"]:
    # Escalate immediately for CRITICAL tickets with certain patterns
    if state.raw_ticket.priority == "CRITICAL" and state.classification.requires_immediate_human:
        return "escalate"
    return "perform_rca"

# Build the graph
workflow = StateGraph(AgentState)

workflow.add_node("analyze_ticket", ticket_analysis_agent.analyze)
workflow.add_node("perform_rca", rca_agent.perform_rca)
workflow.add_node("resolve", resolution_agent.resolve)
workflow.add_node("validate", validation_agent.validate)
workflow.add_node("auto_resolve", resolution_layer.auto_resolve)
workflow.add_node("assisted_resolve", resolution_layer.assisted_resolve)
workflow.add_node("escalate", escalation_agent.escalate)

workflow.set_entry_point("analyze_ticket")

workflow.add_conditional_edges("analyze_ticket", route_after_analysis)
workflow.add_edge("perform_rca", "resolve")
workflow.add_edge("resolve", "validate")
workflow.add_conditional_edges("validate", route_after_validation)
workflow.add_edge("auto_resolve", END)
workflow.add_edge("assisted_resolve", END)
workflow.add_edge("escalate", END)

app = workflow.compile(checkpointer=postgres_checkpointer)
```

---

## 9. Tool Design

### 9.1 Tool Registry

Each tool follows the LangChain `@tool` pattern with structured input/output:

```python
from langchain_core.tools import tool
from pydantic import BaseModel, Field

# ── Tool 1: Proposal Lookup ──────────────────────────────────────────
class ProposalLookupInput(BaseModel):
    proposal_id: str = Field(description="PARIVESH proposal ID, e.g. EC/2026/12345")

@tool("ProposalLookupTool", args_schema=ProposalLookupInput)
def proposal_lookup_tool(proposal_id: str) -> dict:
    """
    Retrieve full details of a PARIVESH proposal including current status,
    category, applicant info, and workflow stage.
    Use this when the ticket mentions a proposal ID or proposal-related issues.
    """
    response = parivesh_client.get(f"/api/proposals/{proposal_id}", timeout=10)
    return response.json()

# ── Tool 2: Workflow Status ──────────────────────────────────────────
class WorkflowStatusInput(BaseModel):
    proposal_id: str = Field(description="PARIVESH proposal ID")
    include_history: bool = Field(default=False, description="Include workflow history")

@tool("WorkflowStatusTool", args_schema=WorkflowStatusInput)
def workflow_status_tool(proposal_id: str, include_history: bool = False) -> dict:
    """
    Get the current workflow stage, pending actions, and bottlenecks
    for a given proposal. Identifies which authority needs to act next.
    """
    ...

# ── Tool 3: Authority Mapping ────────────────────────────────────────
class AuthorityMappingInput(BaseModel):
    category: str = Field(description="Project category: A, B1, B2")
    state: str = Field(description="State code, e.g. JH, MH, DL")
    sector: str = Field(description="Sector type, e.g. MINING, INFRASTRUCTURE")

@tool("AuthorityMappingTool", args_schema=AuthorityMappingInput)
def authority_mapping_tool(category: str, state: str, sector: str) -> dict:
    """
    Determine which authority (MoEFCC, SEIAA, SEAC) is responsible
    for a proposal based on category, state, and sector.
    """
    ...

# ── Tool 4: User Role ────────────────────────────────────────────────
@tool("UserRoleTool")
def user_role_tool(user_id: str) -> dict:
    """
    Get roles, permissions, and associated proposals for a PARIVESH user.
    Use to understand what actions a user is authorized to perform.
    """
    ...

# ── Tool 5: Payment Status ───────────────────────────────────────────
@tool("PaymentStatusTool")
def payment_status_tool(proposal_id: str) -> dict:
    """
    Check payment status for proposal fees, including transaction history,
    pending amounts, and payment gateway references.
    NEVER trigger payments - read-only.
    """
    ...

# ── Tool 6: PDF Generation ───────────────────────────────────────────
class PDFGenerationInput(BaseModel):
    template_type: str = Field(description="Template: RESOLUTION_LETTER, ESCALATION_NOTICE")
    data: dict = Field(description="Template variables")

@tool("PDFGenerationTool", args_schema=PDFGenerationInput)
def pdf_generation_tool(template_type: str, data: dict) -> dict:
    """
    Generate official PDF documents from templates.
    Returns a signed URL to the generated document.
    Requires validation_approved=True in agent state.
    """
    ...

# ── Tool 7: Notification Status ─────────────────────────────────────
@tool("NotificationStatusTool")
def notification_status_tool(ticket_id: str) -> dict:
    """
    Check status of all notifications sent for a ticket across channels.
    Identify if user received responses and their delivery status.
    """
    ...

# ── Tool 8: Log Analysis ─────────────────────────────────────────────
class LogAnalysisInput(BaseModel):
    service: str = Field(description="Service name to search logs for")
    time_range_hours: int = Field(default=24, description="Hours to look back")
    error_pattern: str = Field(description="Error pattern or exception to search")

@tool("LogAnalysisTool", args_schema=LogAnalysisInput)
def log_analysis_tool(service: str, time_range_hours: int, error_pattern: str) -> dict:
    """
    Search application logs for errors, exceptions, or patterns related to
    the reported issue. Returns relevant log excerpts with timestamps.
    Sanitizes sensitive data before returning.
    """
    ...

# ── Tool 9: Database Query ───────────────────────────────────────────
class DatabaseQueryInput(BaseModel):
    query_name: str = Field(description="Named query from approved query library")
    parameters: dict = Field(description="Query parameters")

@tool("DatabaseQueryTool", args_schema=DatabaseQueryInput)
def database_query_tool(query_name: str, parameters: dict) -> dict:
    """
    Execute pre-approved read-only named queries against PARIVESH database.
    Only queries in the approved query library can be executed.
    No dynamic SQL - prevents injection attacks.
    """
    approved_queries = query_registry.get(query_name)
    if not approved_queries:
        raise ValueError(f"Query '{query_name}' is not in the approved library")
    ...
```

---

## 10. RAG Architecture

### 10.1 Document Ingestion Pipeline

```
Raw Documents                 Ingestion Pipeline               PGVector Store
─────────────                 ──────────────────               ──────────────
Historical Tickets     ──▶   1. Load & Parse                  document_chunks
(CSV/DB export)               2. Clean & Normalize     ──▶    (id, chunk_text,
SOP Documents (PDF)    ──▶   3. Chunk (512 tokens,            embedding,
FAQ Database (JSON)    ──▶      50 token overlap)             metadata,
RCA Reports (PDF)      ──▶   4. Generate Embeddings           doc_type)
                              5. Store with metadata
                              6. Index with HNSW
```

### 10.2 Retrieval Strategy

```python
class RAGService:
    
    async def retrieve_context(
        self, 
        query: str, 
        doc_types: list[str],
        top_k: int = 5,
        rerank: bool = True
    ) -> list[RetrievedChunk]:
        
        # Step 1: Embed the query
        query_embedding = await self.embedding_model.embed(query)
        
        # Step 2: Vector similarity search (HNSW, cosine)
        chunks = await self.pgvector_client.similarity_search(
            embedding=query_embedding,
            doc_types=doc_types,
            top_k=top_k * 3,    # Fetch more for reranking
            threshold=0.70       # Minimum similarity threshold
        )
        
        # Step 3: Rerank using cross-encoder (Gemini or local model)
        if rerank and len(chunks) > top_k:
            chunks = await self.reranker.rerank(query, chunks, top_k=top_k)
        
        # Step 4: Fetch parent document metadata
        return self._enrich_with_metadata(chunks[:top_k])
    
    async def hybrid_search(self, query: str) -> list[RetrievedChunk]:
        """
        Combine dense vector search with sparse BM25 keyword search.
        Merge results using Reciprocal Rank Fusion (RRF).
        """
        dense_results = await self.retrieve_context(query, rerank=False)
        sparse_results = await self.bm25_search(query)
        return self._reciprocal_rank_fusion(dense_results, sparse_results)
```

### 10.3 Embedding Configuration

```python
# Primary: Google text-embedding-004 (768 dimensions)
# Fallback: sentence-transformers/paraphrase-multilingual-mpnet-base-v2
# Supports: English + Hindi (critical for PARIVESH user base)

EMBEDDING_CONFIG = {
    "model": "models/text-embedding-004",
    "task_type": "RETRIEVAL_DOCUMENT",  # or RETRIEVAL_QUERY for queries
    "dimensions": 768,
    "batch_size": 100,
    "max_retries": 3
}

CHUNKING_CONFIG = {
    "chunk_size": 512,          # tokens
    "chunk_overlap": 50,        # tokens
    "separators": ["\n\n", "\n", ". ", "। "],  # Hindi-aware separator
    "length_function": tiktoken_len
}
```

### 10.4 Context Window Assembly

```
System Prompt (fixed)
    + Ticket Context (classification, entities)
    + RAG Context (top-5 relevant chunks)
    + Tool Results (from tool calls)
    + Conversation History (last 10 messages)
    + Response Format Instructions
    ─────────────────────────────────────────
    Total: ~8,000 tokens (fits Gemini Flash 1M context efficiently)
```

---

## 11. Deployment Architecture

### 11.1 Kubernetes Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                   KUBERNETES CLUSTER (GKE / EKS / On-prem)           │
│                                                                        │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  INGRESS LAYER                                                  │  │
│  │  ┌────────────────────┐   ┌────────────────────────────────┐   │  │
│  │  │  NGINX Ingress     │   │   Cert-Manager (Let's Encrypt) │   │  │
│  │  │  Controller        │   │   or Internal CA               │   │  │
│  │  └────────────────────┘   └────────────────────────────────┘   │  │
│  └─────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  SPRING BOOT NAMESPACE (java-services)                          │  │
│  │  Deployment: api-gateway        (2 replicas, HPA 2-10)         │  │
│  │  Deployment: whatsapp-adapter   (2 replicas)                   │  │
│  │  Deployment: helpdesk-adapter   (2 replicas)                   │  │
│  │  Deployment: email-adapter      (1 replica, CronJob for IMAP)  │  │
│  │  Deployment: ticket-service     (3 replicas, HPA)              │  │
│  │  Deployment: notification-svc   (2 replicas)                   │  │
│  │  Deployment: parivesh-integ     (2 replicas)                   │  │
│  │  Deployment: document-service   (2 replicas)                   │  │
│  │  Deployment: monitoring-service (1 replica)                    │  │
│  └─────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  PYTHON NAMESPACE (ai-services)                                 │  │
│  │  Deployment: ai-orchestrator    (2 replicas, HPA 2-8)          │  │
│  │  Deployment: rag-service        (2 replicas)                   │  │
│  │  Deployment: tool-service       (2 replicas)                   │  │
│  │  Deployment: knowledge-ingest   (1 replica)                    │  │
│  └─────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌─────────────────────────────────────────────────────────────────┐  │
│  │  DATA NAMESPACE (data-services)                                 │  │
│  │  StatefulSet: postgresql-primary  (PVC: 500GB SSD)             │  │
│  │  StatefulSet: postgresql-replica  (Read replicas: 2)           │  │
│  │  StatefulSet: kafka-cluster       (3 brokers)                  │  │
│  │  StatefulSet: zookeeper           (3 nodes)                    │  │
│  │  StatefulSet: redis-cluster       (1 primary + 2 replicas)     │  │
│  └─────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────┘
```

### 11.2 Resource Requirements

| Service | CPU Request | CPU Limit | Memory Request | Memory Limit |
|---|---|---|---|---|
| api-gateway | 500m | 2000m | 512Mi | 1Gi |
| ai-orchestrator | 1000m | 4000m | 1Gi | 4Gi |
| rag-service | 1000m | 4000m | 2Gi | 8Gi |
| ticket-service | 500m | 2000m | 512Mi | 2Gi |
| postgresql | 2000m | 8000m | 4Gi | 16Gi |
| kafka (per broker) | 1000m | 4000m | 2Gi | 8Gi |
| redis | 500m | 2000m | 1Gi | 4Gi |

---

## 12. Security Architecture

### 12.1 Authentication & Authorization

```
External Users ──▶ API Gateway ──▶ JWT Validation (Keycloak/Auth0)
                                        │
                                        ▼
                              Role-Based Access Control (RBAC)
                              ┌─────────────────────────────────┐
                              │ Roles:                          │
                              │  - ROLE_USER (end users)        │
                              │  - ROLE_SUPPORT (agents)        │
                              │  - ROLE_SUPERVISOR (managers)   │
                              │  - ROLE_ADMIN (administrators)  │
                              │  - ROLE_AI_SERVICE (internal)   │
                              └─────────────────────────────────┘

Internal Service-to-Service:
  - Mutual TLS (mTLS) between all services
  - Service Mesh: Istio or Linkerd
  - Internal API keys for AI services (rotated every 90 days)
```

### 12.2 Data Security

```
At Rest:
  - PostgreSQL: AES-256 encryption (pgcrypto for sensitive columns)
  - Kafka: Encrypted topics
  - MinIO/S3: SSE-S3 or SSE-KMS
  - Kubernetes Secrets: Sealed Secrets or HashiCorp Vault

In Transit:
  - All external: TLS 1.3 minimum
  - Internal: mTLS via Istio service mesh
  - Kafka: TLS + SASL authentication

Sensitive Data Handling:
  - PII masking in logs (phone numbers, emails, Aadhaar)
  - Tool outputs sanitized before LLM context injection
  - Database Query Tool: No raw SQL, only named queries
  - Audit logs: Immutable (append-only, no DELETE/UPDATE)
```

### 12.3 LLM Security Controls

```
Prompt Injection Prevention:
  - Input sanitization before LLM calls
  - System prompt separation from user content
  - Output validation against expected schema
  - Hallucination detection via tool result cross-check

Rate Limiting:
  - Per-user: 50 requests/hour
  - Per-channel: 1000 requests/hour
  - AI service: 100 concurrent LLM calls

Content Filtering:
  - Output checked against PARIVESH domain vocabulary
  - Sensitive data patterns stripped from LLM responses
  - All LLM calls logged with input/output hash
```

### 12.4 Compliance

```
- CERT-In guidelines for government IT systems
- MeitY cloud policy compliance
- Data residency: All data within Indian data centers
- DPDP Act 2023 compliance (Personal Data Protection)
- Audit trail retention: 7 years (immutable)
- VAPT testing: Quarterly
- Penetration testing: Bi-annual
```

---

## 13. Development Roadmap

### Phase 1: POC (Weeks 1-6)
- Single channel (WhatsApp only)
- Basic ticket ingestion and classification
- Simple RCA with vector search
- 3 tools: ProposalLookup, WorkflowStatus, UserRole
- PostgreSQL + PGVector setup
- Gemini Flash integration
- Manual escalation only

### Phase 2: MVP (Weeks 7-16)
- All 4 channels (WhatsApp, Helpdesk, Email, API)
- Complete 5-agent LangGraph pipeline
- All 9 tools implemented
- Full RAG system with knowledge ingestion
- Auto-resolution for top 20 ticket categories
- Human escalation portal (basic)
- Monitoring dashboard
- Security hardening

### Phase 3: Production Beta (Weeks 17-24)
- Performance optimization (sub-5s response target)
- Feedback loop: human resolutions feed back into knowledge base
- Advanced analytics: confidence trend, resolution rate
- SLA enforcement automation
- Hindi language support
- Load testing and capacity planning
- Security audit and VAPT

### Phase 4: Full Production (Weeks 25-32)
- Multi-language support (regional languages)
- Predictive escalation (before SLA breach)
- Proactive notifications (workflow stall detection)
- Knowledge base auto-curation
- Integration with NIC monitoring systems
- DR testing and documentation

---

## 14. MVP Scope

### Included in MVP

| # | Feature | Priority |
|---|---|---|
| 1 | WhatsApp + Helpdesk + Email ingestion | P0 |
| 2 | Ticket normalization and storage | P0 |
| 3 | TicketAnalysisAgent (classify + extract entities) | P0 |
| 4 | RCAAgent with vector search (top-5 retrieval) | P0 |
| 5 | ResolutionAgent with 9 tools | P0 |
| 6 | ValidationAgent with confidence scoring | P0 |
| 7 | EscalationAgent with context bundle | P0 |
| 8 | Auto-resolution for PROCESS + ACCESS ticket types | P1 |
| 9 | RAG knowledge base (historical tickets + SOPs + FAQs) | P0 |
| 10 | Human escalation portal (Spring Boot + Angular) | P1 |
| 11 | Audit logging (immutable) | P0 |
| 12 | Agent decision explainability panel | P1 |
| 13 | Basic monitoring dashboard | P1 |
| 14 | WhatsApp response (template messages) | P0 |
| 15 | Email response | P0 |

### Excluded from MVP

- Proactive monitoring / predictive escalation
- Regional language support (beyond Hindi)
- PDF generation tool
- Log analysis tool (requires log infrastructure access)
- Mobile app for human agents
- Advanced analytics / BI dashboards

### MVP Success Metrics

| Metric | Target |
|---|---|
| Ticket classification accuracy | ≥ 90% |
| Auto-resolution rate | ≥ 40% of tickets |
| Average response time (auto) | < 30 seconds |
| Average response time (escalated) | < 4 hours |
| Human escalation accuracy | ≥ 95% of escalated tickets correctly categorized |
| System uptime | ≥ 99.5% |

---

## 15. POC Scope

### POC Objectives (Weeks 1-6)

1. **Prove Gemini Flash can classify PARIVESH tickets accurately** (target: ≥ 85% on 50-ticket test set)
2. **Prove PGVector retrieval returns relevant historical tickets** (target: precision@5 ≥ 0.80)
3. **Prove LangGraph can orchestrate 3 agents end-to-end** without failures
4. **Prove ProposalLookup + WorkflowStatus tools work** against PARIVESH staging API
5. **Prove WhatsApp webhook integration works** with Meta Cloud API sandbox
6. **Prove a ticket can flow end-to-end** from WhatsApp message to auto-reply within 60 seconds

### POC Deliverables

```
poc/
├── docker-compose.yml              # One-command local setup
├── seed-data/
│   ├── sample_tickets_50.csv       # 50 labeled sample tickets
│   ├── sop_documents/              # 5 sample SOPs
│   └── faq.json                    # 50 sample FAQs
├── python-ai/
│   ├── agents/                     # 3 agents (analyze, rca, resolve)
│   ├── tools/                      # 3 tools (proposal, workflow, user)
│   ├── rag/                        # Basic RAG pipeline
│   └── main.py                     # FastAPI app
├── spring-boot/
│   ├── ticket-service/             # Basic ticket CRUD
│   └── whatsapp-adapter/           # Webhook handler
├── database/
│   ├── schema.sql                  # Core tables + pgvector
│   └── seed.sql                    # Test data
├── evaluation/
│   ├── classification_eval.py      # Accuracy measurement
│   └── retrieval_eval.py           # Precision@k measurement
└── README.md                       # Setup and run instructions
```

### POC Technology Choices to Validate

| Decision | Options | POC Validates |
|---|---|---|
| LLM | Gemini Flash | Cost, latency, accuracy |
| Embedding | text-embedding-004 | Hindi quality, retrieval precision |
| Vector DB | PGVector vs dedicated Chroma | Performance at 10K docs |
| Orchestration | LangGraph 0.3 | State management, reliability |
| Channel | Meta Cloud API | Webhook reliability, template approval |

---

## 16. Production Rollout Strategy

### Stage 1: Controlled Pilot (Month 7)
- **Scope**: 10 internal support agents, 100 real tickets/day
- **Mode**: Assisted only (AI suggests, human approves all actions)
- **Goal**: Calibrate confidence thresholds with real data
- **Exit criteria**: AI suggestion acceptance rate ≥ 70%

### Stage 2: Limited Auto-Resolution (Month 8-9)
- **Scope**: 50 agents, 500 tickets/day
- **Mode**: Auto-resolve for LOW + MEDIUM priority, specific categories
- **Goal**: Validate auto-resolution safety and accuracy
- **Exit criteria**: Auto-resolution accuracy ≥ 95%, zero critical errors

### Stage 3: Full Auto-Resolution (Month 10-11)
- **Scope**: All support agents, all channels
- **Mode**: Full pipeline (auto for conf ≥ 0.85, assisted for 0.60-0.85, escalate < 0.60)
- **Goal**: Achieve target resolution metrics
- **Exit criteria**: All MVP success metrics met for 30 consecutive days

### Stage 4: Production Hardening (Month 12)
- Performance optimization based on production telemetry
- Knowledge base curation from 2000+ real resolutions
- Confidence threshold tuning per category
- Disaster recovery drill
- Security audit sign-off
- Training for all support staff

### Rollback Plan

```
Trigger conditions for rollback:
  - Auto-resolution accuracy drops below 90%
  - Critical P0/P1 ticket mishandled by AI
  - Any data security incident
  - System availability < 99%

Rollback procedure:
  1. Toggle feature flag: AI_AUTO_RESOLVE=false (instant, no downtime)
  2. All tickets route to human agents
  3. AI continues in "suggestion mode" for assisted resolution
  4. Investigate root cause
  5. Fix, test, gradual re-enable
```

### Monitoring KPIs for Go/No-Go

```
Green (proceed):  Auto-resolution rate > 40%, accuracy > 95%, p95 latency < 5s
Yellow (monitor): Auto-resolution rate 30-40%, accuracy 90-95%, p95 latency 5-10s
Red (rollback):   Auto-resolution accuracy < 90% OR any P0 incident
```

---

*End of Architecture Document — PARIVESH AI Support Resolution Platform v1.0*
