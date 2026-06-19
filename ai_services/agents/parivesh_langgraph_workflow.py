"""
PARIVESH AI Support Agent - Complete LangGraph workflow blueprint.

This module provides a production-oriented code structure for:
1) Issue intake
2) Entity extraction
3) Historical ticket retrieval (RAG)
4) Probable RCA inference
5) Tool selection
6) Tool execution
7) RCA re-evaluation
8) Resolution generation
9) Resolution decision (auto/suggest/escalate)
10) User response generation
"""

from __future__ import annotations

import asyncio
import json
import math
import random
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Awaitable, Callable, Literal, Protocol, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Decision thresholds
# ---------------------------------------------------------------------------

AUTO_RESOLVE_THRESHOLD = 0.85
SUGGEST_RESOLUTION_THRESHOLD = 0.60


# ---------------------------------------------------------------------------
# Domain models
# ---------------------------------------------------------------------------


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ResolutionMode(str, Enum):
    AUTO_RESOLVE = "AUTO_RESOLVE"
    SUGGEST_RESOLUTION = "SUGGEST_RESOLUTION"
    ESCALATE = "ESCALATE"


class SupportIssue(BaseModel):
    ticket_id: str
    title: str
    description: str
    channel: Literal["WHATSAPP", "HELPDESK", "EMAIL", "API"] = "API"
    user_id: str | None = None
    user_language: str = "en"
    created_at_epoch_ms: int | None = None


class ExtractedIssueContext(BaseModel):
    proposal_number: str | None = None
    user_type: str | None = None
    module: str | None = None
    issue_category: str | None = None
    severity: Severity = Severity.MEDIUM
    extraction_confidence: float = 0.0
    missing_fields: list[str] = Field(default_factory=list)


class RAGTicketHit(BaseModel):
    ticket_id: str
    summary: str
    resolution_summary: str | None = None
    rca_summary: str | None = None
    similarity_score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class RCAHypothesis(BaseModel):
    probable_rca: str
    confidence: float = 0.0
    evidence: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    affected_components: list[str] = Field(default_factory=list)


class ToolRequest(BaseModel):
    name: str
    purpose: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolExecutionResult(BaseModel):
    tool_name: str
    success: bool
    latency_ms: int
    output: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class ResolutionDraft(BaseModel):
    summary: str
    detailed_steps: list[str] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    references: list[str] = Field(default_factory=list)
    safety_notes: list[str] = Field(default_factory=list)
    confidence: float = 0.0


class DecisionPayload(BaseModel):
    mode: ResolutionMode
    confidence: float
    reason: str
    escalation_team: str | None = None
    sla_minutes: int | None = None


class UserResponse(BaseModel):
    title: str
    body: str
    mode: ResolutionMode
    next_steps: list[str] = Field(default_factory=list)


class ErrorRecord(BaseModel):
    node: str
    code: str
    message: str
    is_retriable: bool = False
    timestamp_epoch_ms: int


class ScoreBreakdown(BaseModel):
    extraction: float = 0.0
    retrieval: float = 0.0
    rca_pre_tool: float = 0.0
    tool_success: float = 0.0
    rca_post_tool: float = 0.0
    resolution_quality: float = 0.0
    risk_penalty: float = 0.0
    final_score: float = 0.0


class GraphAuditEvent(BaseModel):
    node: str
    action: str
    details: str
    latency_ms: int
    timestamp_epoch_ms: int


class SupportAgentState(TypedDict):
    run_id: str
    issue: dict[str, Any]
    extracted: dict[str, Any] | None
    rag_hits: list[dict[str, Any]]
    rca_pre: dict[str, Any] | None
    selected_tools: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    rca_post: dict[str, Any] | None
    resolution: dict[str, Any] | None
    decision: dict[str, Any] | None
    user_response: dict[str, Any] | None
    score_breakdown: dict[str, Any]
    confidence_score: float
    retry_counters: dict[str, int]
    error_records: list[dict[str, Any]]
    audit_trail: list[dict[str, Any]]
    current_step: str


# ---------------------------------------------------------------------------
# External dependency protocols
# ---------------------------------------------------------------------------


