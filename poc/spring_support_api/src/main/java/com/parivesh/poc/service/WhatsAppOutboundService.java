package com.parivesh.poc.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.reactive.function.client.WebClientResponseException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;

@Service
public class WhatsAppOutboundService {

    private static final Logger logger = LoggerFactory.getLogger(WhatsAppOutboundService.class);

    private final WebClient webClient;
    private final RuntimeIntegrationConfigService runtimeIntegrationConfigService;
        private final AtomicReference<Map<String, Object>> lastSendAttempt = new AtomicReference<>(Map.of(
            "success", false,
            "status", "NEVER_SENT",
            "timestamp", OffsetDateTime.now().toString()
        ));

    public WhatsAppOutboundService(
            WebClient.Builder webClientBuilder,
            RuntimeIntegrationConfigService runtimeIntegrationConfigService,
            @Value("${whatsapp.api.base-url:https://graph.facebook.com}") String baseUrl,
            @Value("${whatsapp.api.graph-version:v20.0}") String graphVersion
    ) {
        this.webClient = webClientBuilder.baseUrl(baseUrl + "/" + graphVersion).build();
        this.runtimeIntegrationConfigService = runtimeIntegrationConfigService;
    }

    public boolean sendTextMessage(String recipientPhone, String messageText) {
        return sendTextMessageDetailed(recipientPhone, messageText).success();
        }

        public SendAttempt sendTextMessageDetailed(String recipientPhone, String messageText) {
        String accessToken = runtimeIntegrationConfigService.currentAccessToken();
        String phoneNumberId = runtimeIntegrationConfigService.currentPhoneNumberId();

        if (!isConfigured() || recipientPhone == null || recipientPhone.isBlank() || messageText == null || messageText.isBlank()) {
            logger.warn("WhatsApp send skipped. Configured={}, hasRecipient={}, hasMessage={}",
                    isConfigured(), recipientPhone != null && !recipientPhone.isBlank(), messageText != null && !messageText.isBlank());
            SendAttempt attempt = new SendAttempt(
                false,
                "NOT_CONFIGURED_OR_INVALID_INPUT",
                0,
                "Missing token/phone-id or invalid recipient/message",
                ""
            );
            recordAttempt(attempt, "", "");
            return attempt;
        }

        String normalizedRecipient = normalizeRecipient(recipientPhone);
        if (normalizedRecipient.isBlank()) {
            logger.warn("WhatsApp send skipped due to invalid recipient format. Original: {}, MinRequired: 10 digits", recipientPhone);
            SendAttempt attempt = new SendAttempt(
                    false,
                    "INVALID_RECIPIENT",
                    0,
                    "Recipient must contain at least 10 digits",
                    ""
            );
            recordAttempt(attempt, normalizedRecipient, phoneNumberId);
            return attempt;
        }

        try {
            logger.debug("WhatsApp sending message to {} via phone_number_id={}", normalizedRecipient, phoneNumberId);
            
            Map<String, Object> payload = Map.of(
                    "messaging_product", "whatsapp",
                    "to", normalizedRecipient,
                    "type", "text",
                    "text", Map.of(
                            "preview_url", false,
                            "body", messageText
                    )
            );
            
            logger.debug("WhatsApp API request payload: {}", payload);
            
            var response = webClient.post()
                    .uri("/{phoneNumberId}/messages", phoneNumberId)
                    .header(HttpHeaders.AUTHORIZATION, "Bearer " + accessToken)
                    .contentType(MediaType.APPLICATION_JSON)
                    .bodyValue(payload)
                    .retrieve()
                    .toBodilessEntity()
                    .block();

                int statusCode = response == null ? 200 : response.getStatusCode().value();
                SendAttempt attempt = new SendAttempt(true, "SENT", statusCode, "", "");
                recordAttempt(attempt, normalizedRecipient, phoneNumberId);
                    
            logger.info("WhatsApp message sent successfully to {} via phone_number_id={}. Status: {}", 
                    normalizedRecipient, phoneNumberId, response.getStatusCode());
                return attempt;
        } catch (WebClientResponseException ex) {
            logger.error("WhatsApp API error. Status: {}, Recipient: {}, PhoneNumberId: {}, Error: {}",
                    ex.getStatusCode(), normalizedRecipient, phoneNumberId, ex.getResponseBodyAsString(), ex);
                SendAttempt attempt = new SendAttempt(
                    false,
                    "GRAPH_API_ERROR",
                    ex.getStatusCode().value(),
                    ex.getMessage(),
                    ex.getResponseBodyAsString()
                );
                recordAttempt(attempt, normalizedRecipient, phoneNumberId);
                return attempt;
        } catch (Exception ex) {
            logger.error("WhatsApp send failed. Recipient: {}, PhoneNumberId: {}, Error: {}, Type: {}",
                    normalizedRecipient, phoneNumberId, ex.getMessage(), ex.getClass().getSimpleName(), ex);
                SendAttempt attempt = new SendAttempt(
                    false,
                    "SEND_EXCEPTION",
                    0,
                    ex.getMessage() == null ? ex.getClass().getSimpleName() : ex.getMessage(),
                    ""
                );
                recordAttempt(attempt, normalizedRecipient, phoneNumberId);
                return attempt;
        }
    }

            public Map<String, Object> lastSendAttempt() {
            return lastSendAttempt.get();
            }

    public boolean isConfigured() {
        String accessToken = runtimeIntegrationConfigService.currentAccessToken();
        String phoneNumberId = runtimeIntegrationConfigService.currentPhoneNumberId();
        return accessToken != null && !accessToken.isBlank() && phoneNumberId != null && !phoneNumberId.isBlank();
    }

    private String normalizeRecipient(String recipientPhone) {
        String trimmed = recipientPhone == null ? "" : recipientPhone.trim();
        if (trimmed.isBlank()) {
            return "";
        }
        // WhatsApp Cloud API expects international format digits without a '+' prefix.
        String digitsOnly = trimmed.replaceAll("[^0-9]", "");
        return digitsOnly.length() < 10 ? "" : digitsOnly;
    }

    private void recordAttempt(SendAttempt attempt, String recipient, String phoneNumberId) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("timestamp", OffsetDateTime.now().toString());
        payload.put("success", attempt.success());
        payload.put("status", attempt.status());
        payload.put("http_status", attempt.httpStatus());
        payload.put("error", attempt.error());
        payload.put("graph_response", attempt.graphResponse());
        payload.put("recipient", recipient == null ? "" : recipient);
        payload.put("phone_number_id", phoneNumberId == null ? "" : phoneNumberId);
        lastSendAttempt.set(payload);
    }

    public record SendAttempt(
            boolean success,
            String status,
            int httpStatus,
            String error,
            String graphResponse
    ) {}
}
