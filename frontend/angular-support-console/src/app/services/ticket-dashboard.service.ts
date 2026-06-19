import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import {
  AgentStatus,
  CreateTicketRequest,
  DraftReplyResponse,
  DevTunnelSettings,
  DashboardSettings,
  LogSnapshot,
  ReplyRequest,
  TicketRecord,
  TicketStatus,
  WhatsAppSettings
} from '../models/ticket-dashboard.models';

@Injectable({ providedIn: 'root' })
export class TicketDashboardService {
  constructor(private readonly http: HttpClient) {}

  getTickets(baseUrl: string): Observable<TicketRecord[]> {
    return this.http.get<TicketRecord[]>(`${baseUrl}/api/tickets`);
  }

  createTicket(baseUrl: string, payload: CreateTicketRequest): Observable<TicketRecord> {
    return this.http.post<TicketRecord>(`${baseUrl}/api/tickets`, payload);
  }

  addReply(baseUrl: string, ticketId: string, payload: ReplyRequest): Observable<TicketRecord> {
    return this.http.post<TicketRecord>(`${baseUrl}/api/tickets/${ticketId}/reply`, payload);
  }

  generateDraftReply(baseUrl: string, ticketId: string, prompt: string): Observable<DraftReplyResponse> {
    return this.http.post<DraftReplyResponse>(`${baseUrl}/api/tickets/${ticketId}/draft-reply`, {
      prompt
    });
  }

  updateStatus(baseUrl: string, ticketId: string, status: TicketStatus): Observable<TicketRecord> {
    return this.http.post<TicketRecord>(`${baseUrl}/api/tickets/${ticketId}/status`, { status });
  }

  updatePriority(baseUrl: string, ticketId: string, priority: string): Observable<any> {
    return this.http.post<any>(`${baseUrl}/api/tickets/${ticketId}/priority`, { priority });
  }

  deleteTicket(baseUrl: string, ticketId: string): Observable<void> {
    return this.http.delete<void>(`${baseUrl}/api/tickets/${ticketId}`);
  }

  getModel(baseUrl: string): Observable<DashboardSettings> {
    return this.http.get<DashboardSettings>(`${baseUrl}/api/settings/model`);
  }

  saveModel(baseUrl: string, modelName: string): Observable<DashboardSettings> {
    return this.http.post<DashboardSettings>(`${baseUrl}/api/settings/model`, {
      model_name: modelName
    });
  }

  getAgentStatus(baseUrl: string): Observable<AgentStatus> {
    return this.http.get<AgentStatus>(`${baseUrl}/api/agent/status`);
  }

  getSpringLogs(baseUrl: string, tail = 120): Observable<LogSnapshot> {
    return this.http.get<LogSnapshot>(`${baseUrl}/api/v1/ops/logs?tail=${tail}`);
  }

  getFastApiLogs(baseUrl: string, tail = 120): Observable<LogSnapshot> {
    return this.http.get<LogSnapshot>(`/ai-api/logs?tail=${tail}`);
  }

  getWhatsAppSettings(baseUrl: string): Observable<WhatsAppSettings> {
    return this.http.get<WhatsAppSettings>(`${baseUrl}/api/settings/whatsapp`);
  }

  saveWhatsAppSettings(
    baseUrl: string,
    accessToken: string,
    phoneNumberId: string
  ): Observable<WhatsAppSettings> {
    return this.http.post<WhatsAppSettings>(`${baseUrl}/api/settings/whatsapp`, {
      access_token: accessToken,
      phone_number_id: phoneNumberId
    });
  }

  getDevTunnelSettings(baseUrl: string): Observable<DevTunnelSettings> {
    return this.http.get<DevTunnelSettings>(`${baseUrl}/api/settings/dev-tunnel`);
  }

  saveDevTunnelSettings(baseUrl: string, frontendTunnelUrl: string): Observable<DevTunnelSettings> {
    return this.http.post<DevTunnelSettings>(`${baseUrl}/api/settings/dev-tunnel`, {
      frontend_tunnel_url: frontendTunnelUrl
    });
  }
}
