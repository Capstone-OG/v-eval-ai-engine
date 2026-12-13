"""
socratic_tutor.py — Socratic AI Tutor REST & SSE Streaming Router (Core Flow 4 / Phase 4)
==========================================================================================
Provides student-facing conversational endpoints for real-time Socratic learning:

1. `POST /api/v1/socratic/ask`: Direct JSON response for testing / non-streaming clients.
2. `POST /api/v1/socratic/ask-stream`: Real-time Server-Sent Events (SSE) streaming
   (`text/event-stream`) with automatic database interaction logging in
   `v_eval_ai.ai_tutor_interaction_logs`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Any, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from graph.graph_db import GRAPH_SCHEMA, content_connection, graph_connection
from graph.hybrid_retriever import HybridGraphRetriever, SocraticSubgraph, STATUS_LOW_CONFIDENCE
from socratic.intent_router import (
    IntentCategory,
    RoutingDecision,
    classify_intent,
    has_task_context,
    heuristic_route,
)
from socratic.socratic_engine import (
    generate_socratic_guidance,
    generate_socratic_guidance_stream,
    is_greeting,
    resolve_validation_status,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/socratic", tags=["Socratic AI Tutor"])


# ---------------------------------------------------------------------------
# Request & Response Contracts
# ---------------------------------------------------------------------------


class SocraticAskRequest(BaseModel):
    student_id: UUID = Field(..., description="Unique student account UUID")
    question_id: UUID = Field(..., description="Target exam question UUID")
    question_latex: str = Field(..., min_length=1, description="Question stem text in LaTeX")
    options: dict[str, str] = Field(default_factory=dict, description="Option dictionary {'A': '...', 'B': '...'}")
    student_selected_option: str = Field(..., min_length=1, max_length=10, description="Option letter picked by student (e.g. 'B')")
    correct_option: str = Field(..., min_length=1, max_length=10, description="Ground truth correct option (e.g. 'A')")
    skill_id: Optional[UUID] = Field(default=None, description="Optional taxonomy skill UUID for search scoping")
    student_query: Optional[str] = Field(default=None, description="Optional conversational question/query sent by the student")
    conversation_history: list[dict[str, Any]] = Field(default_factory=list, description="Recent conversation turns [{'role': 'student'|'tutor', 'text': '...'}]")


class SocraticAskResponse(BaseModel):
    interaction_id: Optional[str] = None
    guidance_text: str
    is_fallback: bool
    validation_status: str
    rejection_reason: str = ""
    archetype_code: Optional[str] = None
    matched_trap_code: Optional[str] = None
    subgraph_status: str
    intent_category: Optional[str] = None


class ReportInteractionRequest(BaseModel):
    reason: Optional[str] = Field(default=None, description="Reason for reporting wrong answer")
    student_id: Optional[UUID] = Field(default=None, description="Optional student ID verification")


class ReportInteractionResponse(BaseModel):
    id: str
    student_reported: bool
    mentor_resolution: Optional[str] = None
    message: str
    report_reason: Optional[str] = None
    workflow_status: Optional[str] = None


class TeacherHandleInteractionRequest(BaseModel):
    teacher_id: Optional[UUID] = None
    teacher_name: Optional[str] = None
    action_type: str = Field(default="PEDAGOGICAL_FIX", description="EXEMPLAR | TRAP | VERIFIED_ACCURATE | PEDAGOGICAL_FIX")
    teacher_notes: Optional[str] = None
    golden_solution: Optional[str] = None
    socratic_steps: list[str] = Field(default_factory=list)
    correct_option: Optional[str] = None
    trap_code: Optional[str] = None
    trap_name: Optional[str] = None
    trap_option: Optional[str] = None
    trap_explanation: Optional[str] = None
    trap_socratic_hint: Optional[str] = None
    submit_to_manager: bool = True


class ManagerReviewInteractionRequest(BaseModel):
    decision: str = Field(..., description="APPROVED | REJECTED")
    manager_id: Optional[UUID] = None
    manager_name: Optional[str] = None
    manager_notes: Optional[str] = None


class ResolveInteractionRequest(BaseModel):
    resolution: str = Field(default="VERIFIED_ACCURATE")
    notes: Optional[str] = None
    reviewer_id: Optional[UUID] = None
    reviewer_name: Optional[str] = None


class InteractionWorkflowResponse(BaseModel):
    id: str
    workflow_status: str
    mentor_resolution: Optional[str] = None
    teacher_action_type: Optional[str] = None
    teacher_name: Optional[str] = None
    teacher_notes: Optional[str] = None
    manager_decision: Optional[str] = None
    manager_name: Optional[str] = None
    manager_notes: Optional[str] = None
    message: str


class OverrideExemplarRequest(BaseModel):
    golden_solution: str = Field(..., min_length=5, description="Standard golden solution text/steps in LaTeX")
    question_latex: Optional[str] = Field(default=None, description="Override or verified question LaTeX")
    correct_option: Optional[str] = Field(default=None, description="Correct option letter (e.g. 'A')")
    explanation_steps: list[str] = Field(default_factory=list, description="List of step-by-step LaTeX derivations")
    archetype_pattern_id: Optional[UUID] = Field(default=None, description="Target archetype UUID")


class OverrideExemplarResponse(BaseModel):
    exemplar_id: str
    archetype_pattern_id: str
    message: str


class AddNewTrapRequest(BaseModel):
    trap_name: str = Field(..., min_length=2, description="Human readable name of the misconception")
    misconception_explanation: str = Field(..., min_length=5, description="Detailed pedagogical analysis of the error")
    socratic_hint: str = Field(..., min_length=5, description="Guiding question to nudge students")
    wrong_option: Optional[str] = Field(default=None, description="Option letter associated with this trap (e.g. 'B')")
    trap_code: Optional[str] = Field(default=None, description="Unique trap code (auto-generated if omitted)")
    archetype_pattern_id: Optional[UUID] = Field(default=None, description="Target archetype UUID")


class AddNewTrapResponse(BaseModel):
    trap_id: str
    trap_code: str
    archetype_pattern_id: str
    message: str


class TutorInteractionItem(BaseModel):
    id: str
    student_id: str
    question_id: str
    archetype_pattern_id: Optional[str] = None
    student_selected_option: str
    correct_option: str
    matched_trap_id: Optional[str] = None
    ai_guidance_transcript: list[dict[str, Any]] = Field(default_factory=list)
    validation_status: str
    student_reported: bool
    mentor_resolution: Optional[str] = None
    created_at: str
    pattern_code: Optional[str] = None
    pattern_name: Optional[str] = None
    core_theory_latex: Optional[str] = None
    trap_code: Optional[str] = None
    trap_name: Optional[str] = None
    misconception_explanation: Optional[str] = None
    question_latex: Optional[str] = None
    options: Optional[dict[str, str]] = None
    report_reason: Optional[str] = None
    reported_by_student_id: Optional[str] = None
    reported_at: Optional[str] = None
    workflow_status: Optional[str] = None
    teacher_id: Optional[str] = None
    teacher_name: Optional[str] = None
    teacher_action_type: Optional[str] = None
    teacher_notes: Optional[str] = None
    teacher_proposal: Optional[dict[str, Any]] = None
    teacher_handled_at: Optional[str] = None
    manager_id: Optional[str] = None
    manager_name: Optional[str] = None
    manager_decision: Optional[str] = None
    manager_notes: Optional[str] = None
    manager_reviewed_at: Optional[str] = None


_WORKFLOW_SCHEMA_ENSURED = False


def _ensure_tutor_workflow_schema(cur) -> None:
    """Idempotently add question snapshot and 3-tier report workflow columns."""
    global _WORKFLOW_SCHEMA_ENSURED
    if _WORKFLOW_SCHEMA_ENSURED:
        return
    cur.execute(
        f"""
        ALTER TABLE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
            ADD COLUMN IF NOT EXISTS question_latex text,
            ADD COLUMN IF NOT EXISTS options_json jsonb,
            ADD COLUMN IF NOT EXISTS report_reason text,
            ADD COLUMN IF NOT EXISTS reported_by_student_id uuid,
            ADD COLUMN IF NOT EXISTS reported_at timestamptz,
            ADD COLUMN IF NOT EXISTS workflow_status varchar(40),
            ADD COLUMN IF NOT EXISTS teacher_id uuid,
            ADD COLUMN IF NOT EXISTS teacher_name varchar(150),
            ADD COLUMN IF NOT EXISTS teacher_action_type varchar(50),
            ADD COLUMN IF NOT EXISTS teacher_notes text,
            ADD COLUMN IF NOT EXISTS teacher_proposal_json jsonb,
            ADD COLUMN IF NOT EXISTS teacher_handled_at timestamptz,
            ADD COLUMN IF NOT EXISTS manager_id uuid,
            ADD COLUMN IF NOT EXISTS manager_name varchar(150),
            ADD COLUMN IF NOT EXISTS manager_decision varchar(40),
            ADD COLUMN IF NOT EXISTS manager_notes text,
            ADD COLUMN IF NOT EXISTS manager_reviewed_at timestamptz;
        """
    )
    _WORKFLOW_SCHEMA_ENSURED = True


# ---------------------------------------------------------------------------
# Database Logging Helper
# ---------------------------------------------------------------------------


_ALLOWED_FK_TABLES = frozenset({"archetype_patterns", "pattern_traps"})
_UNSET_OPTION_MARKERS = frozenset({"", "NONE", "CHƯA CHỌN", "CHƯA XÁC ĐỊNH"})


def _sanitize_option_letter(raw_opt: Optional[str], default: str) -> str:
    """Return a clean option letter, falling back to default when NONE/placeholder is passed."""
    cleaned = str(raw_opt or "").strip().upper()
    return default if cleaned in _UNSET_OPTION_MARKERS else cleaned


def _lookup_content_skill_metadata(question_id: Optional[str]) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Best-effort lookup of (skill_id, pattern_name, core_theorems) from v_eval_content."""
    if not question_id:
        return None, None, None
    try:
        UUID(str(question_id))
    except (ValueError, TypeError, AttributeError):
        return None, None, None

    try:
        with content_connection() as content_conn:
            with content_conn.cursor() as content_cur:
                content_cur.execute(
                    """
                    SELECT q.skill_id::text AS skill_id,
                           s.name AS skill_name,
                           m.title AS material_title,
                           m.content AS material_content,
                           q.explanation AS explanation
                    FROM v_eval_content."Questions" q
                    LEFT JOIN v_eval_content."Skills" s ON s.skill_id = q.skill_id
                    LEFT JOIN LATERAL (
                        SELECT title, content
                        FROM v_eval_content."Materials"
                        WHERE skill_id = q.skill_id
                        LIMIT 1
                    ) m ON TRUE
                    WHERE q.question_id = %s::uuid
                    LIMIT 1;
                    """,
                    (str(question_id),),
                )
                row = content_cur.fetchone()
                if not row:
                    return None, None, None
                skill_id = row.get("skill_id")
                pattern_name = row.get("skill_name") or row.get("material_title")
                core_theorems = row.get("material_content") or row.get("explanation")
                return skill_id, pattern_name, core_theorems
    except Exception as exc:
        logger.debug("Content skill lookup skipped for question %s (%s)", question_id, exc)
        return None, None, None


