# Spring Boot Services — Folder Structure
# PARIVESH AI Support Resolution Platform

parivesh-support-platform/
├── pom.xml                                    # Parent POM (BOM for all services)
│
├── api-gateway/                               # Spring Cloud Gateway
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/gateway/
│       │   ├── ApiGatewayApplication.java
│       │   ├── config/
│       │   │   ├── GatewayConfig.java         # Route definitions
│       │   │   ├── SecurityConfig.java        # JWT filter, CORS
│       │   │   └── RateLimitConfig.java       # Redis-based rate limiting
│       │   ├── filter/
│       │   │   ├── JwtAuthFilter.java
│       │   │   ├── RequestLoggingFilter.java
│       │   │   └── CorrelationIdFilter.java
│       │   └── fallback/
│       │       └── GatewayFallbackController.java
│       └── resources/
│           └── application.yml
│
├── whatsapp-adapter/                          # Meta Cloud API integration
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/whatsapp/
│       │   ├── WhatsAppAdapterApplication.java
│       │   ├── config/
│       │   │   ├── WhatsAppConfig.java        # API credentials, webhook token
│       │   │   └── KafkaProducerConfig.java
│       │   ├── controller/
│       │   │   ├── WebhookController.java     # POST /webhook/whatsapp
│       │   │   └── HealthController.java
│       │   ├── service/
│       │   │   ├── WebhookVerificationService.java   # HMAC-SHA256 validation
│       │   │   ├── MessageProcessingService.java     # Parse incoming messages
│       │   │   ├── MediaDownloadService.java          # Download images/docs
│       │   │   ├── WhatsAppSenderService.java         # Send messages back
│       │   │   └── SessionService.java               # Redis conversation context
│       │   ├── model/
│       │   │   ├── dto/
│       │   │   │   ├── InboundMessageDTO.java
│       │   │   │   ├── OutboundMessageDTO.java
│       │   │   │   └── TemplateMessageDTO.java
│       │   │   └── event/
│       │   │       └── TicketCreationEvent.java
│       │   └── kafka/
│       │       └── TicketEventProducer.java
│       └── resources/
│           ├── application.yml
│           └── templates/                     # WhatsApp HSM templates
│               ├── ticket_created.json
│               └── resolution_sent.json
│
├── helpdesk-adapter/                          # Portal REST API
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/helpdesk/
│       │   ├── HelpdeskAdapterApplication.java
│       │   ├── config/
│       │   │   ├── WebSocketConfig.java       # Real-time ticket updates
│       │   │   └── SecurityConfig.java
│       │   ├── controller/
│       │   │   ├── TicketController.java      # POST /api/helpdesk/tickets
│       │   │   ├── AttachmentController.java  # POST /api/helpdesk/attachments
│       │   │   └── TicketStatusController.java
│       │   ├── service/
│       │   │   ├── TicketSubmissionService.java
│       │   │   ├── AttachmentService.java
│       │   │   └── TicketUpdateNotifier.java  # WebSocket push
│       │   └── model/dto/
│       │       ├── CreateTicketRequest.java
│       │       └── TicketStatusResponse.java
│       └── resources/
│           └── application.yml
│
├── email-adapter/                             # IMAP/SMTP integration
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/email/
│       │   ├── EmailAdapterApplication.java
│       │   ├── config/
│       │   │   ├── MailConfig.java            # JavaMail session config
│       │   │   └── SchedulingConfig.java
│       │   ├── service/
│       │   │   ├── IMAPPollingService.java    # @Scheduled IMAP fetcher
│       │   │   ├── EmailParserService.java    # Extract ticket from email
│       │   │   ├── SpamFilterService.java     # Rule-based spam filter
│       │   │   └── SMTPSenderService.java     # Send reply emails
│       │   └── scheduler/
│       │       └── EmailIngestionJob.java     # @Scheduled job
│       └── resources/
│           └── application.yml
│
├── ticket-service/                            # Core ticket management
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/ticket/
│       │   ├── TicketServiceApplication.java
│       │   ├── config/
│       │   │   ├── KafkaConfig.java
│       │   │   └── JpaConfig.java
│       │   ├── controller/
│       │   │   ├── TicketController.java      # CRUD REST endpoints
│       │   │   ├── TicketSearchController.java
│       │   │   └── EscalationController.java
│       │   ├── service/
│       │   │   ├── TicketService.java
│       │   │   ├── TicketRouterService.java   # Channel normalization
│       │   │   ├── PriorityCalculatorService.java
│       │   │   ├── SLAService.java
│       │   │   └── TicketAssignmentService.java
│       │   ├── kafka/
│       │   │   ├── TicketEventConsumer.java   # Consume from adapters
│       │   │   └── AIReadyEventProducer.java  # Publish to ai-ready topic
│       │   ├── repository/
│       │   │   ├── TicketRepository.java      # JPA repository
│       │   │   ├── TicketMessageRepository.java
│       │   │   └── ResolutionRepository.java
│       │   ├── domain/
│       │   │   ├── Ticket.java                # @Entity
│       │   │   ├── TicketMessage.java
│       │   │   ├── Resolution.java
│       │   │   └── enums/
│       │   │       ├── TicketStatus.java
│       │   │       ├── TicketChannel.java
│       │   │       └── TicketPriority.java
│       │   └── model/dto/
│       │       ├── CreateTicketDTO.java
│       │       ├── TicketResponseDTO.java
│       │       └── UnifiedTicketDTO.java      # Normalized across channels
│       └── resources/
│           ├── application.yml
│           └── db/migration/                  # Flyway migrations
│               ├── V1__initial_schema.sql
│               ├── V2__add_indexes.sql
│               └── V3__add_audit_tables.sql
│
├── parivesh-integration/                      # Proxy to PARIVESH backend
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/integration/
│       │   ├── ParivareshIntegrationApplication.java
│       │   ├── config/
│       │   │   ├── WebClientConfig.java       # WebClient with retry + circuit breaker
│       │   │   └── CircuitBreakerConfig.java  # Resilience4j config
│       │   ├── controller/
│       │   │   ├── ProposalController.java    # GET /api/proposals/{id}
│       │   │   ├── WorkflowController.java    # GET /api/workflow/status/{id}
│       │   │   ├── AuthorityController.java   # GET /api/authority/mapping
│       │   │   ├── UserController.java        # GET /api/users/{id}/roles
│       │   │   ├── PaymentController.java     # GET /api/payments/{id}/status
│       │   │   ├── LogController.java         # POST /api/logs/analyze
│       │   │   ├── DataQueryController.java   # POST /api/data/query
│       │   │   └── DocumentController.java    # POST /api/documents/generate
│       │   ├── service/
│       │   │   ├── ProposalService.java
│       │   │   ├── WorkflowService.java
│       │   │   ├── AuthorityMappingService.java
│       │   │   ├── UserRoleService.java
│       │   │   ├── PaymentService.java
│       │   │   ├── LogAnalysisService.java
│       │   │   ├── NamedQueryService.java     # Approved query library
│       │   │   └── PDFGenerationService.java
│       │   └── cache/
│       │       └── ProposalCacheService.java  # Redis caching for proposals
│       └── resources/
│           ├── application.yml
│           └── queries/
│               └── approved-queries.yml       # Named query library (read-only SQL)
│
├── notification-service/                      # Multi-channel notification dispatch
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/notification/
│       │   ├── NotificationServiceApplication.java
│       │   ├── kafka/
│       │   │   └── NotificationEventConsumer.java
│       │   ├── service/
│       │   │   ├── NotificationDispatchService.java
│       │   │   ├── WhatsAppNotificationService.java
│       │   │   └── EmailNotificationService.java
│       │   └── model/
│       │       └── NotificationEvent.java
│       └── resources/
│           └── application.yml
│
├── monitoring-service/                        # Audit + Metrics + Dashboard
│   ├── pom.xml
│   └── src/main/
│       ├── java/com/parivesh/monitoring/
│       │   ├── MonitoringServiceApplication.java
│       │   ├── controller/
│       │   │   ├── AuditController.java       # GET /api/audit/logs
│       │   │   ├── MetricsController.java     # GET /api/metrics/confidence
│       │   │   └── DashboardController.java   # Dashboard aggregations
│       │   ├── service/
│       │   │   ├── AuditLogService.java       # Immutable audit writes
│       │   │   ├── ConfidenceMetricsService.java
│       │   │   └── ToolExecutionMetricsService.java
│       │   └── repository/
│       │       ├── AuditLogRepository.java
│       │       └── ConfidenceMetricsRepository.java
│       └── resources/
│           └── application.yml
│
└── common/                                    # Shared library (not a service)
    ├── pom.xml
    └── src/main/java/com/parivesh/common/
        ├── security/
        │   ├── JwtTokenUtil.java
        │   └── SecurityConstants.java
        ├── exception/
        │   ├── GlobalExceptionHandler.java
        │   ├── TicketNotFoundException.java
        │   └── ExternalServiceException.java
        ├── model/
        │   ├── ApiResponse.java               # Standard API response wrapper
        │   └── PagedResponse.java
        ├── kafka/
        │   ├── KafkaTopics.java               # Topic name constants
        │   └── TicketKafkaEvent.java          # Shared Kafka event schema
        └── util/
            ├── DateUtil.java
            └── MaskingUtil.java               # PII masking for logs
