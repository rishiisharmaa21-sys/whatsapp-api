package com.parivesh.poc.config;

import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Contact;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.info.License;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class OpenApiConfig {

    @Bean
    public OpenAPI supportPocOpenApi() {
        return new OpenAPI().info(new Info()
                .title("Parivesh AI Support API")
                .description("API documentation for support ticket orchestration, dashboard integration, and WhatsApp webhook endpoints.")
                .version("v1")
                .contact(new Contact()
                        .name("Parivesh Support Team"))
                .license(new License()
                        .name("Internal Use")));
    }
}
