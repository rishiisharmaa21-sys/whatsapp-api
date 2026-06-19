# PARIVESH WhatsApp AI Support Platform

## Technical Design and Operations Document

Version: 1.0  
Date: 2026-06-16  
Scope: Current POC implementation, demo operations, and production hardening guidance

---

## 1. Executive Summary

The PARIVESH WhatsApp AI Support Platform is a support automation POC that receives citizen/user issues from WhatsApp, creates support tickets, runs AI-assisted classification and response generation, stores conversation state, and provides an Angular dashboard for support agents.

The current system is designed around four runtime concerns:

1. Inbound WhatsApp ingestion through Meta webhook callbacks.
2. Ticket orchestration and persistence through Spring Boot and MongoDB.
3. AI classification, retrieval, and fallback response generation through FastAPI, Gemini, PostgreSQL, and PGVector.
4. Agent operations through an Angular dashboard, including ticket triage, reply, close/reopen, delete, WhatsApp runtime settings, and live logs.

The POC is suitable for demos and controlled pilots. For production, this document recommends replacing temporary tunnels with stable public infrastructure, adding persistent secret management, stronger authentication, observability, audit retention, and queue-backed asynchronous processing.

---

## 2. Current POC Topology

### Runtime Components

| Component | Technology | Local Port | Responsibility |
|---|---:|---:|---|
| Angular Support Console | Angular | 4200 | Agent dashboard, ticket operations, WhatsApp settings, hidden logs drawer |
| Spring Support API | Spring Boot 3 / Java 21 | 8084 | WhatsApp webhook, dashboard API, ticket orchestration, outbound WhatsApp calls |
| FastAPI AI Agent | Python / FastAPI | 8100 | AI resolution, retrieval, fallback knowledge response, FastAPI logs |
| MongoDB | MongoDB 7 | 27018 -> 27017 | Ticket store and runtime WhatsApp/tunnel settings |
| PostgreSQL + PGVector | pgvector/pgvector:pg16 | 5433 -> 5432 | Historical tickets, embeddings, retrieval context |
| Cloudflare quick tunnel | cloudflared | public URL | Temporary public callback URL for Meta webhook demo |

### Docker Compose Services

The POC compose stack lives at:

```text
poc/docker-compose.poc.yml
```

Service names:

```text
poc-mongo
poc-postgres
poc-fastapi-agent
poc-spring-api
```

Spring API uses:

```text
MONGODB_URI=mongodb://poc-mongo:27017/helpdesk_ai
AI_AGENT_BASE_URL=http://poc-fastapi-agent:8100
SPRING_LOG_FILE=/var/log/parivesh/spring-support-api.log
```

FastAPI uses:

```text
DATABASE_URL=postgresql://<user>:<password>@poc-postgres:5432/<db>
GOOGLE_API_KEY=<gemini key>
PARIVESH_FASTAPI_LOG_FILE=/var/log/parivesh/fastapi-agent.log
```

---

## 3. High-Level Architecture

```text
WhatsApp User
    |
    | inbound message
    v
Meta WhatsApp Cloud API
    |
    | POST public webhook URL
    v
Cloudflare Tunnel / Public HTTPS
    |
    v
Spring Boot WhatsAppWebhookController
    |
    | parse, validate, async dispatch
    v
TicketOrchestrationService
    |                         |
    | ticket persistence       | AI resolve / draft
    v                         v
MongoDB                 FastAPI AI Agent
                              |
                              v
                      PostgreSQL + PGVector

Agent Dashboard
    |
    | /spring-api proxied API calls
    v
Spring DashboardIntegrationController
    |
    | list/create/reply/status/delete/config/logs
    v
MongoDB + WhatsApp Cloud API
```

---

## 4. Key Modules and Responsibilities

### 4.1 Angular Support Console

Path:

```text
frontend/angular-support-console
```

Primary files:

```text
src/app/app.ts
src/app/app.html
src/app/app.scss
src/app/services/ticket-dashboard.service.ts
src/app/models/ticket-dashboard.models.ts
```

Responsibilities:

