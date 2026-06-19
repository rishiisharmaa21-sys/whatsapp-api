package com.parivesh.poc.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.parivesh.poc.dto.SupportTicket;
import com.parivesh.poc.dto.TicketMessage;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.data.mongodb.core.MongoTemplate;
import org.springframework.data.mongodb.core.query.Criteria;
import org.springframework.data.mongodb.core.query.Query;
import org.springframework.data.mongodb.core.query.Update;
import org.springframework.stereotype.Service;

import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.atomic.AtomicLong;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

@Service
public class TicketOrchestrationService {

    private static final Logger logger = LoggerFactory.getLogger(TicketOrchestrationService.class);

    private static final DateTimeFormatter ID_DATE = DateTimeFormatter.ofPattern("yyyyMMdd");
    private static final DateTimeFormatter TS = DateTimeFormatter.ISO_OFFSET_DATE_TIME;
    private static final List<String> ACTIVE_STATUSES = List.of("OPEN", "IN_PROGRESS", "WAITING_USER_INPUT", "ESCALATED_DEV");
    private static final String PROPOSAL_TRACK_BASE_URL = "https://parivesh.nic.in/mis/trackYourProposal/onBasesOfProposalNo";
    private static final String MAIN_BACKEND_SWAGGER_URL = "https://parivesh.nic.in/parivesh_api/swagger-ui/index.html";
    private static final String PROCESSFLOW_SWAGGER_URL = "https://parivesh.nic.in/workgroupmaster/swagger-ui/index.html";
    private static final String LOGIN_SWAGGER_URL = "https://parivesh.nic.in/ua/swagger-ui/index.html";
    private static final String ADMIN_SWAGGER_URL = "https://parivesh.nic.in/admin_api/swagger-ui/index.html";
    private static final String FAQ_API_URL = "https://parivesh.nic.in/cms/faq/getList";
    private static final String USER_MANUAL_API_URL = "https://parivesh.nic.in/cms/userManual/getList";
    private static final String OM_SEARCH_API_PREFIX = "https://parivesh.nic.in/cms/omCircularCompilation/searchOM?query=";
    private static final String PARIVESH_WEB_SEARCH_URL = "https://parivesh.nic.in/#/search";
    private static final Pattern PROPOSAL_FULL_PATTERN = Pattern.compile("(?i)\\b([A-Z]{2,6}/[A-Z]{2,6}/[A-Z]{2,10}/\\d{6}/(?:19|20)\\d{2})\\b");
    private static final Pattern SIX_DIGIT_PATTERN = Pattern.compile("(?<!\\d)(\\d{6})(?!\\d)");
        private static final Set<String> USER_MANUAL_CATEGORIES = Set.of(
            "others",
            "environmental-clearance",
            "forest-clearance",
            "wildlife-clearance",
            "crz-clearance",
            "exotic-species",
            "campa"
        );

    private final AiAgentClient aiAgentClient;
    private final KnowledgeContextService knowledgeContextService;
    private final WhatsAppOutboundService whatsAppOutboundService;
    private final SupportTicketRepository supportTicketRepository;
    private final MongoTemplate mongoTemplate;
    private final double l1ConfidenceThreshold;
    private final Set<String> l1AutoResolveCategories;
    private final AtomicLong sequence = new AtomicLong(1);
    private final ObjectMapper objectMapper = new ObjectMapper();
        private final HttpClient httpClient = HttpClient.newBuilder()
            .connectTimeout(Duration.ofSeconds(5))
            .followRedirects(HttpClient.Redirect.NORMAL)
            .build();

    public TicketOrchestrationService(
            AiAgentClient aiAgentClient,
            KnowledgeContextService knowledgeContextService,
            WhatsAppOutboundService whatsAppOutboundService,
            SupportTicketRepository supportTicketRepository,
            MongoTemplate mongoTemplate,
            @Value("${support.l1.confidence-threshold:0.82}") double l1ConfidenceThreshold,
            @Value("${support.l1.auto-resolve-categories:GUIDANCE,ACCESS,PROCESS}") String l1CategoriesRaw
    ) {
        this.aiAgentClient = aiAgentClient;
        this.knowledgeContextService = knowledgeContextService;
        this.whatsAppOutboundService = whatsAppOutboundService;
        this.supportTicketRepository = supportTicketRepository;
        this.mongoTemplate = mongoTemplate;
        this.l1ConfidenceThreshold = l1ConfidenceThreshold;
        this.l1AutoResolveCategories = parseCategories(l1CategoriesRaw);
    }

    public SupportTicket createAndProcessTicket(String channel, String sender, String ticketText) {
        if ("WHATSAPP".equalsIgnoreCase(channel)) {
            return processInboundWhatsAppMessage(sender, ticketText);
        }

        String now = TS.format(OffsetDateTime.now());
        String ticketId = buildUniqueTicketId(channel);

        Map<String, Object> aiData;
        try {
            aiData = resolveWithKnowledge(ticketId, channel, sender, ticketText);
        } catch (Exception ex) {
            SupportTicket fallback = new SupportTicket(
                    ticketId,
                    channel,
                    sender,
                    ticketText,
                    "UNCLASSIFIED",
                    0.0,
                    "AI pipeline unavailable.",
                    "Ticket captured and marked pending review.",
                    "IN_PROGRESS",
                    false,
                    "",
                    "",
                    "L1",
                    now,
                    now,
                    List.of(buildMessage("USER", sender, ticketText, now)),
                    "MEDIUM"
            );
            supportTicketRepository.save(fallback);
            notifyUser(fallback, null);
            return fallback;
        }

        String classification = extractClassification(aiData);
        double confidence = extractConfidence(aiData);
        String rca = extractResolutionSummary(aiData, "RCA unavailable");
        String suggestedResolution = extractResolutionMessage(aiData, "Resolution unavailable");

        boolean autoClosed = isAutoCloseKnowledgeCase(aiData);
        if (autoClosed) {
            suggestedResolution = appendReopenGuidance(suggestedResolution);
        }
        boolean l1Resolved = autoClosed || (confidence >= l1ConfidenceThreshold && l1AutoResolveCategories.contains(classification));
        String status = autoClosed ? "CLOSED" : l1Resolved ? "RESOLVED" : "IN_PROGRESS";
        String assignedTo = autoClosed ? "AUTO_CLOSED" : "L1";

        SupportTicket ticket = new SupportTicket(
                ticketId,
                channel,
                sender,
                ticketText,
                classification,
                confidence,
                rca,
                suggestedResolution,
                status,
                l1Resolved,
                "",
                "",
                assignedTo,
                now,
                now,
                appendAgentMessageIfPresent(
                    List.of(buildMessage("USER", sender, ticketText, now)),
                    aiData,
                    suggestedResolution,
                    now
                ),
                "MEDIUM"
        );

        supportTicketRepository.save(ticket);
        notifyUser(ticket, aiData);
        return ticket;
    }

    public List<SupportTicket> listTickets() {
        return new ArrayList<>(supportTicketRepository.findAllByOrderByCreatedAtDesc());
    }

    public SupportTicket getTicket(String ticketId) {
        return supportTicketRepository.findById(ticketId).orElse(null);
    }

    public boolean deleteTicket(String ticketId) {
        if (ticketId == null || ticketId.isBlank() || !supportTicketRepository.existsById(ticketId)) {
            return false;
        }
        supportTicketRepository.deleteById(ticketId);
        logger.info("Dashboard ticket deleted. ticketId={}", ticketId);
        return true;
    }