def _ensure_target_archetype_id(
    cur,
    requested_archetype_id: Optional[UUID],
    log_row: dict[str, Any],
) -> str:
    """Resolve an existing archetype_patterns ID or provision one for curriculum-backed logs."""
    if requested_archetype_id:
        resolved = _resolve_existing_fk(cur, "archetype_patterns", str(requested_archetype_id))
        if not resolved:
            raise HTTPException(
                status_code=400,
                detail=f"Requested archetype_pattern_id {requested_archetype_id} not found",
            )
        return resolved

    existing_raw = log_row.get("archetype_pattern_id")
    if existing_raw:
        resolved = _resolve_existing_fk(cur, "archetype_patterns", str(existing_raw))
        if resolved:
            return resolved

    question_id = str(log_row.get("question_id") or "")
    skill_id, skill_name, core_theorems = _lookup_content_skill_metadata(question_id)
    target_skill_id = skill_id or question_id or str(uuid4())

    cur.execute(
        f"""
        SELECT id::text AS id
        FROM {GRAPH_SCHEMA}.archetype_patterns
        WHERE skill_id = %s::uuid
        LIMIT 1;
        """,
        (target_skill_id,),
    )
    matched = cur.fetchone()
    if matched and matched.get("id"):
        archetype_id = matched["id"]
    else:
        pattern_code = f"CURRICULUM_{target_skill_id[:8].upper()}"
        pattern_name = (skill_name or "Chuyên đề ôn tập ĐGNL")[:255]
        theorems_text = (core_theorems or log_row.get("question_latex") or "Kiến thức chuẩn ĐGNL.").strip()
        cur.execute(
            f"""
            INSERT INTO {GRAPH_SCHEMA}.archetype_patterns
            (skill_id, pattern_code, pattern_name, core_theorems, is_verified)
            VALUES (%s::uuid, %s, %s, %s, TRUE)
            ON CONFLICT (pattern_code) DO UPDATE
            SET pattern_name = COALESCE(NULLIF({GRAPH_SCHEMA}.archetype_patterns.pattern_name, ''), EXCLUDED.pattern_name)
            RETURNING id::text AS id;
            """,
            (target_skill_id, pattern_code, pattern_name, theorems_text),
        )
        created = cur.fetchone()
        if not created or not created.get("id"):
            raise HTTPException(status_code=500, detail="Could not resolve archetype_pattern_id for Knowledge Graph update")
        archetype_id = created["id"]

    if log_row.get("id"):
        cur.execute(
            f"""
            UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
            SET archetype_pattern_id = %s::uuid
            WHERE id = %s::uuid;
            """,
            (archetype_id, str(log_row["id"])),
        )
    return archetype_id


