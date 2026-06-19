// ============================================================
// PARIVESH AI Support Resolution Platform
// MongoDB Schema — Collections, Validators & Indexes
// MongoDB 7.0 + Atlas Vector Search (or mongot for local)
// Run via: mongosh parivesh_support < mongodb_schema.js
// ============================================================

// Switch to (or create) the database
use("parivesh_support");

// ============================================================
// USERS
// ============================================================
db.createCollection("users", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["external_id", "user_type", "is_active", "created_at", "updated_at"],
      properties: {
        _id:            { bsonType: "objectId" },
        external_id:    { bsonType: "string", description: "Unique PARIVESH user ID" },
        phone_number:   { bsonType: "string" },
        email:          { bsonType: "string" },
        full_name:      { bsonType: "string" },
        user_type: {
          bsonType: "string",
          enum: ["AUTHORITY", "PROJECT_PROPONENT", "CONSULTANT", "SEIAA", "MOEFCC", "INTERNAL"]
        },
        organization:   { bsonType: "string" },
        state_code:     { bsonType: "string" },
        parivesh_roles: { bsonType: "array", items: { bsonType: "string" } },
        preferred_lang: { bsonType: "string" },
        is_active:      { bsonType: "bool" },
        created_at:     { bsonType: "date" },
        updated_at:     { bsonType: "date" }
      }
    }
  }
});

db.users.createIndex({ external_id: 1 }, { unique: true });
db.users.createIndex({ phone_number: 1 }, { unique: true, sparse: true });
db.users.createIndex({ email: 1 }, { unique: true, sparse: true });

// ============================================================
// SUPPORT AGENTS
// ============================================================
db.createCollection("support_agents", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["employee_id", "full_name", "email", "created_at"],
      properties: {
        _id:          { bsonType: "objectId" },
        employee_id:  { bsonType: "string" },
        full_name:    { bsonType: "string" },
        email:        { bsonType: "string" },
        team: {
          bsonType: "string",
          enum: ["TECH_SUPPORT", "FINANCE_TEAM", "ADMIN_TEAM", "DOMAIN_EXPERT", "DATA_TEAM", "SUPERVISOR"]
        },
        skills:       { bsonType: "array", items: { bsonType: "string" } },
        is_available: { bsonType: "bool" },
        current_load: { bsonType: "int" },
        max_load:     { bsonType: "int" },
        created_at:   { bsonType: "date" }
      }
    }
  }
});

db.support_agents.createIndex({ employee_id: 1 }, { unique: true });
db.support_agents.createIndex({ email: 1 }, { unique: true });
db.support_agents.createIndex({ team: 1 });
db.support_agents.createIndex({ is_available: 1 });

// ============================================================
// TICKETS
// Core document — embeds messages, attachments, and resolution
// for single-document fetch (no joins needed for ticket view)
// ============================================================
db.createCollection("tickets", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["ticket_number", "channel", "status", "priority", "title", "description", "created_at", "updated_at"],
      properties: {
        _id:              { bsonType: "objectId" },
        ticket_number:    { bsonType: "string" },
        channel: {
          bsonType: "string",
          enum: ["WHATSAPP", "HELPDESK", "EMAIL", "API"]
        },
        status: {
          bsonType: "string",
          enum: ["OPEN", "IN_PROGRESS", "AI_PROCESSING", "RESOLVED", "ESCALATED", "CLOSED", "REJECTED"]
        },
        priority: {
          bsonType: "string",
          enum: ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
        },
        category: {
          bsonType: "string",
          enum: ["TECHNICAL", "PROCESS", "PAYMENT", "ACCESS", "DATA", "GUIDANCE", "OTHER"]
        },
        sub_category:     { bsonType: "string" },
        title:            { bsonType: "string" },
        description:      { bsonType: "string" },
        // References (stored as ObjectId — no FK enforcement, application-layer integrity)
        user_id:          { bsonType: "objectId" },
        user_type:        { bsonType: "string" },
        proposal_id:      { bsonType: "string" },
        submitted_by:     { bsonType: "string" },
        assigned_agent_id:{ bsonType: "objectId" },
        resolution_mode: {
          bsonType: "string",
          enum: ["AUTO", "ASSISTED", "HUMAN"]
        },
        confidence_score: { bsonType: "double", minimum: 0, maximum: 1 },
        sla_hours:        { bsonType: "int" },
        sla_due_at:       { bsonType: "date" },
        first_response_at:{ bsonType: "date" },
        resolved_at:      { bsonType: "date" },
        closed_at:        { bsonType: "date" },
        created_at:       { bsonType: "date" },
        updated_at:       { bsonType: "date" },
        metadata:         { bsonType: "object" },

        // Embedded: conversation thread (replaces ticket_messages table)
        messages: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["sender_type", "content", "created_at"],
            properties: {
              _id:           { bsonType: "objectId" },
              sender_type:   { bsonType: "string", enum: ["USER", "AGENT", "AI", "SYSTEM"] },
              sender_id:     { bsonType: "string" },
              content:       { bsonType: "string" },
              content_type:  { bsonType: "string", enum: ["TEXT", "HTML", "MARKDOWN"] },
              attachments:   { bsonType: "array" },
              channel_msg_id:{ bsonType: "string" },
              is_internal:   { bsonType: "bool" },
              created_at:    { bsonType: "date" }
            }
          }
        },

        // Embedded: file attachments (replaces ticket_attachments table)
        attachments: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["filename", "storage_key", "uploaded_at"],
            properties: {
              _id:             { bsonType: "objectId" },
              filename:        { bsonType: "string" },
              storage_key:     { bsonType: "string" },
              mime_type:       { bsonType: "string" },
              file_size_bytes: { bsonType: "long" },
              uploaded_at:     { bsonType: "date" }
            }
          }
        },

        // Embedded: resolution (replaces resolutions table)
        resolution: {
          bsonType: "object",
          properties: {
            resolution_type:   { bsonType: "string", enum: ["AUTO", "ASSISTED", "HUMAN"] },
            resolution_summary:{ bsonType: "string" },
            steps_taken:       { bsonType: "array" },
            tools_used:        { bsonType: "array" },
            rca_pattern_id:    { bsonType: "objectId" },
            response_sent:     { bsonType: "string" },
            feedback_score:    { bsonType: "int", minimum: 1, maximum: 5 },
            feedback_comment:  { bsonType: "string" },
            feedback_at:       { bsonType: "date" },
            resolved_by:       { bsonType: "objectId" },
            resolved_at:       { bsonType: "date" }
          }
        },

        // Embedded: escalation summary (replaces escalations table)
        escalation: {
          bsonType: "object",
          properties: {
            escalation_reason:  { bsonType: "string" },
            confidence_at_esc:  { bsonType: "double" },
            assigned_team:      { bsonType: "string" },
            assigned_agent_id:  { bsonType: "objectId" },
            context_bundle:     { bsonType: "object" },
            status:             { bsonType: "string", enum: ["PENDING", "ACCEPTED", "RESOLVED"] },
            escalated_at:       { bsonType: "date" },
            accepted_at:        { bsonType: "date" },
            resolved_at:        { bsonType: "date" }
          }
        }
      }
    }
  }
});

