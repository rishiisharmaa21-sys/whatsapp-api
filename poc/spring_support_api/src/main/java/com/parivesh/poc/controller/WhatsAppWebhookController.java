package com.parivesh.poc.controller;

import com.parivesh.poc.dto.SupportTicket;
import com.parivesh.poc.service.TicketOrchestrationService;
import com.parivesh.poc.service.WebhookHealthService;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.HexFormat;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;

@RestController
@RequestMapping({"/api/v1/whatsapp", "/spring-api", ""})
@Tag(name = "WhatsApp Webhook", description = "Meta WhatsApp webhook verification and inbound message ingestion")
public class WhatsAppWebhookController {

    private static final Logger logger = LoggerFactory.getLogger(WhatsAppWebhookController.class);

    private final TicketOrchestrationService ticketOrchestrationService;
    private final String webhookVerifyToken;
    private final String appSecret;
    private final ObjectMapper objectMapper;
    private final WebhookHealthService webhookHealthService;

    public WhatsAppWebhookController(
            TicketOrchestrationService ticketOrchestrationService,
            WebhookHealthService webhookHealthService,
            @Value("${whatsapp.webhook.verify-token:local_verify_token}") String webhookVerifyToken,
            @Value("${whatsapp.webhook.app-secret:}") String appSecret,
            ObjectMapper objectMapper
    ) {
        this.ticketOrchestrationService = ticketOrchestrationService;
        this.webhookHealthService = webhookHealthService;
        this.webhookVerifyToken = webhookVerifyToken;
        this.appSecret = appSecret;
        this.objectMapper = objectMapper;
    }

    @GetMapping("/webhook")
    @Operation(summary = "Verify webhook", description = "Verification endpoint used by Meta to validate webhook setup.")
    public ResponseEntity<String> verifyWebhook(
            @RequestParam(name = "hub.mode", required = false) String mode,
            @RequestParam(name = "hub.verify_token", required = false) String verifyToken,
            @RequestParam(name = "hub.challenge", required = false) String challenge
    ) {
        boolean valid = "subscribe".equalsIgnoreCase(mode)
                && verifyToken != null
                && verifyToken.equals(webhookVerifyToken)
                && challenge != null;
        if (!valid) {
            return ResponseEntity.status(403).body("forbidden");
        }
        return ResponseEntity.ok(challenge);
    }

    @PostMapping("/webhook")
    @Operation(summary = "Receive webhook events", description = "Processes inbound WhatsApp messages and creates support tickets.")
    public ResponseEntity<Map<String, Object>> receiveWebhook(
            @RequestBody String rawBody,
            @RequestHeader(name = "X-Hub-Signature-256", required = false) String signatureHeader
    ) {
        logger.info("WhatsApp webhook received. payload_size={}, has_signature={}",
            rawBody == null ? 0 : rawBody.length(),
            signatureHeader != null && !signatureHeader.isBlank());

        if (!isValidSignature(rawBody, signatureHeader)) {
            logger.warn("WhatsApp webhook rejected: invalid signature");
            return ResponseEntity.status(401).body(Map.of(
                    "success", false,
                    "message", "invalid webhook signature"
            ));
        }

        Map<String, Object> payload;
        try {
            payload = objectMapper.readValue(rawBody, new TypeReference<>() {
            });
        } catch (Exception ex) {
            logger.warn("WhatsApp webhook rejected: invalid JSON payload", ex);
            return ResponseEntity.badRequest().body(Map.of(
                    "success", false,
                    "message", "invalid json payload"
            ));
        }

        List<InboundMessage> messages = extractMessages(payload);
        logger.info("WhatsApp webhook parsed. inbound_messages={}", messages.size());

        webhookHealthService.recordWebhookReceived(messages.size());
        String correlationId = UUID.randomUUID().toString();

        CompletableFuture.runAsync(() -> processInboundMessages(messages, correlationId));

        return ResponseEntity.ok(Map.of(
            "success", true,
            "processing", "async",
            "message_count", messages.size(),
            "correlation_id", correlationId,
            "timestamp", OffsetDateTime.now().toString()
        ));
        }

        private void processInboundMessages(List<InboundMessage> messages, String correlationId) {
        List<Map<String, Object>> results = new ArrayList<>();
        int processed = 0;
        int failed = 0;

        for (InboundMessage message : messages) {
            logger.info("Processing inbound WhatsApp message. from={}, type={}", message.from(), message.type());
            try {
                SupportTicket ticket = ticketOrchestrationService.createAndProcessTicket(
                        "WHATSAPP",
                        message.from(),
                        message.text()
                );
                processed++;
                webhookHealthService.recordProcessedMessage(message.type());
                results.add(Map.of(
                        "from", message.from(),
                        "type", message.type(),
                        "status", "processed",
                        "ticket_id", ticket == null ? "" : ticket.ticketId()
                ));
            } catch (Exception ex) {
                failed++;
                webhookHealthService.recordFailedMessage(ex.getMessage());
                logger.error("WhatsApp inbound processing failed. from={}, type={}, error={}", message.from(), message.type(), ex.getMessage(), ex);
                results.add(Map.of(
                        "from", message.from(),
                        "type", message.type(),
                        "status", "failed",
                        "error", ex.getMessage() == null ? "unknown error" : ex.getMessage()
                ));
            }
        }

            logger.info("WhatsApp async processing finished. correlation_id={}, total={}, processed={}, failed={}",
                correlationId, messages.size(), processed, failed);
    }

