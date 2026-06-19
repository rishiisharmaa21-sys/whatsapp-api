# PARIVESH AI Support Platform — Project README

## Quick Start

```bash
# 1. Copy environment variables
cp .env.example .env
# Edit .env with your GOOGLE_API_KEY and WhatsApp credentials

# 2. Start all services
docker compose -f docker-compose.dev.yml up -d

# 3. Initialize knowledge base (run once)
curl -X POST http://localhost:8103/api/v1/knowledge/ingest \
  -H "X-Internal-Key: localdev_internal_key" \
  -H "Content-Type: application/json" \
  -d @seed-data/sample_faqs.json

# 4. Test end-to-end ticket flow
curl -X POST http://localhost:8084/api/v1/tickets \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "channel": "API",
    "userEmail": "test@example.com",
    "title": "Unable to submit Form-1 for EC proposal",
    "description": "Getting error ERR-5042 when uploading EIA report in Form-1 of proposal EC/2026/12345",
    "proposalId": "EC/2026/12345",
    "priority": "HIGH"
  }'
```

## Service URLs (Local Development)

| Service | URL | Purpose |
|---|---|---|
| API Gateway | http://localhost:8080 | Main entry point |
| Ticket Service | http://localhost:8084 | Ticket CRUD |
| WhatsApp Adapter | http://localhost:8081 | WA webhook |
| PARIVESH Integration | http://localhost:8085 | Backend proxy |
| AI Orchestrator | http://localhost:8100 | LangGraph engine |
| RAG Service | http://localhost:8101 | Vector retrieval |
| Tool Service | http://localhost:8102 | Tool execution |
| Knowledge Ingestion | http://localhost:8103 | Doc ingestion |
| MongoDB | mongodb://parivesh:localdev_password@localhost:27018/parivesh_support?authSource=admin | Dev document store |
| Grafana | http://localhost:3000 | Monitoring |
| Prometheus | http://localhost:9090 | Metrics |
| Kafka UI | http://localhost:8180 | Kafka topics |

## Environment Variables

```env
# Required
GOOGLE_API_KEY=your_gemini_api_key_here

# WhatsApp (Meta Cloud API)
WHATSAPP_WEBHOOK_VERIFY_TOKEN=your_verify_token
WHATSAPP_APP_SECRET=your_app_secret
WHATSAPP_ACCESS_TOKEN=your_access_token
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id

# PARIVESH Backend
PARIVESH_BACKEND_URL=https://parivesh-staging.gov.in
PARIVESH_BACKEND_API_KEY=your_api_key

# Database (dev defaults in docker-compose)
POSTGRES_PASSWORD=localdev_password
MONGODB_PORT=27018

# JWT
JWT_SECRET=your_jwt_secret_min_256_bits
```

## Architecture Overview

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the complete architecture document.

### File Structure

```
whatsapp-ai/
├── docs/
│   ├── ARCHITECTURE.md              # Full architecture documentation
│   ├── FOLDER_STRUCTURE_SPRINGBOOT.md
│   ├── FOLDER_STRUCTURE_PYTHON.md
│   └── API_CONTRACTS.yaml           # OpenAPI 3.1 spec
├── database/
│   └── schema.sql                   # PostgreSQL + PGVector schema
├── ai_services/
│   ├── agents/
│   │   └── agent_design.py          # LangGraph agent implementations
│   └── tools/
│       └── tool_design.py           # 9 LangChain tools
├── deployment/
│   └── k8s/
│       └── deployment.yaml          # Kubernetes manifests
├── docker-compose.dev.yml           # Local development
└── README.md
```

## Kafka Topics

| Topic | Producer | Consumer | Purpose |
|---|---|---|---|
| `tickets.incoming` | Channel Adapters | Ticket Service | Raw ticket events |
| `tickets.ai-ready` | Ticket Service | AI Orchestrator | Normalized tickets ready for AI |
| `tickets.resolved` | AI Orchestrator | Notification Service | Auto-resolved tickets |
| `tickets.escalated` | AI Orchestrator | Helpdesk Portal | Escalated tickets |
| `notifications.outbound` | Multiple | Notification Service | Multi-channel notifications |

## Confidence Score Thresholds

| Score Range | Resolution Mode | Action |
|---|---|---|
| ≥ 0.85 | AUTO | Automatically resolve + send response |
| 0.60 – 0.84 | ASSISTED | AI suggests, human approves |
| < 0.60 | HUMAN | Full escalation to support team |

## Agent Pipeline

```
Ticket → AnalysisAgent → RCAAgent → ResolutionAgent → ValidationAgent
                                                              ↓
                                          ┌─────────────────────────────┐
                                          │  confidence ≥ 0.85 → AUTO   │
                                          │  0.60-0.84  → ASSISTED      │
                                          │  < 0.60     → ESCALATION    │
                                          └─────────────────────────────┘
```
