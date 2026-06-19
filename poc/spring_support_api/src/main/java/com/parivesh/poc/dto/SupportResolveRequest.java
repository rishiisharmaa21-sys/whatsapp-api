package com.parivesh.poc.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record SupportResolveRequest(
        @NotBlank
        @Size(min = 10, max = 5000)
        String ticketText
) {
}
