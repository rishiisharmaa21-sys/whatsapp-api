export type TicketStatus = 'OPEN' | 'IN_PROGRESS' | 'ESCALATED' | 'RESOLVED' | 'CLOSED';

export interface TicketAttachment {
  filename: string;
  mime_type: string;
  content_base64: string;
  file_size_bytes?: number;
  uploaded_at?: string;
}

export interface TicketMessage {
  sender_type: string;
  sender_id: string;
  content: string;
  content_type: string;
  attachments: TicketAttachment[];
  is_internal: boolean;
  timestamp?: string;
  created_at: string;
}

export interface AgentWorklogEntry {
  step: string;
  details: string;
  status: string;
}

export interface TicketRecord {
  id: string;
  ticket_number: string;
  channel: string;
  status: TicketStatus;
  priority: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW' | string;
  category: string;
  title: string;
  description: string;
  proposal_id: string;
  user_type: string;
  submitted_by: string;
  whatsapp_recipient?: string;
  resolution_mode: string;
  confidence_score: number;
  sla_due_at?: string;
  sla_hours?: number;
  created_at: string;
  updated_at: string;
  resolved_at?: string;
  notes?: string;
  metadata?: {
    selected_model?: string;
    created_via_dashboard?: boolean;
    auto_closed?: boolean;
    closed_by?: string;
    pending_user_question?: string;
  };
  agent_worklog?: AgentWorklogEntry[];
  messages: TicketMessage[];
  attachments: TicketAttachment[];
  ai_sentiment?: string;
  ai_summary?: string;
  ai_suggested_resolution?: string;
}

export interface AgentStatus {
  up: boolean;
  status_code: number;
  latency_ms: number;
  checked_at: string;
  error: string;
}

export interface LogSnapshot {
  service: string;
  log_file: string;
  tail: number;
  available: boolean;
  generated_at: string;
  lines: string[];
}

export interface DashboardSettings {
  model_name: string;
  updated_at: string;
}

export interface WhatsAppSettings {
  access_token: string;
  phone_number_id: string;
  configured: boolean;
  updated_at?: string;
}

export interface DevTunnelSettings {
  frontend_tunnel_url: string;
  webhook_url: string;
  recommended_command: string;
  notes: string;
  updated_at?: string;
}

export interface CreateTicketRequest {
  title: string;
  description: string;
  channel: string;
  user_type: string;
  priority: string;
  category: string;
  proposal_id: string;
  submitted_by: string;
}

export interface ReplyAttachmentRequest {
  file_name: string;
  mime_type: string;
  content_base64: string;
}

export interface ReplyRequest {
  reply_text: string;
  send_mode: 'INTERNAL' | 'WHATSAPP';
  reply_phone: string;
  attachments: ReplyAttachmentRequest[];
}

export interface DraftReplyRequest {
  prompt: string;
}

export interface DraftReplyResponse {
  ticket_id: string;
  prompt: string;
  draft_reply: string;
  summary?: string;
  classification?: string;
  confidence_score?: number;
  model_name?: string;
  ai_available?: boolean;
  warning?: string;
  generated_at?: string;
}
