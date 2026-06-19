package com.parivesh.poc.dto;

import jakarta.validation.constraints.NotBlank;

public record TicketStatusUpdateRequest(
        @NotBlank String status,
        String note,
        boolean notifyWhatsapp
) {
}
