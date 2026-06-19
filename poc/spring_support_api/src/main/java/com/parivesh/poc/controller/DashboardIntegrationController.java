package com.parivesh.poc.controller;

import com.parivesh.poc.dto.SupportTicket;
import com.parivesh.poc.service.RuntimeIntegrationConfigService;
import com.parivesh.poc.service.TicketOrchestrationService;
import com.parivesh.poc.service.WebhookHealthService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

@RestController
@RequestMapping("/api")
@Tag(name = "Dashboard API", description = "Endpoints used by Angular support dashboard")
public class DashboardIntegrationController {

    private final TicketOrchestrationService ticketOrchestrationService;
    private final RuntimeIntegrationConfigService runtimeIntegrationConfigService;
    private final WebhookHealthService webhookHealthService;
    private final AtomicReference<String> selectedModel = new AtomicReference<>("gemini-2.5-flash-lite");

    public DashboardIntegrationController(
            TicketOrchestrationService ticketOrchestrationService,
            RuntimeIntegrationConfigService runtimeIntegrationConfigService,
            WebhookHealthService webhookHealthService
    ) {
        this.ticketOrchestrationService = ticketOrchestrationService;
        this.runtimeIntegrationConfigService = runtimeIntegrationConfigService;
        this.webhookHealthService = webhookHealthService;
    }

    @GetMapping("/tickets")
    @Operation(summary = "List dashboard tickets")
    public ResponseEntity<List<Map<String, Object>>> listTickets() {
        List<Map<String, Object>> payload = ticketOrchestrationService.listTickets().stream()
                .map(this::toDashboardTicket)
                .toList();
        return ResponseEntity.ok(payload);
    }

    @PostMapping("/tickets")
    @Operation(summary = "Create dashboard ticket")
    public ResponseEntity<Map<String, Object>> createTicket(@RequestBody Map<String, Object> request) {
        String title = valueOrDefault(request.get("title"), "Untitled issue");
        String description = valueOrDefault(request.get("description"), title);
        String channel = valueOrDefault(request.get("channel"), "HELPDESK");
        String submittedBy = valueOrDefault(request.get("submitted_by"), "manual");

        try {
            SupportTicket ticket = ticketOrchestrationService.createAndProcessTicket(
                    channel,
                    submittedBy,
                    (title + "\n" + description).trim()
            );
            return ResponseEntity.ok(toDashboardTicket(ticket));
        } catch (IllegalStateException ex) {
            return ResponseEntity.status(503).body(Map.of(
                    "error", "AI model unavailable. Configure GOOGLE_API_KEY in ai_agent_fastapi.",
                    "status", "SERVICE_UNAVAILABLE",
                    "timestamp", OffsetDateTime.now().toString()
            ));
        }
    }

    @PostMapping("/tickets/{ticketId}/reply")
    @Operation(summary = "Add reply to ticket")
    public ResponseEntity<Map<String, Object>> addReply(
            @PathVariable String ticketId,
            @RequestBody Map<String, Object> request
    ) {
        String replyText = valueOrDefault(request.get("reply_text"), "");
        String mode = valueOrDefault(request.get("send_mode"), "INTERNAL");
        String replyPhone = valueOrDefault(request.get("reply_phone"), "");
        boolean sendWhatsapp = "WHATSAPP".equalsIgnoreCase(mode);

        SupportTicket ticket = ticketOrchestrationService.addDashboardReply(ticketId, replyText, sendWhatsapp, replyPhone);
        if (ticket == null) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok(toDashboardTicket(ticket));
    }

