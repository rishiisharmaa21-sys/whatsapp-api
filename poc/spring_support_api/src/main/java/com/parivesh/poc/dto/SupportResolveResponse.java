package com.parivesh.poc.dto;

import java.util.Map;

public record SupportResolveResponse(
        Map<String, Object> ticketClassification,
        Object similarHistoricalIssues,
        String rca,
        String suggestedResolution,
        Double confidenceScore
) {
}