- Lists support tickets with status, priority, channel, and auto-closed tags.
- Displays ticket conversation and AI worklog.
- Supports manual reply and WhatsApp reply.
- Supports AI draft generation through Spring/FastAPI.
- Supports status changes: reopen, mark resolved, close.
- Supports hard delete of a selected ticket from MongoDB.
- Stores and displays WhatsApp runtime config status.
- Shows a hidden bottom-right logs button that opens live Spring/FastAPI logs.
- Auto-refreshes dashboard state every 15 seconds.

### 4.2 Spring Support API

Path:

```text
poc/spring_support_api
```

Important classes:

| Class | Responsibility |
|---|---|
| `WhatsAppWebhookController` | Meta webhook verification and inbound webhook processing |
| `DashboardIntegrationController` | Dashboard-facing ticket/config/test/debug APIs |
| `TicketOrchestrationService` | Ticket lifecycle, classification flow, auto-close logic, WhatsApp follow-up logic |
| `WhatsAppOutboundService` | Sends text messages through Meta Graph API |
| `RuntimeIntegrationConfigService` | Runtime WhatsApp token, phone number ID, and tunnel URL settings |
| `SupportTicketRepository` | Mongo repository for `support_tickets` |
| `WebhookHealthService` | Webhook diagnostics counters |
| `OpsLogController` / `SystemLogService` | Spring log tail endpoint |

### 4.3 FastAPI AI Agent

Path:

```text
poc/ai_agent_fastapi
```

Important files:

| File | Responsibility |
|---|---|
| `app/main.py` | FastAPI app, health endpoint, logs endpoint, embedding seed endpoint |
| `app/workflow.py` | Workflow engine, knowledge fallback, classification and response logic |
| `app/prompts.py` | Prompt schema and model output expectations |
| `app/db.py` | PostgreSQL/PGVector connectivity helpers |

Responsibilities:

- AI classification and response generation.
- Historical ticket search and knowledge-based fallback.
- Specific knowledge responses for password expiry, account lock, registration, Aadhaar/eKYC/role issues, dashboard slowness, uploads, and proposal-related issues.
- Log exposure through `GET /logs?tail=<n>`.

### 4.4 Data Stores

MongoDB stores:

- `support_tickets`
- Runtime integration settings such as WhatsApp access token, phone number ID, and tunnel URL.

PostgreSQL stores:

- Historical tickets.
- Embeddings for similarity search.
- Seed/reference data loaded through initialization scripts.

---

## 5. WhatsApp Integration Design

### 5.1 Meta Configuration

Meta requires:

```text
Callback URL: https://<public-host>/api/v1/whatsapp/webhook
Verify token: configured WHATSAPP_WEBHOOK_VERIFY_TOKEN
Webhook field: messages subscribed
```

For the current POC, the verified token used during testing was:

```text
test-verify-token
```

### 5.2 Development Mode Constraint

When the Meta app is in Development mode, inbound webhook delivery is limited by Meta rules. Production user messages will not be delivered unless:

- The app is Live, or
- The sender is an admin/developer/tester/allowed test recipient as per Meta configuration.

For demos, use a verified/test sender number.

### 5.3 Webhook Verification Flow

Endpoint:

```http
GET /api/v1/whatsapp/webhook
```

Meta sends:

```text
hub.mode=subscribe
hub.verify_token=<token>
hub.challenge=<challenge>
```

Spring behavior:

1. Validate `hub.mode == subscribe`.
2. Validate `hub.verify_token` equals configured verify token.
3. Validate challenge exists.
4. Return challenge as plain text.
5. Return `403 forbidden` for invalid token or malformed verification request.

Smoke test:

```bash
curl -sS -m 20 \
  "https://<public-host>/api/v1/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=test-verify-token&hub.challenge=smoke_ok"
```

Expected:

```text
smoke_ok
```

### 5.4 Inbound Message Flow

Endpoint:

```http
POST /api/v1/whatsapp/webhook
```

Flow:

```text
Meta POST
  -> WhatsAppWebhookController.receiveWebhook()
  -> Optional X-Hub-Signature-256 validation
  -> JSON parsing
  -> extract messages from entry[].changes[].value.messages[]
  -> return HTTP 200 quickly
  -> process messages asynchronously
  -> TicketOrchestrationService.createAndProcessTicket("WHATSAPP", sender, text)
  -> MongoDB support_tickets
  -> FastAPI AI agent if needed
  -> WhatsApp outbound response if configured
```

Supported inbound message categories include text and normalized placeholders for media/interactive messages. Text is the primary demo path.

### 5.5 Outbound Message Flow

Outbound is handled by `WhatsAppOutboundService`.

Graph API endpoint pattern:

```text
POST https://graph.facebook.com/<version>/<phone-number-id>/messages
Authorization: Bearer <access-token>
```

Payload:

```json
{
  "messaging_product": "whatsapp",
  "to": "6589785146",
  "type": "text",
  "text": {
    "preview_url": false,
    "body": "message"
  }
}
```

The service:

- Reads access token and phone number ID from runtime settings.
- Normalizes recipient to digits only.
- Rejects recipients with fewer than 10 digits.
- Records the last outbound attempt for diagnostics.

### 5.6 Runtime WhatsApp Settings

Dashboard APIs:

```http
GET  /api/settings/whatsapp
POST /api/settings/whatsapp
```

Runtime config includes:

```text
access_token
phone_number_id
configured
```

Security note: Access tokens should not be committed to source control or shared in documents. Production must move these values to a secret manager.

---

## 6. Ticket Lifecycle

### 6.1 Ticket Record

Mongo document type:

```text
SupportTicket
```

Fields:

```text
ticketId
channel
sender
ticketText
classification
confidenceScore
rca
suggestedResolution
status
l1Resolved
pendingUserQuestion
escalationReason
assignedTo
createdAt
updatedAt
messages
priority
```

### 6.2 Status Model

Internal statuses include:

```text
OPEN
IN_PROGRESS
WAITING_USER_INPUT
ESCALATED_DEV
RESOLVED
CLOSED
```

Dashboard maps:

```text
WAITING_USER_INPUT -> IN_PROGRESS
ESCALATED_DEV -> ESCALATED
```

### 6.3 Active Conversation Matching

For WhatsApp messages, the service attempts to find an existing active ticket for the same sender:

```text
channel = WHATSAPP
sender = incoming sender
status in OPEN, IN_PROGRESS, WAITING_USER_INPUT, ESCALATED_DEV
order by updatedAt desc
```

If found, the inbound message is treated as a continuation. If no active ticket exists, a new ticket is created.

### 6.4 Auto-Close Behavior

The service auto-closes knowledge cases where a deterministic answer is sufficient. Current examples include:

- Password expired or account locked.
- Forgot password guidance.
- Aadhaar/eKYC not verified.
- No role assigned.
- PARIVESH user registration link.
- Some known guidance flows where the agent can answer confidently.

Auto-closed dashboard indication:

```text
resolution_mode = AUTO_CLOSED
metadata.auto_closed = true
metadata.closed_by = PARI_AI_AGENT
```

User guidance appended:

```text
If you are still facing the issue, you can reopen this ticket from the dashboard or reply again on WhatsApp.
```

### 6.5 Manual Agent Operations

Dashboard supports:

- Create ticket.
- Generate AI draft.
- Use AI draft.
- Save internal note.
- Send WhatsApp reply.
- Update priority.
- Mark resolved.
- Close ticket.
- Reopen ticket.
- Delete ticket.

Delete endpoint:

```http
DELETE /api/tickets/{ticketId}
```

Delete behavior:

- Checks ticket existence.
- Deletes Mongo document by ID.
- Returns `204 No Content` on success.
- Returns `404 Not Found` if the ticket does not exist.

This is a hard delete in the POC. For production, prefer soft delete with audit metadata.

---

## 7. Knowledge and AI Response Rules

### 7.1 Implemented Knowledge Rules