def _resolve_existing_fk(cur, table_name: str, record_id: Optional[str]) -> Optional[str]:
    """Return record_id only when it is a valid UUID present in the referenced table."""
    if table_name not in _ALLOWED_FK_TABLES or not record_id:
        return None
    try:
        normalized_id = str(UUID(str(record_id)))
    except (ValueError, TypeError, AttributeError):
        return None
    cur.execute(
        f"SELECT id::text AS id FROM {GRAPH_SCHEMA}.{table_name} WHERE id = %s::uuid LIMIT 1;",
        (normalized_id,),
    )
    row = cur.fetchone()
    if row:
        return row["id"]
    logger.warning(
        "Skipping unpersisted FK %s=%s when logging AI tutor interaction.",
        table_name, normalized_id,
    )
    return None


def log_interaction(
    student_id: str,
    question_id: str,
    archetype_pattern_id: Optional[str],
    student_selected_option: str,
    correct_option: str,
    matched_trap_id: Optional[str],
    ai_guidance_transcript: list[dict[str, Any]],
    validation_status: str,
    question_latex: Optional[str] = None,
    options: Optional[dict[str, str]] = None,
) -> Optional[str]:
    """Persist student tutor session into v_eval_ai.ai_tutor_interaction_logs."""
    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                _ensure_tutor_workflow_schema(cur)
                safe_archetype_id = _resolve_existing_fk(cur, "archetype_patterns", archetype_pattern_id)
                safe_trap_id = _resolve_existing_fk(cur, "pattern_traps", matched_trap_id)
                cur.execute(
                    f"""
                    INSERT INTO {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    (student_id, question_id, archetype_pattern_id, student_selected_option,
                     correct_option, matched_trap_id, ai_guidance_transcript, validation_status,
                     question_latex, options_json)
                    VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s::uuid, %s::jsonb, %s, %s, %s::jsonb)
                    RETURNING id::text AS id;
                    """,
                    (
                        student_id,
                        question_id,
                        safe_archetype_id,
                        student_selected_option,
                        correct_option,
                        safe_trap_id,
                        json.dumps(ai_guidance_transcript, ensure_ascii=False),
                        validation_status,
                        question_latex,
                        json.dumps(options, ensure_ascii=False) if options else None,
                    ),
                )
                row = cur.fetchone()
                conn.commit()
                return row["id"] if row else None
    except Exception as exc:
        logger.error("Failed to log AI tutor interaction: %s", exc)
        return None


# ---------------------------------------------------------------------------
# Decoupled Dual-Track Resolver (Track 1: Task Grounding | Track 2: Intent Router)
# ---------------------------------------------------------------------------


async def _resolve_dual_track(
    req: SocraticAskRequest,
) -> tuple[RoutingDecision, SocraticSubgraph]:
    """Execute Track 1 (KG Anchor) and Track 2 (Dynamic Intent & Tone Router) concurrently."""
    has_task = has_task_context(req.question_latex, req.student_query)
    intent_task = classify_intent(
        question_latex=req.question_latex,
        student_query=req.student_query,
        student_selected_option=req.student_selected_option,
        conversation_history=req.conversation_history,
    )

    if not has_task:
        decision = await intent_task
        subgraph = SocraticSubgraph(status="GENERAL_CHAT")
        return decision, subgraph

    # Fast heuristic check: If student query is an obvious standalone greeting/persona check,
    # skip expensive vector retrieval immediately (0ms KG latency).
    fast_decision = heuristic_route(req.question_latex, req.student_query, conversation_history=req.conversation_history)
    if fast_decision.category == IntentCategory.C1:
        decision = fast_decision
        subgraph = SocraticSubgraph(status="GENERAL_CHAT")
        return decision, subgraph

    async def _retrieve_kg() -> SocraticSubgraph:
        try:
            from starlette.concurrency import run_in_threadpool
            retriever = HybridGraphRetriever()
            return await run_in_threadpool(
                retriever.retrieve,
                question_latex=req.question_latex,
                options=req.options,
                student_selected_option=req.student_selected_option,
                correct_option=req.correct_option,
                skill_id=str(req.skill_id) if req.skill_id else None,
                question_id=str(req.question_id) if req.question_id else None,
            )
        except Exception as exc:
            logger.warning("Knowledge retrieval failed (%s). Using resilient LOW_CONFIDENCE subgraph.", exc)
            return SocraticSubgraph(
                status=STATUS_LOW_CONFIDENCE,
                student_selected_option=(req.student_selected_option or "").strip().upper() or None,
                student_selected_option_text=req.options.get(req.student_selected_option.strip().upper()) if req.options else None,
            )

    decision, subgraph = await asyncio.gather(intent_task, _retrieve_kg())
    # If LLM classified it as C1 (pure persona inquiry), suppress KG usage
    if decision.category == IntentCategory.C1:
        subgraph = SocraticSubgraph(status="GENERAL_CHAT")
    return decision, subgraph


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/ask", response_model=SocraticAskResponse, summary="Ask Socratic AI Tutor (JSON response)")
async def ask_socratic_json(req: SocraticAskRequest) -> SocraticAskResponse:
    """Synchronous JSON Socratic tutor endpoint using decoupled dual-track architecture."""
    decision, subgraph = await _resolve_dual_track(req)
    selected_text = req.options.get(req.student_selected_option.strip().upper()) if req.options else None

    guidance_text, judge_result, is_fallback = await generate_socratic_guidance(
        question_latex=req.question_latex,
        student_selected_option=req.student_selected_option,
        correct_option=req.correct_option,
        subgraph_context=subgraph.to_dict(),
        options=req.options,
        student_selected_option_text=selected_text,
        student_query=req.student_query,
        routing_decision=decision,
        conversation_history=req.conversation_history,
    )

    val_status = resolve_validation_status(judge_result, is_fallback)
    transcript = [
        {"role": "student", "option": req.student_selected_option, "option_text": selected_text, "query": req.student_query},
        {"role": "tutor", "text": guidance_text, "is_fallback": is_fallback, "category": decision.category.value},
    ]

    interaction_id = log_interaction(
        student_id=str(req.student_id),
        question_id=str(req.question_id),
        archetype_pattern_id=subgraph.resolved_archetype_pattern_id,
        student_selected_option=req.student_selected_option,
        correct_option=req.correct_option,
        matched_trap_id=subgraph.matched_trap.id if subgraph.matched_trap else None,
        ai_guidance_transcript=transcript,
        validation_status=val_status,
        question_latex=req.question_latex,
        options=req.options,
    )

    return SocraticAskResponse(
        interaction_id=interaction_id,
        guidance_text=guidance_text,
        is_fallback=is_fallback,
        validation_status=val_status,
        rejection_reason=judge_result.rejection_reason,
        archetype_code=subgraph.anchor.pattern_code if subgraph.anchor else None,
        matched_trap_code=subgraph.matched_trap.trap_code if subgraph.matched_trap else None,
        subgraph_status=subgraph.status,
        intent_category=decision.category.value,
    )


