# Python AI Services — Folder Structure
# PARIVESH AI Support Resolution Platform

parivesh-ai-services/
│
├── pyproject.toml                          # Python project config (uv / poetry)
├── .env.example                            # Environment variable template
├── docker-compose.dev.yml                  # Local dev compose
│
├── ai_orchestrator/                        # LangGraph Orchestration Service
│   ├── main.py                             # FastAPI app entry point (port 8100)
│   ├── requirements.txt
│   ├── Dockerfile
│   │
│   ├── api/
│   │   ├── __init__.py
│   │   ├── router.py                       # FastAPI routers
│   │   ├── v1/
│   │   │   ├── agent_routes.py             # POST /api/v1/agent/process
│   │   │   ├── run_routes.py               # GET /api/v1/agent/runs/{runId}
│   │   │   └── health_routes.py
│   │   └── dependencies.py                 # FastAPI dependency injection
│   │
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base_agent.py                   # Abstract base with audit logging
│   │   ├── ticket_analysis_agent.py        # Agent 1: classify + extract
│   │   ├── rca_agent.py                    # Agent 2: root cause analysis
│   │   ├── resolution_agent.py             # Agent 3: tool-using resolver
│   │   ├── validation_agent.py             # Agent 4: verify + score confidence
│   │   └── escalation_agent.py             # Agent 5: package + route escalation
│   │
│   ├── graph/
│   │   ├── __init__.py
│   │   ├── state.py                        # AgentState TypedDict definition
│   │   ├── graph_builder.py                # LangGraph StateGraph construction
│   │   ├── routers.py                      # Conditional edge routing functions
│   │   └── checkpointer.py                 # PostgreSQL checkpointer setup
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── ticket.py                       # Pydantic TicketDTO
│   │   ├── classification.py               # TicketClassification schema
│   │   ├── rca.py                          # RCAResult schema
│   │   ├── resolution.py                   # ResolutionPlan schema
│   │   ├── validation.py                   # ValidationResult schema
│   │   └── escalation.py                   # ContextBundle schema
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── llm_service.py                  # Gemini Flash client wrapper
│   │   ├── run_service.py                  # Manage agent run lifecycle
│   │   └── audit_service.py               # Write to agent_decisions table
│   │
│   ├── kafka/
│   │   ├── __init__.py
│   │   ├── consumer.py                     # Consume tickets.ai-ready
│   │   └── producer.py                     # Publish resolution events
│   │
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py                     # Pydantic Settings (env vars)
│   │   └── logging_config.py              # Structured JSON logging
│   │
│   └── tests/
│       ├── test_ticket_analysis.py
│       ├── test_rca_agent.py
│       ├── test_resolution_agent.py
│       └── test_graph_flow.py
│
├── rag_service/                            # RAG Retrieval Service
│   ├── main.py                             # FastAPI app (port 8101)
│   ├── requirements.txt
│   ├── Dockerfile
│   │
│   ├── api/
│   │   └── v1/
│   │       ├── retrieval_routes.py         # POST /api/v1/rag/retrieve
│   │       └── search_routes.py            # POST /api/v1/rag/hybrid-search
│   │
│   ├── retrieval/
│   │   ├── __init__.py
│   │   ├── retriever.py                    # Main RAG retrieval pipeline
│   │   ├── embedder.py                     # Gemini text-embedding-004 client
│   │   ├── reranker.py                     # Cross-encoder reranking
│   │   └── bm25_searcher.py               # Sparse keyword search
│   │
│   ├── database/
│   │   ├── __init__.py
│   │   ├── pgvector_client.py             # asyncpg + pgvector queries
│   │   └── queries.py                      # SQL query templates
│   │
│   ├── models/
│   │   ├── retrieval_request.py
│   │   └── retrieval_response.py
│   │
│   ├── config/
│   │   └── settings.py
│   │
│   └── tests/
│       ├── test_retriever.py
│       └── test_embedder.py
│
├── tool_service/                           # Tool Registry and Execution
│   ├── main.py                             # FastAPI app (port 8102)
│   ├── requirements.txt
│   ├── Dockerfile
│   │
│   ├── api/
│   │   └── v1/
│   │       ├── tool_routes.py              # POST /api/v1/tools/execute
│   │       └── registry_routes.py         # GET /api/v1/tools/list
│   │
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── registry.py                     # Tool registry (name → function map)
│   │   ├── base_tool.py                    # Base tool with retry + logging
│   │   ├── proposal_lookup_tool.py
│   │   ├── workflow_status_tool.py
│   │   ├── authority_mapping_tool.py
│   │   ├── user_role_tool.py
│   │   ├── payment_status_tool.py
│   │   ├── pdf_generation_tool.py
│   │   ├── notification_status_tool.py
│   │   ├── log_analysis_tool.py
│   │   └── database_query_tool.py
│   │
│   ├── clients/
│   │   ├── __init__.py
│   │   ├── parivesh_client.py             # HTTP client for Spring Boot APIs
│   │   └── query_registry.py              # Approved named queries
│   │
│   ├── models/
│   │   ├── tool_request.py
│   │   └── tool_response.py
│   │
│   ├── config/
│   │   └── settings.py
│   │
│   └── tests/
│       ├── test_proposal_lookup.py
│       └── test_tools_integration.py
│
├── knowledge_ingestion/                    # Document ingestion pipeline
│   ├── main.py                             # FastAPI app (port 8103)
│   ├── requirements.txt
│   ├── Dockerfile
│   │
│   ├── api/
│   │   └── v1/
│   │       ├── ingest_routes.py            # POST /api/v1/knowledge/ingest
│   │       └── status_routes.py            # GET /api/v1/knowledge/status/{jobId}
│   │
│   ├── pipeline/
│   │   ├── __init__.py
│   │   ├── document_loader.py             # Load CSV, PDF, JSON, DB
│   │   ├── text_cleaner.py               # Clean and normalize text
│   │   ├── chunker.py                     # RecursiveCharacterTextSplitter
│   │   ├── embedder.py                    # Batch embedding with Gemini
│   │   └── storage_writer.py             # Write to PostgreSQL + PGVector
│   │
│   ├── loaders/
│   │   ├── ticket_loader.py              # Load historical tickets from DB
│   │   ├── pdf_loader.py                 # Load SOPs from PDF files
│   │   ├── faq_loader.py                 # Load FAQs from JSON
│   │   └── rca_loader.py                 # Load RCA reports
│   │
│   ├── models/
│   │   └── ingestion_job.py
│   │
│   ├── config/
│   │   └── settings.py
│   │
│   └── tests/
│       └── test_pipeline.py
│
└── shared/                                # Shared Python utilities
    ├── __init__.py
    ├── models/
    │   ├── common.py                      # Shared Pydantic models
    │   └── enums.py                       # TicketChannel, TicketStatus, etc.
    ├── database/
    │   ├── connection.py                  # asyncpg connection pool
    │   └── migrations.py                 # Alembic setup
    ├── security/
    │   ├── auth.py                        # API key validation
    │   └── sanitizer.py                  # Input/output PII sanitizer
    ├── observability/
    │   ├── logging.py                     # Structured JSON logging (structlog)
    │   ├── tracing.py                     # OpenTelemetry tracing
    │   └── metrics.py                     # Prometheus metrics
    └── exceptions/
        └── base_exceptions.py