| User Intent | Response Behavior |
|---|---|
| Password expired / account locked | Share forgot password URL: `https://parivesh.nic.in/parivesh-ua/#/forgot-password` |
| Aadhaar not verified / eKYC / no role assigned | Inform that eKYC mail has been sent to registered email and user should verify |
| Wants to register on PARIVESH | Share registration URL: `https://parivesh.nic.in/newupgrade/#/userRegistration` |
| Dashboard slowness | Ask to refresh, clear browser cache/cookies, retry; collect time/browser/action if issue persists |
| Upload stuck | Ask for proposal number, document type, file size, screenshot/error |
| Proposal tracking | Ask for proposal number if missing; attempt lookup if available |

### 7.2 AI Fallback

If Gemini/FastAPI is unavailable, the system avoids failing ticket creation. It stores the ticket and marks it for review or generates fallback deterministic guidance where possible.

Common dashboard warning:

```text
AI draft generation unavailable (service 8100/Gemini not ready). Showing fallback draft.
```

This is acceptable for demo continuity. For production, alerts should be raised when the AI agent or model provider is unavailable.

---

## 8. EC Proposal Count Use Case

### 8.1 Target API

The requested PARIVESH dashboard API pattern is:

```http
GET https://parivesh.nic.in/admin_api/dashboard/getEcCountByStatus?fromDate=2026-06-01&toDate=2026-06-30&is_state=false&isGetClearanceData=false&isCrzData=false
```

### 8.2 Conversation Design

Expected WhatsApp conversation:

```text
User: How many EC proposals received in June?
Bot: Please share date range in YYYY-MM-DD to YYYY-MM-DD format.
User: 2026-06-01 to 2026-06-30
Bot: Fetches API and formats sector-wise counts.
```

If user requests a specific sector:

```text
User: EC count for Coal Mining in June
Bot: Ask date range if missing, call API, filter sectorName contains "Coal Mining".
```

### 8.3 Response Formatting Rule

Only show:

```text
Sector
Received proposals
Granted proposals
Average time taken
```

Example WhatsApp response:

```text
EC proposal summary: 2026-06-01 to 2026-06-30

Industrial Projects - 1
Received: 26
Granted: 19
Avg time taken: 28 days

Non-Coal Mining
Received: 17
Granted: 2
Avg time taken: 39 days
```

### 8.4 Implementation Status

This use case is documented as a target extension. The current codebase contains proposal tracking and guidance flows, but no dedicated `getEcCountByStatus` integration endpoint was found in the current POC code during this document update.

Recommended implementation:

1. Add a Spring integration client for the PARIVESH admin dashboard API.
2. Add date-range extraction and validation in `TicketOrchestrationService`.
3. Add a formatter that limits fields to received, granted, and average time taken.
4. Add sector filtering by normalized `sectorName`.
5. Add timeout and graceful fallback if PARIVESH API is unavailable.
6. Add tests using a mocked response payload.

---

## 9. Dashboard Design

### 9.1 Main Dashboard

The Angular dashboard is operational rather than marketing-oriented. It shows:

- Ticket stats.
- Search and filters.
- Ticket list.
- Ticket detail.
- Conversation timeline.
- AI analysis and worklog.
- AI draft generator.
- Reply composer.
- Sticky action bar.

### 9.2 Hidden Logs Drawer

The previous visible logs section was replaced with a small bottom-right `Logs` button. Clicking it opens a slide-up drawer with:

- Spring Boot logs.
- FastAPI logs.
- Availability indicators.

Frontend endpoints:

```http
GET /spring-api/api/v1/ops/logs?tail=120
GET /ai-api/logs?tail=120
```

Spring log source:

```text
/var/log/parivesh/spring-support-api.log
```

FastAPI log source:

```text
/var/log/parivesh/fastapi-agent.log
```

### 9.3 Ticket Delete UX

The selected ticket can be deleted from:

- Header delete button.
- Sticky action bar delete button.

The UI confirms:

```text
Delete ticket <ticket-number>? This removes it from the dashboard database.
```

After success:

- The ticket is removed from MongoDB.
- The dashboard refreshes.
- Selection moves to the next available ticket.