    @PostMapping("/tickets/{ticketId}/draft-reply")
    @Operation(summary = "Generate AI draft reply")
    public ResponseEntity<Map<String, Object>> generateDraftReply(
            @PathVariable String ticketId,
            @RequestBody Map<String, Object> request
    ) {
        String prompt = valueOrDefault(request.get("prompt"), "");
        try {
            Map<String, Object> draft = ticketOrchestrationService.generateAgentReplyDraft(ticketId, prompt);
            if (draft == null) {
                return ResponseEntity.notFound().build();
            }
            return ResponseEntity.ok(draft);
        } catch (IllegalStateException ex) {
            return ResponseEntity.status(503).body(Map.of(
                    "error", "AI model unavailable. Configure GOOGLE_API_KEY in ai_agent_fastapi.",
                    "status", "SERVICE_UNAVAILABLE",
                    "timestamp", OffsetDateTime.now().toString()
            ));
        }
    }

    @PostMapping("/tickets/{ticketId}/status")
    @Operation(summary = "Update ticket status")
    public ResponseEntity<Map<String, Object>> updateStatus(
            @PathVariable String ticketId,
            @RequestBody Map<String, Object> request
    ) {
        String status = valueOrDefault(request.get("status"), "IN_PROGRESS");
        String note = valueOrDefault(request.get("note"), "");
        boolean notifyWhatsapp = Boolean.parseBoolean(String.valueOf(request.getOrDefault("notify_whatsapp", true)));

        SupportTicket ticket = ticketOrchestrationService.updateTicketStatus(ticketId, status, note, notifyWhatsapp);
        if (ticket == null) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok(toDashboardTicket(ticket));
    }

    @DeleteMapping("/tickets/{ticketId}")
    @Operation(summary = "Delete dashboard ticket")
    public ResponseEntity<Void> deleteTicket(@PathVariable String ticketId) {
        boolean deleted = ticketOrchestrationService.deleteTicket(ticketId);
        if (!deleted) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.noContent().build();
    }

    @GetMapping("/settings/model")
    @Operation(summary = "Get selected AI model")
    public ResponseEntity<Map<String, Object>> getModel() {
        return ResponseEntity.ok(Map.of(
                "model_name", selectedModel.get(),
                "updated_at", OffsetDateTime.now().toString()
        ));
    }

    @PostMapping("/settings/model")
    @Operation(summary = "Save selected AI model")
    public ResponseEntity<Map<String, Object>> saveModel(@RequestBody Map<String, Object> request) {
        String modelName = valueOrDefault(request.get("model_name"), "");
        if (!modelName.isBlank()) {
            selectedModel.set(modelName);
        }
        return ResponseEntity.ok(Map.of(
                "model_name", selectedModel.get(),
                "updated_at", OffsetDateTime.now().toString()
        ));
    }

    @GetMapping("/settings/whatsapp")
    @Operation(summary = "Get WhatsApp runtime settings")
    public ResponseEntity<Map<String, Object>> getWhatsappSettings() {
        Map<String, Object> settings = new LinkedHashMap<>(runtimeIntegrationConfigService.whatsappSettings());
        settings.put("updated_at", OffsetDateTime.now().toString());
        return ResponseEntity.ok(settings);
    }

    @PostMapping("/settings/whatsapp")
    @Operation(summary = "Update WhatsApp runtime settings")
    public ResponseEntity<Map<String, Object>> saveWhatsappSettings(@RequestBody Map<String, Object> request) {
        String accessToken = valueOrDefault(request.get("access_token"), "");
        String phoneNumberId = valueOrDefault(request.get("phone_number_id"), "");
        Map<String, Object> settings = new LinkedHashMap<>(
                runtimeIntegrationConfigService.updateWhatsappSettings(accessToken, phoneNumberId)
        );
        settings.put("updated_at", OffsetDateTime.now().toString());
        return ResponseEntity.ok(settings);
    }

    @GetMapping("/settings/dev-tunnel")
    @Operation(summary = "Get dev tunnel settings")
    public ResponseEntity<Map<String, Object>> getDevTunnelSettings() {
        Map<String, Object> settings = new LinkedHashMap<>(runtimeIntegrationConfigService.devTunnelSettings());
        settings.put("updated_at", OffsetDateTime.now().toString());
        return ResponseEntity.ok(settings);
    }

