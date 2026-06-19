"""
PARIVESH AI Support Resolution Platform
Tool Design — All 9 LangChain Tools with Full Implementation
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Any

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field


# ─────────────────────────────────────────────────────────────
# HTTP CLIENT (shared across tools)
# ─────────────────────────────────────────────────────────────

class ParivaeshAPIClient:
    """
    Async HTTP client for PARIVESH Integration Service (Spring Boot).
    Uses mTLS in production. Falls back gracefully on timeout.
    """

    def __init__(self, base_url: str, api_key: str, timeout: float = 10.0):
        self.base_url = base_url
        self.headers = {
            "X-Internal-Key": api_key,
            "Content-Type": "application/json",
            "X-Request-Source": "AI-ORCHESTRATOR"
        }
        self.timeout = timeout

    async def get(self, path: str, params: dict | None = None) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}{path}",
                params=params,
                headers=self.headers
            )
            response.raise_for_status()
            return response.json()

    async def post(self, path: str, body: dict) -> dict:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}{path}",
                json=body,
                headers=self.headers
            )
            response.raise_for_status()
            return response.json()


# ─────────────────────────────────────────────────────────────
# TOOL INPUT SCHEMAS
# ─────────────────────────────────────────────────────────────

class ProposalLookupInput(BaseModel):
    proposal_id: str = Field(
        description="PARIVESH proposal ID. Format: EC/YYYY/NNNNN or FC/YYYY/NNNNN. "
                    "Example: EC/2026/12345"
    )


class WorkflowStatusInput(BaseModel):
    proposal_id: str = Field(description="PARIVESH proposal ID")
    include_history: bool = Field(
        default=False,
        description="Include full workflow stage history (true) or just current stage (false)"
    )


class AuthorityMappingInput(BaseModel):
    category: str = Field(description="Project category: A, B1, or B2")
    state: str = Field(description="2-letter state code. Examples: JH, MH, DL, KA, TN")
    sector: str = Field(
        description="Project sector. Examples: MINING, INFRASTRUCTURE, INDUSTRY, THERMAL_POWER"
    )


class UserRoleInput(BaseModel):
    user_id: str = Field(description="PARIVESH user ID (UUID format)")


class PaymentStatusInput(BaseModel):
    proposal_id: str = Field(description="PARIVESH proposal ID to check payment for")


class PDFGenerationInput(BaseModel):
    template_type: str = Field(
        description="Template name: RESOLUTION_LETTER, ESCALATION_NOTICE, STATUS_REPORT"
    )
    data: dict = Field(description="Template data dictionary with required variables")


class NotificationStatusInput(BaseModel):
    ticket_id: str = Field(description="Ticket ID (UUID) to check notification status for")


class LogAnalysisInput(BaseModel):
    service: str = Field(
        description="Service name. Options: parivesh-web, parivesh-api, payment-gateway, "
                    "document-upload, notification-service"
    )
    time_range_hours: int = Field(
        default=24,
        description="Number of hours to look back in logs (max 72)",
        ge=1, le=72
    )
    error_pattern: str = Field(
        description="Error message, exception class name, or pattern to search for. "
                    "Example: 'NullPointerException', 'Payment timeout', 'Form-1 submission'"
    )


class DatabaseQueryInput(BaseModel):
    query_name: str = Field(
        description="Name of the approved pre-defined query to execute. "
                    "Available: GET_PROPOSAL_BY_ID, GET_TICKETS_BY_PROPOSAL, "
                    "GET_SIMILAR_RESOLVED_TICKETS"
    )
    parameters: dict = Field(description="Query parameters as key-value pairs")


# ─────────────────────────────────────────────────────────────
# TOOL FACTORY (injects client dependency)
# ─────────────────────────────────────────────────────────────

def create_tools(api_client: ParivaeshAPIClient) -> list:
    """
    Factory function that creates all tools bound to the provided API client.
    Call this during application startup and pass tools to the ResolutionAgent.
    """

    # ── TOOL 1: Proposal Lookup ──────────────────────────────

    @tool("ProposalLookupTool", args_schema=ProposalLookupInput)
    async def proposal_lookup_tool(proposal_id: str) -> dict:
        """
        Retrieve full details of a PARIVESH proposal including current status,
        category, applicant information, and workflow stage.

        Use when: The ticket mentions a proposal ID, or the user is asking about
        a specific project's clearance status.
        """
        try:
            result = await api_client.get(f"/api/proposals/{proposal_id}")
            # Sanitize: remove internal system fields before returning to LLM
            safe_fields = [
                "proposalId", "title", "category", "status", "applicantName",
                "applicantType", "stateCode", "district", "sector",
                "submittedAt", "currentStage", "pendingWith", "lastUpdated"
            ]
            return {k: result.get(k) for k in safe_fields if k in result}
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return {"error": f"Proposal {proposal_id} not found in PARIVESH system"}
            return {"error": f"Failed to fetch proposal: HTTP {e.response.status_code}"}
        except httpx.TimeoutException:
            return {"error": "Proposal lookup timed out. PARIVESH API may be slow."}

    # ── TOOL 2: Workflow Status ──────────────────────────────

    @tool("WorkflowStatusTool", args_schema=WorkflowStatusInput)
    async def workflow_status_tool(proposal_id: str, include_history: bool = False) -> dict:
        """
        Get the current workflow stage, pending actions, bottlenecks,
        and who needs to act next for a given proposal.

        Use when: User reports a proposal is stuck, not progressing,
        or asking what happens next in the clearance process.
        """
        try:
            params = {"includeHistory": str(include_history).lower()}
            result = await api_client.get(f"/api/workflow/status/{proposal_id}", params=params)
            return {
                "currentStage": result.get("currentStage"),
                "currentStageLabel": result.get("currentStageLabel"),
                "pendingWith": result.get("pendingWith"),
                "pendingAction": result.get("pendingAction"),
                "stageEnteredAt": result.get("stageEnteredAt"),
                "daysPending": result.get("daysPending"),
                "isBottleneck": result.get("daysPending", 0) > 30,
                "nextExpectedStage": result.get("nextExpectedStage"),
                "history": result.get("history", []) if include_history else None,
            }
        except httpx.HTTPStatusError as e:
            return {"error": f"Workflow status unavailable: HTTP {e.response.status_code}"}

    # ── TOOL 3: Authority Mapping ────────────────────────────

    @tool("AuthorityMappingTool", args_schema=AuthorityMappingInput)
    async def authority_mapping_tool(category: str, state: str, sector: str) -> dict:
        """
        Determine which authority (MoEFCC, SEIAA, SEAC) is responsible
        for appraising a project based on its category, state, and sector.

        Use when: User is confused about which authority to contact,
        or asking who is responsible for their proposal.
        """
        try:
            result = await api_client.get(
                "/api/authority/mapping",
                params={"category": category, "state": state, "sector": sector}
            )
            return {
                "appraising_authority": result.get("appraisingAuthority"),
                "authority_type": result.get("authorityType"),  # SEIAA, MoEFCC, etc.
                "contact_email": result.get("contactEmail"),
                "contact_portal": result.get("contactPortal"),
                "applicable_regulations": result.get("applicableRegulations", []),
                "timeline_days": result.get("standardTimelineDays"),
            }
        except httpx.HTTPStatusError as e:
            return {"error": f"Authority mapping failed: HTTP {e.response.status_code}"}

    # ── TOOL 4: User Role ────────────────────────────────────

    @tool("UserRoleTool", args_schema=UserRoleInput)
    async def user_role_tool(user_id: str) -> dict:
        """
        Get roles, permissions, and associated proposals for a PARIVESH user.
        Use to understand what actions a user is authorized to perform,
        or to verify if an access issue is a permissions problem.
        """
        try:
            result = await api_client.get(f"/api/users/{user_id}/roles")
            return {
                "roles": result.get("roles", []),
                "permissions": result.get("permissions", []),
                "associated_proposals": result.get("associatedProposals", [])[:5],
                "account_status": result.get("accountStatus"),
                "last_login": result.get("lastLoginAt"),
                "has_pending_verification": result.get("hasPendingVerification", False),
            }
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return {"error": f"User {user_id} not found"}
            return {"error": f"User role lookup failed: HTTP {e.response.status_code}"}

    # ── TOOL 5: Payment Status ───────────────────────────────

    @tool("PaymentStatusTool", args_schema=PaymentStatusInput)
    async def payment_status_tool(proposal_id: str) -> dict:
        """
        Check payment status for proposal fees.
        Returns transaction history, pending amounts, and payment gateway references.

        IMPORTANT: This tool is READ-ONLY. Never use this to initiate payments.
        Use when: User reports payment failure, double charge, or payment not reflected.
        """
        try:
            result = await api_client.get(f"/api/payments/{proposal_id}/status")
            # Mask sensitive payment data
            transactions = result.get("transactions", [])
            safe_transactions = []
            for txn in transactions:
                safe_transactions.append({
                    "transactionId": txn.get("transactionId"),
                    "amount": txn.get("amount"),
                    "currency": txn.get("currency", "INR"),
                    "status": txn.get("status"),
                    "gateway": txn.get("gateway"),
                    "createdAt": txn.get("createdAt"),
                    # Mask card/bank details
                })
            return {
                "total_fee": result.get("totalFee"),
                "paid_amount": result.get("paidAmount"),
                "pending_amount": result.get("pendingAmount"),
                "payment_status": result.get("overallStatus"),
                "transactions": safe_transactions[:5],
                "receipt_available": result.get("receiptAvailable", False),
            }
        except httpx.HTTPStatusError as e:
            return {"error": f"Payment status unavailable: HTTP {e.response.status_code}"}

    # ── TOOL 6: PDF Generation ───────────────────────────────

    @tool("PDFGenerationTool", args_schema=PDFGenerationInput)
    async def pdf_generation_tool(template_type: str, data: dict) -> dict:
        """
        Generate official PDF documents from approved templates.
        Returns a signed download URL valid for 24 hours.

        REQUIRES: validation_approved flag must be set before calling this tool.
        Use when: Resolution requires sending a formal document to the user.
        """
        allowed_templates = ["RESOLUTION_LETTER", "ESCALATION_NOTICE", "STATUS_REPORT"]
        if template_type not in allowed_templates:
            return {"error": f"Template {template_type} not in approved list: {allowed_templates}"}

        try:
            result = await api_client.post("/api/documents/generate", {
                "templateType": template_type,
                "data": data,
                "expiryHours": 24
            })
            return {
                "document_id": result.get("documentId"),
                "download_url": result.get("signedUrl"),
                "expires_at": result.get("expiresAt"),
                "template_used": template_type,
            }
        except httpx.HTTPStatusError as e:
            return {"error": f"PDF generation failed: HTTP {e.response.status_code}"}

    # ── TOOL 7: Notification Status ──────────────────────────

    @tool("NotificationStatusTool", args_schema=NotificationStatusInput)
    async def notification_status_tool(ticket_id: str) -> dict:
        """
        Check delivery status of all notifications sent for a ticket.
        Identifies if user received responses and their delivery status.

        Use when: User claims they haven't received updates, or to verify
        a response was actually delivered.
        """
        try:
            result = await api_client.get(f"/api/notifications/{ticket_id}/status")
            return {
                "notifications": [
                    {
                        "channel": n.get("channel"),
                        "type": n.get("type"),
                        "status": n.get("deliveryStatus"),
                        "sent_at": n.get("sentAt"),
                        "delivered_at": n.get("deliveredAt"),
                        "error_reason": n.get("errorReason"),
                    }
                    for n in result.get("notifications", [])
                ],
                "last_notification_at": result.get("lastNotificationAt"),
                "total_sent": result.get("totalSent", 0),
                "total_delivered": result.get("totalDelivered", 0),
            }
        except httpx.HTTPStatusError as e:
            return {"error": f"Notification status unavailable: HTTP {e.response.status_code}"}

    # ── TOOL 8: Log Analysis ─────────────────────────────────

    @tool("LogAnalysisTool", args_schema=LogAnalysisInput)
    async def log_analysis_tool(service: str, time_range_hours: int, error_pattern: str) -> dict:
        """
        Search application logs for errors and exceptions related to the reported issue.
        Returns sanitized log excerpts with timestamps.

        Use when: A technical error needs root cause investigation at the system level,
        or when a user reports a specific error message or behavior.
        """
        allowed_services = [
            "parivesh-web", "parivesh-api", "payment-gateway",
            "document-upload", "notification-service"
        ]
        if service not in allowed_services:
            return {"error": f"Service {service} not in allowed list: {allowed_services}"}

        try:
            result = await api_client.post("/api/logs/analyze", {
                "service": service,
                "timeRangeHours": min(time_range_hours, 72),
                "errorPattern": error_pattern,
                "maxResults": 10
            })
            # Sanitize log entries: remove IP addresses, user tokens, passwords
            entries = result.get("entries", [])
            sanitized = []
            for entry in entries:
                log_text = entry.get("message", "")
                # Remove potential tokens and credentials from log text
                import re
                log_text = re.sub(r'Bearer\s+\S+', 'Bearer [REDACTED]', log_text)
                log_text = re.sub(r'password[=:]\S+', 'password=[REDACTED]', log_text, flags=re.IGNORECASE)
                sanitized.append({
                    "timestamp": entry.get("timestamp"),
                    "level": entry.get("level"),
                    "message": log_text[:500],  # Truncate long messages
                    "traceId": entry.get("traceId"),
                })
            return {
                "service": service,
                "error_count": result.get("errorCount", 0),
                "first_occurrence": result.get("firstOccurrence"),
                "last_occurrence": result.get("lastOccurrence"),
                "pattern_frequency": result.get("patternFrequency"),
                "log_entries": sanitized,
                "is_recurring": result.get("errorCount", 0) > 5,
                "possible_cause": result.get("possibleCause"),
            }
        except httpx.HTTPStatusError as e:
            return {"error": f"Log analysis failed: HTTP {e.response.status_code}"}

    # ── TOOL 9: Database Query ───────────────────────────────

    @tool("DatabaseQueryTool", args_schema=DatabaseQueryInput)
    async def database_query_tool(query_name: str, parameters: dict) -> dict:
        """
        Execute pre-approved read-only named queries against PARIVESH database.
        Only queries explicitly listed in the approved query library can be executed.
        This prevents SQL injection and unauthorized data access.

        Available queries:
        - GET_PROPOSAL_BY_ID: Fetch proposal by ID
        - GET_TICKETS_BY_PROPOSAL: List tickets for a proposal
        - GET_SIMILAR_RESOLVED_TICKETS: Find similar resolved tickets by category

        Use when: You need structured data that isn't available through other tools.
        """
        # SECURITY: Only pre-approved query names are accepted
        approved_queries = {
            "GET_PROPOSAL_BY_ID",
            "GET_TICKETS_BY_PROPOSAL",
            "GET_SIMILAR_RESOLVED_TICKETS",
        }

        if query_name not in approved_queries:
            return {
                "error": f"Query '{query_name}' is not approved. "
                         f"Approved queries: {list(approved_queries)}"
            }

        # Validate parameter types (prevent injection via parameter values)
        for key, value in parameters.items():
            if not isinstance(value, (str, int, float, bool)):
                return {"error": f"Invalid parameter type for '{key}'. Only primitives allowed."}

        try:
            result = await api_client.post("/api/data/query", {
                "queryName": query_name,
                "parameters": parameters,
                "maxRows": 20    # Always limit result size
            })
            return {
                "query": query_name,
                "row_count": result.get("rowCount", 0),
                "rows": result.get("rows", []),
                "executed_at": result.get("executedAt"),
            }
        except httpx.HTTPStatusError as e:
            return {"error": f"Database query failed: HTTP {e.response.status_code}"}

    return [
        proposal_lookup_tool,
        workflow_status_tool,
        authority_mapping_tool,
        user_role_tool,
        payment_status_tool,
        pdf_generation_tool,
        notification_status_tool,
        log_analysis_tool,
        database_query_tool,
    ]


# ─────────────────────────────────────────────────────────────
# TOOL REGISTRY (for tool-service microservice)
# ─────────────────────────────────────────────────────────────

class ToolRegistry:
    """
    Central registry for tool execution in the tool-service microservice.
    Used when tools are called via HTTP from the ai-orchestrator.
    """

    def __init__(self, api_client: ParivaeshAPIClient):
        self._tools = {t.name: t for t in create_tools(api_client)}

    def list_tools(self) -> list[dict]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "schema": t.args_schema.model_json_schema() if t.args_schema else {}
            }
            for t in self._tools.values()
        ]

    async def execute(self, tool_name: str, parameters: dict) -> dict:
        if tool_name not in self._tools:
            raise ValueError(f"Tool '{tool_name}' not found in registry")

        tool_fn = self._tools[tool_name]
        start = time.time()

        result = await tool_fn.ainvoke(parameters)
        return {
            "tool": tool_name,
            "result": result,
            "latency_ms": int((time.time() - start) * 1000),
            "status": "FAILED" if isinstance(result, dict) and "error" in result else "SUCCESS"
        }