---

## 10. API Reference

### 10.1 Dashboard APIs

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/tickets` | List tickets |
| POST | `/api/tickets` | Create ticket |
| POST | `/api/tickets/{ticketId}/reply` | Add internal or WhatsApp reply |
| POST | `/api/tickets/{ticketId}/draft-reply` | Generate AI draft |
| POST | `/api/tickets/{ticketId}/status` | Update status |
| POST | `/api/tickets/{ticketId}/priority` | Update priority |
| DELETE | `/api/tickets/{ticketId}` | Delete ticket |
| GET | `/api/settings/model` | Get selected AI model |
| POST | `/api/settings/model` | Save selected AI model |
| GET | `/api/settings/whatsapp` | Get WhatsApp runtime config |
| POST | `/api/settings/whatsapp` | Save WhatsApp runtime config |
| GET | `/api/settings/dev-tunnel` | Get tunnel/webhook helper settings |
| POST | `/api/settings/dev-tunnel` | Save tunnel URL |
| GET | `/api/agent/status` | Agent status |
| GET | `/api/debug/whatsapp` | Webhook/outbound diagnostics |

### 10.2 Test APIs

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/test/whatsapp-send` | Send outbound WhatsApp smoke message |
| POST | `/api/test/whatsapp-inbound` | Simulate inbound message through production orchestration |
| GET | `/api/test/whatsapp-config` | Inspect runtime WhatsApp config, masked |

### 10.3 Webhook APIs

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/whatsapp/webhook` | Meta webhook verification |
| POST | `/api/v1/whatsapp/webhook` | Meta inbound webhook event |

### 10.4 Logs APIs

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/ops/logs?tail=120` | Spring logs |
| GET | `/logs?tail=120` | FastAPI logs |

---

## 11. Operations Runbook

### 11.1 Start Docker Services

```bash
docker compose -f poc/docker-compose.poc.yml --env-file .env up -d --build
```

### 11.2 Start Frontend

```bash
cd frontend/angular-support-console
npm start -- --host 127.0.0.1 --port 4200
```

Dashboard:

```text
http://127.0.0.1:4200
```

### 11.3 Start Public Tunnel

For direct Spring webhook:

```bash
cloudflared tunnel --url http://localhost:8084
```

Callback URL format:

```text
https://<cloudflare-host>/api/v1/whatsapp/webhook
```

For Angular dev server proxy-based callback:

```bash
cloudflared tunnel --url http://localhost:4200
```

Callback URL format:

```text
https://<cloudflare-host>/spring-api/webhook
```

Important: Cloudflare quick-tunnel URLs are not permanent. If the tunnel restarts, update Meta webhook callback URL.

### 11.4 Verify Webhook

```bash
curl -sS -m 20 \
  "https://<cloudflare-host>/api/v1/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=test-verify-token&hub.challenge=smoke_ok"
```

Expected:

```text
smoke_ok
```

### 11.5 Verify Services

```bash
curl -sS -m 20 http://localhost:8084/api/agent/status
curl -sS -m 20 http://localhost:8100/health
curl -sS -m 20 http://localhost:8084/api/tickets
curl -sS -m 20 "http://localhost:8084/api/v1/ops/logs?tail=5"
curl -sS -m 20 "http://localhost:8100/logs?tail=5"
```

### 11.6 Outbound WhatsApp Smoke Test

```bash
curl -sS -m 30 -X POST http://localhost:8084/api/test/whatsapp-send \
  -H "Content-Type: application/json" \
  -d '{
    "phone": "6589785146",
    "message": "PARIVESH smoke test: services are running and WhatsApp outbound is working."
  }'
```

Expected:

```text
success = true
status = SENT
http_status = 200
```

### 11.7 Inbound Simulation Test

```bash
curl -sS -m 30 -X POST http://localhost:8084/api/test/whatsapp-inbound \
  -H "Content-Type: application/json" \
  -d '{
    "phone": "6590000013",
    "message": "I want to register on parivesh as new user"
  }'
```

Expected:

- Ticket created or handled.
- Registration URL returned in conversation.
- Auto-close may occur for deterministic knowledge cases.

### 11.8 Delete Smoke Test

Use only synthetic records for delete testing.

Expected DELETE result:

```http
HTTP/1.1 204 No Content
```

---

## 12. Troubleshooting

### 12.1 Meta says callback URL or verify token could not be validated

Check:

1. Public URL is current and reachable.
2. Correct endpoint path is used.
3. Verify token exactly matches backend value.
4. `test-verify-token` uses hyphens, not underscores.
5. Tunnel is still running.
6. Spring service is up on port 8084.

Command:

```bash
curl -i "https://<public-host>/api/v1/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=test-verify-token&hub.challenge=hello"
```

### 12.2 Outbound works but inbound does not

Most likely causes:

- Meta callback still points to old quick-tunnel URL.
- Meta app is in Development mode and sender is not an allowed tester/admin.
- `messages` webhook field is not subscribed.
- Verify token mismatch.
- Tunnel is pointing to frontend but callback path uses direct Spring path, or vice versa.
- Spring logs show signature rejection if `WHATSAPP_APP_SECRET` is configured incorrectly.

### 12.3 AI draft unavailable

Check:

- FastAPI service is up.
- `GOOGLE_API_KEY` is configured.
- Gemini quota/rate limit is not exhausted.
- FastAPI `/health` returns `{"status":"ok"}`.

The platform should still preserve tickets and show fallback drafts for continuity.

### 12.4 Tickets not appearing

Check:

- Mongo container is healthy.
- Spring `MONGODB_URI` points to `poc-mongo:27017/helpdesk_ai`.
- Dashboard is calling `/spring-api/api/tickets` through Angular proxy.
- Inbound webhook POST is arriving in Spring logs.
- If user has an active ticket, message may append to existing ticket rather than creating a new one.

### 12.5 Logs drawer empty

Check:

- Compose volume mounts exist:
  - `./logs/spring:/var/log/parivesh`
  - `./logs/fastapi:/var/log/parivesh`
- Spring `SPRING_LOG_FILE` is configured.
- FastAPI `PARIVESH_FASTAPI_LOG_FILE` is configured.

---

## 13. Security Considerations

### Current POC

- Runtime WhatsApp access token is stored in Mongo runtime settings.
- App secret can be blank in development, which bypasses signature validation.
- Dashboard does not describe a full authentication/authorization model.
- Delete is hard delete.
- Cloudflare quick tunnel is ephemeral.

### Production Requirements

1. Store Meta tokens, app secret, and API keys in a secret manager.
2. Enable and enforce `X-Hub-Signature-256` validation.
3. Use stable HTTPS ingress with WAF/rate limits.
4. Add dashboard authentication and role-based authorization.
5. Restrict delete to admin roles.
6. Convert hard delete to soft delete with immutable audit trail.
7. Mask tokens in all logs and API responses.
8. Add IP/rate protection for webhook endpoints.
9. Add dead-letter handling for failed inbound processing.
10. Add backup and restore procedures for MongoDB and PostgreSQL.

---

## 14. Observability

Current observability:

- Spring application file logs.
- FastAPI rotating file logs.
- Dashboard hidden logs drawer.
- Webhook health snapshot.
- Last WhatsApp outbound attempt diagnostics.
- Docker container health/status.

Recommended production observability:

- Spring Actuator metrics.
- FastAPI Prometheus metrics.
- Grafana dashboards.
- Structured JSON logs with correlation IDs.
- Alerting for:
  - Webhook POST failures.
  - No inbound messages for expected time window.
  - WhatsApp outbound Graph API errors.
  - AI service downtime.
  - Mongo/Postgres health failures.
  - Token expiry or permission errors.

---

## 15. Production Architecture Recommendations

### Replace Quick Tunnel

Use:

- Public DNS name.
- Load balancer or API gateway.
- TLS certificate.
- Stable callback URL.

Example:

```text
https://support-api.parivesh.nic.in/api/v1/whatsapp/webhook
```

### Add Queue Between Webhook and Ticket Processing