class RAGRetriever(Protocol):
    async def search_tickets(self, query: str, top_k: int) -> list[dict[str, Any]]:
        ...


class ToolExecutor(Protocol):
    async def execute(self, tool_name: str, parameters: dict[str, Any]) -> dict[str, Any]:
        ...


# ---------------------------------------------------------------------------
# Tool definitions (catalog + metadata)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    required_inputs: tuple[str, ...]
    read_only: bool = True
    default_timeout_seconds: int = 8
    retriable: bool = True


TOOL_CATALOG: dict[str, ToolDefinition] = {
    "ProposalLookupTool": ToolDefinition(
        name="ProposalLookupTool",
        description="Fetch proposal metadata and current status by proposal number.",
        required_inputs=("proposal_number",),
    ),
    "WorkflowStatusTool": ToolDefinition(
        name="WorkflowStatusTool",
        description="Retrieve workflow stage, pending actor, and stage timestamps.",
        required_inputs=("proposal_number",),
    ),
    "UserRoleTool": ToolDefinition(
        name="UserRoleTool",
        description="Validate user role and permissions for requested operation.",
        required_inputs=("user_id",),
    ),
    "PaymentStatusTool": ToolDefinition(
        name="PaymentStatusTool",
        description="Check fee/payment status for a proposal.",
        required_inputs=("proposal_number",),
    ),
    "NotificationStatusTool": ToolDefinition(
        name="NotificationStatusTool",
        description="Inspect outbound notification delivery status for ticket.",
        required_inputs=("ticket_id",),
    ),
    "LogAnalysisTool": ToolDefinition(
        name="LogAnalysisTool",
        description="Search sanitized service logs for relevant technical errors.",
        required_inputs=("service", "pattern"),
    ),
    "DatabaseQueryTool": ToolDefinition(
        name="DatabaseQueryTool",
        description="Run pre-approved read-only query templates.",
        required_inputs=("query_name", "parameters"),
    ),
}


# ---------------------------------------------------------------------------
# Prompt library
# ---------------------------------------------------------------------------


PROMPT_EXTRACT = """
You are a PARIVESH support triage specialist.

Extract these fields from the issue:
- proposal_number
- user_type
- module
- issue_category
- severity (CRITICAL/HIGH/MEDIUM/LOW)

Return strictly valid JSON with this schema:
{
  "proposal_number": "string|null",
  "user_type": "string|null",
  "module": "string|null",
  "issue_category": "string|null",
  "severity": "CRITICAL|HIGH|MEDIUM|LOW",
  "extraction_confidence": 0.0,
  "missing_fields": ["field_name"]
}

Rules:
- Keep extraction conservative when data is ambiguous.
- If proposal format is unclear, set proposal_number to null.
- Confidence must be in range [0,1].
""".strip()


PROMPT_RCA_PRE = """
You are a PARIVESH incident analyst.

Given the extracted context and historical tickets from RAG, infer the most probable root cause.
Return strictly valid JSON with this schema:
{
  "probable_rca": "string",
  "confidence": 0.0,
  "evidence": ["string"],
  "assumptions": ["string"],
  "affected_components": ["string"]
}

Use historical evidence where possible. If evidence is weak, lower confidence.
""".strip()


PROMPT_SELECT_TOOLS = """
You are selecting the minimum safe tool set for support investigation.

Use only available tools:
{tool_names}

Return strictly valid JSON:
{
  "tools": [
    {
      "name": "ToolName",
      "purpose": "why this tool is needed",
      "arguments": {"k": "v"}
    }
  ]
}

Rules:
- Prefer read-only tools.
- Keep calls minimal and directly tied to RCA uncertainty.
- If no tools needed, return an empty list.
""".strip()


PROMPT_RCA_POST = """
You are re-evaluating the root cause after tool execution.

Return strictly valid JSON with schema:
{
  "probable_rca": "string",
  "confidence": 0.0,
  "evidence": ["string"],
  "assumptions": ["string"],
  "affected_components": ["string"]
}

Incorporate tool evidence. If tool evidence contradicts prior RCA, revise RCA.
""".strip()


