package com.parivesh.poc.controller;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;

import com.parivesh.poc.dto.SupportResolveRequest;
import com.parivesh.poc.dto.SupportTicket;
import com.parivesh.poc.dto.TicketReplyRequest;
import com.parivesh.poc.dto.TicketStatusUpdateRequest;
import com.parivesh.poc.service.AiAgentClient;
import com.parivesh.poc.service.TicketOrchestrationService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/support")
@Tag(name = "Support API", description = "Ticket resolution and manual support operations")
public class SupportController {

    private final AiAgentClient aiAgentClient;
    private final TicketOrchestrationService ticketOrchestrationService;

    public SupportController(AiAgentClient aiAgentClient, TicketOrchestrationService ticketOrchestrationService) {
        this.aiAgentClient = aiAgentClient;
        this.ticketOrchestrationService = ticketOrchestrationService;
    }

    @PostMapping("/resolve")
    @Operation(summary = "Resolve a ticket", description = "Runs the AI resolver directly against provided ticket text.")
    public ResponseEntity<Map<String, Object>> resolve(@Valid @RequestBody SupportResolveRequest request) {
        try {
            Map<String, Object> data = aiAgentClient.resolveTicket(
                    java.util.UUID.randomUUID().toString(),
                    "API",
                    "manual",
                    request.ticketText()
            );
            return ResponseEntity.ok(Map.of(
                    "success", true,
                    "timestamp", OffsetDateTime.now().toString(),
                    "data", data
            ));
        } catch (Exception ex) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).body(Map.of(
                    "success", false,
                    "timestamp", OffsetDateTime.now().toString(),
                    "error", "AI model unavailable. Configure GOOGLE_API_KEY in ai_agent_fastapi."
            ));
        }
    }

    @PostMapping("/tickets")
    @Operation(summary = "Create and process ticket", description = "Creates a support ticket and routes it through the orchestration workflow.")
    public ResponseEntity<Map<String, Object>> createTicket(@Valid @RequestBody SupportResolveRequest request) {
        try {
            SupportTicket ticket = ticketOrchestrationService.createAndProcessTicket("API", "manual", request.ticketText());
            return ResponseEntity.status(HttpStatus.CREATED).body(Map.of(
                    "success", true,
                    "timestamp", OffsetDateTime.now().toString(),
                    "ticket", ticket
            ));
        } catch (IllegalStateException ex) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE).body(Map.of(
                    "success", false,
                    "timestamp", OffsetDateTime.now().toString(),
                    "error", "AI model unavailable. Configure GOOGLE_API_KEY in ai_agent_fastapi."
            ));
        }
    }

    @GetMapping("/tickets")
    @Operation(summary = "List support tickets")
    public ResponseEntity<List<SupportTicket>> listTickets() {
        return ResponseEntity.ok(ticketOrchestrationService.listTickets());
    }

    @GetMapping("/tickets/{ticketId}")
    @Operation(summary = "Get ticket by ID")
    public ResponseEntity<SupportTicket> getTicket(@PathVariable String ticketId) {
        SupportTicket ticket = ticketOrchestrationService.getTicket(ticketId);
        if (ticket == null) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok(ticket);
    }

    @PostMapping("/tickets/{ticketId}/reply")
    @Operation(summary = "Reply to a ticket")
    public ResponseEntity<SupportTicket> addReply(@PathVariable String ticketId, @Valid @RequestBody TicketReplyRequest request) {
        SupportTicket ticket = ticketOrchestrationService.addDashboardReply(ticketId, request.message(), request.sendWhatsapp(), request.replyPhone());
        if (ticket == null) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok(ticket);
    }

    @PostMapping("/tickets/{ticketId}/status")
    @Operation(summary = "Update ticket status")
    public ResponseEntity<SupportTicket> updateStatus(@PathVariable String ticketId, @Valid @RequestBody TicketStatusUpdateRequest request) {
        SupportTicket ticket = ticketOrchestrationService.updateTicketStatus(ticketId, request.status(), request.note(), request.notifyWhatsapp());
        if (ticket == null) {
            return ResponseEntity.notFound().build();
        }
        return ResponseEntity.ok(ticket);
    }
}