@router.post("/ask-stream", summary="Ask Socratic AI Tutor via real-time SSE stream")
async def ask_socratic_stream(req: SocraticAskRequest) -> StreamingResponse:
    """Real-time SSE token stream (text/event-stream) with decoupled dual-track routing & pedagogical validation."""
    decision, subgraph = await _resolve_dual_track(req)
    selected_text = req.options.get(req.student_selected_option.strip().upper()) if req.options else None
    subgraph_dict = subgraph.to_dict()

    async def event_generator():
        # 0. Emit status event
        status_msg = {
            "type": "status",
            "message": "Gia sư đang phân tích thắc mắc của bạn...",
            "category": decision.category.value,
        }
        yield f"event: status\ndata: {json.dumps(status_msg, ensure_ascii=False)}\n\n"

        # 1. Emit metadata event
        meta_event = {
            "type": "metadata",
            "archetype_code": subgraph.anchor.pattern_code if subgraph.anchor else None,
            "matched_trap_code": subgraph.matched_trap.trap_code if subgraph.matched_trap else None,
            "subgraph_status": subgraph.status,
            "intent_category": decision.category.value,
        }
        yield f"event: metadata\ndata: {json.dumps(meta_event, ensure_ascii=False)}\n\n"

        # 2. Stream tokens and capture Judge validation metadata
        full_text_parts = []
        validation_meta: dict[str, Any] = {}
        stream_failed = False
        try:
            async for chunk in generate_socratic_guidance_stream(
                question_latex=req.question_latex,
                student_selected_option=req.student_selected_option,
                correct_option=req.correct_option,
                subgraph_context=subgraph_dict,
                options=req.options,
                student_selected_option_text=selected_text,
                student_query=req.student_query,
                routing_decision=decision,
                conversation_history=req.conversation_history,
                validation_meta=validation_meta,
            ):
                full_text_parts.append(chunk)
                payload = {"type": "token", "token": chunk}
                yield f"event: token\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        except Exception as stream_err:
            stream_failed = True
            logger.error("Error during stream generation: %s", stream_err)
            err_payload = {"type": "error", "error": str(stream_err)}
            yield f"event: error\ndata: {json.dumps(err_payload, ensure_ascii=False)}\n\n"

        # 3. Save log with real Judge validation status and emit completion event
        full_text = "".join(full_text_parts)
        is_fallback = bool(validation_meta.get("is_fallback", stream_failed))
        val_status = (
            "OVERRIDDEN"
            if stream_failed and not validation_meta.get("validation_status")
            else str(validation_meta.get("validation_status") or "PASSED")
        )
        transcript = [
            {"role": "student", "option": req.student_selected_option, "option_text": selected_text, "query": req.student_query},
            {"role": "tutor", "text": full_text, "is_fallback": is_fallback, "category": decision.category.value},
        ]
        interaction_id = log_interaction(
            student_id=str(req.student_id),
            question_id=str(req.question_id),
            archetype_pattern_id=subgraph.resolved_archetype_pattern_id,
            student_selected_option=req.student_selected_option,
            correct_option=req.correct_option,
            matched_trap_id=subgraph.matched_trap.id if subgraph.matched_trap else None,
            ai_guidance_transcript=transcript,
            validation_status=val_status,
            question_latex=req.question_latex,
            options=req.options,
        )

        done_payload = {
            "type": "done",
            "interaction_id": interaction_id,
            "validation_status": val_status,
            "is_fallback": is_fallback,
        }
        yield f"event: done\ndata: {json.dumps(done_payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---------------------------------------------------------------------------
# Human-in-the-Loop & Mentor Resolution Endpoints (Core Flow 4 - Phase 6)
# ---------------------------------------------------------------------------


@router.post(
    "/interactions/{interaction_id}/report",
    response_model=ReportInteractionResponse,
    summary="Report inaccurate/misleading AI tutor response",
)
def report_interaction(interaction_id: UUID, req: ReportInteractionRequest) -> ReportInteractionResponse:
    """Record student feedback on flawed AI guidance and route to responsible teacher."""
    clean_reason = req.reason.strip() if req.reason and req.reason.strip() else "Học sinh báo cáo câu trả lời AI chưa chính xác"
    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                _ensure_tutor_workflow_schema(cur)
                cur.execute(
                    f"""
                    UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    SET student_reported = TRUE,
                        report_reason = %s,
                        reported_by_student_id = COALESCE(%s::uuid, reported_by_student_id, student_id),
                        reported_at = COALESCE(reported_at, CURRENT_TIMESTAMP),
                        workflow_status = CASE
                            WHEN workflow_status IS NULL OR workflow_status IN ('', 'NONE')
                                THEN 'PENDING_TEACHER_REVIEW'
                            ELSE workflow_status
                        END
                    WHERE id = %s::uuid
                    RETURNING id::text AS id, student_reported, mentor_resolution, report_reason, workflow_status;
                    """,
                    (clean_reason, str(req.student_id) if req.student_id else None, str(interaction_id)),
                )
                row = cur.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail=f"Interaction log {interaction_id} not found")
                conn.commit()
                return ReportInteractionResponse(
                    id=row["id"],
                    student_reported=row["student_reported"],
                    mentor_resolution=row["mentor_resolution"],
                    report_reason=row.get("report_reason"),
                    workflow_status=row.get("workflow_status"),
                    message="Báo cáo câu trả lời sai đã được ghi nhận và chuyển tới Giáo viên phụ trách lớp.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to report interaction %s", interaction_id)
        raise HTTPException(status_code=500, detail=f"Database error reporting interaction: {exc}") from exc


