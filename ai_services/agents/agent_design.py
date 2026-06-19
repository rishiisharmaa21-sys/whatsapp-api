"""
PARIVESH AI Support Resolution Platform
Agent Design — Python / LangGraph Implementation
"""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Any, Literal
from uuid import UUID, uuid4

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from pydantic import BaseModel, Field

# ─────────────────────────────────────────────────────────────
# STATE DEFINITION
# ─────────────────────────────────────────────────────────────

from typing import TypedDict, Annotated
import operator


class TicketDTO(BaseModel):
    ticket_id: str
    ticket_number: str
    channel: Literal["WHATSAPP", "HELPDESK", "EMAIL", "API"]
    title: str
    description: str
    user_id: str | None = None
    user_type: str | None = None
    proposal_id: str | None = None
    priority: str = "MEDIUM"
    metadata: dict = Field(default_factory=dict)


class TicketClassification(BaseModel):
    category: str
    sub_category: str
    intent: str
    urgency: str
    entities: dict[str, Any]
    search_keywords: list[str]
    requires_immediate_human: bool = False
    confidence: float


class RCAResult(BaseModel):
    root_cause: str
    causal_chain: list[str]
    affected_components: list[str]
    confidence: float
    required_tools: list[str]
    similar_tickets: list[dict]


class ResolutionPlan(BaseModel):
    steps: list[dict]
    response_message: str
    tools_used: list[str]
    has_unsafe_actions: bool = False
    safe_to_auto_resolve: bool = False


class ValidationResult(BaseModel):
    is_complete: bool
    is_accurate: bool
    is_safe: bool
    confidence: float
    issues: list[str]
    approved_steps: list[int]
    human_review_steps: list[int]


class AuditEntry(BaseModel):
    agent: str
    node: str
    action: str
    result: str
    timestamp: float
    tokens_used: int = 0
    latency_ms: int = 0


class ToolCall(BaseModel):
    tool_name: str
    tool_input: dict
    tool_output: dict | None = None
    status: str = "PENDING"
    latency_ms: int = 0


class AgentState(TypedDict):
    """LangGraph state — passed between all agent nodes."""
    ticket_id: str
    run_id: str
    raw_ticket: dict                        # TicketDTO as dict
    classification: dict | None             # TicketClassification as dict
    rca_result: dict | None                 # RCAResult as dict
    resolution_plan: dict | None            # ResolutionPlan as dict
    validation_result: dict | None          # ValidationResult as dict
    confidence_score: float
    escalation_flag: bool
    tool_calls: Annotated[list[dict], operator.add]
    audit_trail: Annotated[list[dict], operator.add]
    messages: list[dict]
    similar_chunks: list[dict]              # From RAG retrieval


# ─────────────────────────────────────────────────────────────
# BASE AGENT
# ─────────────────────────────────────────────────────────────

class BaseAgent(ABC):
    """Abstract base class for all PARIVESH agents."""

    def __init__(self, llm: ChatGoogleGenerativeAI):
        self.llm = llm
        self.agent_name = self.__class__.__name__

    def _audit(self, node: str, action: str, result: str,
               tokens: int = 0, latency_ms: int = 0) -> dict:
        return AuditEntry(
            agent=self.agent_name,
            node=node,
            action=action,
            result=result,
            timestamp=time.time(),
            tokens_used=tokens,
            latency_ms=latency_ms,
        ).model_dump()

    @abstractmethod
    async def run(self, state: AgentState) -> AgentState:
        """Execute agent logic and return updated state."""
        ...


# ─────────────────────────────────────────────────────────────
# AGENT 1: TICKET ANALYSIS AGENT
# ─────────────────────────────────────────────────────────────

