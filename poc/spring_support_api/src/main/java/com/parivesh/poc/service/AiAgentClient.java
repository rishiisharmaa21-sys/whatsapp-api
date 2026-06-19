package com.parivesh.poc.service;

import java.util.Map;
import java.time.Duration;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;

@Service
public class AiAgentClient {

    private final WebClient webClient;
    private final WebClient dashboardClient;
    private final String fallbackModelName;
    private final Duration resolveTimeout;
    private final Duration dashboardTimeout;

    public AiAgentClient(
            WebClient.Builder webClientBuilder,
            @Value("${ai.agent.base-url}") String baseUrl,
            @Value("${dashboard.settings-url:http://localhost:18084/api/settings/model}") String dashboardSettingsUrl,
            @Value("${gemini.model:gemini-2.5-flash-lite}") String fallbackModelName,
            @Value("${ai.agent.resolve-timeout-seconds:20}") long resolveTimeoutSeconds,
            @Value("${dashboard.settings-timeout-seconds:3}") long dashboardTimeoutSeconds
    ) {
        this.webClient = webClientBuilder.baseUrl(normalizeBaseUrl(baseUrl)).build();
        this.dashboardClient = webClientBuilder.baseUrl(dashboardSettingsUrl).build();
        this.fallbackModelName = fallbackModelName;
        this.resolveTimeout = Duration.ofSeconds(Math.max(3, resolveTimeoutSeconds));
        this.dashboardTimeout = Duration.ofSeconds(Math.max(1, dashboardTimeoutSeconds));
    }

    private String normalizeBaseUrl(String baseUrl) {
        String value = baseUrl == null ? "" : baseUrl.trim();
        if (value.startsWith("http://") || value.startsWith("https://")) {
            return value;
        }
        return "http://" + value;
    }

    public Map<String, Object> resolveTicket(String ticketId, String channel, String sender, String ticketText) {
        String modelName = resolveSelectedModel();
        return this.webClient.post()
            .uri("/poc/resolve")
                .bodyValue(Map.of(
                "ticket_text", ticketText,
                "model_name", modelName
                ))
                .retrieve()
                .bodyToMono(Map.class)
                .block(resolveTimeout);
    }

    public String currentModelName() {
        return resolveSelectedModel();
    }

    @SuppressWarnings("unchecked")
    private String resolveSelectedModel() {
        try {
            Map<String, Object> payload = this.dashboardClient.get()
                    .retrieve()
                    .bodyToMono(Map.class)
                    .block(dashboardTimeout);
            if (payload != null) {
                Object selected = payload.get("model_name");
                if (selected == null) {
                    selected = payload.get("selected_model");
                }
                if (selected != null && !String.valueOf(selected).isBlank()) {
                    return String.valueOf(selected).trim();
                }
            }
        } catch (Exception ignored) {
        }
        return fallbackModelName;
    }
}
