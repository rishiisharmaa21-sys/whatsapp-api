export interface SimilarIssue {
  ticket_ref: string;
  ticket_text: string;
  classification: string;
  module?: string | null;
  issue_category?: string | null;
  severity?: string | null;
  rca: string;
  resolution: string;
  hybrid_score: number;
}

export interface ResolveOutcome {
  ticket_classification: Record<string, unknown>;
  similar_historical_issues: SimilarIssue[];
  rca: string;
  suggested_resolution: string;
  confidence_score: number;
}

export interface SpringResolveResponse {
  success: boolean;
  timestamp: string;
  data: ResolveOutcome;
}

export interface SupportTicket {
  ticketId: string;
  channel: string;
  sender: string;
  ticketText: string;
  classification: string;
  confidenceScore: number;
  rca: string;
  suggestedResolution: string;
  status: string;
  l1Resolved: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface CreateTicketResponse {
  success: boolean;
  timestamp: string;
  ticket: SupportTicket;
}