    public SupportTicket processInboundWhatsAppMessage(String sender, String messageText) {
        SupportTicket base = supportTicketRepository
                .findTopByChannelIgnoreCaseAndSenderAndStatusInOrderByUpdatedAtDesc("WHATSAPP", sender, ACTIVE_STATUSES)
                .orElse(null);

        SupportTicket resolutionHandled = handleResolutionConfirmation(base, sender, messageText);
        if (resolutionHandled != null) {
            return resolutionHandled;
        }

        SupportTicket scrutinyHandled = handleScrutinyStuckDetection(base, sender, messageText);
        if (scrutinyHandled != null) {
            return scrutinyHandled;
        }

        SupportTicket serviceAvailabilityFollowupHandled = handleServiceAvailabilityFollowUp(base, sender, messageText);
        if (serviceAvailabilityFollowupHandled != null) {
            return serviceAvailabilityFollowupHandled;
        }

        SupportTicket proposalTrackingHandled = handleProposalTrackingFirstLine(base, sender, messageText);
        if (proposalTrackingHandled != null) {
            return proposalTrackingHandled;
        }

        SupportTicket serviceAvailabilityHandled = handleServiceAvailabilityFirstLine(base, sender, messageText);
        if (serviceAvailabilityHandled != null) {
            return serviceAvailabilityHandled;
        }

        SupportTicket frontendSyncHandled = handleFrontendSyncFirstLine(base, sender, messageText);
        if (frontendSyncHandled != null) {
            return frontendSyncHandled;
        }

        SupportTicket knowledgeLookupHandled = handleKnowledgeLookupFirstLine(base, sender, messageText);
        if (knowledgeLookupHandled != null) {
            return knowledgeLookupHandled;
        }

        if (base == null) {
            String now = TS.format(OffsetDateTime.now());
            String ticketId = buildUniqueTicketId("WHATSAPP");
            sendSessionStartAck(sender, ticketId, "PENDING_TRIAGE");
            Map<String, Object> aiData;
            try {
            aiData = resolveWithKnowledge(ticketId, "WHATSAPP", sender, messageText);
            } catch (Exception ex) {
            SupportTicket fallback = new SupportTicket(
                ticketId,
                "WHATSAPP",
                sender,
                messageText,
                "UNCLASSIFIED",
                0.0,
                "AI pipeline unavailable.",
                "Ticket captured and marked pending review.",
                "IN_PROGRESS",
                false,
                "",
                "",
                "L1",
                now,
                now,
                List.of(buildMessage("USER", sender, messageText, now)),
                "MEDIUM"
            );
            fallback = supportTicketRepository.save(fallback);
            logger.info("Inbound WHATSAPP fallback ticket saved. ticketId={}, sender={}, status={}, messages={}",
                    fallback.ticketId(), fallback.sender(), fallback.status(), fallback.messages() == null ? 0 : fallback.messages().size());
            notifyUser(fallback, null);
            return fallback;
            }

            String classification = extractClassification(aiData);
            double confidence = extractConfidence(aiData);
            String rca = extractResolutionSummary(aiData, "RCA unavailable");
            String suggestedResolution = extractResolutionMessage(aiData, "Resolution unavailable");
            boolean needsUserInput = extractNeedUserInput(aiData);
            boolean needsEscalation = extractNeedDevEscalation(aiData);
            String pendingQuestion = needsUserInput ? extractPendingQuestion(aiData) : "";
            String escalationReason = needsEscalation ? extractEscalationReason(aiData) : "";
            boolean autoClosed = !needsUserInput && !needsEscalation && isAutoCloseKnowledgeCase(aiData);
            if (autoClosed) {
                suggestedResolution = appendReopenGuidance(suggestedResolution);
            }
            boolean l1Resolved = autoClosed || (!needsUserInput && !needsEscalation && confidence >= l1ConfidenceThreshold);
            String status = autoClosed
                ? "CLOSED"
                : l1Resolved
                ? "RESOLVED"
                : needsEscalation
                ? "ESCALATED_DEV"
                : needsUserInput
                ? "WAITING_USER_INPUT"
                : "IN_PROGRESS";
            String assignedTo = autoClosed ? "AUTO_CLOSED" : needsEscalation ? "L2" : "L1";

            SupportTicket created = new SupportTicket(
                ticketId,
                "WHATSAPP",
                sender,
                messageText,
                classification,
                confidence,
                rca,
                suggestedResolution,
                status,
                l1Resolved,
                pendingQuestion,
                escalationReason,
                assignedTo,
                now,
                now,
                appendAgentMessageIfPresent(
                    List.of(buildMessage("USER", sender, messageText, now)),
                    aiData,
                    suggestedResolution,
                    now
                ),
                "MEDIUM"
            );
            created = supportTicketRepository.save(created);
            logger.info("Inbound WHATSAPP new ticket saved. ticketId={}, sender={}, status={}, messages={}",
                    created.ticketId(), created.sender(), created.status(), created.messages() == null ? 0 : created.messages().size());
            notifyUser(created, aiData);
            return created;
        }

        String now = TS.format(OffsetDateTime.now());
        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));
        Map<String, Object> aiData;
        try {
            aiData = resolveWithKnowledge(base.ticketId(), base.channel(), sender, messageText);
        } catch (Exception ex) {
            SupportTicket updated = new SupportTicket(
                    base.ticketId(),
                    base.channel(),
                    base.sender(),
                    base.ticketText(),
                    base.classification(),
                    base.confidenceScore(),
                    base.rca(),
                    base.suggestedResolution(),
                    "IN_PROGRESS",
                    false,
                    base.pendingUserQuestion(),
                    base.escalationReason(),
                    base.assignedTo(),
                    base.createdAt(),
                    now,
                    timeline,
                    base.priority()
            );
                    updated = supportTicketRepository.save(updated);
                    logger.info("Inbound WHATSAPP existing ticket fallback-updated. ticketId={}, sender={}, status={}, messages={}",
                            updated.ticketId(), updated.sender(), updated.status(), updated.messages() == null ? 0 : updated.messages().size());
                    notifyUser(updated, null);
                    return updated;
        }

        String classification = extractClassification(aiData);
        double confidence = extractConfidence(aiData);
        String rca = extractResolutionSummary(aiData, base.rca());
        String suggestedResolution = extractResolutionMessage(aiData, base.suggestedResolution());
        boolean needsUserInput = extractNeedUserInput(aiData);
        boolean needsEscalation = extractNeedDevEscalation(aiData);
        String pendingQuestion = needsUserInput ? extractPendingQuestion(aiData) : "";
        String escalationReason = needsEscalation ? extractEscalationReason(aiData) : "";
        boolean autoClosed = !needsUserInput && !needsEscalation && isAutoCloseKnowledgeCase(aiData);
        if (autoClosed) {
            suggestedResolution = appendReopenGuidance(suggestedResolution);
        }
        boolean l1Resolved = autoClosed || (!needsUserInput && !needsEscalation && confidence >= l1ConfidenceThreshold);
        String status = autoClosed
                ? "CLOSED"
                : l1Resolved
                ? "RESOLVED"
                : needsEscalation
                ? "ESCALATED_DEV"
                : needsUserInput
                ? "WAITING_USER_INPUT"
                : "IN_PROGRESS";
        String assignedTo = autoClosed ? "AUTO_CLOSED" : needsEscalation ? "L2" : "L1";

        SupportTicket updated = new SupportTicket(
                base.ticketId(),
                base.channel(),
                base.sender(),
                base.ticketText(),
                classification,
                confidence,
                rca,
                suggestedResolution,
                status,
                l1Resolved,
                pendingQuestion,
                escalationReason,
                assignedTo,
                base.createdAt(),
                now,
                appendAgentMessageIfPresent(timeline, aiData, suggestedResolution, now),
                base.priority()
        );

        updated = supportTicketRepository.save(updated);
        logger.info("Inbound WHATSAPP existing ticket updated. ticketId={}, sender={}, status={}, messages={}",
                updated.ticketId(), updated.sender(), updated.status(), updated.messages() == null ? 0 : updated.messages().size());
        notifyUser(updated, aiData);
        return updated;
    }

    private SupportTicket handleProposalTrackingFirstLine(SupportTicket base, String sender, String messageText) {
        if (!isProposalTrackingIntent(messageText)) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        String proposalNumber = extractProposalNumber(messageText);
        boolean hasProposalNumber = proposalNumber != null && !proposalNumber.isBlank();
        Map<String, Object> proposalDetails = hasProposalNumber ? tryResolveProposalDetails(sender, proposalNumber, messageText) : Map.of();
        String responseMessage = hasProposalNumber
            ? formatProposalStatusMessage(proposalNumber, proposalDetails)
                : "Please share your proposal number. It can be full format (e.g. SIA/UP/MIN/540689/2025) or a 6-digit number (e.g. 540689).";

        Map<String, Object> aiData = Map.of(
                "ticket_classification", Map.of("classification", "PROPOSAL_STATUS_TRACKING"),
                "confidence_score", 0.99,
                "needs_user_input", !hasProposalNumber,
                "pending_question", hasProposalNumber ? "" : "Please share your proposal number to continue.",
                "proposal_details", proposalDetails,
                "responseMessage", responseMessage,
                "resolution", Map.of(
                        "summary", "Proposal tracking flow",
                        "responseMessage", responseMessage,
                        "needsUserInput", !hasProposalNumber,
                        "needsDevEscalation", false,
                        "pendingQuestion", hasProposalNumber ? "" : "Please share your proposal number to continue.",
                        "escalationReason", ""
                )
        );

        if (base == null) {
            String ticketId = buildUniqueTicketId("WHATSAPP");
            String status = hasProposalNumber ? "RESOLVED" : "WAITING_USER_INPUT";
            sendSessionStartAck(sender, ticketId, "PROPOSAL_STATUS_TRACKING");
            SupportTicket created = new SupportTicket(
                    ticketId,
                    "WHATSAPP",
                    sender,
                    messageText,
                    "PROPOSAL_STATUS_TRACKING",
                    0.99,
                    "Proposal tracking request detected.",
                    responseMessage,
                    status,
                    hasProposalNumber,
                    hasProposalNumber ? "" : "Please share your proposal number to continue.",
                    "",
                    "L1",
                    now,
                    now,
                        appendAgentMessageIfPresent(
                            List.of(buildMessage("USER", sender, messageText, now)),
                            aiData,
                            responseMessage,
                            now
                        ),
                    "MEDIUM"
            );
            created = supportTicketRepository.save(created);
            notifyUser(created, aiData);
            return created;
        }

        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));
        String status = hasProposalNumber ? "RESOLVED" : "WAITING_USER_INPUT";
        SupportTicket updated = new SupportTicket(
                base.ticketId(),
                base.channel(),
                base.sender(),
                base.ticketText(),
                "PROPOSAL_STATUS_TRACKING",
                0.99,
                "Proposal tracking request detected.",
                responseMessage,
                status,
                hasProposalNumber,
                hasProposalNumber ? "" : "Please share your proposal number to continue.",
                "",
                "L1",
                base.createdAt(),
                now,
                appendAgentMessageIfPresent(timeline, aiData, responseMessage, now),
                base.priority()
        );
        updated = supportTicketRepository.save(updated);
        notifyUser(updated, aiData);
        return updated;
    }

        private SupportTicket handleServiceAvailabilityFirstLine(SupportTicket base, String sender, String messageText) {
        if (!isServiceAvailabilityIntent(messageText)) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        boolean mainBackendUp = isEndpointUp(MAIN_BACKEND_SWAGGER_URL);
        boolean processflowUp = isEndpointUp(PROCESSFLOW_SWAGGER_URL);
        boolean loginUp = isEndpointUp(LOGIN_SWAGGER_URL);
        boolean adminUp = isEndpointUp(ADMIN_SWAGGER_URL);
        boolean slownessReported = isSlownessIntent(messageText);

        boolean mainServicesUp = mainBackendUp && processflowUp && loginUp;
        boolean shouldEscalateL2 = !mainServicesUp || !adminUp || slownessReported;
        String summary = buildServiceCheckSummary(mainBackendUp, processflowUp, loginUp, adminUp, mainServicesUp, slownessReported, shouldEscalateL2);
        String followUpQuestion = "Services are UP and running. Please refresh and retry. If you still face the issue, reply 'still issue' and I will raise this ticket to L2. Reply 'working fine' once it is resolved.";
        String responseMessage = shouldEscalateL2 ? summary : (summary + "\n\n" + followUpQuestion);
        String status = shouldEscalateL2 ? "ESCALATED_DEV" : "WAITING_USER_INPUT";
        String assignedTo = shouldEscalateL2 ? "L2" : "L1";
        double confidenceScore = shouldEscalateL2 ? 0.15 : 0.98;

        Map<String, Object> aiData = Map.of(
            "ticket_classification", Map.of("classification", "PARIVESH_SERVICE_AVAILABILITY"),
            "confidence_score", confidenceScore,
            "needs_user_input", !shouldEscalateL2,
            "pending_question", shouldEscalateL2 ? "" : followUpQuestion,
            "responseMessage", responseMessage,
            "resolution", Map.of(
                "summary", "PARIVESH service availability check",
                "responseMessage", responseMessage,
                "needsUserInput", !shouldEscalateL2,
                "needsDevEscalation", shouldEscalateL2,
                "pendingQuestion", shouldEscalateL2 ? "" : followUpQuestion,
                "escalationReason", shouldEscalateL2 ? "Service outage/slowness requires L2 support." : ""
            )
        );

        if (base == null) {
            String ticketId = buildUniqueTicketId("WHATSAPP");
            sendSessionStartAck(sender, ticketId, "PARIVESH_SERVICE_AVAILABILITY");
            SupportTicket created = new SupportTicket(
                ticketId,
                "WHATSAPP",
                sender,
                messageText,
                "PARIVESH_SERVICE_AVAILABILITY",
                confidenceScore,
                "Service availability check completed.",
                responseMessage,
                status,
                false,
                shouldEscalateL2 ? "" : followUpQuestion,
                shouldEscalateL2 ? "Ticket escalated to L2 due to service availability/slowness." : "",
                assignedTo,
                now,
                now,
                appendAgentMessageIfPresent(
                    List.of(buildMessage("USER", sender, messageText, now)),
                    aiData,
                    responseMessage,
                    now
                ),
                shouldEscalateL2 ? "HIGH" : "MEDIUM"
            );
            created = supportTicketRepository.save(created);
            notifyUser(created, aiData);
            return created;
        }

        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));
        SupportTicket updated = new SupportTicket(
            base.ticketId(),
            base.channel(),
            base.sender(),
            base.ticketText(),
            "PARIVESH_SERVICE_AVAILABILITY",
            confidenceScore,
            "Service availability check completed.",
            responseMessage,
            status,
            false,
            shouldEscalateL2 ? "" : followUpQuestion,
            shouldEscalateL2 ? "Ticket escalated to L2 due to service availability/slowness." : "",
            assignedTo,
            base.createdAt(),
            now,
            appendAgentMessageIfPresent(timeline, aiData, responseMessage, now),
            shouldEscalateL2 ? "HIGH" : "MEDIUM"
        );

        updated = supportTicketRepository.save(updated);
        notifyUser(updated, aiData);
        return updated;
        }

        private SupportTicket handleServiceAvailabilityFollowUp(SupportTicket base, String sender, String messageText) {
        if (base == null) {
            return null;
        }
        if (!"PARIVESH_SERVICE_AVAILABILITY".equalsIgnoreCase(base.classification())) {
            return null;
        }
        if (!"WAITING_USER_INPUT".equalsIgnoreCase(base.status())) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));

        boolean confirmedWorking = isServiceFixedConfirmation(messageText);
        boolean stillIssue = isServiceStillIssueIntent(messageText);

        String status;
        String assignedTo;
        String response;
        String pendingQuestion;
        String escalationReason;

        if (confirmedWorking) {
            status = "RESOLVED";
            assignedTo = "L1";
            response = "Great, thanks for confirming. Closing this ticket now. If the issue appears again, just message and I will reopen a fresh ticket.";
            pendingQuestion = "";
            escalationReason = "";
        } else if (stillIssue) {
            status = "ESCALATED_DEV";
            assignedTo = "L2";
            response = "Understood. I am escalating this to L2 now for deeper investigation. You will receive updates shortly.";
            pendingQuestion = "";
            escalationReason = "Issue persists after refresh/retry while services are reported UP.";
        } else {
            status = "WAITING_USER_INPUT";
            assignedTo = "L1";
            response = "Please refresh and retry once. Reply 'working fine' if resolved, or 'still issue' and I will raise this to L2.";
            pendingQuestion = "Please confirm: working fine or still issue.";
            escalationReason = "";
        }

        Map<String, Object> aiData = Map.of(
                "ticket_classification", Map.of("classification", "PARIVESH_SERVICE_AVAILABILITY"),
                "confidence_score", confirmedWorking ? 0.99 : (stillIssue ? 0.20 : 0.90),
                "needs_user_input", "WAITING_USER_INPUT".equals(status),
                "pending_question", pendingQuestion,
                "responseMessage", response,
                "resolution", Map.of(
                        "summary", "PARIVESH service follow-up",
                        "responseMessage", response,
                        "needsUserInput", "WAITING_USER_INPUT".equals(status),
                        "needsDevEscalation", "ESCALATED_DEV".equals(status),
                        "pendingQuestion", pendingQuestion,
                        "escalationReason", escalationReason
                )
        );

        SupportTicket updated = new SupportTicket(
                base.ticketId(),
                base.channel(),
                base.sender(),
                base.ticketText(),
                base.classification(),
                base.confidenceScore(),
                base.rca(),
                response,
                status,
                "RESOLVED".equals(status),
                pendingQuestion,
                escalationReason,
                assignedTo,
                base.createdAt(),
                now,
                appendAgentMessageIfPresent(timeline, aiData, response, now),
                base.priority()
        );

        updated = supportTicketRepository.save(updated);
        notifyUser(updated, aiData);
        return updated;
        }

        private SupportTicket handleFrontendSyncFirstLine(SupportTicket base, String sender, String messageText) {
        if (!isFrontendSyncIntent(messageText)) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        String response = "This may be due to frontend deployment cache. Please perform a hard refresh: Ctrl+Shift+R, then try again.";

        Map<String, Object> aiData = Map.of(
            "ticket_classification", Map.of("classification", "FRONTEND_SYNC_GUIDANCE"),
            "confidence_score", 0.96,
            "needs_user_input", false,
            "pending_question", "",
            "responseMessage", response,
            "resolution", Map.of(
                "summary", "Frontend cache/deployment sync guidance",
                "responseMessage", response,
                "needsUserInput", false,
                "needsDevEscalation", false,
                "pendingQuestion", "",
                "escalationReason", ""
            )
        );

        if (base == null) {
            String ticketId = buildUniqueTicketId("WHATSAPP");
            sendSessionStartAck(sender, ticketId, "FRONTEND_SYNC_GUIDANCE");
            SupportTicket created = new SupportTicket(
                ticketId,
                "WHATSAPP",
                sender,
                messageText,
                "FRONTEND_SYNC_GUIDANCE",
                0.96,
                "Frontend cache/deployment mismatch suspected.",
                response,
                "RESOLVED",
                true,
                "",
                "",
                "L1",
                now,
                now,
                appendAgentMessageIfPresent(
                    List.of(buildMessage("USER", sender, messageText, now)),
                    aiData,
                    response,
                    now
                ),
                "MEDIUM"
            );
            created = supportTicketRepository.save(created);
            notifyUser(created, aiData);
            return created;
        }

        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));
        SupportTicket updated = new SupportTicket(
            base.ticketId(),
            base.channel(),
            base.sender(),
            base.ticketText(),
            "FRONTEND_SYNC_GUIDANCE",
            0.96,
            "Frontend cache/deployment mismatch suspected.",
            response,
            "RESOLVED",
            true,
            "",
            "",
            "L1",
            base.createdAt(),
            now,
            appendAgentMessageIfPresent(timeline, aiData, response, now),
            base.priority()
        );

        updated = supportTicketRepository.save(updated);
        notifyUser(updated, aiData);
        return updated;
        }

    private SupportTicket handleKnowledgeLookupFirstLine(SupportTicket base, String sender, String messageText) {
        if (!isFaqIntent(messageText) && !isOmSearchIntent(messageText) && !isUserManualIntent(messageText)) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        String response;
        String classification;

        if (isUserManualIntent(messageText)) {
            classification = "USER_MANUAL_LOOKUP";
            String category = extractUserManualCategory(messageText);
            if (canFetchUserManual(category)) {
                response = "User Manual category: " + category + ". Use API: " + USER_MANUAL_API_URL + " with payload {\"category\":\"" + category + "\"}.";
            } else {
                response = "Unable to fetch User Manual right now. Please try again from web or retry API " + USER_MANUAL_API_URL + " with payload category=" + category + ".";
            }
        } else if (isFaqIntent(messageText)) {
            classification = "FAQ_LOOKUP";
            response = "You can check PARIVESH FAQs here: " + FAQ_API_URL;
        } else {
            classification = "OM_CIRCULAR_SEARCH";
            String keywords = extractOmSearchKeywords(messageText);
            if (keywords.isBlank()) {
                response = "Please share keywords for OM/Circular/Notification search. Example: forest clearance timeline.";
            } else {
                String searchUrl = OM_SEARCH_API_PREFIX + URLEncoder.encode(keywords, StandardCharsets.UTF_8);
                if (isEndpointUp(searchUrl)) {
                    response = "You can use this OM/Circular/Notification search URL: " + searchUrl;
                } else {
                    response = "Unable to fetch search results right now. Please visit " + PARIVESH_WEB_SEARCH_URL + " for the search and try again on web.";
                }
            }
        }

        Map<String, Object> aiData = Map.of(
                "ticket_classification", Map.of("classification", classification),
                "confidence_score", 0.97,
                "needs_user_input", false,
                "pending_question", "",
                "responseMessage", response,
                "resolution", Map.of(
                        "summary", "Knowledge lookup first-line response",
                        "responseMessage", response,
                        "needsUserInput", false,
                        "needsDevEscalation", false,
                        "pendingQuestion", "",
                        "escalationReason", ""
                )
        );

        if (base == null) {
            String ticketId = buildUniqueTicketId("WHATSAPP");
            SupportTicket created = new SupportTicket(
                    ticketId,
                    "WHATSAPP",
                    sender,
                    messageText,
                    classification,
                    0.97,
                    "Knowledge lookup handled.",
                    response,
                    "RESOLVED",
                    true,
                    "",
                    "",
                    "L1",
                    now,
                    now,
                        appendAgentMessageIfPresent(
                            List.of(buildMessage("USER", sender, messageText, now)),
                            aiData,
                            response,
                            now
                        ),
                    "MEDIUM"
            );
            created = supportTicketRepository.save(created);
            notifyUser(created, aiData);
            return created;
        }

        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));
        SupportTicket updated = new SupportTicket(
                base.ticketId(),
                base.channel(),
                base.sender(),
                base.ticketText(),
                classification,
                0.97,
                "Knowledge lookup handled.",
                response,
                "RESOLVED",
                true,
                "",
                "",
                "L1",
                base.createdAt(),
                now,
                appendAgentMessageIfPresent(timeline, aiData, response, now),
                base.priority()
        );

        updated = supportTicketRepository.save(updated);
        notifyUser(updated, aiData);
        return updated;
    }

    private SupportTicket handleResolutionConfirmation(SupportTicket base, String sender, String messageText) {
        if (!isResolutionMessage(messageText)) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        String response = "Thank you for confirming the resolution. Closing this ticket now. If needed, raise a new ticket anytime.";

        Map<String, Object> aiData = Map.of(
                "ticket_classification", Map.of("classification", "RESOLUTION_CONFIRMATION"),
                "confidence_score", 0.99,
                "needs_user_input", false,
                "responseMessage", response
        );
        
        // If there's no existing ticket, create a new one and resolve it
        if (base == null) {
            String ticketId = buildUniqueTicketId("WHATSAPP");
            sendSessionStartAck(sender, ticketId, "RESOLUTION_CONFIRMATION");
            
            SupportTicket created = new SupportTicket(
                    ticketId,
                    "WHATSAPP",
                    sender,
                    messageText,
                    "RESOLUTION_CONFIRMATION",
                    0.99,
                    "User confirmed resolution.",
                    response,
                    "RESOLVED",
                    true,
                    "",
                    "",
                    "L1",
                    now,
                    now,
                    appendAgentMessageIfPresent(
                        List.of(buildMessage("USER", sender, messageText, now)),
                        aiData,
                        response,
                        now
                    ),
                    "MEDIUM"
            );
            created = supportTicketRepository.save(created);
            notifyUser(created, aiData);
            return created;
        }
        
        // Resolve existing ticket
        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));
        
        SupportTicket updated = new SupportTicket(
                base.ticketId(),
                base.channel(),
                base.sender(),
                base.ticketText(),
                "RESOLUTION_CONFIRMATION",
                0.99,
                "User confirmed resolution.",
                response,
                "RESOLVED",
                true,
                "",
                "",
                "L1",
                base.createdAt(),
                now,
                appendAgentMessageIfPresent(timeline, aiData, response, now),
                base.priority()
        );
        updated = supportTicketRepository.save(updated);
        notifyUser(updated, aiData);
        return updated;
    }

    private SupportTicket handleScrutinyStuckDetection(SupportTicket base, String sender, String messageText) {
        if (!isScrutinyStuckIntent(messageText)) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        boolean dmsAvailable = isDmsServiceAvailable();
        
        String response;
        if (dmsAvailable) {
            response = "Document management Service is up. Documents may be stuck in scrutiny due to session timeout. " +
                "Please try logging out and logging back in to refresh your session.";
        } else {
            response = "Document management Service appears to be down. Please try again in a few minutes.";
        }

        Map<String, Object> aiData = Map.of(
                "ticket_classification", Map.of("classification", "SCRUTINY_STUCK"),
                "confidence_score", 0.98,
                "dms_available", dmsAvailable,
                "responseMessage", response
        );

        if (base == null) {
            String ticketId = buildUniqueTicketId("WHATSAPP");
            sendSessionStartAck(sender, ticketId, "SCRUTINY_STUCK");
            
            SupportTicket created = new SupportTicket(
                    ticketId,
                    "WHATSAPP",
                    sender,
                    messageText,
                    "SCRUTINY_STUCK",
                    0.98,
                    "Documents stuck at scrutiny.",
                    response,
                    "RESOLVED",
                    true,
                    "",
                    "",
                    "L1",
                    now,
                    now,
                    appendAgentMessageIfPresent(
                        List.of(buildMessage("USER", sender, messageText, now)),
                        aiData,
                        response,
                        now
                    ),
                    "HIGH"
            );
            created = supportTicketRepository.save(created);
            notifyUser(created, aiData);
            return created;
        }

        List<TicketMessage> timeline = appendMessage(base.messages(), buildMessage("USER", sender, messageText, now));
        
        SupportTicket updated = new SupportTicket(
                base.ticketId(),
                base.channel(),
                base.sender(),
                base.ticketText(),
                "SCRUTINY_STUCK",
                0.98,
                "Documents stuck at scrutiny.",
                response,
                "RESOLVED",
                true,
                "",
                "",
                "L1",
                base.createdAt(),
                now,
                appendAgentMessageIfPresent(timeline, aiData, response, now),
                base.priority()
        );
        updated = supportTicketRepository.save(updated);
        notifyUser(updated, aiData);
        return updated;
    }

    private boolean isProposalTrackingIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }

        String normalized = text.toLowerCase(Locale.ROOT);
        boolean hasProposalWord = normalized.contains("proposal")
                || normalized.contains("parivesh")
                || normalized.contains("project");
        boolean hasTrackingWord = normalized.contains("track")
                || normalized.contains("tracking")
                || normalized.contains("status")
                || normalized.contains("check")
                || normalized.contains("where");
        boolean hasProposalNumber = extractProposalNumber(text) != null && !extractProposalNumber(text).isBlank();
        return hasProposalWord && hasTrackingWord && hasProposalNumber;
    }

    private boolean isScrutinyStuckIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        boolean scrutinyWord = normalized.contains("scrutiny") || normalized.contains("stuck") || normalized.contains("pending");
        boolean documentWord = normalized.contains("document") || normalized.contains("upload") || normalized.contains("uploaded");
        return scrutinyWord && documentWord;
    }

    private boolean isServiceAvailabilityIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }

        String normalized = text.toLowerCase(Locale.ROOT);
        boolean issueWord = normalized.contains("unable")
                || normalized.contains("not able")
                || normalized.contains("cannot")
                || normalized.contains("can't")
                || normalized.contains("cant")
                || normalized.contains("down")
                || normalized.contains("login")
                || normalized.contains("my task")
                || normalized.contains("task")
                || normalized.contains("not visible")
                || normalized.contains("action is not visible")
                || normalized.contains("dashboard")
                || normalized.contains("report")
                || normalized.contains("slow")
                || normalized.contains("slowness")
                || normalized.contains("latency")
                || normalized.contains("taking time");
        boolean pariveshContext = normalized.contains("parivesh")
                || normalized.contains("proposal")
                || normalized.contains("instance")
                || normalized.contains("service")
                || normalized.contains("api");
        return issueWord && pariveshContext;
    }

    private boolean isServiceFixedConfirmation(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        return normalized.contains("working fine")
                || normalized.contains("issue resolved")
                || normalized.contains("resolved")
                || normalized.contains("fixed")
                || normalized.contains("now working")
                || normalized.contains("yes working")
                || normalized.equals("ok")
                || normalized.equals("okay");
    }

    private boolean isServiceStillIssueIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        return normalized.contains("still issue")
                || normalized.contains("still not working")
                || normalized.contains("not working")
                || normalized.contains("same issue")
                || normalized.contains("problem persists")
                || normalized.contains("raise l2")
                || normalized.contains("escalate")
                || normalized.contains("l2");
    }

    private boolean isSlownessIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        return normalized.contains("slow")
                || normalized.contains("slowness")
                || normalized.contains("latency")
                || normalized.contains("taking time")
                || normalized.contains("very slow")
                || normalized.contains("performance issue");
    }

    private boolean isFrontendSyncIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }

        String normalized = text.toLowerCase(Locale.ROOT);
        boolean issueWord = normalized.contains("error")
                || normalized.contains("details")
                || normalized.contains("not reflect")
                || normalized.contains("not showing")
                || normalized.contains("not visible")
                || normalized.contains("stale")
                || normalized.contains("old data")
                || normalized.contains("frontend")
                || normalized.contains("deployment");
        boolean signalWord = normalized.contains("sometimes")
                || normalized.contains("sometime")
                || normalized.contains("intermittent")
                || normalized.contains("cache")
                || normalized.contains("after deployment")
                || normalized.contains("after deploy");
        return issueWord && signalWord;
    }

    private boolean isFaqIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        return normalized.contains("faq")
                || normalized.contains("frequently asked")
                || normalized.contains("common question");
    }

    private boolean isUserManualIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        return normalized.contains("user manual")
                || normalized.contains("manual")
                || normalized.contains("category")
                || normalized.contains("environmental-clearance")
                || normalized.contains("forest-clearance")
                || normalized.contains("wildlife-clearance")
                || normalized.contains("crz-clearance")
                || normalized.contains("exotic-species")
                || normalized.contains("campa");
    }

    private boolean isOmSearchIntent(String text) {
        if (text == null || text.isBlank()) {
            return false;
        }
        String normalized = text.toLowerCase(Locale.ROOT);
        boolean domain = normalized.contains("om")
                || normalized.contains("circular")
                || normalized.contains("notification");
        boolean search = normalized.contains("search")
                || normalized.contains("find")
                || normalized.contains("detail")
                || normalized.contains("details")
                || normalized.contains("where");
        return domain && search;
    }

    private String extractOmSearchKeywords(String text) {
        if (text == null || text.isBlank()) {
            return "";
        }

        String cleaned = text
                .replaceAll("(?i)\\bom\\b", " ")
                .replaceAll("(?i)\\bcircular\\b", " ")
                .replaceAll("(?i)\\bnotification\\b", " ")
                .replaceAll("(?i)\\bsearch\\b", " ")
                .replaceAll("(?i)\\bfind\\b", " ")
                .replaceAll("(?i)\\bdetails?\\b", " ")
                .replaceAll("(?i)\\bwhere\\b", " ")
                .replaceAll("(?i)\\bin\\b", " ")
                .replaceAll("(?i)\\bfor\\b", " ")
                .replaceAll("\\s+", " ")
                .trim();
        return cleaned;
    }

    private String extractUserManualCategory(String text) {
        if (text == null || text.isBlank()) {
            return "others";
        }
        String normalized = text.toLowerCase(Locale.ROOT);

        if (normalized.contains("environment") || normalized.contains("environmental-clearance")) {
            return "environmental-clearance";
        }
        if (normalized.contains("forest") || normalized.contains("forest-clearance")) {
            return "forest-clearance";
        }
        if (normalized.contains("wildlife") || normalized.contains("wildlife-clearance")) {
            return "wildlife-clearance";
        }
        if (normalized.contains("crz") || normalized.contains("crz-clearance")) {
            return "crz-clearance";
        }
        if (normalized.contains("exotic") || normalized.contains("exotic-species")) {
            return "exotic-species";
        }
        if (normalized.contains("campa")) {
            return "campa";
        }
        if (normalized.contains("others")) {
            return "others";
        }

        return "others";
    }

    private boolean canFetchUserManual(String category) {
        String normalizedCategory = category == null ? "others" : category.trim().toLowerCase(Locale.ROOT);
        if (!USER_MANUAL_CATEGORIES.contains(normalizedCategory)) {
            normalizedCategory = "others";
        }

        try {
            HttpRequest request = HttpRequest.newBuilder(URI.create(USER_MANUAL_API_URL))
                    .timeout(Duration.ofSeconds(8))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString("{\"category\":\"" + normalizedCategory + "\"}"))
                    .build();
            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            int status = response.statusCode();
            return status >= 200 && status < 400;
        } catch (Exception ex) {
            return false;
        }
    }

    private String formatProposalStatusMessage(String proposalNumber, Map<String, Object> proposalData) {
        String status = coalesceProposalField(proposalData, "status", "proposalStatus", "currentStatus", "workflowStatus", "statusName");
        String project = coalesceProposalField(proposalData, "project", "projectName", "title", "name");
        String applicant = coalesceProposalField(proposalData, "applicant", "applicantName", "nameOfUserAgency", "proponentName", "submittedBy", "submitted_by");
        String state = coalesceProposalField(proposalData, "state", "stateName", "stateCode");
        String sector = coalesceProposalField(proposalData, "sector", "sectorName");
        String clearance = coalesceProposalField(proposalData, "clearance", "clearanceType", "category", "module");
        String authority = coalesceProposalField(proposalData, "authority", "issuing_authority", "pendingWith", "appraisingAuthority", "authorityName");
        String cafNo = coalesceProposalField(proposalData, "cafNo", "cafNumber", "cafnumber", "caf_number", "caf_id", "cafId");
        String submitted = coalesceProposalField(proposalData, "submitted", "submittedAt", "submissionDate", "dateOfSubmission", "createdAt", "created_at");

        StringBuilder message = new StringBuilder();
        message.append("📋 *Proposal Status*\n\n");
        message.append("*Proposal No:* ").append(proposalNumber).append("\n");
        message.append("*Status:* ").append(status).append("\n");
        message.append("*Project:* ").append(project).append("\n");
        message.append("*Applicant:* ").append(applicant).append("\n");
        message.append("*State:* ").append(state).append("\n");
        message.append("*Sector:* ").append(sector).append("\n");
        message.append("*Clearance:* ").append(clearance).append("\n");
        message.append("*Authority:* ").append(authority).append("\n");
        message.append("*CAF No:* ").append(cafNo).append("\n");
        message.append("*Submitted:* ").append(submitted).append("\n\n");
        message.append("Track online: https://parivesh.nic.in");
        
        return message.toString();
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> tryResolveProposalDetails(String sender, String proposalNumber, String messageText) {
        String lookupText = messageText + "\nproposal_number=" + proposalNumber;
        try {
            Map<String, Object> aiData = resolveWithKnowledge(
                    "TRACK-" + proposalNumber,
                    "WHATSAPP",
                    sender,
                    lookupText
            );

            Object direct = aiData.get("proposal_details");
            if (direct instanceof Map<?, ?> directMap) {
                return normalizeProposalPayload((Map<String, Object>) directMap);
            }

            Object proposal = aiData.get("proposal");
            if (proposal instanceof Map<?, ?> proposalMap) {
                return normalizeProposalPayload((Map<String, Object>) proposalMap);
            }

            Object data = aiData.get("data");
            if (data instanceof List<?> list && !list.isEmpty() && list.get(0) instanceof Map<?, ?> firstItem) {
                return normalizeProposalPayload((Map<String, Object>) firstItem);
            }

            Object resolution = aiData.get("resolution");
            if (resolution instanceof Map<?, ?> resolutionMap) {
                Object nested = ((Map<String, Object>) resolutionMap).get("proposal");
                if (nested instanceof Map<?, ?> nestedMap) {
                    return normalizeProposalPayload((Map<String, Object>) nestedMap);
                }
                Object nestedData = ((Map<String, Object>) resolutionMap).get("data");
                if (nestedData instanceof List<?> nestedList && !nestedList.isEmpty() && nestedList.get(0) instanceof Map<?, ?> firstItem) {
                    return normalizeProposalPayload((Map<String, Object>) firstItem);
                }
            }
        } catch (Exception ignored) {
            // Best effort only; proposal flow should not fail if enrichment API is unavailable.
        }
        return fetchProposalDetailsFromParivesh(proposalNumber);
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> normalizeProposalPayload(Map<String, Object> raw) {
        if (raw == null || raw.isEmpty()) {
            return Map.of();
        }

        Object data = raw.get("data");
        if (data instanceof List<?> list && !list.isEmpty() && list.get(0) instanceof Map<?, ?> firstItem) {
            return (Map<String, Object>) firstItem;
        }

        return raw;
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> fetchProposalDetailsFromParivesh(String proposalNumber) {
        if (proposalNumber == null || proposalNumber.isBlank()) {
            return Map.of();
        }

        try {
            String lookupUrl = buildProposalTrackingUrl(proposalNumber);
            HttpRequest request = HttpRequest.newBuilder(URI.create(lookupUrl))
                    .timeout(Duration.ofSeconds(10))
                    .GET()
                    .build();
            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() < 200 || response.statusCode() >= 300) {
                return Map.of();
            }

            Map<String, Object> root = objectMapper.readValue(response.body(), Map.class);
            Object data = root.get("data");
            if (data instanceof List<?> list && !list.isEmpty() && list.get(0) instanceof Map<?, ?> firstItem) {
                return (Map<String, Object>) firstItem;
            }
            return root;
        } catch (Exception ex) {
            return Map.of();
        }
    }

    @SuppressWarnings("unchecked")
    private String coalesceProposalField(Map<String, Object> proposalData, String... keys) {
        if (proposalData == null || proposalData.isEmpty()) {
            return "Not available";
        }

        for (String key : keys) {
            Object value = proposalData.get(key);
            if (value != null && !String.valueOf(value).isBlank()) {
                return String.valueOf(value).trim();
            }
        }

        for (Object nestedValue : proposalData.values()) {
            if (nestedValue instanceof Map<?, ?> nestedMap) {
                String nested = coalesceProposalField((Map<String, Object>) nestedMap, keys);
                if (!"Not available".equals(nested)) {
                    return nested;
                }
            }
        }

        return "Not available";
    }

    private String extractProposalNumber(String text) {
        if (text == null || text.isBlank()) {
            return "";
        }

        Matcher fullMatcher = PROPOSAL_FULL_PATTERN.matcher(text.trim().toUpperCase(Locale.ROOT));
        if (fullMatcher.find()) {
            return fullMatcher.group(1).trim();
        }

        Matcher sixDigitMatcher = SIX_DIGIT_PATTERN.matcher(text);
        if (sixDigitMatcher.find()) {
            return sixDigitMatcher.group(1);
        }

        return "";
    }

    private String buildProposalTrackingUrl(String proposalNumber) {
        return PROPOSAL_TRACK_BASE_URL + "?proposalNo=" + proposalNumber + "&isLogin=false";
    }

    private boolean isEndpointUp(String url) {
        try {
            HttpRequest request = HttpRequest.newBuilder(URI.create(url))
                    .timeout(Duration.ofSeconds(7))
                    .GET()
                    .build();
            HttpResponse<Void> response = httpClient.send(request, HttpResponse.BodyHandlers.discarding());
            int status = response.statusCode();
            return status >= 200 && status < 400;
        } catch (Exception ex) {
            return false;
        }
    }

    private String buildServiceCheckSummary(boolean mainBackendUp, boolean processflowUp, boolean loginUp, boolean adminUp, boolean mainServicesUp, boolean slownessReported, boolean escalatedToL2) {
        StringBuilder sb = new StringBuilder();
        sb.append("PARIVESH service check:\n");
        sb.append("- Main Backend: ").append(mainBackendUp ? "UP" : "DOWN").append("\n");
        sb.append("- Processflow / Business Logic: ").append(processflowUp ? "UP" : "DOWN").append("\n");
        sb.append("- Login: ").append(loginUp ? "UP" : "DOWN").append("\n");
        sb.append("- Admin / Dashboard: ").append(adminUp ? "UP" : "DOWN").append("\n");

        if (slownessReported) {
            sb.append("- User-reported slowness: YES\n");
        }

        if (!mainServicesUp) {
            sb.append("Impact: One or more core services (Main Backend, Processflow, Login) are DOWN, so users may be unable to access PARIVESH, login, or perform proposal actions.\n");
        }
        if (!adminUp) {
            sb.append("Impact: Admin/Dashboard is DOWN, so dashboards, data views, or reports may be unavailable.\n");
        }
        if (mainServicesUp && adminUp) {
            sb.append("All monitored services are UP right now.");
        }

        if (escalatedToL2) {
            sb.append("\nTicket has been escalated to L2 level with HIGH priority.");
        }

        return sb.toString().trim();
    }

    public SupportTicket addDashboardReply(String ticketId, String message, boolean sendWhatsapp, String replyPhone) {
        SupportTicket ticket = supportTicketRepository.findById(ticketId).orElse(null);
        if (ticket == null) {
            return null;
        }

        String now = TS.format(OffsetDateTime.now());
        List<TicketMessage> timeline = appendMessage(ticket.messages(), buildMessage("AGENT", "L1_DASHBOARD", message, now));

        SupportTicket updated = new SupportTicket(
                ticket.ticketId(),
                ticket.channel(),
                ticket.sender(),
                ticket.ticketText(),
                ticket.classification(),
                ticket.confidenceScore(),
                ticket.rca(),
                message,
                "IN_PROGRESS",
                false,
                ticket.pendingUserQuestion(),
                ticket.escalationReason(),
                ticket.assignedTo(),
                ticket.createdAt(),
                now,
                timeline,
                ticket.priority()
        );

        Query query = Query.query(Criteria.where("ticketId").is(ticketId));
        Update update = new Update()
                .set("suggestedResolution", message)
                .set("status", "IN_PROGRESS")
                .set("l1Resolved", false)
                .set("pendingUserQuestion", ticket.pendingUserQuestion())
                .set("escalationReason", ticket.escalationReason())
                .set("assignedTo", ticket.assignedTo())
                .set("updatedAt", now)
                .set("messages", timeline);

        var updateResult = mongoTemplate.updateFirst(query, update, SupportTicket.class);
        if (updateResult.getMatchedCount() == 0) {
            return null;
        }

        if (sendWhatsapp && "WHATSAPP".equalsIgnoreCase(ticket.channel())) {
            String recipient = replyPhone == null || replyPhone.isBlank() ? ticket.sender() : replyPhone;
            boolean sent = whatsAppOutboundService.sendTextMessage(recipient, message);
            if (!sent) {
                logger.warn("WhatsApp reply was not sent for ticket {}. recipient={}", ticket.ticketId(), recipient);
            }
        }
        return updated;
    }

    public boolean testWhatsAppSend(String phone, String message) {
        logger.info("Testing WhatsApp send. phone={}, message_len={}", phone, message.length());
        return whatsAppOutboundService.sendTextMessage(phone, message);
    }

    public Map<String, Object> testWhatsAppSendDetailed(String phone, String message) {
        logger.info("Testing WhatsApp send (detailed). phone={}, message_len={}", phone, message.length());
        WhatsAppOutboundService.SendAttempt attempt = whatsAppOutboundService.sendTextMessageDetailed(phone, message);
        return Map.of(
                "success", attempt.success(),
                "status", attempt.status(),
                "http_status", attempt.httpStatus(),
                "error", attempt.error(),
                "graph_response", attempt.graphResponse()
        );
    }

    public Map<String, Object> lastWhatsAppSendAttempt() {
        return whatsAppOutboundService.lastSendAttempt();
    }

    public boolean isDmsServiceAvailable() {
        try {
            HttpRequest request = HttpRequest.newBuilder()
                    .uri(new URI("https://parivesh.nic.in/dms/swagger-ui/index.html"))
                    .timeout(Duration.ofSeconds(5))
                    .GET()
                    .build();
            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            return response.statusCode() >= 200 && response.statusCode() < 400;
        } catch (Exception ex) {
            logger.warn("Document management Service health check failed: {}", ex.getMessage());
            return false;
        }
    }

    public boolean isResolutionMessage(String ticketText) {
        if (ticketText == null) return false;
        String lower = ticketText.toLowerCase(Locale.ROOT);
        return lower.contains("issue has been resolved") || lower.contains("working fine") || 
               lower.contains("resolved") || lower.contains("fixed") || lower.contains("working now");
    }

    public SupportTicket updateTicketPriority(String ticketId, String priority) {
        SupportTicket ticket = supportTicketRepository.findById(ticketId).orElse(null);
        if (ticket == null) {
            return null;
        }
        String normalized = priority == null ? "MEDIUM" : priority.toUpperCase(Locale.ROOT);
        if (!normalized.matches("LOW|MEDIUM|HIGH|CRITICAL")) {
            normalized = "MEDIUM";
        }
        SupportTicket updated = new SupportTicket(
                ticket.ticketId(),
                ticket.channel(),
                ticket.sender(),
                ticket.ticketText(),
                ticket.classification(),
                ticket.confidenceScore(),
                ticket.rca(),
                ticket.suggestedResolution(),
                ticket.status(),
                ticket.l1Resolved(),
                ticket.pendingUserQuestion(),
                ticket.escalationReason(),
                ticket.assignedTo(),
                ticket.createdAt(),
                TS.format(OffsetDateTime.now()),
                ticket.messages(),
                normalized
        );
        return supportTicketRepository.save(updated);
    }

    public Map<String, Object> generateAgentReplyDraft(String ticketId, String operatorPrompt) {
        SupportTicket ticket = supportTicketRepository.findById(ticketId).orElse(null);
        if (ticket == null) {
            return null;
        }

        String modelName = aiAgentClient.currentModelName();

        String prompt = operatorPrompt == null ? "" : operatorPrompt.trim();
        StringBuilder context = new StringBuilder();
        context.append("You are drafting a support reply for the end user. Keep the response concise, actionable, and polite. ");
        context.append("Do not include internal notes.\n\n");
        context.append("Ticket ID: ").append(ticket.ticketId()).append("\n");
        context.append("Channel: ").append(ticket.channel()).append("\n");
        context.append("Classification: ").append(toStringOrDefault(ticket.classification(), "UNCLASSIFIED")).append("\n");
        context.append("Current status: ").append(toStringOrDefault(ticket.status(), "IN_PROGRESS")).append("\n");
        context.append("Existing suggested resolution: ").append(toStringOrDefault(ticket.suggestedResolution(), "")).append("\n\n");
        context.append("User ticket text:\n").append(toStringOrDefault(ticket.ticketText(), "")).append("\n\n");

        if (ticket.messages() != null && !ticket.messages().isEmpty()) {
            context.append("Recent conversation:\n");
            int start = Math.max(0, ticket.messages().size() - 8);
            for (int i = start; i < ticket.messages().size(); i++) {
                TicketMessage m = ticket.messages().get(i);
                context.append("- ")
                        .append(toStringOrDefault(m.senderType(), "UNKNOWN"))
                        .append(": ")
                        .append(toStringOrDefault(m.content(), ""))
                        .append("\n");
            }
            context.append("\n");
        }

        context.append("Operator instructions for this draft:\n");
        context.append(prompt.isBlank() ? "Create the best next reply for the user." : prompt).append("\n");

        Map<String, Object> aiData;
        boolean aiAvailable = true;
        String warning = "";
        try {
            aiData = resolveWithKnowledge(
                ticket.ticketId(),
                ticket.channel(),
                "L1_DASHBOARD",
                context.toString()
            );
        } catch (Exception ex) {
            aiAvailable = false;
            warning = "AI draft generation unavailable (service 8100/Gemini not ready). Showing fallback draft.";
            aiData = Map.of(
                "resolution", Map.of(
                    "summary", toStringOrDefault(ticket.rca(), "AI unavailable"),
                    "responseMessage", toStringOrDefault(ticket.suggestedResolution(), "Thank you for your update. We are reviewing your request and will share the next steps shortly.")
                ),
                "ticket_classification", Map.of("classification", toStringOrDefault(ticket.classification(), "UNCLASSIFIED")),
                "confidence_score", ticket.confidenceScore()
            );
        }

        String draftReply = extractResolutionMessage(aiData, ticket.suggestedResolution());
        String draftSummary = extractResolutionSummary(aiData, ticket.rca());

        Map<String, Object> out = new java.util.LinkedHashMap<>();
        out.put("ticket_id", ticket.ticketId());
        out.put("prompt", prompt);
        out.put("draft_reply", draftReply);
        out.put("summary", draftSummary);
        out.put("classification", extractClassification(aiData));
        out.put("confidence_score", extractConfidence(aiData));
        out.put("model_name", modelName);
        out.put("ai_available", aiAvailable);
        out.put("warning", warning);
        out.put("generated_at", TS.format(OffsetDateTime.now()));
        return out;
    }

    public SupportTicket updateTicketStatus(String ticketId, String status, String note, boolean notifyWhatsapp) {
        SupportTicket ticket = supportTicketRepository.findById(ticketId).orElse(null);
        if (ticket == null) {
            return null;
        }

        String normalized = status == null ? "IN_PROGRESS" : status.trim().toUpperCase(Locale.ROOT);
        String now = TS.format(OffsetDateTime.now());
        List<TicketMessage> timeline = ticket.messages();
        if (note != null && !note.isBlank()) {
            timeline = appendMessage(timeline, buildMessage("SYSTEM", "STATUS_UPDATE", note.trim(), now));
        }

        String assignedTo = "ESCALATED_DEV".equals(normalized) ? "L2" : ticket.assignedTo();
        boolean l1Resolved = "RESOLVED".equals(normalized) || "CLOSED".equals(normalized);
        SupportTicket updated = new SupportTicket(
                ticket.ticketId(),
                ticket.channel(),
                ticket.sender(),
                ticket.ticketText(),
                ticket.classification(),
                ticket.confidenceScore(),
                ticket.rca(),
                ticket.suggestedResolution(),
                normalized,
                l1Resolved,
                "WAITING_USER_INPUT".equals(normalized) ? ticket.pendingUserQuestion() : "",
                "ESCALATED_DEV".equals(normalized) ? ticket.escalationReason() : "",
                assignedTo,
                ticket.createdAt(),
                now,
                timeline,
                ticket.priority()
        );

        updated = supportTicketRepository.save(updated);
        if (notifyWhatsapp && "WHATSAPP".equalsIgnoreCase(ticket.channel())) {
            String noteText = note == null || note.isBlank() ? "" : " Note: " + note.trim();
            whatsAppOutboundService.sendTextMessage(ticket.sender(), "Ticket " + ticket.ticketId() + " status updated to " + normalized + "." + noteText);
        }
        return updated;
    }

    private String buildUniqueTicketId(String channel) {
        String ticketId = buildTicketId(channel);
        while (supportTicketRepository.existsById(ticketId)) {
            ticketId = buildTicketId(channel);
        }
        return ticketId;
    }

    private String buildTicketId(String channel) {
        String prefix = channel == null ? "GEN" : channel.replaceAll("[^A-Za-z0-9]", "").toUpperCase(Locale.ROOT);
        if (prefix.length() > 3) {
            prefix = prefix.substring(0, 3);
        }
        long next = sequence.getAndIncrement();
        return "TKT-" + prefix + "-" + ID_DATE.format(OffsetDateTime.now()) + "-" + String.format("%05d", next);
    }

    @SuppressWarnings("unchecked")
    private String extractClassification(Map<String, Object> aiData) {
        return extractClassificationField(aiData, "classification", "category", "UNCLASSIFIED").toUpperCase(Locale.ROOT);
    }

    @SuppressWarnings("unchecked")
    private String extractClassificationField(Map<String, Object> aiData, String primaryKey, String secondaryKey, String fallback) {
        if (aiData == null) {
            return fallback;
        }
        Object clsRaw = aiData.get("ticket_classification");
        if (clsRaw == null) {
            clsRaw = aiData.get("ticketClassification");
        }
        if (clsRaw instanceof Map<?, ?> clsMap) {
            Object val = ((Map<String, Object>) clsMap).get(primaryKey);
            if (val == null) {
                val = ((Map<String, Object>) clsMap).get(secondaryKey);
            }
            String normalized = toStringOrDefault(val, fallback);
            if (!normalized.isBlank()) {
                return normalized;
            }
        }
        return fallback;
    }

    private boolean isAutoCloseKnowledgeCase(Map<String, Object> aiData) {
        String issueCategory = extractClassificationField(aiData, "issue_category", "issueCategory", "")
                .toUpperCase(Locale.ROOT);
        return Set.of(
                "PASSWORD_EXPIRED_ACCOUNT_LOCKED",
                "EKYC_AADHAAR_ROLE_VERIFICATION",
                "REGISTRATION_GUIDANCE"
        ).contains(issueCategory);
    }

    private String appendReopenGuidance(String message) {
        String base = toStringOrDefault(message, "Resolution has been shared.");
        String lower = base.toLowerCase(Locale.ROOT);
        if (lower.contains("still facing") || lower.contains("reopen")) {
            return base;
        }
        if (!base.endsWith(".") && !base.endsWith("!") && !base.endsWith("?")) {
            base = base + ".";
        }
        return base + " If you are still facing the issue, you can reopen this ticket from the dashboard or reply again on WhatsApp.";
    }

    private Map<String, Object> resolveWithKnowledge(String ticketId, String channel, String sender, String ticketText) {
        String enrichedTicketText = knowledgeContextService.enrichTicketText(ticketText);
        return aiAgentClient.resolveTicket(ticketId, channel, sender, enrichedTicketText);
    }

    private double extractConfidence(Map<String, Object> aiData) {
        Object raw = aiData.get("confidence_score");
        if (raw == null) {
            raw = aiData.get("confidenceScore");
        }
        if (raw instanceof Number num) {
            return Math.max(0.0, Math.min(1.0, num.doubleValue()));
        }
        return 0.0;
    }

    private Set<String> parseCategories(String raw) {
        if (raw == null || raw.isBlank()) {
            return Set.of();
        }
        return Arrays.stream(raw.split(","))
                .map(String::trim)
                .filter(s -> !s.isBlank())
                .map(s -> s.toUpperCase(Locale.ROOT))
                .collect(LinkedHashSet::new, Set::add, Set::addAll);
    }

    private String toStringOrDefault(Object raw, String fallback) {
        if (Objects.isNull(raw)) {
            return fallback;
        }
        String text = String.valueOf(raw).trim();
        return text.isBlank() ? fallback : text;
    }

    @SuppressWarnings("unchecked")
    private boolean extractNeedUserInput(Map<String, Object> aiData) {
        Object direct = aiData.get("needs_user_input");
        if (direct instanceof Boolean b) {
            return b;
        }
        Object resolution = aiData.get("resolution");
        if (resolution instanceof Map<?, ?> map) {
            Object nested = ((Map<String, Object>) map).get("needsUserInput");
            if (nested instanceof Boolean b) {
                return b;
            }
        }
        return false;
    }

    @SuppressWarnings("unchecked")
    private boolean extractNeedDevEscalation(Map<String, Object> aiData) {
        Object direct = aiData.get("needs_dev_escalation");
        if (direct instanceof Boolean b) {
            return b;
        }
        Object resolution = aiData.get("resolution");
        if (resolution instanceof Map<?, ?> map) {
            Object nested = ((Map<String, Object>) map).get("needsDevEscalation");
            if (nested instanceof Boolean b) {
                return b;
            }
        }
        return false;
    }

    @SuppressWarnings("unchecked")
    private String extractPendingQuestion(Map<String, Object> aiData) {
        Object direct = aiData.get("pending_question");
        if (direct != null && !String.valueOf(direct).isBlank()) {
            return String.valueOf(direct).trim();
        }
        Object resolution = aiData.get("resolution");
        if (resolution instanceof Map<?, ?> map) {
            Object nested = ((Map<String, Object>) map).get("pendingQuestion");
            if (nested != null && !String.valueOf(nested).isBlank()) {
                return String.valueOf(nested).trim();
            }
        }
        return "Please share additional details so we can continue resolving this ticket.";
    }

    @SuppressWarnings("unchecked")
    private String extractEscalationReason(Map<String, Object> aiData) {
        Object direct = aiData.get("escalation_reason");
        if (direct != null && !String.valueOf(direct).isBlank()) {
            return String.valueOf(direct).trim();
        }
        Object resolution = aiData.get("resolution");
        if (resolution instanceof Map<?, ?> map) {
            Object nested = ((Map<String, Object>) map).get("escalationReason");
            if (nested != null && !String.valueOf(nested).isBlank()) {
                return String.valueOf(nested).trim();
            }
        }
        return "Requires specialist review.";
    }

    private TicketMessage buildMessage(String senderType, String senderId, String content, String ts) {
        return new TicketMessage(senderType, senderId, content, ts);
    }

    private List<TicketMessage> appendMessage(List<TicketMessage> existing, TicketMessage next) {
        List<TicketMessage> out = new ArrayList<>();
        if (existing != null) {
            out.addAll(existing);
        }
        out.add(next);
        return out;
    }

    private List<TicketMessage> appendAgentMessageIfPresent(
            List<TicketMessage> existing,
            Map<String, Object> aiData,
            String fallbackMessage,
            String ts
    ) {
        String agentMessage = extractResolutionMessage(aiData, fallbackMessage);
        if (agentMessage == null || agentMessage.isBlank()) {
            return existing;
        }

        List<TicketMessage> out = new ArrayList<>();
        if (existing != null) {
            out.addAll(existing);
        }

        if (!out.isEmpty()) {
            TicketMessage last = out.get(out.size() - 1);
            String lastContent = last.content() == null ? "" : last.content().trim();
            if ("AI_AGENT".equalsIgnoreCase(last.senderType()) && lastContent.equals(agentMessage.trim())) {
                return out;
            }
        }

        out.add(buildMessage("AI_AGENT", "PARI_AI", agentMessage, ts));
        return out;
    }

    @SuppressWarnings("unchecked")
    private String extractResolutionSummary(Map<String, Object> aiData, String fallback) {
        if (aiData == null) {
            return fallback;
        }

        Object resolutionObj = aiData.get("resolution");
        if (resolutionObj instanceof Map<?, ?> resolutionMap) {
            Object message = ((Map<String, Object>) resolutionMap).get("summary");
            if (message == null) {
                message = ((Map<String, Object>) resolutionMap).get("responseMessage");
            }
            return toStringOrDefault(message, fallback);
        }

        Object directSummary = aiData.get("rca");
        if (directSummary == null) {
            directSummary = aiData.get("summary");
        }

        return toStringOrDefault(directSummary, fallback);
    }

    @SuppressWarnings("unchecked")
    private String extractResolutionMessage(Map<String, Object> aiData, String fallback) {
        if (aiData == null) {
            return fallback;
        }

        Object resolutionObj = aiData.get("resolution");
        if (resolutionObj instanceof Map<?, ?> resolutionMap) {
            Object message = ((Map<String, Object>) resolutionMap).get("responseMessage");
            if (message == null) {
                message = ((Map<String, Object>) resolutionMap).get("summary");
            }
            return toStringOrDefault(message, fallback);
        }

        Object directMessage = aiData.get("responseMessage");
        if (directMessage == null) {
            directMessage = aiData.get("suggested_resolution");
        }
        return toStringOrDefault(directMessage, fallback);
    }

    private void notifyUser(SupportTicket ticket, Map<String, Object> aiData) {
        if (!"WHATSAPP".equalsIgnoreCase(ticket.channel())) {
            return;
        }

        String message;
        String agentMessage = extractResolutionMessage(aiData, ticket.suggestedResolution());
        if ("WAITING_USER_INPUT".equalsIgnoreCase(ticket.status())) {
            String pendingQuestion = ticket.pendingUserQuestion() == null || ticket.pendingUserQuestion().isBlank()
                    ? "Please share additional details."
                    : ticket.pendingUserQuestion();
            message = buildTicketMessage(
                    ticket,
                    agentMessage,
                    "needs more details",
                    pendingQuestion
            );
            whatsAppOutboundService.sendTextMessage(ticket.sender(), message);
            return;
        }

        if ("ESCALATED_DEV".equalsIgnoreCase(ticket.status())) {
            message = "Ticket " + ticket.ticketId() + " has been escalated to L2 level with HIGH priority."
                    + (ticket.escalationReason() == null || ticket.escalationReason().isBlank() ? "" : " Reason: " + ticket.escalationReason());
            whatsAppOutboundService.sendTextMessage(ticket.sender(), message);
            return;
        }

        if ("RESOLVED".equalsIgnoreCase(ticket.status()) || "CLOSED".equalsIgnoreCase(ticket.status())) {
            String resolutionMessage = extractResolutionMessage(aiData, ticket.suggestedResolution());
            String closureLabel = "AUTO_CLOSED".equalsIgnoreCase(ticket.assignedTo()) ? "AUTO-CLOSED by PARI AI agent" : ticket.status().toUpperCase(Locale.ROOT);
            String resolutionText = resolutionMessage == null || resolutionMessage.isBlank()
                    ? "Resolution has been shared."
                    : appendReopenGuidance(resolutionMessage);
            message = "Ticket " + ticket.ticketId() + " is " + closureLabel + ". " + resolutionText;
            whatsAppOutboundService.sendTextMessage(ticket.sender(), message);
            return;
        }

        if ("IN_PROGRESS".equalsIgnoreCase(ticket.status())) {
            message = buildTicketMessage(
                    ticket,
                    agentMessage,
                    "is in progress",
                    "PARI AI agent is working on the issue and will share updates."
            );
            whatsAppOutboundService.sendTextMessage(ticket.sender(), message);
            return;
        }

        agentMessage = extractResolutionMessage(aiData, "");
        if (!agentMessage.isBlank()) {
            message = agentMessage;
        } else if (ticket.l1Resolved()) {
            message = "PARIVESH support ticket " + ticket.ticketId() + " has been auto-resolved. "
                    + "Category: " + ticket.classification() + ". "
                    + "Resolution: " + ticket.suggestedResolution();
        } else {
            message = "PARIVESH support ticket " + ticket.ticketId() + " has been created and is pending review. "
                    + "Category: " + ticket.classification() + ". "
                    + "Our team will review it shortly.";
        }

        whatsAppOutboundService.sendTextMessage(ticket.sender(), message);
    }

    private String buildTicketMessage(SupportTicket ticket, String agentMessage, String statusText, String fallback) {
        StringBuilder sb = new StringBuilder();
        sb.append("Ticket ").append(ticket.ticketId()).append(" ").append(statusText).append(".");
        if (agentMessage != null && !agentMessage.isBlank()) {
            sb.append(" ").append(agentMessage.trim());
        }
        if (fallback != null && !fallback.isBlank()) {
            String fallbackText = fallback.trim();
            if (agentMessage == null || agentMessage.isBlank() || !agentMessage.contains(fallbackText)) {
                sb.append(" ").append(fallbackText);
            }
        }
        return sb.toString().trim();
    }

    private void sendSessionStartAck(String sender, String ticketId, String classification) {
        String safeClassification = classification == null || classification.isBlank() ? "PENDING_TRIAGE" : classification;
        String message = "Ticket created: " + ticketId + ". Classification: " + safeClassification
                + ". PARI AI agent is working on the issue and will share updates.";
        whatsAppOutboundService.sendTextMessage(sender, message);
    }
}