Recommended:

```text
Meta -> Spring webhook -> durable queue -> ticket worker -> Mongo/AI/outbound
```

Benefits:

- Faster webhook acknowledgement.
- Retry support.
- Dead-letter queue.
- Better resilience during AI or database downtime.

### Add Soft Delete

Instead of deleting documents:

```text
deleted = true
deletedAt = timestamp
deletedBy = user
deleteReason = text
```

Dashboard should hide deleted tickets by default.

### Add Audit Events

Create a separate collection/table:

```text
ticket_audit_events
```

Events:

- Created.
- Inbound received.
- AI classified.
- Reply generated.
- Reply sent.
- Status changed.
- Auto-closed.
- Reopened.
- Deleted.

---

## 16. Demo Checklist

Before demo:

1. Start Docker stack.
2. Start Angular frontend.
3. Start public tunnel.
4. Update Meta callback URL if tunnel changed.
5. Verify webhook with exact token.
6. Confirm `messages` webhook field is subscribed.
7. Confirm sender number is allowed in Meta Development mode.
8. Confirm outbound WhatsApp smoke test is `SENT`.
9. Confirm inbound simulation creates or updates a ticket.
10. Open dashboard and check hidden logs drawer.

Demo scenarios:

1. User sends login issue.
2. System creates ticket.
3. AI suggests or auto-sends response.
4. Agent views conversation and AI worklog.
5. Agent sends WhatsApp reply.
6. User confirms working fine.
7. Ticket closes or is marked auto-closed.
8. Agent reopens if needed.
9. Admin deletes a test ticket from dashboard.

---

## 17. Known Limitations

1. Cloudflare quick-tunnel URL is temporary.
2. Meta Development mode limits inbound senders.
3. Runtime token persistence is POC-grade.
4. Delete is hard delete.
5. AI availability depends on Gemini key/quota.
6. EC proposal count integration is documented but not yet implemented in current POC code.
7. Dashboard auth and RBAC are not yet production-grade.
8. Webhook processing uses asynchronous in-process execution rather than a durable queue.

---

## 18. File Reference

| Area | Path |
|---|---|
| Docker POC stack | `poc/docker-compose.poc.yml` |
| Spring API | `poc/spring_support_api` |
| WhatsApp webhook controller | `poc/spring_support_api/src/main/java/com/parivesh/poc/controller/WhatsAppWebhookController.java` |
| Dashboard API controller | `poc/spring_support_api/src/main/java/com/parivesh/poc/controller/DashboardIntegrationController.java` |
| Ticket orchestration | `poc/spring_support_api/src/main/java/com/parivesh/poc/service/TicketOrchestrationService.java` |
| WhatsApp outbound service | `poc/spring_support_api/src/main/java/com/parivesh/poc/service/WhatsAppOutboundService.java` |
| Runtime integration config | `poc/spring_support_api/src/main/java/com/parivesh/poc/service/RuntimeIntegrationConfigService.java` |
| FastAPI app | `poc/ai_agent_fastapi/app/main.py` |
| FastAPI workflow | `poc/ai_agent_fastapi/app/workflow.py` |
| Angular app | `frontend/angular-support-console/src/app` |
| Existing architecture doc | `docs/ARCHITECTURE.md` |
| Monitoring doc | `docs/MONITORING_DASHBOARD.md` |

---

## 19. Acceptance Criteria

The POC is considered demo-ready when:

1. `poc-spring-api`, `poc-fastapi-agent`, `poc-mongo`, and `poc-postgres` are running.
2. Angular dashboard loads at `http://127.0.0.1:4200`.
3. Webhook verification returns the challenge.
4. Outbound WhatsApp smoke test returns `SENT`.
5. Inbound WhatsApp test creates or updates a ticket.
6. Dashboard displays the ticket and conversation.
7. AI fallback works if Gemini is unavailable.
8. Auto-closed tickets show `AUTO CLOSED BY AGENT`.
9. Logs drawer shows Spring/FastAPI logs.
10. Delete removes only the selected ticket after confirmation.