class TicketAnalysisAgent(BaseAgent):

    SYSTEM_PROMPT = """You are a PARIVESH support ticket analyzer.
PARIVESH is India's government environmental clearance platform.

Analyze the ticket and return ONLY valid JSON with this exact schema:
{
  "category": "TECHNICAL|PROCESS|PAYMENT|ACCESS|DATA|GUIDANCE|OTHER",
  "sub_category": "<specific area>",
  "intent": "INFORMATION_REQUEST|BUG_REPORT|ACCESS_ISSUE|DATA_CORRECTION|GUIDANCE|COMPLAINT",
  "urgency": "CRITICAL|HIGH|MEDIUM|LOW",
  "entities": {
    "proposal_id": "<if mentioned>",
    "form_type": "<form name if mentioned>",
    "error_code": "<error code if mentioned>",
    "module": "<PARIVESH module>",
    "feature": "<specific feature>"
  },
  "search_keywords": ["keyword1", "keyword2", "keyword3"],
  "requires_immediate_human": false,
  "confidence": 0.92,
  "language": "en|hi"
}

PARIVESH modules: EC (Environmental Clearance), FC (Forest Clearance), 
CRZ, Wildlife, SEIAA, MoEFCC, Payment Gateway, Document Upload, Forms."""

    async def run(self, state: AgentState) -> AgentState:
        start = time.time()
        ticket = state["raw_ticket"]

        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=f"""
Ticket Title: {ticket['title']}
Description: {ticket['description']}
Channel: {ticket['channel']}
User Type: {ticket.get('user_type', 'UNKNOWN')}
Proposal ID: {ticket.get('proposal_id', 'NOT_PROVIDED')}
Priority (user-stated): {ticket.get('priority', 'MEDIUM')}
""")
        ]

        response = await self.llm.ainvoke(messages)
        latency_ms = int((time.time() - start) * 1000)

        import json
        classification_data = json.loads(response.content)
        classification = TicketClassification(**classification_data)

        audit = self._audit(
            node="analyze_ticket",
            action=f"Classified ticket as {classification.category}/{classification.sub_category}",
            result=f"Confidence: {classification.confidence}",
            tokens=response.usage_metadata.get("total_tokens", 0) if hasattr(response, 'usage_metadata') else 0,
            latency_ms=latency_ms
        )

        return {
            **state,
            "classification": classification.model_dump(),
            "confidence_score": classification.confidence,
            "audit_trail": [audit],
        }


# ─────────────────────────────────────────────────────────────
# AGENT 2: RCA AGENT
# ─────────────────────────────────────────────────────────────

class RCAAgent(BaseAgent):

    SYSTEM_PROMPT = """You are a Root Cause Analysis expert for the PARIVESH system.

Given the ticket classification and similar historical cases, perform RCA.

Return ONLY valid JSON:
{
  "root_cause": "<concise root cause statement>",
  "causal_chain": [
    "Step 1: ...",
    "Step 2: ...",
    "Step 3: ..."
  ],
  "affected_components": ["API", "Database", "UI", "Integration", "Config"],
  "confidence": 0.88,
  "required_tools": ["WorkflowStatusTool", "ProposalLookupTool"],
  "investigation_steps": ["Check proposal status", "Verify user permissions"]
}"""

    def __init__(self, llm: ChatGoogleGenerativeAI, rag_client):
        super().__init__(llm)
        self.rag_client = rag_client

    async def run(self, state: AgentState) -> AgentState:
        start = time.time()
        classification = state["classification"]
        ticket = state["raw_ticket"]

        # Step 1: Vector search for similar tickets and RCA patterns
        search_query = f"{ticket['title']} {ticket['description']}"
        similar_chunks = await self.rag_client.retrieve(
            query=search_query,
            doc_types=["TICKET", "RCA"],
            top_k=5
        )

        # Step 2: Build context from retrieved chunks
        rag_context = "\n\n".join([
            f"[{c['doc_type']}] {c['chunk_text']}"
            for c in similar_chunks
        ])

        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=f"""
Ticket Category: {classification['category']} / {classification['sub_category']}
Intent: {classification['intent']}
Entities: {classification['entities']}

Ticket Description:
{ticket['description']}

Similar Historical Cases:
{rag_context}
""")
        ]

        response = await self.llm.ainvoke(messages)
        latency_ms = int((time.time() - start) * 1000)

        import json
        rca_data = json.loads(response.content)
        rca_result = RCAResult(**rca_data)

        audit = self._audit(
            node="perform_rca",
            action=f"RCA completed. Root cause: {rca_result.root_cause[:80]}",
            result=f"Confidence: {rca_result.confidence}, Tools needed: {rca_result.required_tools}",
            latency_ms=latency_ms
        )

        return {
            **state,
            "rca_result": rca_result.model_dump(),
            "similar_chunks": similar_chunks,
            "confidence_score": (state["confidence_score"] + rca_result.confidence) / 2,
            "audit_trail": [audit],
        }


# ─────────────────────────────────────────────────────────────
# AGENT 3: RESOLUTION AGENT (Tool-Using)
# ─────────────────────────────────────────────────────────────

