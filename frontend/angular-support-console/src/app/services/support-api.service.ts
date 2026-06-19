import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { CreateTicketResponse, SpringResolveResponse, SupportTicket } from '../models/support.models';

@Injectable({ providedIn: 'root' })
export class SupportApiService {
  constructor(private readonly http: HttpClient) {}

  resolveWithSpring(baseUrl: string, ticketText: string): Observable<SpringResolveResponse> {
    return this.http.post<SpringResolveResponse>(`${baseUrl}/api/v1/support/resolve`, {
      ticketText
    });
  }

  createTicket(baseUrl: string, ticketText: string): Observable<CreateTicketResponse> {
    return this.http.post<CreateTicketResponse>(`${baseUrl}/api/v1/support/tickets`, {
      ticketText
    });
  }

  listTickets(baseUrl: string): Observable<SupportTicket[]> {
    return this.http.get<SupportTicket[]>(`${baseUrl}/api/v1/support/tickets`);
  }
}