db.tickets.createIndex({ ticket_number: 1 }, { unique: true });
db.tickets.createIndex({ status: 1 });
db.tickets.createIndex({ priority: 1 });
db.tickets.createIndex({ user_id: 1 });
db.tickets.createIndex({ proposal_id: 1 }, { sparse: true });
db.tickets.createIndex({ channel: 1 });
db.tickets.createIndex({ category: 1 });
db.tickets.createIndex({ created_at: -1 });
db.tickets.createIndex({ sla_due_at: 1 }, { sparse: true });
// Compound for dashboard queries
db.tickets.createIndex({ status: 1, priority: 1, created_at: -1 });

// ============================================================
// AGENT RUNS
// ============================================================
db.createCollection("agent_runs", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["ticket_id", "run_status", "started_at"],
      properties: {
        _id:              { bsonType: "objectId" },
        ticket_id:        { bsonType: "objectId" },
        run_status: {
          bsonType: "string",
          enum: ["RUNNING", "COMPLETED", "FAILED", "ESCALATED"]
        },
        graph_state:      { bsonType: "object" },
        confidence_score: { bsonType: "double" },
        resolution_mode:  { bsonType: "string", enum: ["AUTO", "ASSISTED", "HUMAN"] },
        total_tokens_used:{ bsonType: "int" },
        llm_model:        { bsonType: "string" },
        started_at:       { bsonType: "date" },
        completed_at:     { bsonType: "date" },
        error_message:    { bsonType: "string" },
        retry_count:      { bsonType: "int" },
        run_metadata:     { bsonType: "object" },

        // Embedded: per-node decisions (replaces agent_decisions table)
        decisions: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["agent_name", "node_name", "input_snapshot", "output_snapshot", "executed_at"],
            properties: {
              _id:             { bsonType: "objectId" },
              agent_name:      { bsonType: "string" },
              node_name:       { bsonType: "string" },
              input_snapshot:  { bsonType: "object" },
              output_snapshot: { bsonType: "object" },
              reasoning:       { bsonType: "string" },
              confidence:      { bsonType: "double" },
              tokens_used:     { bsonType: "int" },
              latency_ms:      { bsonType: "int" },
              executed_at:     { bsonType: "date" }
            }
          }
        },

        // Embedded: tool executions (replaces tool_executions table)
        tool_executions: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["tool_name", "tool_input", "status", "executed_at"],
            properties: {
              _id:           { bsonType: "objectId" },
              tool_name:     { bsonType: "string" },
              tool_input:    { bsonType: "object" },
              tool_output:   { bsonType: "object" },
              status:        { bsonType: "string", enum: ["SUCCESS", "FAILED", "TIMEOUT"] },
              error_message: { bsonType: "string" },
              latency_ms:    { bsonType: "int" },
              executed_at:   { bsonType: "date" }
            }
          }
        }
      }
    }
  }
});

