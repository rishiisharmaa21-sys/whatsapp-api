from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, TypedDict

import asyncpg
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph

from .db import to_pgvector_literal
from .prompts import CLASSIFICATION_PROMPT, RCA_PROMPT, RESOLUTION_PROMPT


logger = logging.getLogger(__name__)


class SupportState(TypedDict):
    ticket_text: str
    ticket_classification: dict[str, Any]
    similar_historical_issues: list[dict[str, Any]]
    rca: str
    suggested_resolution: str
    confidence_score: float


class WorkflowEngine:
    OLLAMA_MODEL_ALIASES = {
        "qwen-3": "qwen3:14b",
        "qwen3": "qwen3:14b",
        "qwen/qwen3": "qwen3:14b",
        "qwen/qwen3-235b-a22b": "qwen3:14b",
    }

    OPENROUTER_MODEL_ALIASES = {
        "mistral-small": "mistralai/mistral-small-3.2-24b-instruct",
        "mistral-small-latest": "mistralai/mistral-small-3.2-24b-instruct",
        "deepseek": "deepseek/deepseek-chat-v3-0324",
        "deepseek-chat": "deepseek/deepseek-chat-v3-0324",
    }

    def __init__(
        self,
        db_pool: asyncpg.Pool | None,
        historical_data_path: Path | None = None,
        chat_model: str | None = None,
        embedding_model: str | None = None,
    ) -> None:
        self.db_pool = db_pool
        self.chat_model = chat_model or os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        self.embedding_model = embedding_model or os.getenv("EMBEDDING_MODEL", "models/text-embedding-004")
        self.google_api_key = os.getenv("GOOGLE_API_KEY", "").strip()
        self.ollama_base_url = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1").strip()
        self.openrouter_api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
        self.openrouter_base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").strip()
        self.require_gemini = os.getenv("AI_REQUIRE_GEMINI", "false").strip().lower() == "true"
        self.historical_issues = self._load_historical_issues(historical_data_path)

    def with_chat_model(self, chat_model: str | None) -> "WorkflowEngine":
        engine = WorkflowEngine(
            self.db_pool,
            None,
            chat_model=chat_model or self.chat_model,
            embedding_model=self.embedding_model,
        )
        engine.google_api_key = self.google_api_key
        engine.ollama_base_url = self.ollama_base_url
        engine.openrouter_api_key = self.openrouter_api_key
        engine.openrouter_base_url = self.openrouter_base_url
        engine.historical_issues = list(self.historical_issues)
        return engine

    def _load_historical_issues(self, historical_data_path: Path | None) -> list[dict[str, Any]]:
        if historical_data_path is None or not historical_data_path.exists():
            return []
        try:
            return json.loads(historical_data_path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _build_chat(self) -> ChatGoogleGenerativeAI | ChatOpenAI | None:
        normalized_model = self._normalize_chat_model(self.chat_model)
        if self._is_ollama_model(normalized_model):
            return ChatOpenAI(
                model=normalized_model,
                api_key="ollama",
                base_url=self.ollama_base_url,
                temperature=0.1,
                max_tokens=600,
            )

        if not normalized_model.startswith("gemini"):
            if not self.openrouter_api_key:
                return None
            return ChatOpenAI(
                model=normalized_model,
                api_key=self.openrouter_api_key,
                base_url=self.openrouter_base_url,
                temperature=0.1,
                max_tokens=600,
                default_headers={
                    "HTTP-Referer": os.getenv("OPENROUTER_HTTP_REFERER", "http://localhost:4200"),
                    "X-Title": os.getenv("OPENROUTER_APP_TITLE", "PARIVESH AI Support"),
                },
            )

        if not self.google_api_key:
            return None
        return ChatGoogleGenerativeAI(
            model=normalized_model,
            google_api_key=self.google_api_key,
            temperature=0.1,
            max_tokens=600,
        )

    def _normalize_chat_model(self, model_name: str | None) -> str:
        normalized = (model_name or self.chat_model or "").strip()
        if not normalized:
            return "gemini-2.5-flash-lite"
        ollama_model = self.OLLAMA_MODEL_ALIASES.get(normalized.lower())
        if ollama_model:
            return ollama_model
        return self.OPENROUTER_MODEL_ALIASES.get(normalized.lower(), normalized)

    def _is_ollama_model(self, model_name: str) -> bool:
        normalized = model_name.lower()
        return normalized.startswith("qwen3:") or normalized.startswith("ollama/")

    def _build_embedder(self) -> GoogleGenerativeAIEmbeddings | None:
        if not self.google_api_key:
            return None
        return GoogleGenerativeAIEmbeddings(
            model=self.embedding_model,
            google_api_key=self.google_api_key,
        )

    async def _ask_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        chat = self._build_chat()
        if chat is None:
            if self.require_gemini:
                raise RuntimeError("Gemini is required but GOOGLE_API_KEY is not configured")
            return {}
        try:
            response = await chat.ainvoke(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_prompt),
                ]
            )
        except Exception as ex:
            if self.require_gemini:
                raise
            logger.warning("LLM provider unavailable; using deterministic fallback. error=%s", ex)
            return {}
        content = response.content if isinstance(response.content, str) else json.dumps(response.content)
        content = content.strip()
        if content.startswith("```"):
            content = content.strip("`").replace("json", "", 1).strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {}

    async def _classify(self, state: SupportState) -> SupportState:
        ticket_text = state["ticket_text"]
        prompt = f"Ticket text: {ticket_text}"
        data = await self._ask_json(CLASSIFICATION_PROMPT, prompt)

        if not data:
            data = self._fallback_classification(ticket_text)

        state["ticket_classification"] = data
        return state

    async def _retrieve(self, state: SupportState) -> SupportState:
        ticket_text = state["ticket_text"]
        embedder = self._build_embedder()

        if self.db_pool is None:
            state["similar_historical_issues"] = self._retrieve_from_local_history(ticket_text)
            return state

        async def lexical_fallback(conn: asyncpg.Connection) -> list[dict[str, Any]]:
            rows = await conn.fetch(
                """
                SELECT h.ticket_ref, h.ticket_text, h.classification, h.module, h.issue_category,
                       h.severity, h.rca, h.resolution,
                       ts_rank_cd(h.keywords, plainto_tsquery('simple', $1)) AS lexical_score
                FROM historical_tickets h
                WHERE h.keywords @@ plainto_tsquery('simple', $1)
                ORDER BY lexical_score DESC
                LIMIT 5
                """,
                ticket_text,
            )
            return [
                {
                    **dict(row),
                    "hybrid_score": float(row["lexical_score"] or 0.0),
                }
                for row in rows
            ]

        async with self.db_pool.acquire() as conn:
            if embedder is None:
                state["similar_historical_issues"] = await lexical_fallback(conn)
                return state

            try:
                query_vector = embedder.embed_query(ticket_text)
            except Exception:
                state["similar_historical_issues"] = await lexical_fallback(conn)
                return state

            query_literal = to_pgvector_literal(query_vector)

            rows = await conn.fetch(
                """
                WITH semantic AS (
                    SELECT h.id,
                           (1 - (e.embedding <=> $1::vector)) AS semantic_score
                    FROM historical_tickets h
                    JOIN historical_ticket_embeddings e ON e.ticket_id = h.id
                    ORDER BY e.embedding <=> $1::vector
                    LIMIT 8
                ),
                lexical AS (
                    SELECT h.id,
                           ts_rank_cd(h.keywords, plainto_tsquery('simple', $2)) AS lexical_score
                    FROM historical_tickets h
                    WHERE h.keywords @@ plainto_tsquery('simple', $2)
                    ORDER BY lexical_score DESC
                    LIMIT 8
                )
                SELECT h.ticket_ref, h.ticket_text, h.classification, h.module, h.issue_category,
                       h.severity, h.rca, h.resolution,
                       COALESCE(s.semantic_score, 0) AS semantic_score,
                       COALESCE(l.lexical_score, 0) AS lexical_score,
                       (0.65 * COALESCE(s.semantic_score, 0) + 0.35 * COALESCE(l.lexical_score, 0)) AS hybrid_score
                FROM historical_tickets h
                LEFT JOIN semantic s ON s.id = h.id
                LEFT JOIN lexical l ON l.id = h.id
                WHERE s.id IS NOT NULL OR l.id IS NOT NULL
                ORDER BY hybrid_score DESC
                LIMIT 5
                """,
                query_literal,
                ticket_text,
            )

            state["similar_historical_issues"] = [
                {
                    "ticket_ref": row["ticket_ref"],
                    "ticket_text": row["ticket_text"],
                    "classification": row["classification"],
                    "module": row["module"],
                    "issue_category": row["issue_category"],
                    "severity": row["severity"],
                    "rca": row["rca"],
                    "resolution": row["resolution"],
                    "hybrid_score": float(row["hybrid_score"] or 0.0),
                }
                for row in rows
            ]

        return state

    def _retrieve_from_local_history(self, ticket_text: str) -> list[dict[str, Any]]:
        query_tokens = self._tokenize(ticket_text)
        if not query_tokens:
            return []

        scored: list[dict[str, Any]] = []
        for issue in self.historical_issues:
            issue_tokens = self._tokenize(str(issue.get("ticket_text", "")))
            if not issue_tokens:
                continue
            overlap = len(query_tokens & issue_tokens)
            union = len(query_tokens | issue_tokens)
            if overlap == 0 or union == 0:
                continue
            score = overlap / union
            scored.append({
                "ticket_ref": issue.get("ticket_ref", "LOCAL-HIST"),
                "ticket_text": issue.get("ticket_text", ""),
                "classification": issue.get("classification", "OTHER"),
                "module": issue.get("module"),
                "issue_category": issue.get("issue_category"),
                "severity": issue.get("severity"),
                "rca": issue.get("rca", "RCA unavailable"),
                "resolution": issue.get("resolution", "Resolution unavailable"),
                "hybrid_score": round(score, 4),
            })

        scored.sort(key=lambda item: item["hybrid_score"], reverse=True)
        return scored[:5]

    def _tokenize(self, text: str) -> set[str]:
        normalized = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
        return {token for token in normalized.split() if len(token) > 2}

    def _fallback_classification(self, ticket_text: str) -> dict[str, str]:
        text_l = self._original_ticket_text(ticket_text).lower()

        if any(term in text_l for term in ("aadhaar", "aadhar", "ekyc", "e-kyc", "kyc")) \
                or ("role" in text_l and any(term in text_l for term in ("assign", "assigned", "missing", "not"))):
            return {
                "classification": "ACCESS",
                "module": "USER_EKYC_ROLE",
                "issue_category": "EKYC_AADHAAR_ROLE_VERIFICATION",
                "severity": "LOW",
            }

        if "register" in text_l or "registration" in text_l or "sign up" in text_l or "signup" in text_l \
                or ("create" in text_l and "account" in text_l) or "new user" in text_l:
            return {
                "classification": "GUIDANCE",
                "module": "USER_REGISTRATION",
                "issue_category": "REGISTRATION_GUIDANCE",
                "severity": "LOW",
            }

        if any(term in text_l for term in ("password expired", "account locked", "forgot password", "forget password", "password reset")) \
                or any(term in text_l for term in ("login", "log in", "signin", "sign in", "password", "otp")):
            return {
                "classification": "ACCESS",
                "module": "AUTHENTICATION",
                "issue_category": "PASSWORD_EXPIRED_ACCOUNT_LOCKED",
                "severity": "LOW",
            }

        if any(term in text_l for term in ("slow", "slowness", "latency", "not loading", "loading")):
            return {
                "classification": "TECHNICAL",
                "module": "DASHBOARD",
                "issue_category": "PERFORMANCE",
                "severity": "LOW",
            }

        if any(term in text_l for term in ("upload", "document", "file", "attachment")):
            return {
                "classification": "TECHNICAL",
                "module": "DOCUMENT_UPLOAD",
                "issue_category": "UPLOAD_FAILURE",
                "severity": "MEDIUM",
            }

        if any(term in text_l for term in ("proposal", "project", "track", "tracking", "status")):
            return {
                "classification": "PROCESS",
                "module": "PROPOSAL_TRACKING",
                "issue_category": "STATUS_TRACKING",
                "severity": "LOW",
            }

        if any(term in text_l for term in ("payment", "receipt", "debit", "transaction", "fee")):
            return {
                "classification": "PAYMENT",
                "module": "PAYMENT",
                "issue_category": "PAYMENT_STATUS",
                "severity": "MEDIUM",
            }

        if any(term in text_l for term in ("stuck", "pending", "delay", "approval", "scrutiny")):
            return {
                "classification": "PROCESS",
                "module": "WORKFLOW",
                "issue_category": "PROCESS_DELAY",
                "severity": "MEDIUM",
            }

        if any(term in text_l for term in ("error", "fail", "failed", "exception", "unable")):
            return {
                "classification": "TECHNICAL",
                "module": "PARIVESH_PORTAL",
                "issue_category": "GENERAL_ERROR",
                "severity": "MEDIUM",
            }

        return {
            "classification": "OTHER",
            "module": "PARIVESH_PORTAL",
            "issue_category": "GENERAL_SUPPORT",
            "severity": "LOW",
        }

    def _original_ticket_text(self, ticket_text: str) -> str:
        marker = "\n\nRelevant knowledge from internal MongoDB knowledge base:"
        if marker in ticket_text:
            return ticket_text.split(marker, 1)[0]
        return ticket_text

    def _fallback_resolution(self, state: SupportState) -> str:
        cls = state.get("ticket_classification", {})
        category = str(cls.get("issue_category", "")).upper()
        module = str(cls.get("module", "")).upper()

        if category == "PASSWORD_EXPIRED_ACCOUNT_LOCKED":
            return (
                "Please reset your password using the forgot password link "
                "https://parivesh.nic.in/parivesh-ua/#/forgot-password and then try logging in again."
            )

        if category == "EKYC_AADHAAR_ROLE_VERIFICATION":
            return (
                "eKYC mail has been sent over your registered email. "
                "You are requested to verify using that email. After verification, the role/access mapping can be processed."
            )

        if category == "REGISTRATION_GUIDANCE":
            return "Please register on PARIVESH using https://parivesh.nic.in/newupgrade/#/userRegistration"

        if category == "LOGIN_ACCESS":
            return (
                "Please retry login after clearing browser cache and requesting a fresh OTP/password reset. "
                "If login still fails, share the registered user ID, role, and any error shown so we can validate access mapping."
            )

        if category == "PERFORMANCE":
            return (
                "Please refresh the dashboard and clear browser cache/cookies once. "
                "If slowness continues, share the approximate time, browser, and action where it slows down so L2 can verify logs."
            )

        if category == "UPLOAD_FAILURE":
            return (
                "Please retry with a supported PDF file under the allowed size and a simple filename. "
                "If upload remains stuck, share the proposal number, document type, file size, and screenshot of the error."
            )

        if module == "PROPOSAL_TRACKING":
            return (
                "Please share the proposal number/application ID to check the latest status. "
                "If already shared, we will validate the workflow stage and update you with the next action."
            )

        if category == "PAYMENT_STATUS":
            return (
                "Please wait for payment reconciliation and share the transaction/reference number if the receipt is not generated. "
                "We will verify the payment status and advise whether a retry is required."
            )

        if category == "PROCESS_DELAY":
            return (
                "We will check the workflow stage and pending owner for this request. "
                "Please share the proposal/application number if not already provided."
            )

        return (
            "Thank you for sharing the issue. We are reviewing the request and will share the next steps shortly. "
            "Please provide any proposal number, screenshot, or exact error message if available."
        )

    async def _derive_rca(self, state: SupportState) -> SupportState:
        issues = state.get("similar_historical_issues", [])
        if not issues:
            state["rca"] = "Insufficient historical evidence; likely transient system or user-input issue."
            return state

        context = "\n".join(
            f"- {i['ticket_ref']}: RCA={i['rca']} | Resolution={i['resolution']}"
            for i in issues[:3]
        )
        payload = f"Ticket: {state['ticket_text']}\nSimilar cases:\n{context}"
        data = await self._ask_json(RCA_PROMPT, payload)
        state["rca"] = data.get("rca") or issues[0]["rca"]
        return state

    async def _resolution(self, state: SupportState) -> SupportState:
        payload = (
            f"Ticket: {state['ticket_text']}\n"
            f"Classification: {state.get('ticket_classification', {})}\n"
            f"Probable RCA: {state.get('rca', '')}"
        )
        data = await self._ask_json(RESOLUTION_PROMPT, payload)
        if data.get("suggested_resolution"):
            state["suggested_resolution"] = data["suggested_resolution"]
        elif state.get("similar_historical_issues"):
            state["suggested_resolution"] = state["similar_historical_issues"][0]["resolution"]
        else:
            state["suggested_resolution"] = self._fallback_resolution(state)
        return state

    async def _confidence(self, state: SupportState) -> SupportState:
        cls = state.get("ticket_classification", {})
        classification = str(cls.get("classification", "OTHER")).upper()
        severity = str(cls.get("severity", "MEDIUM"))
        sev_weight = {
            "LOW": 0.02,
            "MEDIUM": 0.00,
            "HIGH": -0.03,
            "CRITICAL": -0.07,
        }.get(severity, 0.0)

        issues = state.get("similar_historical_issues", [])
        retrieval_score = 0.0
        if issues:
            retrieval_score = sum(float(i.get("hybrid_score", 0.0)) for i in issues[:3]) / min(3, len(issues))
            retrieval_score = max(0.0, min(1.0, retrieval_score))
            top_issue = issues[0]
            if str(top_issue.get("classification", "")).upper() == classification and top_issue.get("resolution"):
                retrieval_score = max(retrieval_score, 0.78)

        completeness_bonus = 0.12 if state.get("rca") and state.get("suggested_resolution") else 0.0
        base = 0.45
        final = max(0.0, min(1.0, base + 0.45 * retrieval_score + completeness_bonus + sev_weight))
        state["confidence_score"] = round(final, 4)
        return state

    def build(self):
        graph = StateGraph(SupportState)
        graph.add_node("classify", self._classify)
        graph.add_node("retrieve_similar", self._retrieve)
        graph.add_node("derive_rca", self._derive_rca)
        graph.add_node("suggest_resolution", self._resolution)
        graph.add_node("compute_confidence", self._confidence)

        graph.set_entry_point("classify")
        graph.add_edge("classify", "retrieve_similar")
        graph.add_edge("retrieve_similar", "derive_rca")
        graph.add_edge("derive_rca", "suggest_resolution")
        graph.add_edge("suggest_resolution", "compute_confidence")
        graph.add_edge("compute_confidence", END)
        return graph.compile()
