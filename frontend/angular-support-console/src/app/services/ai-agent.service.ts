import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

import { ResolveOutcome } from '../models/support.models';

@Injectable({ providedIn: 'root' })
export class AiAgentService {
  constructor(private readonly http: HttpClient) {}

  resolveWithFastApi(baseUrl: string, ticketText: string, modelName?: string): Observable<ResolveOutcome> {
    return this.http.post<ResolveOutcome>(`${baseUrl}/poc/resolve`, {
      ticket_text: ticketText,
      model_name: modelName
    });
  }
}
