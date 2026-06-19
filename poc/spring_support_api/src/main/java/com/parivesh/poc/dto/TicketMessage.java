package com.parivesh.poc.dto;

public record TicketMessage(
        String senderType,
        String senderId,
        String content,
        String createdAt
) {
}