@router.post(
    "/interactions/{interaction_id}/teacher-handle",
    response_model=InteractionWorkflowResponse,
    summary="Teacher handles student AI report and submits proposal/findings to Manager",
)
def teacher_handle_interaction(
    interaction_id: UUID,
    req: TeacherHandleInteractionRequest,
) -> InteractionWorkflowResponse:
    """Persist teacher handling and forward the report to Academic Manager review."""
    action_type = (req.action_type or "PEDAGOGICAL_FIX").strip().upper()
    if action_type not in {"EXEMPLAR", "TRAP", "VERIFIED_ACCURATE", "PEDAGOGICAL_FIX"}:
        action_type = "PEDAGOGICAL_FIX"

    proposal_payload = {
        "action_type": action_type,
        "teacher_id": str(req.teacher_id) if req.teacher_id else None,
        "teacher_name": req.teacher_name or "Giảng viên phụ trách",
        "teacher_notes": (req.teacher_notes or "").strip(),
        "golden_solution": (req.golden_solution or "").strip(),
        "socratic_steps": [s.strip() for s in (req.socratic_steps or []) if s and s.strip()],
        "correct_option": req.correct_option,
        "trap_code": (req.trap_code or "").strip(),
        "trap_name": (req.trap_name or "").strip(),
        "trap_option": req.trap_option,
        "trap_explanation": (req.trap_explanation or "").strip(),
        "trap_socratic_hint": (req.trap_socratic_hint or "").strip(),
    }
    next_status = "PENDING_MANAGER_REVIEW" if req.submit_to_manager else "TEACHER_HANDLED"

    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                _ensure_tutor_workflow_schema(cur)
                cur.execute(
                    f"""
                    SELECT id::text AS id, workflow_status
                    FROM {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    WHERE id = %s::uuid;
                    """,
                    (str(interaction_id),),
                )
                existing = cur.fetchone()
                if not existing:
                    raise HTTPException(status_code=404, detail=f"Interaction log {interaction_id} not found")

                current_status = (existing.get("workflow_status") or "").strip().upper()
                if current_status in {"PENDING_MANAGER_REVIEW", "APPROVED_BY_MANAGER"}:
                    raise HTTPException(
                        status_code=409,
                        detail="Bản đề xuất đang chờ Academic Manager xét duyệt hoặc đã được phê duyệt.",
                    )

                cur.execute(
                    f"""
                    UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    SET student_reported = TRUE,
                        workflow_status = %s,
                        teacher_id = COALESCE(%s::uuid, teacher_id),
                        teacher_name = COALESCE(%s, teacher_name),
                        teacher_action_type = %s,
                        teacher_notes = %s,
                        teacher_proposal_json = %s::jsonb,
                        teacher_handled_at = CURRENT_TIMESTAMP,
                        manager_decision = NULL,
                        manager_notes = NULL,
                        manager_reviewed_at = NULL
                    WHERE id = %s::uuid
                    RETURNING id::text AS id, workflow_status, mentor_resolution, teacher_action_type, teacher_name, teacher_notes;
                    """,
                    (
                        next_status,
                        str(req.teacher_id) if req.teacher_id else None,
                        req.teacher_name,
                        action_type,
                        (req.teacher_notes or "").strip(),
                        json.dumps(proposal_payload, ensure_ascii=False),
                        str(interaction_id),
                    ),
                )
                row = cur.fetchone()
                conn.commit()
                return InteractionWorkflowResponse(
                    id=row["id"],
                    workflow_status=row["workflow_status"],
                    mentor_resolution=row.get("mentor_resolution"),
                    teacher_action_type=row.get("teacher_action_type"),
                    teacher_name=row.get("teacher_name"),
                    teacher_notes=row.get("teacher_notes"),
                    message="Đã lưu phương án xử lý của Giáo viên và chuyển sang Quản lý (Manager) duyệt.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed teacher handle for interaction %s", interaction_id)
        raise HTTPException(status_code=500, detail=f"Database error handling interaction: {exc}") from exc