PROMPT_RESOLUTION = """
You are a PARIVESH support resolution specialist.

Generate a practical and policy-safe resolution from final RCA + tool outputs.
Return strictly valid JSON:
{
  "summary": "string",
  "detailed_steps": ["string"],
  "recommended_actions": ["string"],
  "references": ["string"],
  "safety_notes": ["string"],
  "confidence": 0.0
}

Rules:
- Do not provide unsafe system internals.
- Keep user-facing steps concise and executable.
""".strip()


PROMPT_USER_RESPONSE = """
You are PARIVESH Support AI.

Produce user-facing response in a clear and respectful tone.
Return strictly valid JSON:
{
  "title": "string",
  "body": "string",
  "next_steps": ["string"]
}

Adapt tone to resolution mode: AUTO_RESOLVE, SUGGEST_RESOLUTION, ESCALATE.
Never expose internal RCA assumptions directly.
""".strip()


# ---------------------------------------------------------------------------
# Utility functions: retries, parsing, scoring, escalation
# ---------------------------------------------------------------------------


def _now_ms() -> int:
    return int(time.time() * 1000)


def _safe_float(value: Any, fallback: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


async def retry_async(
    fn: Callable[[], Awaitable[Any]],
    max_attempts: int,
    base_delay_seconds: float,
    retry_on: tuple[type[Exception], ...],
) -> Any:
    attempt = 1
    while True:
        try:
            return await fn()
        except retry_on:
            if attempt >= max_attempts:
                raise
            jitter = random.uniform(0.0, 0.2)
            await asyncio.sleep(base_delay_seconds * (2 ** (attempt - 1)) + jitter)
            attempt += 1


def safe_json_loads(raw_content: str) -> dict[str, Any]:
    text = raw_content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text.replace("json", "", 1).strip()
    return json.loads(text)


def _append_audit(state: SupportAgentState, event: GraphAuditEvent) -> None:
    state["audit_trail"].append(event.model_dump())


def _append_error(
    state: SupportAgentState,
    node: str,
    code: str,
    message: str,
    is_retriable: bool,
) -> None:
    state["error_records"].append(
        ErrorRecord(
            node=node,
            code=code,
            message=message,
            is_retriable=is_retriable,
            timestamp_epoch_ms=_now_ms(),
        ).model_dump()
    )


def calculate_confidence_score(state: SupportAgentState) -> ScoreBreakdown:
    extracted = ExtractedIssueContext(**(state.get("extracted") or {})) if state.get("extracted") else None
    rca_pre = RCAHypothesis(**(state.get("rca_pre") or {})) if state.get("rca_pre") else None
    rca_post = RCAHypothesis(**(state.get("rca_post") or {})) if state.get("rca_post") else None
    resolution = ResolutionDraft(**(state.get("resolution") or {})) if state.get("resolution") else None

    rag_hits = [RAGTicketHit(**h) for h in state.get("rag_hits", [])]
    retrieval = 0.0
    if rag_hits:
        top_scores = sorted([_clamp01(h.similarity_score) for h in rag_hits], reverse=True)[:3]
        retrieval = sum(top_scores) / len(top_scores)

    tool_results = [ToolExecutionResult(**r) for r in state.get("tool_results", [])]
    if tool_results:
        tool_success = sum(1 for r in tool_results if r.success) / len(tool_results)
    else:
        tool_success = 0.6

    extraction_score = _clamp01(extracted.extraction_confidence) if extracted else 0.0
    rca_pre_score = _clamp01(rca_pre.confidence) if rca_pre else 0.0
    rca_post_score = _clamp01(rca_post.confidence) if rca_post else rca_pre_score
    resolution_score = _clamp01(resolution.confidence) if resolution else 0.0

    risk_penalty = 0.0
    if extracted and extracted.severity == Severity.CRITICAL:
        risk_penalty += 0.08
    if any(not r.success for r in tool_results):
        risk_penalty += 0.05
    if extracted and len(extracted.missing_fields) >= 2:
        risk_penalty += 0.05

    weighted = (
        0.15 * extraction_score
        + 0.15 * retrieval
        + 0.15 * rca_pre_score
        + 0.20 * tool_success
        + 0.20 * rca_post_score
        + 0.15 * resolution_score
    )
    final_score = _clamp01(weighted - risk_penalty)

    return ScoreBreakdown(
        extraction=extraction_score,
        retrieval=retrieval,
        rca_pre_tool=rca_pre_score,
        tool_success=tool_success,
        rca_post_tool=rca_post_score,
        resolution_quality=resolution_score,
        risk_penalty=risk_penalty,
        final_score=final_score,
    )


def compute_escalation(
    extracted: ExtractedIssueContext | None,
    score: ScoreBreakdown,
    tool_results: list[ToolExecutionResult],
    hard_failures: int,
) -> DecisionPayload:
    severity = extracted.severity if extracted else Severity.MEDIUM

    if severity == Severity.CRITICAL and score.final_score < 0.90:
        return DecisionPayload(
            mode=ResolutionMode.ESCALATE,
            confidence=score.final_score,
            reason="Critical severity requires human oversight unless near-certain.",
            escalation_team="L2_INCIDENT_RESPONSE",
            sla_minutes=15,
        )

    if hard_failures >= 2:
        return DecisionPayload(
            mode=ResolutionMode.ESCALATE,
            confidence=score.final_score,
            reason="Multiple execution failures prevented reliable automated resolution.",
            escalation_team="SUPPORT_PLATFORM",
            sla_minutes=30,
        )

    if score.final_score >= AUTO_RESOLVE_THRESHOLD:
        return DecisionPayload(
            mode=ResolutionMode.AUTO_RESOLVE,
            confidence=score.final_score,
            reason="High confidence and acceptable operational risk.",
        )

    if score.final_score >= SUGGEST_RESOLUTION_THRESHOLD:
        return DecisionPayload(
            mode=ResolutionMode.SUGGEST_RESOLUTION,
            confidence=score.final_score,
            reason="Medium confidence; recommend human-in-the-loop approval.",
            escalation_team="L1_SUPPORT",
            sla_minutes=120,
        )

    return DecisionPayload(
        mode=ResolutionMode.ESCALATE,
        confidence=score.final_score,
        reason="Low confidence; escalation required.",
        escalation_team="L2_DOMAIN_EXPERT",
        sla_minutes=60,
    )


# ---------------------------------------------------------------------------
# LLM helper
# ---------------------------------------------------------------------------


async def invoke_json_llm(
    llm: ChatGoogleGenerativeAI,
    system_prompt: str,
    user_payload: str,
    *,
    max_attempts: int = 3,
) -> dict[str, Any]:
    async def _call() -> dict[str, Any]:
        response = await llm.ainvoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_payload),
            ]
        )
        content = response.content if isinstance(response.content, str) else json.dumps(response.content)
        return safe_json_loads(content)

    return await retry_async(
        fn=_call,
        max_attempts=max_attempts,
        base_delay_seconds=0.4,
        retry_on=(json.JSONDecodeError, ValueError, RuntimeError),
    )


