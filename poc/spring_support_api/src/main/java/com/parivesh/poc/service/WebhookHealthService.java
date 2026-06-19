package com.parivesh.poc.service;

import org.springframework.stereotype.Service;

import java.time.OffsetDateTime;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicLong;

@Service
public class WebhookHealthService {

	private final AtomicLong receivedWebhookCount = new AtomicLong(0);
	private final AtomicLong receivedMessageCount = new AtomicLong(0);
	private final AtomicLong processedMessageCount = new AtomicLong(0);
	private final AtomicLong failedMessageCount = new AtomicLong(0);
	private final AtomicLong consecutiveFailures = new AtomicLong(0);
	private final ConcurrentHashMap<String, AtomicLong> eventTypeBreakdown = new ConcurrentHashMap<>();

	private volatile String lastInboundMessageAt = "NEVER";
	private volatile String lastProcessedMessageAt = "NEVER";
	private volatile String lastFailureAt = "NEVER";
	private volatile String lastError = "";

	public void recordWebhookReceived(int messageCount) {
		receivedWebhookCount.incrementAndGet();
		receivedMessageCount.addAndGet(Math.max(0, messageCount));
		lastInboundMessageAt = OffsetDateTime.now().toString();
	}

	public void recordProcessedMessage(String type) {
		processedMessageCount.incrementAndGet();
		consecutiveFailures.set(0);
		lastProcessedMessageAt = OffsetDateTime.now().toString();
		String normalizedType = (type == null || type.isBlank()) ? "unknown" : type.trim().toLowerCase();
		eventTypeBreakdown.computeIfAbsent(normalizedType, key -> new AtomicLong(0)).incrementAndGet();
	}

	public void recordFailedMessage(String error) {
		failedMessageCount.incrementAndGet();
		consecutiveFailures.incrementAndGet();
		lastFailureAt = OffsetDateTime.now().toString();
		lastError = error == null ? "unknown error" : error;
	}

	public Map<String, Object> snapshot() {
		Map<String, Object> out = new LinkedHashMap<>();
		out.put("status", consecutiveFailures.get() >= 3 ? "DEGRADED" : "HEALTHY");
		out.put("received_webhook_count", receivedWebhookCount.get());
		out.put("received_message_count", receivedMessageCount.get());
		out.put("processed_message_count", processedMessageCount.get());
		out.put("failed_message_count", failedMessageCount.get());
		out.put("consecutive_failures", consecutiveFailures.get());
		out.put("last_inbound_message_at", lastInboundMessageAt);
		out.put("last_processed_message_at", lastProcessedMessageAt);
		out.put("last_failure_at", lastFailureAt);
		out.put("last_error", lastError);

		Map<String, Long> breakdown = new LinkedHashMap<>();
		eventTypeBreakdown.forEach((key, value) -> breakdown.put(key, value.get()));
		out.put("event_type_breakdown", breakdown);
		out.put("diagnostics_timestamp", OffsetDateTime.now().toString());
		return out;
	}
}