class ResolutionAgent(BaseAgent):

    SYSTEM_PROMPT = """You are a PARIVESH AI Support Engineer with tool access.

Based on the RCA, determine which tools to call and in what order.
After calling tools, synthesize a resolution.

Return ONLY valid JSON:
{
  "steps": [
    {
      "step": 1,
      "tool": "ProposalLookupTool",
      "purpose": "Verify proposal current status",
      "input": {"proposal_id": "EC/2026/12345"}
    },
    {
      "step": 2,
      "action": "Provide guidance",
      "description": "Based on findings, instruct user to..."
    }
  ],
  "response_message": "Dear user, I have reviewed your case...",
  "has_unsafe_actions": false,
  "safe_to_auto_resolve": true
}

SAFETY RULES:
- DO NOT modify any data without has_unsafe_actions=true
- DO NOT reveal internal system details
- DO NOT suggest payment actions — read-only only
- Response must be in user's language preference"""

    def __init__(self, llm: ChatGoogleGenerativeAI, tool_client, rag_client):
        super().__init__(llm)
        self.tool_client = tool_client
        self.rag_client = rag_client

    async def run(self, state: AgentState) -> AgentState:
        start = time.time()
        rca = state["rca_result"]
        classification = state["classification"]
        ticket = state["raw_ticket"]

        # Retrieve SOPs and FAQs for resolution context
        sop_chunks = await self.rag_client.retrieve(
            query=f"{classification['category']} {rca['root_cause']}",
            doc_types=["SOP", "FAQ"],
            top_k=3
        )
        sop_context = "\n\n".join([c['chunk_text'] for c in sop_chunks])

        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=f"""
Root Cause: {rca['root_cause']}
Causal Chain: {rca['causal_chain']}
Required Tools: {rca['required_tools']}
User Type: {ticket.get('user_type')}
Proposal ID: {ticket.get('proposal_id')}
Ticket: {ticket['title']}

Relevant SOPs/FAQs:
{sop_context}
""")
        ]

        response = await self.llm.ainvoke(messages)
        import json
        plan_data = json.loads(response.content)

        # Execute tool calls defined in the plan
        tool_calls = []
        tool_results = {}
        for step in plan_data.get("steps", []):
            if "tool" in step:
                tool_name = step["tool"]
                tool_input = step.get("input", {})
                t_start = time.time()
                try:
                    result = await self.tool_client.execute(tool_name, tool_input)
                    tool_results[tool_name] = result
                    tool_calls.append(ToolCall(
                        tool_name=tool_name,
                        tool_input=tool_input,
                        tool_output=result,
                        status="SUCCESS",
                        latency_ms=int((time.time() - t_start) * 1000)
                    ).model_dump())
                except Exception as e:
                    tool_calls.append(ToolCall(
                        tool_name=tool_name,
                        tool_input=tool_input,
                        tool_output={"error": str(e)},
                        status="FAILED",
                        latency_ms=int((time.time() - t_start) * 1000)
                    ).model_dump())

        # Re-invoke LLM with tool results to finalize response
        if tool_results:
            messages.append(HumanMessage(content=f"Tool results: {json.dumps(tool_results)}"))
            messages.append(HumanMessage(content="Now provide the final resolution plan JSON."))
            response = await self.llm.ainvoke(messages)
            plan_data = json.loads(response.content)

        resolution_plan = ResolutionPlan(**plan_data)
        latency_ms = int((time.time() - start) * 1000)

        audit = self._audit(
            node="resolve",
            action=f"Resolution drafted. Tools used: {[tc['tool_name'] for tc in tool_calls]}",
            result=f"Safe to auto-resolve: {resolution_plan.safe_to_auto_resolve}",
            latency_ms=latency_ms
        )

        return {
            **state,
            "resolution_plan": resolution_plan.model_dump(),
            "tool_calls": tool_calls,
            "audit_trail": [audit],
        }


# ─────────────────────────────────────────────────────────────
# AGENT 4: VALIDATION AGENT
# ─────────────────────────────────────────────────────────────

