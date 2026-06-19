package com.parivesh.poc.dto;

import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

import java.util.List;

@Document(collection = "support_tickets")
public record SupportTicket(
        @Id
        String ticketId,
        String channel,
        String sender,
        String ticketText,
        String classification,
        double confidenceScore,
        String rca,
        String suggestedResolution,
        String status,
        boolean l1Resolved,
        String pendingUserQuestion,
        String escalationReason,
        String assignedTo,
        String createdAt,
        String updatedAt,
        List<TicketMessage> messages,
        String priority
) {
}
