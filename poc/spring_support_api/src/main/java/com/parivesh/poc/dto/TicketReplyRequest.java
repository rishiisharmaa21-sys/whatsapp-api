package com.parivesh.poc.dto;

import jakarta.validation.constraints.NotBlank;

public record TicketReplyRequest(
        @NotBlank String message,
        boolean sendWhatsapp,
        String replyPhone
) {
}