@router.post(
    "/interactions/{interaction_id}/manager-review",
    response_model=InteractionWorkflowResponse,
    summary="Manager reviews and approves/rejects teacher-handled AI error report",
)
def manager_review_interaction(
    interaction_id: UUID,
    req: ManagerReviewInteractionRequest,
) -> InteractionWorkflowResponse:
    """Approve (optionally committing exemplar/trap to KG) or reject back to Teacher."""
    decision = (req.decision or "").strip().upper()
    if decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=400, detail="Decision must be APPROVED or REJECTED")

    clean_manager_notes = (req.manager_notes or "").strip()
    if decision == "REJECTED" and len(clean_manager_notes) < 3:
        raise HTTPException(
            status_code=400,
            detail="Vui lòng nhập lý do từ chối (tối thiểu 3 ký tự) để Giảng viên tiếp tục chỉnh sửa.",
        )

    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                _ensure_tutor_workflow_schema(cur)
                cur.execute(
                    f"""
                    SELECT id::text AS id, workflow_status, archetype_pattern_id::text AS archetype_pattern_id,
                           question_id::text AS question_id, question_latex, correct_option,
                           student_selected_option, teacher_action_type, teacher_name,
                           teacher_notes, teacher_proposal_json, matched_trap_id::text AS matched_trap_id
                    FROM {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    WHERE id = %s::uuid;
                    """,
                    (str(interaction_id),),
                )
                row = cur.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail=f"Interaction log {interaction_id} not found")

                current_status = (row.get("workflow_status") or "").strip().upper()
                if current_status != "PENDING_MANAGER_REVIEW":
                    raise HTTPException(
                        status_code=409,
                        detail="Chỉ có thể xét duyệt đề xuất đang ở trạng thái chờ Academic Manager duyệt.",
                    )

                proposal_raw = row.get("teacher_proposal_json")
                if isinstance(proposal_raw, str):
                    try:
                        proposal = json.loads(proposal_raw)
                    except Exception:
                        proposal = {}
                elif isinstance(proposal_raw, dict):
                    proposal = proposal_raw
                else:
                    proposal = {}

                action_type = (row.get("teacher_action_type") or proposal.get("action_type") or "PEDAGOGICAL_FIX").upper()
                archetype_id = row.get("archetype_pattern_id")
                matched_trap_id = row.get("matched_trap_id")
                new_resolution: Optional[str] = None

                if decision == "APPROVED":
                    has_exemplar_fix = bool((proposal.get("golden_solution") or "").strip())
                    has_trap_fix = bool((proposal.get("trap_name") or "").strip() and (proposal.get("trap_explanation") or "").strip())

                    if has_exemplar_fix:
                        archetype_id = _ensure_target_archetype_id(cur, None, row)
                        cur.execute(
                            f"""
                            INSERT INTO {GRAPH_SCHEMA}.pattern_exemplars
                            (archetype_pattern_id, question_latex, golden_solution, correct_option, explanation_steps)
                            VALUES (%s::uuid, %s, %s, %s, %s::jsonb);
                            """,
                            (
                                archetype_id,
                                row.get("question_latex") or f"Question {row.get('question_id')}",
                                proposal["golden_solution"],
                                _sanitize_option_letter(proposal.get("correct_option") or row.get("correct_option"), "A"),
                                json.dumps(proposal.get("socratic_steps") or [], ensure_ascii=False),
                            ),
                        )
                        new_resolution = "OVERRIDDEN_EXEMPLAR_SAVED"

                    if has_trap_fix:
                        archetype_id = _ensure_target_archetype_id(cur, None, row)
                        trap_code = proposal.get("trap_code") or f"TRAP_MENTOR_{uuid4().hex[:8].upper()}"
                        cur.execute(
                            f"""
                            INSERT INTO {GRAPH_SCHEMA}.pattern_traps
                            (archetype_pattern_id, trap_code, trap_name, wrong_option, misconception_explanation, socratic_hint)
                            VALUES (%s::uuid, %s, %s, %s, %s, %s)
                            RETURNING id::text AS id;
                            """,
                            (
                                archetype_id,
                                trap_code,
                                proposal["trap_name"],
                                _sanitize_option_letter(proposal.get("trap_option") or row.get("student_selected_option"), "B"),
                                proposal["trap_explanation"],
                                proposal.get("trap_socratic_hint") or row.get("teacher_notes") or "Hãy kiểm tra kỹ điều kiện bài toán.",
                            ),
                        )
                        trap_inserted = cur.fetchone()
                        if trap_inserted:
                            matched_trap_id = trap_inserted["id"]
                        if not new_resolution:
                            new_resolution = "NEW_TRAP_ADDED"

                    if not new_resolution:
                        if action_type == "VERIFIED_ACCURATE":
                            new_resolution = "VERIFIED_ACCURATE"
                        else:
                            new_resolution = "MANAGER_APPROVED_FIX"

                    cur.execute(
                        f"""
                        UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                        SET workflow_status = 'APPROVED_BY_MANAGER',
                            mentor_resolution = %s,
                            matched_trap_id = COALESCE(%s::uuid, matched_trap_id),
                            manager_id = COALESCE(%s::uuid, manager_id),
                            manager_name = COALESCE(%s, manager_name),
                            manager_decision = 'APPROVED',
                            manager_notes = %s,
                            manager_reviewed_at = CURRENT_TIMESTAMP
                        WHERE id = %s::uuid;
                        """,
                        (
                            new_resolution,
                            matched_trap_id,
                            str(req.manager_id) if req.manager_id else None,
                            req.manager_name or "Quản lý học vụ",
                            (req.manager_notes or "").strip(),
                            str(interaction_id),
                        ),
                    )
                    conn.commit()
                    return InteractionWorkflowResponse(
                        id=str(interaction_id),
                        workflow_status="APPROVED_BY_MANAGER",
                        mentor_resolution=new_resolution,
                        teacher_action_type=action_type,
                        teacher_name=row.get("teacher_name"),
                        teacher_notes=row.get("teacher_notes"),
                        manager_decision="APPROVED",
                        manager_name=req.manager_name or "Quản lý học vụ",
                        manager_notes=(req.manager_notes or "").strip(),
                        message="Manager đã phê duyệt báo cáo xử lý của Giáo viên và hoàn tất lưu hệ thống.",
                    )

                # REJECTED -> return to teacher review
                cur.execute(
                    f"""
                    UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    SET workflow_status = 'REJECTED_RETURN_TO_TEACHER',
                        manager_id = COALESCE(%s::uuid, manager_id),
                        manager_name = COALESCE(%s, manager_name),
                        manager_decision = 'REJECTED',
                        manager_notes = %s,
                        manager_reviewed_at = CURRENT_TIMESTAMP
                    WHERE id = %s::uuid;
                    """,
                    (
                        str(req.manager_id) if req.manager_id else None,
                        req.manager_name or "Quản lý học vụ",
                        clean_manager_notes,
                        str(interaction_id),
                    ),
                )
                conn.commit()
                return InteractionWorkflowResponse(
                    id=str(interaction_id),
                    workflow_status="REJECTED_RETURN_TO_TEACHER",
                    mentor_resolution=None,
                    teacher_action_type=action_type,
                    teacher_name=row.get("teacher_name"),
                    teacher_notes=row.get("teacher_notes"),
                    manager_decision="REJECTED",
                    manager_name=req.manager_name or "Quản lý học vụ",
                    manager_notes=clean_manager_notes,
                    message="Manager đã trả lại báo cáo để Giáo viên bổ sung xử lý.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed manager review for interaction %s", interaction_id)
        raise HTTPException(status_code=500, detail=f"Database error reviewing interaction: {exc}") from exc


@router.post(
    "/interactions/{interaction_id}/resolve",
    response_model=InteractionWorkflowResponse,
    summary="Resolve or close AI tutor report directly (Manager/Director)",
)
def resolve_interaction(interaction_id: UUID, req: ResolveInteractionRequest) -> InteractionWorkflowResponse:
    """Resolve a reported interaction directly in PostgreSQL."""
    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                _ensure_tutor_workflow_schema(cur)
                cur.execute(
                    f"""
                    UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    SET mentor_resolution = %s,
                        workflow_status = 'APPROVED_BY_MANAGER',
                        manager_id = COALESCE(%s::uuid, manager_id),
                        manager_name = COALESCE(%s, manager_name),
                        manager_decision = 'APPROVED',
                        manager_notes = COALESCE(%s, manager_notes),
                        manager_reviewed_at = CURRENT_TIMESTAMP
                    WHERE id = %s::uuid
                    RETURNING id::text AS id, workflow_status, mentor_resolution, manager_name, manager_notes;
                    """,
                    (
                        (req.resolution or "VERIFIED_ACCURATE").strip(),
                        str(req.reviewer_id) if req.reviewer_id else None,
                        req.reviewer_name,
                        (req.notes or "").strip() or None,
                        str(interaction_id),
                    ),
                )
                row = cur.fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail=f"Interaction log {interaction_id} not found")
                conn.commit()
                return InteractionWorkflowResponse(
                    id=row["id"],
                    workflow_status=row["workflow_status"],
                    mentor_resolution=row.get("mentor_resolution"),
                    manager_decision="APPROVED",
                    manager_name=row.get("manager_name"),
                    manager_notes=row.get("manager_notes"),
                    message="Đã hoàn tất thẩm định và đóng báo cáo trên hệ thống.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to resolve interaction %s", interaction_id)
        raise HTTPException(status_code=500, detail=f"Database error resolving interaction: {exc}") from exc


