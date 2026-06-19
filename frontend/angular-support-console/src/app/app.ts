import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit, computed, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';

import {
  AgentStatus,
  CreateTicketRequest,
  DraftReplyResponse,
  LogSnapshot,
  ReplyAttachmentRequest,
  ReplyRequest,
  TicketRecord,
  TicketStatus
} from './models/ticket-dashboard.models';
import { TicketDashboardService } from './services/ticket-dashboard.service';

@Component({
  selector: 'app-root',
  imports: [CommonModule, FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.scss'
})
export class App implements OnInit, OnDestroy {
  protected readonly title = signal('L1 Agent Operations');
  protected ticketApiBase = '/spring-api';
  protected modelName = 'gemini-2.5-flash-lite';
  private readonly autoRefreshMs = 15000;
  private refreshHandle: number | null = null;

  protected readonly loading = signal(false);
  protected readonly savingModel = signal(false);
  protected readonly savingWhatsApp = signal(false);
  protected readonly savingTunnel = signal(false);
  protected readonly errorMessage = signal('');
  protected readonly successMessage = signal('');

  protected readonly tickets = signal<TicketRecord[]>([]);
  protected readonly selectedTicketId = signal<string>('');
  protected readonly agentStatus = signal<AgentStatus | null>(null);
  protected readonly springLogs = signal<string[]>([]);
  protected readonly fastApiLogs = signal<string[]>([]);
  protected readonly springLogsMeta = signal<LogSnapshot | null>(null);
  protected readonly fastApiLogsMeta = signal<LogSnapshot | null>(null);
  protected readonly showLiveLogs = signal(false);
  protected selectedPriority = 'MEDIUM';

  protected filterPriority = '';
  protected filterStatus = '';
  protected filterChannel = '';
  protected filterQuery = '';

  protected createTitle = '';
  protected createDescription = '';
  protected createChannel = 'HELPDESK';
  protected createUserType = 'PROJECT_PROPONENT';
  protected createPriority = 'AUTO';
  protected createCategory = 'AUTO';
  protected createProposalId = '';
  protected createSubmittedBy = '';

  protected replyText = '';
  protected replyMode: 'INTERNAL' | 'WHATSAPP' = 'INTERNAL';
  protected replyPhone = '';
  protected pendingAttachment: ReplyAttachmentRequest | null = null;
  protected aiPrompt = '';
  protected aiDraftReply = '';
  protected aiDraftMeta = '';
  protected readonly generatingDraft = signal(false);
  protected readonly showSettings = signal(false);
  protected readonly showCreateForm = signal(false);

  protected whatsappAccessToken = '';
  protected whatsappPhoneNumberId = '';
  protected whatsappConfigured = false;

  protected frontendTunnelUrl = '';
  protected webhookUrl = '';
  protected tunnelCommand = 'devtunnel host -p 4200 --allow-anonymous';

  protected readonly filteredTickets = computed(() => {
    const query = this.filterQuery.trim().toLowerCase();
    return this.tickets().filter((ticket) => {
      const priorityOk = !this.filterPriority || ticket.priority === this.filterPriority;
      const statusOk = !this.filterStatus || ticket.status === this.filterStatus;
      const channelOk = !this.filterChannel || ticket.channel === this.filterChannel;
      const queryOk =
        !query ||
        ticket.title.toLowerCase().includes(query) ||
        ticket.ticket_number.toLowerCase().includes(query);
      return priorityOk && statusOk && channelOk && queryOk;
    });
  });

  protected readonly selectedTicket = computed(() => {
    const selected = this.selectedTicketId();
    return this.tickets().find((t) => t.id === selected) || null;
  });

  protected readonly selectedTicketFinalized = computed(() => {
    const status = this.selectedTicket()?.status;
    return status === 'RESOLVED' || status === 'CLOSED';
  });

  protected readonly totalTickets = computed(() => this.tickets().length);
  protected readonly resolvedTickets = computed(
    () => this.tickets().filter((t) => t.status === 'RESOLVED' || t.status === 'CLOSED').length
  );
  protected readonly openTickets = computed(() =>
    this.tickets().filter((t) => t.status === 'OPEN').length
  );
  protected readonly inProgressTickets = computed(() =>
    this.tickets().filter((t) => t.status === 'IN_PROGRESS').length
  );
  protected readonly escalatedTickets = computed(() =>
    this.tickets().filter((t) => t.status === 'ESCALATED').length
  );
  protected readonly overdueTickets = computed(() => {
    const threshold = Date.now() - 30 * 24 * 60 * 60 * 1000;
    return this.tickets().filter((t) => {
      if (t.status === 'RESOLVED' || t.status === 'CLOSED') {
        return false;
      }
      const created = Date.parse(t.created_at);
      return Number.isFinite(created) && created < threshold;
    }).length;
  });

  protected readonly highTickets = computed(
    () => this.tickets().filter((t) => t.priority === 'HIGH').length
  );
  protected readonly mediumTickets = computed(
    () => this.tickets().filter((t) => t.priority === 'MEDIUM').length
  );
  protected readonly lowTickets = computed(
    () => this.tickets().filter((t) => t.priority === 'LOW').length
  );

  constructor(private readonly ticketService: TicketDashboardService) {}

  ngOnInit(): void {
    this.loadDashboard().catch(() => {
      // Errors are surfaced via signal state.
    });

    this.refreshHandle = window.setInterval(() => {
      this.loadDashboard(false).catch(() => {
        // Errors are surfaced via signal state.
      });
    }, this.autoRefreshMs);
  }

  ngOnDestroy(): void {
    if (this.refreshHandle !== null) {
      window.clearInterval(this.refreshHandle);
      this.refreshHandle = null;
    }
  }

  protected async loadDashboard(clearFeedback = true): Promise<void> {
    this.loading.set(true);
    if (clearFeedback) {
      this.clearMessages();
    }
    try {
      const previousSelection = this.selectedTicketId();
      const [tickets, model, status] = await Promise.all([
        firstValueFrom(this.ticketService.getTickets(this.ticketApiBase)),
        firstValueFrom(this.ticketService.getModel(this.ticketApiBase)),
        firstValueFrom(this.ticketService.getAgentStatus(this.ticketApiBase))
      ]);

      const [whatsAppSettings, devTunnelSettings] = await Promise.all([
        firstValueFrom(this.ticketService.getWhatsAppSettings(this.ticketApiBase)).catch(() => ({
          access_token: '',
          phone_number_id: '',
          configured: false
        })),
        firstValueFrom(this.ticketService.getDevTunnelSettings(this.ticketApiBase)).catch(() => ({
          frontend_tunnel_url: '',
          webhook_url: '',
          recommended_command: this.tunnelCommand,
          notes: ''
        }))
      ]);

      const [springLogs, fastApiLogs] = await Promise.all([
        firstValueFrom(this.ticketService.getSpringLogs(this.ticketApiBase)).catch(() => ({
          service: 'springboot',
          log_file: '',
          tail: 0,
          available: false,
          generated_at: '',
          lines: []
        })),
        firstValueFrom(this.ticketService.getFastApiLogs(this.ticketApiBase)).catch(() => ({
          service: 'fastapi',
          log_file: '',
          tail: 0,
          available: false,
          generated_at: '',
          lines: []
        }))
      ]);

      this.tickets.set(tickets);
      this.modelName = model.model_name || this.modelName;
      this.agentStatus.set(status);
      this.springLogs.set(springLogs.lines || []);
      this.fastApiLogs.set(fastApiLogs.lines || []);
      this.springLogsMeta.set(springLogs);
      this.fastApiLogsMeta.set(fastApiLogs);
      this.whatsappAccessToken = whatsAppSettings.access_token || '';
      this.whatsappPhoneNumberId = whatsAppSettings.phone_number_id || '';
      this.whatsappConfigured = !!whatsAppSettings.configured;
      this.frontendTunnelUrl = devTunnelSettings.frontend_tunnel_url || '';
      this.webhookUrl = devTunnelSettings.webhook_url || '';
      this.tunnelCommand = devTunnelSettings.recommended_command || this.tunnelCommand;

      const hasPreviousSelection =
        !!previousSelection && tickets.some((ticket) => ticket.id === previousSelection);
      if (hasPreviousSelection) {
        this.selectedTicketId.set(previousSelection);
      } else if (tickets.length > 0) {
        this.selectTicket(tickets[0].id);
      }
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected selectTicket(ticketId: string): void {
    this.selectedTicketId.set(ticketId);
    const ticket = this.tickets().find((t) => t.id === ticketId);
    if (!ticket) {
      return;
    }
    this.replyMode = ticket.channel === 'WHATSAPP' ? 'WHATSAPP' : 'INTERNAL';
    this.replyPhone = ticket.whatsapp_recipient || '';
    this.replyText = '';
    this.pendingAttachment = null;
    this.aiPrompt = '';
    this.aiDraftReply = '';
    this.aiDraftMeta = '';
    this.selectedPriority = ticket.priority || 'MEDIUM';
  }

  protected async saveModel(): Promise<void> {
    const nextModel = this.modelName.trim();
    if (!nextModel) {
      this.errorMessage.set('Model name is required.');
      return;
    }

    this.savingModel.set(true);
    this.clearMessages();
    try {
      const response = await firstValueFrom(this.ticketService.saveModel(this.ticketApiBase, nextModel));
      this.modelName = response.model_name;
      this.successMessage.set(`Model saved: ${response.model_name}`);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.savingModel.set(false);
    }
  }

  protected async saveWhatsAppConfig(): Promise<void> {
    this.savingWhatsApp.set(true);
    this.clearMessages();
    try {
      const response = await firstValueFrom(
        this.ticketService.saveWhatsAppSettings(
          this.ticketApiBase,
          this.whatsappAccessToken.trim(),
          this.whatsappPhoneNumberId.trim()
        )
      );
      this.whatsappConfigured = !!response.configured;
      this.successMessage.set('WhatsApp settings saved. New values are active immediately.');
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.savingWhatsApp.set(false);
    }
  }

  protected async saveDevTunnelConfig(): Promise<void> {
    this.savingTunnel.set(true);
    this.clearMessages();
    try {
      const response = await firstValueFrom(
        this.ticketService.saveDevTunnelSettings(this.ticketApiBase, this.frontendTunnelUrl.trim())
      );
      this.frontendTunnelUrl = response.frontend_tunnel_url || '';
      this.webhookUrl = response.webhook_url || '';
      this.tunnelCommand = response.recommended_command || this.tunnelCommand;
      this.successMessage.set('Dev tunnel settings saved. Use the webhook URL in Meta console.');
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.savingTunnel.set(false);
    }
  }

  protected async copyWebhookUrl(): Promise<void> {
    if (!this.webhookUrl.trim()) {
      this.errorMessage.set('Webhook URL is empty. Save a frontend tunnel URL first.');
      return;
    }

    try {
      await navigator.clipboard.writeText(this.webhookUrl);
      this.successMessage.set('Webhook URL copied to clipboard.');
    } catch {
      this.errorMessage.set('Clipboard access failed. Copy the webhook URL manually.');
    }
  }

  protected async submitTicket(): Promise<void> {
    const payload: CreateTicketRequest = {
      title: this.createTitle.trim(),
      description: this.createDescription.trim(),
      channel: this.createChannel,
      user_type: this.createUserType,
      priority: this.createPriority,
      category: this.createCategory,
      proposal_id: this.createProposalId.trim(),
      submitted_by: this.createSubmittedBy.trim()
    };

    if (!payload.title || !payload.description) {
      this.errorMessage.set('Issue title and description are required.');
      return;
    }

    this.loading.set(true);
    this.clearMessages();
    try {
      const created = await firstValueFrom(this.ticketService.createTicket(this.ticketApiBase, payload));
      this.successMessage.set(`Ticket ${created.ticket_number} created.`);
      this.resetCreateForm();
      await this.loadDashboard();
      this.selectTicket(created.id);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async submitReply(): Promise<void> {
    const selected = this.selectedTicket();
    if (!selected) {
      this.errorMessage.set('Select a ticket first.');
      return;
    }

    const text = this.replyText.trim();
    if (!text) {
      this.errorMessage.set('Reply message is required.');
      return;
    }

    const payload: ReplyRequest = {
      reply_text: text,
      send_mode: this.replyMode,
      reply_phone: this.replyPhone.trim(),
      attachments: this.pendingAttachment ? [this.pendingAttachment] : []
    };

    this.loading.set(true);
    this.clearMessages();
    try {
      await firstValueFrom(this.ticketService.addReply(this.ticketApiBase, selected.id, payload));
      this.successMessage.set('Reply saved.');
      this.replyText = '';
      this.pendingAttachment = null;
      await this.loadDashboard();
      this.selectTicket(selected.id);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async generateAiDraft(): Promise<void> {
    const selected = this.selectedTicket();
    if (!selected) {
      this.errorMessage.set('Select a ticket first.');
      return;
    }

    this.generatingDraft.set(true);
    this.clearMessages();
    try {
      const draft: DraftReplyResponse = await firstValueFrom(
        this.ticketService.generateDraftReply(this.ticketApiBase, selected.id, this.aiPrompt.trim())
      );
      this.aiDraftReply = (draft.draft_reply || '').trim();
      const modelUsed = draft.model_name || this.modelName;
      this.aiDraftMeta = `${draft.ai_available === false ? 'Fallback draft' : 'AI draft ready'} (${draft.classification || 'UNCLASSIFIED'}${
        typeof draft.confidence_score === 'number' ? `, confidence ${draft.confidence_score.toFixed(2)}` : ''
      }) • Model: ${modelUsed}`;
      if (draft.warning) {
        this.errorMessage.set(draft.warning);
      } else {
        this.successMessage.set('AI draft generated. Review it, then click Use Draft and send if approved.');
      }
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.generatingDraft.set(false);
    }
  }

  protected useAiDraft(): void {
    if (!this.aiDraftReply.trim()) {
      this.errorMessage.set('Generate a draft first.');
      return;
    }
    this.replyText = this.aiDraftReply;
    this.successMessage.set('Draft copied to Reply Message. You can edit and send now.');
  }

  protected async markResolved(): Promise<void> {
    const selected = this.selectedTicket();
    if (!selected) {
      this.errorMessage.set('Select a ticket first.');
      return;
    }
    if (this.isFinalizedStatus(selected.status)) {
      this.errorMessage.set('Reopen the ticket before marking it resolved.');
      return;
    }

    this.loading.set(true);
    this.clearMessages();
    try {
      await firstValueFrom(this.ticketService.updateStatus(this.ticketApiBase, selected.id, 'RESOLVED'));
      this.successMessage.set('Status updated to RESOLVED.');
      await this.loadDashboard();
      this.selectTicket(selected.id);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async updateTicketPriority(): Promise<void> {
    const selected = this.selectedTicket();
    if (!selected) {
      this.errorMessage.set('Select a ticket first.');
      return;
    }

    this.loading.set(true);
    this.clearMessages();
    try {
      await firstValueFrom(this.ticketService.updatePriority(this.ticketApiBase, selected.id, this.selectedPriority));
      this.successMessage.set(`Priority updated to ${this.selectedPriority}.`);
      await this.loadDashboard();
      this.selectTicket(selected.id);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async closeTicket(): Promise<void> {
    const selected = this.selectedTicket();
    if (!selected) {
      this.errorMessage.set('Select a ticket first.');
      return;
    }
    if (this.isFinalizedStatus(selected.status)) {
      this.errorMessage.set('Reopen this ticket before closing it.');
      return;
    }

    this.loading.set(true);
    this.clearMessages();
    try {
      await firstValueFrom(this.ticketService.updateStatus(this.ticketApiBase, selected.id, 'CLOSED'));
      this.successMessage.set('Status updated to CLOSED.');
      await this.loadDashboard();
      this.selectTicket(selected.id);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async reopenTicket(): Promise<void> {
    const selected = this.selectedTicket();
    if (!selected) {
      this.errorMessage.set('Select a ticket first.');
      return;
    }
    if (!this.isFinalizedStatus(selected.status)) {
      this.errorMessage.set('Only resolved or closed tickets can be reopened.');
      return;
    }

    this.loading.set(true);
    this.clearMessages();
    try {
      await firstValueFrom(this.ticketService.updateStatus(this.ticketApiBase, selected.id, 'OPEN'));
      this.successMessage.set('Ticket reopened.');
      await this.loadDashboard();
      this.selectTicket(selected.id);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async deleteSelectedTicket(): Promise<void> {
    const selected = this.selectedTicket();
    if (!selected) {
      this.errorMessage.set('Select a ticket first.');
      return;
    }

    const confirmed = window.confirm(`Delete ticket ${selected.ticket_number}? This removes it from the dashboard database.`);
    if (!confirmed) {
      return;
    }

    this.loading.set(true);
    this.clearMessages();
    try {
      await firstValueFrom(this.ticketService.deleteTicket(this.ticketApiBase, selected.id));
      this.successMessage.set(`Ticket ${selected.ticket_number} deleted.`);
      this.selectedTicketId.set('');
      await this.loadDashboard(false);
    } catch (error) {
      this.errorMessage.set(this.formatError(error));
    } finally {
      this.loading.set(false);
    }
  }

  protected async onAttachmentSelected(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files && input.files[0];
    if (!file) {
      this.pendingAttachment = null;
      return;
    }

    this.pendingAttachment = {
      file_name: file.name,
      mime_type: file.type || 'application/octet-stream',
      content_base64: await this.readAsBase64(file)
    };
  }

  protected statusClass(status: TicketStatus): string {
    switch (status) {
      case 'OPEN':
        return 'chip chip-open';
      case 'IN_PROGRESS':
        return 'chip chip-progress';
      case 'RESOLVED':
      case 'CLOSED':
        return 'chip chip-ok';
      case 'ESCALATED':
        return 'chip chip-escalated';
      default:
        return 'chip';
    }
  }

  protected ticketRowClass(ticket: TicketRecord): string {
    const status = (ticket.status || '').toUpperCase();
    if (status === 'RESOLVED' || status === 'CLOSED') {
      return 'row-closed';
    }

    const priority = (ticket.priority || '').toUpperCase();
    if (priority === 'HIGH' || priority === 'CRITICAL') {
      return 'row-high';
    }
    if (priority === 'MEDIUM') {
      return 'row-medium';
    }
    if (priority === 'LOW') {
      return 'row-low';
    }

    return '';
  }

  private isFinalizedStatus(status: TicketStatus): boolean {
    return status === 'RESOLVED' || status === 'CLOSED';
  }

  protected formatTimestamp(value?: string): string {
    if (!value) {
      return '-';
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
      return value;
    }
    return date.toLocaleString();
  }

  protected agentLabel(): string {
    const status = this.agentStatus();
    return status?.up ? 'AI agent online' : 'AI agent offline';
  }

  protected agentClass(): string {
    const status = this.agentStatus();
    return status?.up ? 'pill ok' : 'pill warn';
  }

  protected toggleLiveLogs(): void {
    this.showLiveLogs.update((current) => !current);
  }

  private resetCreateForm(): void {
    this.createTitle = '';
    this.createDescription = '';
    this.createChannel = 'HELPDESK';
    this.createUserType = 'PROJECT_PROPONENT';
    this.createPriority = 'AUTO';
    this.createCategory = 'AUTO';
    this.createProposalId = '';
    this.createSubmittedBy = '';
  }

  private clearMessages(): void {
    this.errorMessage.set('');
    this.successMessage.set('');
  }

  private formatError(error: unknown): string {
    if (typeof error === 'object' && error !== null && 'error' in error) {
      const errObj = error as { error?: unknown; message?: string };
      if (typeof errObj.error === 'string') {
        return errObj.error;
      }
      if (typeof errObj.error === 'object' && errObj.error !== null && 'error' in errObj.error) {
        const nested = (errObj.error as { error?: string }).error;
        if (typeof nested === 'string' && nested.trim()) {
          return nested;
        }
      }
      if (typeof errObj.message === 'string' && errObj.message.trim()) {
        return errObj.message;
      }
    }
    return 'Request failed. Verify ticket dashboard backend at /ticket-api.';
  }

  private readAsBase64(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || '');
        const commaIndex = result.indexOf(',');
        resolve(commaIndex >= 0 ? result.slice(commaIndex + 1) : result);
      };
      reader.onerror = () => reject(new Error('File read failed.'));
      reader.readAsDataURL(file);
    });
  }
}
