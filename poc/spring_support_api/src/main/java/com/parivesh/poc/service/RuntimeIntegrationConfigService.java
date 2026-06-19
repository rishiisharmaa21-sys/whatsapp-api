package com.parivesh.poc.service;

import com.parivesh.poc.dto.RuntimeIntegrationSettings;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.Map;

@Service
public class RuntimeIntegrationConfigService {

    private static final String SETTINGS_ID = "runtime-integration";

    private final RuntimeIntegrationSettingsRepository runtimeIntegrationSettingsRepository;
    private final String defaultWhatsappAccessToken;
    private final String defaultWhatsappPhoneNumberId;
    private final String defaultFrontendTunnelUrl;

    public RuntimeIntegrationConfigService(
            RuntimeIntegrationSettingsRepository runtimeIntegrationSettingsRepository,
            @Value("${whatsapp.api.access-token:}") String whatsappAccessToken,
            @Value("${whatsapp.api.phone-number-id:}") String whatsappPhoneNumberId,
            @Value("${support.frontend.dev-tunnel-url:}") String frontendTunnelUrl
    ) {
        this.runtimeIntegrationSettingsRepository = runtimeIntegrationSettingsRepository;
        this.defaultWhatsappAccessToken = normalize(whatsappAccessToken);
        this.defaultWhatsappPhoneNumberId = normalize(whatsappPhoneNumberId);
        this.defaultFrontendTunnelUrl = normalize(frontendTunnelUrl);
    }

    public Map<String, Object> whatsappSettings() {
        RuntimeIntegrationSettings settings = loadSettings();
        String token = normalize(settings.whatsappAccessToken());
        String phoneId = normalize(settings.whatsappPhoneNumberId());
        return Map.of(
                "access_token", token,
                "phone_number_id", phoneId,
                "configured", !token.isBlank() && !phoneId.isBlank()
        );
    }

    public Map<String, Object> updateWhatsappSettings(String accessToken, String phoneNumberId) {
        RuntimeIntegrationSettings current = loadSettings();
        saveSettings(
                normalize(accessToken),
                normalize(phoneNumberId),
                normalize(current.frontendTunnelUrl())
        );
        return whatsappSettings();
    }

    public Map<String, Object> devTunnelSettings() {
        RuntimeIntegrationSettings settings = loadSettings();
        String tunnelUrl = normalize(settings.frontendTunnelUrl());
        String webhookPath = tunnelUrl.contains("-18084.") ? "/webhook" : "/spring-api/webhook";
        String webhookUrl = tunnelUrl.isBlank() ? "" : joinUrl(tunnelUrl, webhookPath);

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("frontend_tunnel_url", tunnelUrl);
        out.put("webhook_url", webhookUrl);
        out.put("recommended_command", "devtunnel host -p 18084 --allow-anonymous");
        out.put("notes", "Use port 18084 for direct Spring webhook callbacks. If tunneling 4200 (Angular), keep using /spring-api/webhook.");
        return out;
    }

    public Map<String, Object> updateDevTunnelUrl(String url) {
        RuntimeIntegrationSettings current = loadSettings();
        saveSettings(
                normalize(current.whatsappAccessToken()),
                normalize(current.whatsappPhoneNumberId()),
                normalize(url)
        );
        return devTunnelSettings();
    }

    public String currentAccessToken() {
        RuntimeIntegrationSettings settings = loadSettings();
        return normalize(settings.whatsappAccessToken());
    }

    public String currentPhoneNumberId() {
        RuntimeIntegrationSettings settings = loadSettings();
        return normalize(settings.whatsappPhoneNumberId());
    }

    private RuntimeIntegrationSettings loadSettings() {
        return runtimeIntegrationSettingsRepository.findById(SETTINGS_ID)
                .orElseGet(() -> new RuntimeIntegrationSettings(
                        SETTINGS_ID,
                        defaultWhatsappAccessToken,
                        defaultWhatsappPhoneNumberId,
                        defaultFrontendTunnelUrl,
                        OffsetDateTime.now().toString()
                ));
    }

    private void saveSettings(String accessToken, String phoneNumberId, String frontendTunnelUrl) {
        runtimeIntegrationSettingsRepository.save(new RuntimeIntegrationSettings(
                SETTINGS_ID,
                accessToken,
                phoneNumberId,
                frontendTunnelUrl,
                OffsetDateTime.now().toString()
        ));
    }

    private String normalize(String input) {
        return input == null ? "" : input.trim();
    }

    private String joinUrl(String base, String suffix) {
        if (base.endsWith("/") && suffix.startsWith("/")) {
            return base.substring(0, base.length() - 1) + suffix;
        }
        if (!base.endsWith("/") && !suffix.startsWith("/")) {
            return base + "/" + suffix;
        }
        return base + suffix;
    }
}