@router.get(
    "/interactions",
    response_model=list[TutorInteractionItem],
    summary="List student AI tutor interaction logs for mentor audit",
)
def list_interactions(
    reported_only: bool = Query(default=False, description="Filter only interactions flagged by students"),
    limit: int = Query(default=50, ge=1, le=500, description="Page limit"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination"),
    student_id: Optional[UUID] = Query(default=None, description="Optional exact student UUID filter"),
) -> list[TutorInteractionItem]:
    """Retrieve interaction history enriched with Knowledge Graph Subgraph and review workflow metadata."""
    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                _ensure_tutor_workflow_schema(cur)
                conn.commit()
                cur.execute(
                    f"""
                    SELECT 
                        l.id::text AS id,
                        l.student_id::text AS student_id,
                        l.question_id::text AS question_id,
                        l.archetype_pattern_id::text AS archetype_pattern_id,
                        l.student_selected_option,
                        l.correct_option,
                        l.matched_trap_id::text AS matched_trap_id,
                        l.ai_guidance_transcript,
                        l.validation_status,
                        l.student_reported,
                        l.mentor_resolution,
                        to_char(l.created_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS created_at,
                        l.question_latex,
                        l.options_json,
                        l.report_reason,
                        l.reported_by_student_id::text AS reported_by_student_id,
                        to_char(l.reported_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS reported_at,
                        l.workflow_status,
                        l.teacher_id::text AS teacher_id,
                        l.teacher_name,
                        l.teacher_action_type,
                        l.teacher_notes,
                        l.teacher_proposal_json,
                        to_char(l.teacher_handled_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS teacher_handled_at,
                        l.manager_id::text AS manager_id,
                        l.manager_name,
                        l.manager_decision,
                        l.manager_notes,
                        to_char(l.manager_reviewed_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS manager_reviewed_at,
                        p.pattern_code,
                        p.pattern_name,
                        p.core_theorems AS core_theory_latex,
                        t.trap_code,
                        t.trap_name,
                        t.misconception_explanation
                    FROM {GRAPH_SCHEMA}.ai_tutor_interaction_logs l
                    LEFT JOIN {GRAPH_SCHEMA}.archetype_patterns p ON l.archetype_pattern_id = p.id
                    LEFT JOIN {GRAPH_SCHEMA}.pattern_traps t ON l.matched_trap_id = t.id
                    WHERE (%s = FALSE OR l.student_reported = TRUE)
                      AND (%s::uuid IS NULL OR l.student_id = %s::uuid)
                    ORDER BY l.created_at DESC
                    LIMIT %s OFFSET %s;
                    """,
                    (
                        reported_only,
                        str(student_id) if student_id else None,
                        str(student_id) if student_id else None,
                        limit,
                        offset,
                    ),
                )
                rows = cur.fetchall()
                results = []
                for r in rows:
                    transcript_raw = r["ai_guidance_transcript"]
                    if isinstance(transcript_raw, str):
                        try:
                            transcript_list = json.loads(transcript_raw)
                        except Exception:
                            transcript_list = []
                    elif isinstance(transcript_raw, list):
                        transcript_list = transcript_raw
                    else:
                        transcript_list = []

                    options_raw = r.get("options_json")
                    if isinstance(options_raw, str):
                        try:
                            options_dict = json.loads(options_raw)
                        except Exception:
                            options_dict = None
                    elif isinstance(options_raw, dict):
                        options_dict = options_raw
                    else:
                        options_dict = None

                    proposal_raw = r.get("teacher_proposal_json")
                    if isinstance(proposal_raw, str):
                        try:
                            proposal_dict = json.loads(proposal_raw)
                        except Exception:
                            proposal_dict = None
                    elif isinstance(proposal_raw, dict):
                        proposal_dict = proposal_raw
                    else:
                        proposal_dict = None

                    resolved_workflow = r.get("workflow_status")
                    if not resolved_workflow:
                        if r.get("mentor_resolution"):
                            resolved_workflow = "APPROVED_BY_MANAGER"
                        elif r.get("student_reported"):
                            resolved_workflow = "PENDING_TEACHER_REVIEW"

                    results.append(
                        TutorInteractionItem(
                            id=r["id"],
                            student_id=r["student_id"],
                            question_id=r["question_id"],
                            archetype_pattern_id=r["archetype_pattern_id"],
                            student_selected_option=r["student_selected_option"],
                            correct_option=r["correct_option"],
                            matched_trap_id=r["matched_trap_id"],
                            ai_guidance_transcript=transcript_list,
                            validation_status=r["validation_status"] or "PASSED",
                            student_reported=bool(r["student_reported"]),
                            mentor_resolution=r["mentor_resolution"],
                            created_at=r["created_at"] or "",
                            pattern_code=r["pattern_code"],
                            pattern_name=r["pattern_name"],
                            core_theory_latex=r["core_theory_latex"],
                            trap_code=r["trap_code"],
                            trap_name=r["trap_name"],
                            misconception_explanation=r["misconception_explanation"],
                            question_latex=r.get("question_latex"),
                            options=options_dict,
                            report_reason=r.get("report_reason"),
                            reported_by_student_id=r.get("reported_by_student_id"),
                            reported_at=r.get("reported_at"),
                            workflow_status=resolved_workflow,
                            teacher_id=r.get("teacher_id"),
                            teacher_name=r.get("teacher_name"),
                            teacher_action_type=r.get("teacher_action_type"),
                            teacher_notes=r.get("teacher_notes"),
                            teacher_proposal=proposal_dict,
                            teacher_handled_at=r.get("teacher_handled_at"),
                            manager_id=r.get("manager_id"),
                            manager_name=r.get("manager_name"),
                            manager_decision=r.get("manager_decision"),
                            manager_notes=r.get("manager_notes"),
                            manager_reviewed_at=r.get("manager_reviewed_at"),
                        )
                    )
                return results
    except Exception as exc:
        logger.exception("Failed to query interaction logs")
        raise HTTPException(status_code=500, detail=f"Database error querying interactions: {exc}") from exc


@router.post(
    "/interactions/{interaction_id}/override-exemplar",
    response_model=OverrideExemplarResponse,
    summary="Mentor Action 1: Override solution and save as golden PatternExemplar",
)
def override_exemplar(
    interaction_id: UUID,
    req: OverrideExemplarRequest,
) -> OverrideExemplarResponse:
    """Save an approved mentor solution as a new golden exemplar in the Knowledge Graph."""
    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                # 1. Fetch interaction details
                cur.execute(
                    f"""
                    SELECT id::text AS id, archetype_pattern_id::text AS archetype_pattern_id,
                           question_id::text AS question_id, question_latex, correct_option, ai_guidance_transcript
                    FROM {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    WHERE id = %s::uuid;
                    """,
                    (str(interaction_id),),
                )
                log_row = cur.fetchone()
                if not log_row:
                    raise HTTPException(status_code=404, detail=f"Interaction log {interaction_id} not found")

                target_archetype_id = _ensure_target_archetype_id(cur, req.archetype_pattern_id, log_row)

                question_latex = req.question_latex or log_row.get("question_latex") or f"Question {log_row['question_id']}"
                correct_opt = _sanitize_option_letter(req.correct_option or log_row.get("correct_option"), "A")

                # 2. Insert into pattern_exemplars
                cur.execute(
                    f"""
                    INSERT INTO {GRAPH_SCHEMA}.pattern_exemplars
                    (archetype_pattern_id, question_latex, golden_solution, correct_option, explanation_steps)
                    VALUES (%s::uuid, %s, %s, %s, %s::jsonb)
                    RETURNING id::text AS id;
                    """,
                    (
                        target_archetype_id,
                        question_latex,
                        req.golden_solution,
                        correct_opt,
                        json.dumps(req.explanation_steps, ensure_ascii=False),
                    ),
                )
                exemplar_row = cur.fetchone()
                exemplar_id = exemplar_row["id"] if exemplar_row else str(uuid4())

                # 3. Update interaction log
                cur.execute(
                    f"""
                    UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    SET mentor_resolution = 'OVERRIDDEN_EXEMPLAR_SAVED',
                        workflow_status = 'APPROVED_BY_MANAGER',
                        manager_decision = 'APPROVED',
                        manager_reviewed_at = CURRENT_TIMESTAMP
                    WHERE id = %s::uuid;
                    """,
                    (str(interaction_id),),
                )
                conn.commit()

                return OverrideExemplarResponse(
                    exemplar_id=exemplar_id,
                    archetype_pattern_id=target_archetype_id,
                    message="Lời giải mẫu chuẩn đã được lưu vào Knowledge Graph thành công.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to override exemplar for %s", interaction_id)
        raise HTTPException(status_code=500, detail=f"Database error overriding exemplar: {exc}") from exc


@router.post(
    "/interactions/{interaction_id}/add-trap",
    response_model=AddNewTrapResponse,
    summary="Mentor Action 2: Add novel cognitive trap to Knowledge Graph",
)
def add_new_trap(
    interaction_id: UUID,
    req: AddNewTrapRequest,
) -> AddNewTrapResponse:
    """Register a new student misconception/trap identified by the mentor."""
    try:
        with graph_connection() as conn:
            with conn.cursor() as cur:
                # 1. Fetch interaction details
                cur.execute(
                    f"""
                    SELECT id::text AS id, archetype_pattern_id::text AS archetype_pattern_id,
                           question_id::text AS question_id, question_latex, student_selected_option
                    FROM {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    WHERE id = %s::uuid;
                    """,
                    (str(interaction_id),),
                )
                log_row = cur.fetchone()
                if not log_row:
                    raise HTTPException(status_code=404, detail=f"Interaction log {interaction_id} not found")

                target_archetype_id = _ensure_target_archetype_id(cur, req.archetype_pattern_id, log_row)

                trap_code = req.trap_code or f"TRAP_MENTOR_{uuid4().hex[:8].upper()}"
                wrong_opt = _sanitize_option_letter(req.wrong_option or log_row.get("student_selected_option"), "B")

                # 2. Insert into pattern_traps
                cur.execute(
                    f"""
                    INSERT INTO {GRAPH_SCHEMA}.pattern_traps
                    (archetype_pattern_id, trap_code, trap_name, wrong_option, misconception_explanation, socratic_hint)
                    VALUES (%s::uuid, %s, %s, %s, %s, %s)
                    RETURNING id::text AS id, trap_code;
                    """,
                    (
                        target_archetype_id,
                        trap_code,
                        req.trap_name,
                        wrong_opt,
                        req.misconception_explanation,
                        req.socratic_hint,
                    ),
                )
                trap_row = cur.fetchone()
                trap_id = trap_row["id"] if trap_row else str(uuid4())

                # 3. Update interaction log
                cur.execute(
                    f"""
                    UPDATE {GRAPH_SCHEMA}.ai_tutor_interaction_logs
                    SET mentor_resolution = 'NEW_TRAP_ADDED',
                        workflow_status = 'APPROVED_BY_MANAGER',
                        manager_decision = 'APPROVED',
                        manager_reviewed_at = CURRENT_TIMESTAMP
                    WHERE id = %s::uuid;
                    """,
                    (str(interaction_id),),
                )
                conn.commit()

                return AddNewTrapResponse(
                    trap_id=trap_id,
                    trap_code=trap_code,
                    archetype_pattern_id=target_archetype_id,
                    message=f"Bẫy tư duy mới ({trap_code}) đã được bổ sung vào Knowledge Graph thành công.",
                )
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to add new trap for %s", interaction_id)
        raise HTTPException(status_code=500, detail=f"Database error adding trap: {exc}") from exc


@router.get("/view-mentor", response_class=HTMLResponse, summary="Serve Socratic Mentor Dashboard HTML")
def view_mentor_dashboard() -> HTMLResponse:
    """Serve the human-in-the-loop mentor dashboard web page."""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    rag_root = os.path.dirname(current_dir)
    engine_root = os.path.dirname(rag_root)
    possible_paths = [
        os.path.join(engine_root, "V-Eval-Ai_Engine.API", "wwwroot", "view-tutor-mentor.html"),
        os.path.join(rag_root, "static", "view-tutor-mentor.html"),
    ]
    for p in possible_paths:
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h3>view-tutor-mentor.html not found</h3>", status_code=404)


