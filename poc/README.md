# AI Support Resolution Agent - Local POC

This POC runs locally with:

- FastAPI + LangGraph (AI workflow)
- Gemini Flash (classification/RCA/resolution)
- PostgreSQL + PGVector (historical ticket retrieval)
- Spring Boot (enterprise API facade)

## 1) Project Structure

```text
poc/
  docker-compose.poc.yml
  .env.example
  db/
    init/
      01_schema.sql
      02_seed.sql
  data/
    historical_tickets.json
  ai_agent_fastapi/
    Dockerfile
    requirements.txt
    app/
      main.py
      db.py
      workflow.py
      prompts.py
      models.py
  spring_support_api/
    Dockerfile
    pom.xml
    src/main/java/com/parivesh/poc/
      SupportPocApplication.java
      controller/SupportController.java
      dto/SupportResolveRequest.java
      dto/SupportResolveResponse.java
      service/AiAgentClient.java
    src/main/resources/
      application.yml
```

## 2) Local Setup Steps

1. Copy env file:

```bash
cp poc/.env.example poc/.env
```

2. Set Gemini key in poc/.env:

```env
GOOGLE_API_KEY=your_key_here
```

3. Start POC stack:

```bash
docker compose -f poc/docker-compose.poc.yml --env-file poc/.env up --build
```

4. Test FastAPI directly:

```bash
curl -X POST http://localhost:8100/poc/resolve \
  -H "Content-Type: application/json" \
  -d '{"ticket_text":"Unable to submit Form-1 for proposal EC/2026/12345, getting ERR-5042"}'
```

5. Start Spring Boot facade on Windows with pinned Java and truststore:

```powershell
# From workspace root
$env:WHATSAPP_ACCESS_TOKEN = "<meta_access_token>"
$env:WHATSAPP_PHONE_NUMBER_ID = "<phone_number_id>"

.\poc\spring_support_api\run_support_api.ps1
```

This launcher forces Java 17.0.19 (Temurin path default) and adds
`-Djavax.net.ssl.trustStoreType=WINDOWS-ROOT` to avoid Graph API TLS trust errors.

6. Test Spring Boot facade:

```bash
curl -X POST http://localhost:8084/api/v1/support/resolve \
  -H "Content-Type: application/json" \
  -d '{"ticketText":"Payment done but receipt not visible for FC/2026/54321"}'
```

## 3) Database Schema

See poc/db/init/01_schema.sql.

- historical_tickets stores ticket + RCA + resolution.
- historical_ticket_embeddings stores vector(768) embeddings.
- GIN index supports keyword search.
- HNSW index supports semantic nearest neighbor.

## 4) Sample Historical Dataset

See poc/data/historical_tickets.json and poc/db/init/02_seed.sql.

## 5) FastAPI Implementation

- Entry: poc/ai_agent_fastapi/app/main.py
- LangGraph workflow: poc/ai_agent_fastapi/app/workflow.py
- Retrieval:
  - Semantic: PGVector cosine similarity
  - Hybrid: semantic + keyword score fusion

## 6) Spring Boot Implementation

- Entry: poc/spring_support_api/src/main/java/com/parivesh/poc/SupportPocApplication.java
- REST facade: SupportController
- Integration: AiAgentClient (WebClient) -> FastAPI

## 7) LangGraph Workflow

Nodes:

1. classify
2. retrieve_similar
3. derive_rca
4. suggest_resolution
5. compute_confidence

Output:

- ticket_classification
- similar_historical_issues
- rca
- suggested_resolution
- confidence_score

## 8) Docker Compose Setup

See poc/docker-compose.poc.yml.

Services:

- poc-postgres (pgvector/pgvector:pg16)
- poc-fastapi-agent (port 8100)
- poc-spring-api (port 8084)

## 9) Testing Strategy

1. Unit tests (FastAPI)
- classification fallbacks
- confidence scorer boundaries
- retrieval fusion correctness

2. Integration tests
- FastAPI + Postgres retrieval
- Spring facade -> FastAPI contract

3. Contract tests
- JSON schema checks for API responses

4. Smoke tests
- 3 canonical ticket types: technical, payment, access
- Verify non-empty similar issues and confidence in [0,1]

## Incremental Run Plan

1. Bring up DB + FastAPI first and validate /health and /poc/resolve.
2. Start Spring service and validate /api/v1/support/resolve.
3. Add tests and harden error handling.