# ---------------------------------------------------------------------------
# Node implementations (10-step flow)
# ---------------------------------------------------------------------------


class PariveshSupportWorkflow:
    def __init__(
        self,
        *,
        llm: ChatGoogleGenerativeAI,
        rag_retriever: RAGRetriever,
        tool_executor: ToolExecutor,
    ) -> None:
        self.llm = llm
        self.rag_retriever = rag_retriever
        self.tool_executor = tool_executor

    async def accept_support_issue(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "accept_support_issue"
        try:
            _ = SupportIssue(**state["issue"])
            _append_audit(
                state,
                GraphAuditEvent(
                    node="accept_support_issue",
                    action="validated_input",
                    details="Support issue payload accepted.",
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
            return state
        except Exception as exc:  # broad by design to keep workflow alive
            _append_error(state, "accept_support_issue", "INVALID_INPUT", str(exc), False)
            _append_audit(
                state,
                GraphAuditEvent(
                    node="accept_support_issue",
                    action="validation_failed",
                    details=str(exc),
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
            return state

    async def extract_entities(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "extract_entities"
        issue = SupportIssue(**state["issue"])

        payload = (
            f"Ticket ID: {issue.ticket_id}\n"
            f"Title: {issue.title}\n"
            f"Description: {issue.description}\n"
            f"User Language: {issue.user_language}\n"
        )

        try:
            data = await invoke_json_llm(self.llm, PROMPT_EXTRACT, payload)
            extracted = ExtractedIssueContext(**data)
            state["extracted"] = extracted.model_dump()
            _append_audit(
                state,
                GraphAuditEvent(
                    node="extract_entities",
                    action="entities_extracted",
                    details=(
                        f"proposal={extracted.proposal_number}, module={extracted.module}, "
                        f"category={extracted.issue_category}, severity={extracted.severity}"
                    ),
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
        except Exception as exc:
            _append_error(state, "extract_entities", "EXTRACTION_FAILED", str(exc), True)
            fallback = ExtractedIssueContext(
                severity=Severity.HIGH,
                extraction_confidence=0.2,
                missing_fields=["proposal_number", "user_type", "module", "issue_category"],
            )
            state["extracted"] = fallback.model_dump()

        return state

    async def search_historical_tickets(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "search_historical_tickets"

        extracted = ExtractedIssueContext(**(state.get("extracted") or {}))
        issue = SupportIssue(**state["issue"])

        query_parts = [
            issue.title,
            issue.description,
            extracted.module or "",
            extracted.issue_category or "",
            extracted.proposal_number or "",
        ]
        query = " ".join(p for p in query_parts if p).strip()

        async def _search() -> list[dict[str, Any]]:
            return await self.rag_retriever.search_tickets(query=query, top_k=6)

        try:
            hits = await retry_async(
                fn=_search,
                max_attempts=3,
                base_delay_seconds=0.5,
                retry_on=(TimeoutError, ConnectionError),
            )
            normalized_hits = [RAGTicketHit(**h).model_dump() for h in hits]
            state["rag_hits"] = normalized_hits
            _append_audit(
                state,
                GraphAuditEvent(
                    node="search_historical_tickets",
                    action="rag_retrieval_completed",
                    details=f"hits={len(normalized_hits)}",
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
        except Exception as exc:
            _append_error(state, "search_historical_tickets", "RAG_FAILED", str(exc), True)
            state["rag_hits"] = []

        return state

    async def determine_probable_rca(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "determine_probable_rca"

        extracted = state.get("extracted") or {}
        rag_hits = state.get("rag_hits") or []
        issue = state["issue"]

        payload = json.dumps(
            {
                "issue": issue,
                "extracted": extracted,
                "rag_hits": rag_hits,
            },
            ensure_ascii=True,
            indent=2,
        )

        try:
            data = await invoke_json_llm(self.llm, PROMPT_RCA_PRE, payload)
            rca = RCAHypothesis(**data)
            state["rca_pre"] = rca.model_dump()
            _append_audit(
                state,
                GraphAuditEvent(
                    node="determine_probable_rca",
                    action="rca_prepared",
                    details=f"confidence={rca.confidence:.2f}",
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
        except Exception as exc:
            _append_error(state, "determine_probable_rca", "RCA_PRE_FAILED", str(exc), True)
            state["rca_pre"] = RCAHypothesis(
                probable_rca="Insufficient evidence to determine reliable RCA.",
                confidence=0.25,
                evidence=["LLM RCA generation failed."],
            ).model_dump()

        return state

    async def select_required_tools(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "select_required_tools"

        issue = state["issue"]
        extracted = state.get("extracted") or {}
        rca_pre = state.get("rca_pre") or {}

        payload = json.dumps(
            {
                "issue": issue,
                "extracted": extracted,
                "rca_pre": rca_pre,
                "available_tools": list(TOOL_CATALOG.keys()),
            },
            ensure_ascii=True,
            indent=2,
        )

        try:
            data = await invoke_json_llm(
                self.llm,
                PROMPT_SELECT_TOOLS.format(tool_names=", ".join(TOOL_CATALOG.keys())),
                payload,
            )
            requested = [ToolRequest(**t).model_dump() for t in data.get("tools", [])]

            # Guardrail: keep only known tools and cap count for cost/latency control.
            filtered = [t for t in requested if t["name"] in TOOL_CATALOG][:4]
            state["selected_tools"] = filtered
            _append_audit(
                state,
                GraphAuditEvent(
                    node="select_required_tools",
                    action="tools_selected",
                    details=f"count={len(filtered)}",
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
        except Exception as exc:
            _append_error(state, "select_required_tools", "TOOL_SELECT_FAILED", str(exc), True)
            state["selected_tools"] = []

        return state

    async def execute_tools(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "execute_tools"

        issue = SupportIssue(**state["issue"])
        extracted = ExtractedIssueContext(**(state.get("extracted") or {}))
        selected = [ToolRequest(**t) for t in state.get("selected_tools", [])]

        results: list[ToolExecutionResult] = []

        for request in selected:
            tool_meta = TOOL_CATALOG.get(request.name)
            if not tool_meta:
                results.append(
                    ToolExecutionResult(
                        tool_name=request.name,
                        success=False,
                        latency_ms=0,
                        error="Tool not in catalog.",
                    )
                )
                continue

            args = dict(request.arguments)
            args.setdefault("ticket_id", issue.ticket_id)
            args.setdefault("user_id", issue.user_id)
            args.setdefault("proposal_number", extracted.proposal_number)

            missing_required = [k for k in tool_meta.required_inputs if not args.get(k)]
            if missing_required:
                results.append(
                    ToolExecutionResult(
                        tool_name=request.name,
                        success=False,
                        latency_ms=0,
                        error=f"Missing required inputs: {missing_required}",
                    )
                )
                continue

            call_start = _now_ms()

            async def _run_tool() -> dict[str, Any]:
                try:
                    return await asyncio.wait_for(
                        self.tool_executor.execute(request.name, args),
                        timeout=tool_meta.default_timeout_seconds,
                    )
                except asyncio.TimeoutError as timeout_exc:
                    raise TimeoutError(str(timeout_exc))

            try:
                output = await retry_async(
                    fn=_run_tool,
                    max_attempts=3 if tool_meta.retriable else 1,
                    base_delay_seconds=0.4,
                    retry_on=(TimeoutError, ConnectionError),
                )
                results.append(
                    ToolExecutionResult(
                        tool_name=request.name,
                        success=True,
                        latency_ms=_now_ms() - call_start,
                        output=output,
                    )
                )
            except Exception as exc:
                results.append(
                    ToolExecutionResult(
                        tool_name=request.name,
                        success=False,
                        latency_ms=_now_ms() - call_start,
                        error=str(exc),
                    )
                )
                _append_error(state, "execute_tools", "TOOL_EXEC_FAILED", f"{request.name}: {exc}", True)

        state["tool_results"] = [r.model_dump() for r in results]
        _append_audit(
            state,
            GraphAuditEvent(
                node="execute_tools",
                action="tool_execution_complete",
                details=(
                    f"total={len(results)}, success={sum(1 for r in results if r.success)}, "
                    f"failed={sum(1 for r in results if not r.success)}"
                ),
                latency_ms=_now_ms() - start,
                timestamp_epoch_ms=_now_ms(),
            ),
        )
        return state

    async def reevaluate_rca(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "reevaluate_rca"

        payload = json.dumps(
            {
                "issue": state["issue"],
                "rca_pre": state.get("rca_pre"),
                "tool_results": state.get("tool_results", []),
            },
            ensure_ascii=True,
            indent=2,
        )

        try:
            data = await invoke_json_llm(self.llm, PROMPT_RCA_POST, payload)
            rca = RCAHypothesis(**data)
            state["rca_post"] = rca.model_dump()
            _append_audit(
                state,
                GraphAuditEvent(
                    node="reevaluate_rca",
                    action="rca_updated",
                    details=f"confidence={rca.confidence:.2f}",
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
        except Exception as exc:
            _append_error(state, "reevaluate_rca", "RCA_POST_FAILED", str(exc), True)
            # Fallback to pre-tool RCA if re-eval fails.
            state["rca_post"] = state.get("rca_pre")

        return state

    async def generate_resolution(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "generate_resolution"

        payload = json.dumps(
            {
                "issue": state["issue"],
                "extracted": state.get("extracted"),
                "rca_final": state.get("rca_post") or state.get("rca_pre"),
                "tool_results": state.get("tool_results", []),
            },
            ensure_ascii=True,
            indent=2,
        )

        try:
            data = await invoke_json_llm(self.llm, PROMPT_RESOLUTION, payload)
            resolution = ResolutionDraft(**data)
            state["resolution"] = resolution.model_dump()
            _append_audit(
                state,
                GraphAuditEvent(
                    node="generate_resolution",
                    action="resolution_generated",
                    details=f"confidence={resolution.confidence:.2f}",
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
        except Exception as exc:
            _append_error(state, "generate_resolution", "RESOLUTION_FAILED", str(exc), True)
            state["resolution"] = ResolutionDraft(
                summary="Unable to generate complete automated resolution.",
                detailed_steps=["Please route this ticket for human review."],
                recommended_actions=["Escalate with all collected investigation context."],
                confidence=0.2,
            ).model_dump()

        return state

    async def decide_resolution_mode(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "decide_resolution_mode"

        score = calculate_confidence_score(state)
        hard_failures = sum(1 for e in state.get("error_records", []) if not e.get("is_retriable", False))
        tool_results = [ToolExecutionResult(**r) for r in state.get("tool_results", [])]
        extracted = ExtractedIssueContext(**(state.get("extracted") or {})) if state.get("extracted") else None

        decision = compute_escalation(
            extracted=extracted,
            score=score,
            tool_results=tool_results,
            hard_failures=hard_failures,
        )

        state["score_breakdown"] = score.model_dump()
        state["confidence_score"] = score.final_score
        state["decision"] = decision.model_dump()

        _append_audit(
            state,
            GraphAuditEvent(
                node="decide_resolution_mode",
                action="decision_made",
                details=f"mode={decision.mode}, score={score.final_score:.3f}",
                latency_ms=_now_ms() - start,
                timestamp_epoch_ms=_now_ms(),
            ),
        )
        return state

    async def generate_user_response(self, state: SupportAgentState) -> SupportAgentState:
        start = _now_ms()
        state["current_step"] = "generate_user_response"

        decision = DecisionPayload(**(state.get("decision") or {}))
        resolution = state.get("resolution") or {}
        issue = state.get("issue") or {}

        payload = json.dumps(
            {
                "mode": decision.mode,
                "reason": decision.reason,
                "resolution": resolution,
                "issue": {
                    "ticket_id": issue.get("ticket_id"),
                    "language": issue.get("user_language", "en"),
                },
            },
            ensure_ascii=True,
            indent=2,
        )

        try:
            data = await invoke_json_llm(self.llm, PROMPT_USER_RESPONSE, payload)
            response = UserResponse(
                title=data.get("title", "PARIVESH Support Update"),
                body=data.get("body", "Your request has been processed."),
                mode=decision.mode,
                next_steps=data.get("next_steps", []),
            )
            state["user_response"] = response.model_dump()
            _append_audit(
                state,
                GraphAuditEvent(
                    node="generate_user_response",
                    action="response_created",
                    details=f"mode={decision.mode}",
                    latency_ms=_now_ms() - start,
                    timestamp_epoch_ms=_now_ms(),
                ),
            )
        except Exception as exc:
            _append_error(state, "generate_user_response", "RESPONSE_FAILED", str(exc), True)
            state["user_response"] = UserResponse(
                title="PARIVESH Support Update",
                body="We have reviewed your issue and forwarded it to the support team.",
                mode=decision.mode,
                next_steps=["You will receive an update soon."],
            ).model_dump()

        return state


# ---------------------------------------------------------------------------
# Routing and graph builder
# ---------------------------------------------------------------------------


def route_after_decision(state: SupportAgentState) -> Literal[
    "auto_resolve_terminal", "suggest_resolution_terminal", "escalate_terminal"
]:
    decision = DecisionPayload(**(state.get("decision") or {}))
    if decision.mode == ResolutionMode.AUTO_RESOLVE:
        return "auto_resolve_terminal"
    if decision.mode == ResolutionMode.SUGGEST_RESOLUTION:
        return "suggest_resolution_terminal"
    return "escalate_terminal"


async def auto_resolve_terminal(state: SupportAgentState) -> SupportAgentState:
    _append_audit(
        state,
        GraphAuditEvent(
            node="auto_resolve_terminal",
            action="terminal",
            details="Ticket marked for automated closure.",
            latency_ms=0,
            timestamp_epoch_ms=_now_ms(),
        ),
    )
    return state


async def suggest_resolution_terminal(state: SupportAgentState) -> SupportAgentState:
    _append_audit(
        state,
        GraphAuditEvent(
            node="suggest_resolution_terminal",
            action="terminal",
            details="Ticket routed for human approval with AI recommendation.",
            latency_ms=0,
            timestamp_epoch_ms=_now_ms(),
        ),
    )
    return state


async def escalate_terminal(state: SupportAgentState) -> SupportAgentState:
    _append_audit(
        state,
        GraphAuditEvent(
            node="escalate_terminal",
            action="terminal",
            details="Ticket escalated to human support team.",
            latency_ms=0,
            timestamp_epoch_ms=_now_ms(),
        ),
    )
    return state


def build_parivesh_support_graph(
    *,
    llm: ChatGoogleGenerativeAI,
    rag_retriever: RAGRetriever,
    tool_executor: ToolExecutor,
) -> Any:
    """
    Build a complete LangGraph workflow for PARIVESH AI Support Agent.

    Node map (aligned to requested flow):
    1. accept_support_issue
    2. extract_entities
    3. search_historical_tickets
    4. determine_probable_rca
    5. select_required_tools
    6. execute_tools
    7. reevaluate_rca
    8. generate_resolution
    9. decide_resolution_mode
    10. generate_user_response
    """

    workflow = PariveshSupportWorkflow(
        llm=llm,
        rag_retriever=rag_retriever,
        tool_executor=tool_executor,
    )

    graph = StateGraph(SupportAgentState)

    graph.add_node("accept_support_issue", workflow.accept_support_issue)
    graph.add_node("extract_entities", workflow.extract_entities)
    graph.add_node("search_historical_tickets", workflow.search_historical_tickets)
    graph.add_node("determine_probable_rca", workflow.determine_probable_rca)
    graph.add_node("select_required_tools", workflow.select_required_tools)
    graph.add_node("execute_tools", workflow.execute_tools)
    graph.add_node("reevaluate_rca", workflow.reevaluate_rca)
    graph.add_node("generate_resolution", workflow.generate_resolution)
    graph.add_node("decide_resolution_mode", workflow.decide_resolution_mode)
    graph.add_node("generate_user_response", workflow.generate_user_response)

    graph.add_node("auto_resolve_terminal", auto_resolve_terminal)
    graph.add_node("suggest_resolution_terminal", suggest_resolution_terminal)
    graph.add_node("escalate_terminal", escalate_terminal)

    graph.set_entry_point("accept_support_issue")

    graph.add_edge("accept_support_issue", "extract_entities")
    graph.add_edge("extract_entities", "search_historical_tickets")
    graph.add_edge("search_historical_tickets", "determine_probable_rca")
    graph.add_edge("determine_probable_rca", "select_required_tools")
    graph.add_edge("select_required_tools", "execute_tools")
    graph.add_edge("execute_tools", "reevaluate_rca")
    graph.add_edge("reevaluate_rca", "generate_resolution")
    graph.add_edge("generate_resolution", "decide_resolution_mode")
    graph.add_edge("decide_resolution_mode", "generate_user_response")

    graph.add_conditional_edges(
        "generate_user_response",
        route_after_decision,
        {
            "auto_resolve_terminal": "auto_resolve_terminal",
            "suggest_resolution_terminal": "suggest_resolution_terminal",
            "escalate_terminal": "escalate_terminal",
        },
    )

    graph.add_edge("auto_resolve_terminal", END)
    graph.add_edge("suggest_resolution_terminal", END)
    graph.add_edge("escalate_terminal", END)

    return graph.compile()


def create_initial_state(run_id: str, issue: SupportIssue) -> SupportAgentState:
    return SupportAgentState(
        run_id=run_id,
        issue=issue.model_dump(),
        extracted=None,
        rag_hits=[],
        rca_pre=None,
        selected_tools=[],
        tool_results=[],
        rca_post=None,
        resolution=None,
        decision=None,
        user_response=None,
        score_breakdown=ScoreBreakdown().model_dump(),
        confidence_score=0.0,
        retry_counters={},
        error_records=[],
        audit_trail=[],
        current_step="initialized",
    )
