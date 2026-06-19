package com.parivesh.poc.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.OffsetDateTime;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

@Service
public class SystemLogService {

    private final Path logFilePath;

    public SystemLogService(@Value("${logging.file.name:/var/log/parivesh/spring-support-api.log}") String logFileName) {
        this.logFilePath = Paths.get(logFileName);
    }

    public Map<String, Object> tail(int requestedTail) {
        int tail = Math.max(10, Math.min(requestedTail, 500));
        List<String> lines = readTailLines(logFilePath, tail);
        return Map.of(
                "service", "springboot",
                "log_file", logFilePath.toString(),
                "tail", tail,
                "available", Files.exists(logFilePath),
                "generated_at", OffsetDateTime.now().toString(),
                "lines", lines
        );
    }

    private List<String> readTailLines(Path path, int tail) {
        if (!Files.exists(path)) {
            return List.of();
        }

        ArrayDeque<String> buffer = new ArrayDeque<>(tail + 1);
        try (var reader = Files.newBufferedReader(path, StandardCharsets.UTF_8)) {
            String line;
            while ((line = reader.readLine()) != null) {
                if (buffer.size() == tail) {
                    buffer.removeFirst();
                }
                buffer.addLast(line);
            }
        } catch (IOException ex) {
            return List.of("Failed to read log file: " + ex.getMessage());
        }
        return new ArrayList<>(buffer);
    }
}