    private boolean isValidSignature(String rawBody, String signatureHeader) {
        if (appSecret == null || appSecret.isBlank()) {
            return true;
        }
        if (signatureHeader == null || signatureHeader.isBlank()) {
            return false;
        }
        String expectedPrefix = "sha256=";
        if (!signatureHeader.startsWith(expectedPrefix)) {
            return false;
        }
        String actualHex = signatureHeader.substring(expectedPrefix.length()).trim();

        try {
            Mac hmac = Mac.getInstance("HmacSHA256");
            hmac.init(new SecretKeySpec(appSecret.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            byte[] digest = hmac.doFinal(rawBody.getBytes(StandardCharsets.UTF_8));
            String expectedHex = HexFormat.of().formatHex(digest);
            return expectedHex.equalsIgnoreCase(actualHex);
        } catch (Exception ex) {
            return false;
        }
    }

    @SuppressWarnings("unchecked")
    private List<InboundMessage> extractMessages(Map<String, Object> payload) {
        List<InboundMessage> messages = new ArrayList<>();
        Object entryObj = payload.get("entry");
        if (!(entryObj instanceof List<?> entries)) {
            logger.info("Webhook payload has no entry list");
            return messages;
        }

        for (Object entry : entries) {
            if (!(entry instanceof Map<?, ?> entryMap)) {
                continue;
            }
            Object changesObj = entryMap.get("changes");
            if (!(changesObj instanceof List<?> changes)) {
                continue;
            }

            for (Object change : changes) {
                if (!(change instanceof Map<?, ?> changeMap)) {
                    continue;
                }
                Object valueObj = changeMap.get("value");
                if (!(valueObj instanceof Map<?, ?> valueMap)) {
                    continue;
                }

                Object messagesObj = valueMap.get("messages");
                if (!(messagesObj instanceof List<?> rawMessages)) {
                    continue;
                }

                for (Object rawMessage : rawMessages) {
                    if (!(rawMessage instanceof Map<?, ?> messageMap)) {
                        continue;
                    }
                    String from = asText(messageMap.get("from"));
                    String type = asText(messageMap.get("type"));
                    Object textObj = messageMap.get("text");
                    String text = null;
                    if (textObj instanceof Map<?, ?> textMap) {
                        text = asText(textMap.get("body"));
                    }

                    // Handle non-text message types so tickets are still created when users send
                    // interactive, button, image, audio, or document messages.
                    if ((text == null || text.isBlank()) && messageMap.get("button") instanceof Map<?, ?> buttonMap) {
                        text = asText(buttonMap.get("text"));
                    }
                    if ((text == null || text.isBlank()) && messageMap.get("interactive") instanceof Map<?, ?> interactiveMap) {
                        Object buttonReplyObj = interactiveMap.get("button_reply");
                        if (buttonReplyObj instanceof Map<?, ?> buttonReplyMap) {
                            text = asText(buttonReplyMap.get("title"));
                        }
                        if ((text == null || text.isBlank()) && interactiveMap.get("list_reply") instanceof Map<?, ?> listReplyMap) {
                            text = asText(listReplyMap.get("title"));
                        }
                    }
                    if ((text == null || text.isBlank()) && messageMap.get("image") instanceof Map<?, ?>) {
                        text = "[image message]";
                    }
                    if ((text == null || text.isBlank()) && messageMap.get("audio") instanceof Map<?, ?>) {
                        text = "[audio message]";
                    }
                    if ((text == null || text.isBlank()) && messageMap.get("video") instanceof Map<?, ?>) {
                        text = "[video message]";
                    }
                    if ((text == null || text.isBlank()) && messageMap.get("document") instanceof Map<?, ?>) {
                        text = "[document message]";
                    }
                    if ((text == null || text.isBlank()) && messageMap.get("location") instanceof Map<?, ?>) {
                        text = "[location message]";
                    }

                    if (text != null && !text.isBlank()) {
                        messages.add(new InboundMessage(from == null ? "unknown" : from, text.trim(), type == null ? "unknown" : type));
                    } else {
                        logger.info("Skipping inbound message with empty text. from={}, type={}", from, type);
                    }
                }
            }
        }

        return messages;
    }

    private String asText(Object raw) {
        if (raw == null) {
            return null;
        }
        String value = String.valueOf(raw);
        return value.isBlank() ? null : value;
    }

    private record InboundMessage(String from, String text, String type) {
    }
}