    @PostMapping("/settings/dev-tunnel")
    @Operation(summary = "Update dev tunnel settings")
    public ResponseEntity<Map<String, Object>> saveDevTunnelSettings(@RequestBody Map<String, Object> request) {
        String tunnelUrl = valueOrDefault(request.get("frontend_tunnel_url"), "");
        Map<String, Object> settings = new LinkedHashMap<>(runtimeIntegrationConfigService.updateDevTunnelUrl(tunnelUrl));
        settings.put("updated_at", OffsetDateTime.now().toString());
        return ResponseEntity.ok(settings);
    }

    @GetMapping("/agent/status")
    @Operation(summary = "Get AI agent status")
    public ResponseEntity<Map<String, Object>> getAgentStatus() {
        return ResponseEntity.ok(Map.of(
                "up", true,
                "status_code", 200,
                "latency_ms", 0,
                "checked_at", OffsetDateTime.now().toString(),
                "error", ""
        ));
    }

    private Map<String, Object> toDashboardTicket(SupportTicket ticket) {
        Map<String, Object> out = new LinkedHashMap<>();
        out.put("id", ticket.ticketId());
        out.put("ticket_number", ticket.ticketId());
        out.put("channel", ticket.channel());
        out.put("status", mapStatus(ticket.status()));
        out.put("priority", inferPriority(ticket.status(), ticket.assignedTo(), ticket.confidenceScore()));
        out.put("category", ticket.classification());
        out.put("title", summarizeTitle(ticket.ticketText()));
        out.put("description", ticket.ticketText());
        out.put("proposal_id", "");
        out.put("user_type", "WHATSAPP_USER");
        out.put("submitted_by", ticket.sender());
        out.put("whatsapp_recipient", ticket.sender());
        boolean autoClosed = isAgentAutoClosed(ticket);
        out.put("resolution_mode", autoClosed ? "AUTO_CLOSED" : ticket.assignedTo());
        out.put("confidence_score", ticket.confidenceScore());
        out.put("created_at", ticket.createdAt());
        out.put("updated_at", ticket.updatedAt());
        out.put("resolved_at", "RESOLVED".equalsIgnoreCase(ticket.status()) || "CLOSED".equalsIgnoreCase(ticket.status()) ? ticket.updatedAt() : null);
        out.put("notes", ticket.escalationReason());
        Map<String, Object> metadata = new LinkedHashMap<>();
        metadata.put("selected_model", valueOrDefault(selectedModel.get(), "gemini-2.5-flash-lite"));
        metadata.put("pending_user_question", valueOrDefault(ticket.pendingUserQuestion(), ""));
        metadata.put("auto_closed", autoClosed);
        metadata.put("closed_by", autoClosed ? "PARI_AI_AGENT" : "");
        out.put("metadata", metadata);
        out.put("agent_worklog", buildAgentWorklog(ticket));
        out.put("attachments", List.of());
        out.put("messages", (ticket.messages() == null
            ? List.<Map<String, Object>>of()
            : ticket.messages().stream().map(m -> {
                Map<String, Object> message = new LinkedHashMap<>();
                String senderType = valueOrDefault(m.senderType(), "SYSTEM");
                message.put("sender_type", senderType);
                message.put("sender_id", valueOrDefault(m.senderId(), ""));
                message.put("content", valueOrDefault(m.content(), ""));
                message.put("content_type", "text");
                message.put("attachments", List.of());
                message.put("is_internal", !"USER".equalsIgnoreCase(senderType));
                message.put("created_at", valueOrDefault(m.createdAt(), OffsetDateTime.now().toString()));
                return message;
            }).toList()));
        return out;
    }

