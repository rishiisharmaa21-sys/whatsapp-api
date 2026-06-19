# Enterprise Tool API and Spring Boot Blueprint

This blueprint defines enterprise backend design for AI-agent-consumable tools.
It covers API contract shape, request/response patterns, error handling, security controls, audit logging, and implementation structure.

## Cross-Cutting Standards

- Protocol: REST JSON over HTTPS only.
- Versioning: /api/v1 for external ticket ops, /internal/tools for internal agent tools.
- Correlation: require X-Correlation-Id UUID on every request.
- Idempotency: require Idempotency-Key for state-changing operations.
- Timeouts: tool APIs 2-5s target P95, hard timeout 8s.
- Error envelope: standardized ErrorResponse with errorCode, retriable, correlationId.
- Audit: every request emits immutable audit event with actor, action, entity, result, latency.
- Data policy: mask PII in logs and audit details.

## Tool 1: Proposal Lookup

- API contract: GET /internal/tools/proposals/{proposalNumber}
- Request:
  - path: proposalNumber
  - headers: Authorization, X-Internal-Key, X-Correlation-Id
- Response (200): proposal metadata, status, stage, pending actor
- Error handling:
  - 400 INVALID_PROPOSAL_FORMAT
  - 404 PROPOSAL_NOT_FOUND
  - 503 PARIVESH_BACKEND_UNAVAILABLE (retriable=true)
- Security controls:
  - JWT scope: tools.read
  - API key validation for internal callers
  - backend mTLS for downstream PARIVESH integration
- Audit logging:
  - eventType: TOOL_PROPOSAL_LOOKUP
  - entityType: PROPOSAL
  - entityId: proposalNumber

## Tool 2: Workflow Status

- API contract: GET /internal/tools/workflows/{proposalNumber}/status?includeHistory=false
- Request:
  - path: proposalNumber
  - query: includeHistory
- Response (200): current stage, pending action, bottleneck flag, optional history
- Error handling:
  - 404 WORKFLOW_NOT_FOUND
  - 422 INVALID_WORKFLOW_STATE
  - 503 WORKFLOW_SERVICE_TIMEOUT (retriable=true)
- Security controls:
  - JWT scope: tools.read
  - row-level data authorization by tenant/organization
- Audit logging:
  - eventType: TOOL_WORKFLOW_STATUS

## Tool 3: Authority Mapping

- API contract: GET /internal/tools/authority-mappings?projectCategory=&stateCode=&sector=
- Request:
  - query: projectCategory, stateCode, sector
- Response (200): mapped authority type/name, contacts, timeline
- Error handling:
  - 400 VALIDATION_FAILED
  - 404 AUTHORITY_MAPPING_NOT_FOUND
- Security controls:
  - JWT scope: tools.read
  - input allow-list for stateCode and category values
- Audit logging:
  - eventType: TOOL_AUTHORITY_MAPPING

## Tool 4: User Role Validation

- API contract: POST /internal/tools/users/roles/validate
- Request:
  - body: userId, requestedAction, proposalNumber(optional)
- Response (200): allow/deny, effective roles, denial reason
- Error handling:
  - 400 INVALID_ACTION
  - 403 ACCESS_DENIED
  - 404 USER_NOT_FOUND
- Security controls:
  - JWT scope: tools.authz
  - ABAC + RBAC evaluation
  - replay-safe nonce for sensitive checks
- Audit logging:
  - eventType: TOOL_ROLE_VALIDATION
  - details: requestedAction, decision

## Tool 5: Payment Status

- API contract: GET /internal/tools/payments/{proposalNumber}/status
- Request:
  - path: proposalNumber
- Response (200): total fee, paid amount, pending amount, transaction summary
- Error handling:
  - 404 PAYMENT_RECORD_NOT_FOUND
  - 502 PAYMENT_GATEWAY_ERROR (retriable=true)
- Security controls:
  - JWT scope: tools.read.payment
  - PCI-safe masking for transaction artifacts
- Audit logging:
  - eventType: TOOL_PAYMENT_STATUS

## Tool 6: Notification Status

- API contract: GET /internal/tools/notifications/{ticketId}/status
- Request:
  - path: ticketId
- Response (200): sent/delivered counts and per-notification status
- Error handling:
  - 404 TICKET_NOT_FOUND
  - 503 NOTIFICATION_STORE_UNAVAILABLE (retriable=true)
- Security controls:
  - JWT scope: tools.read
  - channel-specific data masking
- Audit logging:
  - eventType: TOOL_NOTIFICATION_STATUS

## Tool 7: PDF Generation Status

- API contract: GET /internal/tools/pdfs/{documentId}/status
- Request:
  - path: documentId
- Response (200): status QUEUED/PROCESSING/COMPLETED/FAILED/EXPIRED, signed URL if completed
- Error handling:
  - 404 DOCUMENT_NOT_FOUND
  - 410 DOCUMENT_URL_EXPIRED
- Security controls:
  - JWT scope: tools.read.document
  - signed URL TTL max 24h
  - single-use token optional for confidential documents
- Audit logging:
  - eventType: TOOL_PDF_STATUS

## Tool 8: Ticket Creation

- API contract: POST /api/v1/tickets
- Request:
  - body: channel, title, description, proposalNumber, priority, contact identity
  - headers: Idempotency-Key recommended
- Response (201): ticketId, ticketNumber, status
- Error handling:
  - 400 VALIDATION_FAILED
  - 409 DUPLICATE_TICKET
  - 429 RATE_LIMITED
