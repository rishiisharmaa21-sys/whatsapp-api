package com.parivesh.poc.service;

import com.parivesh.poc.dto.RuntimeIntegrationSettings;
import org.springframework.data.mongodb.repository.MongoRepository;

public interface RuntimeIntegrationSettingsRepository extends MongoRepository<RuntimeIntegrationSettings, String> {
}