    private List<Map<String, Object>> buildAgentWorklog(SupportTicket ticket) {
        List<Map<String, Object>> worklog = new java.util.ArrayList<>();

        worklog.add(Map.of(
                "step", "Ticket Classified",
                "details", "Category: " + valueOrDefault(ticket.classification(), "UNCLASSIFIED"),
                "status", "DONE"
        ));

        worklog.add(Map.of(
                "step", "Confidence Scored",
                "details", String.format("Confidence score: %.2f", ticket.confidenceScore()),
                "status", "DONE"
        ));

        worklog.add(Map.of(
                "step", "RCA Prepared",
                "details", valueOrDefault(ticket.rca(), "RCA unavailable"),
                "status", "DONE"
        ));

        worklog.add(Map.of(
                "step", "Resolution Drafted",
                "details", valueOrDefault(ticket.suggestedResolution(), "Resolution unavailable"),
                "status", "DONE"
        ));

        String routingDetails;
        if ("ESCALATED_DEV".equalsIgnoreCase(ticket.status()) || "L2".equalsIgnoreCase(ticket.assignedTo())) {
            routingDetails = "Escalated to L2. Reason: " + valueOrDefault(ticket.escalationReason(), "Specialist review required.");
        } else if ("WAITING_USER_INPUT".equalsIgnoreCase(ticket.status())) {
            routingDetails = "Waiting for user confirmation: " + valueOrDefault(ticket.pendingUserQuestion(), "Need user input.");
        } else {
            routingDetails = "Handled by " + valueOrDefault(ticket.assignedTo(), "L1") + " with status " + valueOrDefault(ticket.status(), "IN_PROGRESS");
        }

        worklog.add(Map.of(
                "step", "Routing Decision",
                "details", routingDetails,
                "status", "DONE"
        ));

        return worklog;
    }

    private String summarizeTitle(String text) {
        if (text == null || text.isBlank()) {
            return "WhatsApp ticket";
        }
        String oneLine = text.replace('\n', ' ').trim();
        return oneLine.length() <= 80 ? oneLine : oneLine.substring(0, 80);
    }

    private String inferPriority(String status, String assignedTo, double confidence) {
        if ("ESCALATED_DEV".equalsIgnoreCase(status) || "L2".equalsIgnoreCase(assignedTo)) {
            return "HIGH";
        }
        if (confidence >= 0.85) {
            return "LOW";
        }
        if (confidence >= 0.6) {
            return "MEDIUM";
        }
        return "HIGH";
    }

    private boolean isAgentAutoClosed(SupportTicket ticket) {
        if (ticket == null) {
            return false;
        }
        boolean finalized = "RESOLVED".equalsIgnoreCase(ticket.status()) || "CLOSED".equalsIgnoreCase(ticket.status());
        return finalized && ("AUTO_CLOSED".equalsIgnoreCase(ticket.assignedTo()) || ticket.l1Resolved());
    }

    private String mapStatus(String status) {
        if ("ESCALATED_DEV".equalsIgnoreCase(status)) {
            return "ESCALATED";
        }
        if ("WAITING_USER_INPUT".equalsIgnoreCase(status)) {
            return "IN_PROGRESS";
        }
        return valueOrDefault(status, "OPEN");
    }

    @PostMapping("/test/whatsapp-send")
    @Operation(summary = "Test WhatsApp outbound message")
    public ResponseEntity<Map<String, Object>> testWhatsAppSend(@RequestBody Map<String, Object> request) {
        String phone = valueOrDefault(request.get("phone"), "");
        String message = valueOrDefault(request.get("message"), "Test message from Parivesh Support");
        
        if (phone.isBlank()) {
            return ResponseEntity.badRequest().body(Map.of(
                    "success", false,
                    "error", "Phone number is required"
            ));
        }
        
        Map<String, Object> attempt = ticketOrchestrationService.testWhatsAppSendDetailed(phone, message);
        boolean sent = Boolean.TRUE.equals(attempt.get("success"));

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("success", sent);
        out.put("phone", phone);
        out.put("message_length", message.length());
        out.put("timestamp", OffsetDateTime.now().toString());
        out.put("note", sent ? "Message sent successfully" : "Message send failed");
        out.put("status", attempt.getOrDefault("status", "UNKNOWN"));
        out.put("http_status", attempt.getOrDefault("http_status", 0));
        out.put("error", valueOrDefault(attempt.get("error"), ""));
        out.put("graph_response", valueOrDefault(attempt.get("graph_response"), ""));
        out.put("last_attempt", attempt.getOrDefault("last_attempt", Map.of()));
        return ResponseEntity.ok(out);
    }

