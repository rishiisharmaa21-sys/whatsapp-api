package com.parivesh.poc.service;

import com.parivesh.poc.dto.SupportTicket;
import org.springframework.data.mongodb.repository.MongoRepository;

import java.util.List;
import java.util.Optional;

public interface SupportTicketRepository extends MongoRepository<SupportTicket, String> {
    List<SupportTicket> findAllByOrderByCreatedAtDesc();

    Optional<SupportTicket> findTopByChannelIgnoreCaseAndSenderAndStatusInOrderByUpdatedAtDesc(
            String channel,
            String sender,
            List<String> statuses
    );
}
