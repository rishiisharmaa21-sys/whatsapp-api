package com.parivesh.poc.controller;

import com.parivesh.poc.service.SystemLogService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
@RequestMapping("/api/v1/ops")
@Tag(name = "Ops", description = "Operational logs and live diagnostics")
public class OpsLogController {

    private final SystemLogService systemLogService;

    public OpsLogController(SystemLogService systemLogService) {
        this.systemLogService = systemLogService;
    }

    @GetMapping("/logs")
    @Operation(summary = "Tail Spring Boot logs")
    public ResponseEntity<Map<String, Object>> tailLogs(@RequestParam(defaultValue = "120") int tail) {
        return ResponseEntity.ok(systemLogService.tail(tail));
    }
}
