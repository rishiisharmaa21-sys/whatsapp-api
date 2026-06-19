package com.parivesh.poc.dto;

import org.springframework.data.annotation.Id;
import org.springframework.data.mongodb.core.mapping.Document;

@Document(collection = "runtime_integration_settings")
public record RuntimeIntegrationSettings(
        @Id
        String id,
        String whatsappAccessToken,
        String whatsappPhoneNumberId,
        String frontendTunnelUrl,
        String updatedAt
) {
}