- Security controls:
  - JWT scope: tickets.write
  - anti-abuse throttling by identity + channel
- Audit logging:
  - eventType: TICKET_CREATED

## Tool 9: Ticket Closure

- API contract: POST /api/v1/tickets/{ticketId}/close
- Request:
  - body: closureReason, closureMode(AUTO/ASSISTED/HUMAN), resolutionSummary, confidenceScore
- Response (200): ticket status RESOLVED/CLOSED with closure metadata
- Error handling:
  - 404 TICKET_NOT_FOUND
  - 409 INVALID_STATE_TRANSITION
  - 412 PRECONDITION_FAILED (stale version)
- Security controls:
  - JWT scope: tickets.close
  - closure policy checks by mode and confidence threshold
- Audit logging:
  - eventType: TICKET_CLOSED
  - details: closureMode, confidenceScore

## Tool 10: Escalation

- API contract: POST /api/v1/tickets/{ticketId}/escalate
- Request:
  - body: reason, assignedTeam, confidenceAtEscalation, contextBundle
- Response (202): escalationId, team, SLA state
- Error handling:
  - 404 TICKET_NOT_FOUND
  - 409 ALREADY_ESCALATED
  - 422 ESCALATION_POLICY_VIOLATION
- Security controls:
  - JWT scope: tickets.escalate
  - policy guardrails for mandatory context bundle
- Audit logging:
  - eventType: TICKET_ESCALATED

## Standard Error Model

Use one error envelope for all APIs.

- success: false
- errorCode: machine-readable stable code
- message: human-readable
- details: object
- retriable: boolean
- timestamp
- correlationId

## Security Control Matrix

- Authentication:
  - OAuth2/JWT for all APIs.
  - InternalApiKey required for /internal/tools/*.
- Authorization:
  - method-level scope checks via Spring Security @PreAuthorize.
- Transport:
  - TLS 1.2+ externally.
  - mTLS for service-to-service.
- Input hardening:
  - Bean Validation on DTOs.
  - allow-lists for enums and state codes.
- Data protection:
  - PII masking in logs.
  - encryption at rest for sensitive fields.
- Abuse prevention:
  - rate limit and circuit breaker patterns.

## Audit Logging Model

Audit event payload fields:

- eventType
- actorType
- actorId
- action
- entityType
- entityId
- result
- latencyMs
- correlationId
- requestHash
- createdAt

Recommended implementation:

- Write audit logs asynchronously to immutable store (audit_log table + monthly partitions).
- Include OpenTelemetry traceId/spanId in event details.

## Spring Boot Implementation Structure

Suggested package layout:

- com.parivesh.support
- com.parivesh.support.tools
- com.parivesh.support.tools.proposal
- com.parivesh.support.tools.workflow
- com.parivesh.support.tools.authority
- com.parivesh.support.tools.userrole
- com.parivesh.support.tools.payment
- com.parivesh.support.tools.notification
- com.parivesh.support.tools.pdf
- com.parivesh.support.ticket
- com.parivesh.support.escalation
- com.parivesh.support.security
- com.parivesh.support.audit
- com.parivesh.support.common

Per domain package internal layers:

- controller
- service
- repository
- dto
- mapper
- validator
- client

Core classes:

- ToolController for each domain endpoint
- DomainService interfaces + implementations
- DownstreamClient adapters for PARIVESH/payment/notification systems
- ErrorCode enum + GlobalExceptionHandler
- SecurityConfig + JwtScopeEvaluator
- AuditAspect and AuditPublisher

Typical request flow:

- Controller validates DTO and correlation headers.
- Service enforces policy and executes business flow.
- Client calls downstream dependency via WebClient + resilience policies.
- Mapper creates response DTO.
- AuditAspect emits immutable event with outcome.

## Spring Boot Pseudocode Skeleton

```java
@RestController
@RequestMapping("/internal/tools/proposals")
@RequiredArgsConstructor
class ProposalLookupController {

    private final ProposalLookupService service;

    @GetMapping("/{proposalNumber}")
    @PreAuthorize("hasAuthority('SCOPE_tools.read')")
    public ApiResponse<ProposalLookupResponse> get(
            @PathVariable String proposalNumber,
            @RequestHeader("X-Correlation-Id") UUID correlationId) {
        return ApiResponse.success(service.lookup(proposalNumber, correlationId), correlationId);
    }
}
```

```java
@Service
@RequiredArgsConstructor
class ProposalLookupServiceImpl implements ProposalLookupService {

    private final PariveshIntegrationClient client;
    private final AuditPublisher audit;

    @Override
    public ProposalLookupResponse lookup(String proposalNumber, UUID correlationId) {
        long start = System.currentTimeMillis();
        try {
            ProposalLookupResponse response = client.fetchProposal(proposalNumber);
            audit.success("TOOL_PROPOSAL_LOOKUP", "PROPOSAL", proposalNumber, correlationId, start);
            return response;
        } catch (Exception ex) {
            audit.failure("TOOL_PROPOSAL_LOOKUP", "PROPOSAL", proposalNumber, correlationId, start, ex);
            throw ex;
        }
    }
}
```

## Operational Recommendations

- Add Resilience4j circuit breaker and retry for downstream clients.
- Add idempotency interceptor for POST ticket close/escalate/create.
- Add contract tests from OpenAPI using spring-cloud-contract.
- Add API gateway policies for token validation, quotas, and WAF rules.