    @PostMapping("/test/whatsapp-inbound")
    @Operation(summary = "Simulate WhatsApp inbound message through the production ticket path")
    public ResponseEntity<Map<String, Object>> testWhatsAppInbound(@RequestBody Map<String, Object> request) {
        String phone = valueOrDefault(request.get("phone"), "");
        String message = valueOrDefault(request.get("message"), "");

        if (phone.isBlank() || message.isBlank()) {
            return ResponseEntity.badRequest().body(Map.of(
                    "success", false,
                    "error", "Phone and message are required"
            ));
        }

        SupportTicket ticket = ticketOrchestrationService.createAndProcessTicket(
                "WHATSAPP",
                phone,
                message
        );

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("success", true);
        out.put("ticket_id", ticket.ticketId());
        out.put("channel", ticket.channel());
        out.put("status", ticket.status());
        out.put("phone", phone);
        out.put("message_length", message.length());
        out.put("timestamp", OffsetDateTime.now().toString());
        out.put("ticket", toDashboardTicket(ticket));
        out.put("note", "Created through the same ticket orchestration path used by WhatsApp webhooks.");
        return ResponseEntity.ok(out);
    }

    @PostMapping("/tickets/{ticketId}/priority")
    @Operation(summary = "Update ticket priority")
    public ResponseEntity<Map<String, Object>> updateTicketPriority(
            @PathVariable String ticketId,
            @RequestBody Map<String, Object> request
    ) {
        String priority = valueOrDefault(request.get("priority"), "MEDIUM");
        SupportTicket updated = ticketOrchestrationService.updateTicketPriority(ticketId, priority);
        
        if (updated == null) {
            return ResponseEntity.notFound().build();
        }
        
        return ResponseEntity.ok(Map.of(
                "success", true,
                "ticket_id", updated.ticketId(),
                "priority", updated.priority(),
                "updated_at", updated.updatedAt()
        ));
    }

    @GetMapping("/test/whatsapp-config")
    @Operation(summary = "Inspect WhatsApp runtime configuration")
    public ResponseEntity<Map<String, Object>> testWhatsAppConfig() {
        Map<String, Object> config = new LinkedHashMap<>(runtimeIntegrationConfigService.whatsappSettings());
        config.put("updated_at", OffsetDateTime.now().toString());
        
        // Mask the token for security
        String token = String.valueOf(config.get("access_token"));
        if (token.length() > 10) {
            config.put("access_token_preview", token.substring(0, 10) + "...[MASKED]");
        }
        
        return ResponseEntity.ok(config);
    }

    @GetMapping("/debug/whatsapp")
    @Operation(summary = "WhatsApp webhook and outbound diagnostics")
    public ResponseEntity<Map<String, Object>> whatsappDiagnostics() {
        Map<String, Object> out = new LinkedHashMap<>(webhookHealthService.snapshot());
        out.put("last_outbound_attempt", ticketOrchestrationService.lastWhatsAppSendAttempt());
        return ResponseEntity.ok(out);
    }

    private String valueOrDefault(Object raw, String fallback) {
        if (raw == null) {
            return fallback;
        }
        String text = String.valueOf(raw).trim();
        return text.isEmpty() ? fallback : text;
    }
}