db.agent_runs.createIndex({ ticket_id: 1 });
db.agent_runs.createIndex({ run_status: 1 });
db.agent_runs.createIndex({ started_at: -1 });
// For tool-level analysis
db.agent_runs.createIndex({ "tool_executions.tool_name": 1 });
db.agent_runs.createIndex({ "decisions.node_name": 1 });

// ============================================================
// KNOWLEDGE DOCUMENTS + CHUNKS
// Vector embeddings stored here — use Atlas Vector Search
// or mongot (local) for kNN / ANN search
// ============================================================
db.createCollection("knowledge_documents", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["doc_type", "content", "is_active", "created_at", "updated_at"],
      properties: {
        _id:           { bsonType: "objectId" },
        doc_type: {
          bsonType: "string",
          enum: ["TICKET", "RCA", "SOP", "FAQ", "MANUAL", "CIRCULAR"]
        },
        title:        { bsonType: "string" },
        source_ref:   { bsonType: "string" },
        content:      { bsonType: "string" },
        content_hash: { bsonType: "string" },
        tags:         { bsonType: "array", items: { bsonType: "string" } },
        category:     { bsonType: "string" },
        sub_category: { bsonType: "string" },
        language:     { bsonType: "string" },
        is_active:    { bsonType: "bool" },
        created_at:   { bsonType: "date" },
        updated_at:   { bsonType: "date" },
        metadata:     { bsonType: "object" },

        // Embedded chunks with embeddings (replaces document_chunks table)
        // embedding field is a 768-dim float array (Gemini / text-embedding-004)
        chunks: {
          bsonType: "array",
          items: {
            bsonType: "object",
            required: ["chunk_index", "chunk_text"],
            properties: {
              _id:         { bsonType: "objectId" },
              chunk_index: { bsonType: "int" },
              chunk_text:  { bsonType: "string" },
              embedding:   { bsonType: "array", items: { bsonType: "double" } },  // 768-dim
              token_count: { bsonType: "int" },
              created_at:  { bsonType: "date" }
            }
          }
        }
      }
    }
  }
});

db.knowledge_documents.createIndex({ content_hash: 1 }, { unique: true, sparse: true });
db.knowledge_documents.createIndex({ doc_type: 1 });
db.knowledge_documents.createIndex({ category: 1 });
db.knowledge_documents.createIndex({ is_active: 1 });
db.knowledge_documents.createIndex({ tags: 1 });

// Vector Search Index (create via Atlas UI / CLI or mongot for local dev)
// Atlas: db.knowledge_documents.createSearchIndex("vector_index", "vectorSearch", {
//   fields: [{ type: "vector", path: "chunks.embedding", numDimensions: 768, similarity: "cosine" }]
// })
// mongot (local): equivalent configuration in mongot.conf

// ============================================================
// RCA PATTERNS
// ============================================================
db.createCollection("rca_patterns", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["pattern_name", "symptoms", "root_cause", "resolution_steps", "created_at", "updated_at"],
      properties: {
        _id:                 { bsonType: "objectId" },
        pattern_name:        { bsonType: "string" },
        category:            { bsonType: "string" },
        symptoms:            { bsonType: "array" },
        root_cause:          { bsonType: "string" },
        affected_components: { bsonType: "array", items: { bsonType: "string" } },
        resolution_steps:    { bsonType: "array" },
        occurrence_count:    { bsonType: "int" },
        last_seen_at:        { bsonType: "date" },
        confidence:          { bsonType: "double", minimum: 0, maximum: 1 },
        is_verified:         { bsonType: "bool" },
        verified_by:         { bsonType: "objectId" },
        created_at:          { bsonType: "date" },
        updated_at:          { bsonType: "date" }
      }
    }
  }
});

db.rca_patterns.createIndex({ category: 1 });
db.rca_patterns.createIndex({ occurrence_count: -1 });
db.rca_patterns.createIndex({ is_verified: 1 });

// ============================================================
// AUDIT LOG
// Append-only. TTL index retains 2 years; archive older to S3.
// ============================================================
db.createCollection("audit_log", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["event_type", "action", "created_at"],
      properties: {
        _id:         { bsonType: "objectId" },
        event_type:  { bsonType: "string" },
        entity_type: { bsonType: "string" },
        entity_id:   { bsonType: "objectId" },
        actor_type:  { bsonType: "string", enum: ["USER", "AI", "SYSTEM", "AGENT"] },
        actor_id:    { bsonType: "string" },
        action:      { bsonType: "string" },
        details:     { bsonType: "object" },
        ip_address:  { bsonType: "string" },
        session_id:  { bsonType: "string" },
        created_at:  { bsonType: "date" }
      }
    }
  }
});

db.audit_log.createIndex({ entity_type: 1, entity_id: 1 });
db.audit_log.createIndex({ event_type: 1 });
db.audit_log.createIndex({ actor_id: 1 });
db.audit_log.createIndex({ created_at: -1 });
// TTL: auto-delete documents older than 2 years (63072000 seconds)
db.audit_log.createIndex({ created_at: 1 }, { expireAfterSeconds: 63072000 });

print("PARIVESH MongoDB schema created successfully.");
print("Collections: users, support_agents, tickets, agent_runs, knowledge_documents, rca_patterns, audit_log");