class ValidationAgent(BaseAgent):

    SYSTEM_PROMPT = """You are a quality assurance validator for AI support resolutions.

Evaluate the resolution and return ONLY valid JSON:
{
  "is_complete": true,
  "is_accurate": true,
  "is_safe": true,
  "confidence": 0.91,
  "issues": [],
  "approved_steps": [1, 2, 3],
  "human_review_steps": []
}

Validation criteria:
1. COMPLETE: Does resolution address the root cause?
2. ACCURATE: Are tool-result facts reflected correctly?
3. SAFE: No data modification without explicit approval?
4. COMPLIANT: Follows PARIVESH support SOPs?
5. CLEAR: Is the user message actionable and clear?"""

    async def run(self, state: AgentState) -> AgentState:
        start = time.time()
        resolution = state["resolution_plan"]
        rca = state["rca_result"]
        tool_calls = state["tool_calls"]

        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=f"""
Root Cause: {rca['root_cause']}
Resolution Steps: {resolution['steps']}
User Response Message: {resolution['response_message']}
Has Unsafe Actions: {resolution['has_unsafe_actions']}
Tool Results: {[{"tool": tc['tool_name'], "status": tc['status']} for tc in tool_calls]}
""")
        ]

        response = await self.llm.ainvoke(messages)
        import json
        val_data = json.loads(response.content)
        validation = ValidationResult(**val_data)
        latency_ms = int((time.time() - start) * 1000)

        # Final confidence = weighted average
        final_confidence = (
            state["confidence_score"] * 0.5 +
            validation.confidence * 0.5
        )

        audit = self._audit(
            node="validate",
            action="Validation complete",
            result=f"Confidence: {final_confidence:.3f}, Issues: {validation.issues}",
            latency_ms=latency_ms
        )

        return {
            **state,
            "validation_result": validation.model_dump(),
            "confidence_score": final_confidence,
            "audit_trail": [audit],
        }


# ─────────────────────────────────────────────────────────────
# AGENT 5: ESCALATION AGENT
# ─────────────────────────────────────────────────────────────

TEAM_ROUTING = {
    "TECHNICAL": "TECH_SUPPORT",
    "PAYMENT": "FINANCE_TEAM",
    "ACCESS": "ADMIN_TEAM",
    "PROCESS": "DOMAIN_EXPERT",
    "DATA": "DATA_TEAM",
    "GUIDANCE": "DOMAIN_EXPERT",
    "OTHER": "TECH_SUPPORT",
}


class EscalationAgent(BaseAgent):

    async def run(self, state: AgentState) -> AgentState:
        classification = state.get("classification") or {}
        category = classification.get("category", "OTHER")
        assigned_team = TEAM_ROUTING.get(category, "TECH_SUPPORT")

        context_bundle = {
            "ticket": state["raw_ticket"],
            "classification": state.get("classification"),
            "rca": state.get("rca_result"),
            "resolution_attempts": state.get("resolution_plan"),
            "validation_issues": state.get("validation_result", {}).get("issues", []),
            "confidence_score": state["confidence_score"],
            "tool_outputs": state.get("tool_calls", []),
            "similar_tickets": state.get("similar_chunks", [])[:3],
            "audit_trail": state.get("audit_trail", []),
            "recommended_team": assigned_team,
        }

        audit = self._audit(
            node="escalate",
            action=f"Escalated to team: {assigned_team}",
            result=f"Confidence was {state['confidence_score']:.3f}"
        )

        return {
            **state,
            "escalation_flag": True,
            "audit_trail": [audit],
            "messages": state.get("messages", []) + [{
                "role": "system",
                "content": f"Escalated to {assigned_team}",
                "context_bundle": context_bundle
            }]
        }


# ─────────────────────────────────────────────────────────────
# ROUTING FUNCTIONS (LangGraph conditional edges)
# ─────────────────────────────────────────────────────────────

def route_after_analysis(state: AgentState) -> Literal["perform_rca", "escalate"]:
    classification = state.get("classification", {})
    if classification.get("requires_immediate_human"):
        return "escalate"
    return "perform_rca"


def route_after_validation(state: AgentState) -> Literal["auto_resolve", "assisted_resolve", "escalate"]:
    confidence = state["confidence_score"]
    validation = state.get("validation_result", {})
    has_unsafe = state.get("resolution_plan", {}).get("has_unsafe_actions", False)

    if confidence >= 0.85 and not has_unsafe and validation.get("is_safe", False):
        return "auto_resolve"
    elif confidence >= 0.60:
        return "assisted_resolve"
    else:
        return "escalate"


# ─────────────────────────────────────────────────────────────
# GRAPH CONSTRUCTION
# ─────────────────────────────────────────────────────────────

async def build_graph(
    llm: ChatGoogleGenerativeAI,
    rag_client,
    tool_client,
    db_connection_string: str
) -> Any:
    """Build and compile the LangGraph agent graph with PostgreSQL checkpointer."""

    ticket_agent = TicketAnalysisAgent(llm)
    rca_agent = RCAAgent(llm, rag_client)
    resolution_agent = ResolutionAgent(llm, tool_client, rag_client)
    validation_agent = ValidationAgent(llm)
    escalation_agent = EscalationAgent(llm)

    async def auto_resolve_node(state: AgentState) -> AgentState:
        """Publish auto-resolution to Kafka and response channel."""
        audit = AuditEntry(
            agent="ResolutionLayer",
            node="auto_resolve",
            action="Auto-resolution triggered",
            result=f"Confidence {state['confidence_score']:.3f} >= 0.85",
            timestamp=time.time()
        )
        return {**state, "audit_trail": [audit.model_dump()]}

    async def assisted_resolve_node(state: AgentState) -> AgentState:
        """Flag for human review with AI suggestion pre-loaded."""
        audit = AuditEntry(
            agent="ResolutionLayer",
            node="assisted_resolve",
            action="Assisted resolution - human review required",
            result=f"Confidence {state['confidence_score']:.3f} between 0.60-0.85",
            timestamp=time.time()
        )
        return {**state, "audit_trail": [audit.model_dump()]}

    graph = StateGraph(AgentState)

    graph.add_node("analyze_ticket", ticket_agent.run)
    graph.add_node("perform_rca", rca_agent.run)
    graph.add_node("resolve", resolution_agent.run)
    graph.add_node("validate", validation_agent.run)
    graph.add_node("auto_resolve", auto_resolve_node)
    graph.add_node("assisted_resolve", assisted_resolve_node)
    graph.add_node("escalate", escalation_agent.run)

    graph.set_entry_point("analyze_ticket")

    graph.add_conditional_edges("analyze_ticket", route_after_analysis, {
        "perform_rca": "perform_rca",
        "escalate": "escalate",
    })
    graph.add_edge("perform_rca", "resolve")
    graph.add_edge("resolve", "validate")
    graph.add_conditional_edges("validate", route_after_validation, {
        "auto_resolve": "auto_resolve",
        "assisted_resolve": "assisted_resolve",
        "escalate": "escalate",
    })
    graph.add_edge("auto_resolve", END)
    graph.add_edge("assisted_resolve", END)
    graph.add_edge("escalate", END)

    checkpointer = AsyncPostgresSaver.from_conn_string(db_connection_string)
    compiled = graph.compile(checkpointer=checkpointer)

    return compiled


# ─────────────────────────────────────────────────────────────
# FASTAPI ENTRY POINT (ai_orchestrator/main.py)
# ─────────────────────────────────────────────────────────────

"""
Example FastAPI usage:

from fastapi import FastAPI
from langchain_google_genai import ChatGoogleGenerativeAI

app = FastAPI(title="PARIVESH AI Orchestrator", version="1.0.0")

llm = ChatGoogleGenerativeAI(
    model="gemini-2.0-flash",
    temperature=0.1,       # Low temperature for deterministic support responses
    max_tokens=2048,
    google_api_key=settings.GOOGLE_API_KEY
)

@app.post("/api/v1/agent/process")
async def process_ticket(request: ProcessTicketRequest):
    compiled_graph = await build_graph(llm, rag_client, tool_client, settings.DATABASE_URL)
    
    initial_state = AgentState(
        ticket_id=request.ticket_id,
        run_id=str(uuid4()),
        raw_ticket=request.ticket_data.model_dump(),
        classification=None,
        rca_result=None,
        resolution_plan=None,
        validation_result=None,
        confidence_score=0.0,
        escalation_flag=False,
        tool_calls=[],
        audit_trail=[],
        messages=[],
        similar_chunks=[]
    )
    
    config = {"configurable": {"thread_id": request.ticket_id}}
    result = await compiled_graph.ainvoke(initial_state, config=config)
    
    return AgentRunResponse(
        run_id=result["run_id"],
        status="ESCALATED" if result["escalation_flag"] else "COMPLETED",
        confidence_score=result["confidence_score"],
        resolution=result.get("resolution_plan"),
        tools_used=result.get("tool_calls", [])
    )
"""
