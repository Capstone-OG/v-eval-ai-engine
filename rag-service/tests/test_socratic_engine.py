"""
test_socratic_engine.py — Unit Tests for Socratic Engine & LLM-as-a-Judge (Offline)
===================================================================================
Covers prompt formatting, heuristic answer-leak defense, subgraph hydration,
and fallback logic without requiring external network access.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from socratic.intent_router import (
    IntentCategory,
    RoutingDecision,
    StudentMood,
    TargetFocus,
    heuristic_route,
)
from socratic.socratic_engine import (
    build_fallback_guidance,
    build_socratic_prompts,
    extract_subgraph_payload,
    generate_socratic_guidance_stream,
    resolve_validation_status,
)
from socratic.validator_judge import (
    JudgeValidationResult,
    _fast_heuristic_guard,
    build_judge_prompt,
    required_criteria,
)


def test_heuristic_detects_direct_answer_leaks():
    # Direct leak phrases
    assert _fast_heuristic_guard("Chào em, em hãy chọn phương án A nhé.", "A") is not None
    assert _fast_heuristic_guard("Do đó đáp án đúng là B.", "B") is not None
    assert _fast_heuristic_guard("Em hãy chọn A để được điểm tối đa.", "A") is not None
    assert _fast_heuristic_guard("kết quả là c", "C") is not None

    # Safe Socratic guidance should NOT trigger leak
    assert _fast_heuristic_guard("Em hãy xem lại công thức v_max = omega * A nhé.", "A") is None
    assert _fast_heuristic_guard("Tần số góc omega bằng bao nhiêu nhỉ?", "B") is None


def test_judge_prompt_construction():
    prompt = build_judge_prompt(
        ai_draft_response="Hãy kiểm tra chu kỳ T.",
        correct_option="A",
        core_theorems="1. omega = 2pi/T",
        student_selected_option="B",
    )
    assert "[BẢN THẢO CÂU TRẢ LỜI CỦA GIA SƯ AI]" in prompt
    assert "Đáp án đúng của câu hỏi: A" in prompt
    assert "Phương án học sinh đã chọn (SAI): B" in prompt
    assert "1. omega = 2pi/T" in prompt


def test_extract_subgraph_payload_with_matched_trap():
    subgraph = {
        "anchor": {
            "pattern_name": "Dao động điều hòa",
            "core_theorems": "v_max = omega * A",
            "fast_solving_heuristics": "Tính omega trước.",
        },
        "matched_trap": {
            "trap_name": "Quên số 2",
            "misconception_explanation": "Tính omega = pi/T thay vì 2pi/T.",
            "socratic_hint": "Một chu kỳ tương ứng bao nhiêu radian?",
        },
    }
    payload = extract_subgraph_payload(subgraph)
    assert payload["pattern_name"] == "Dao động điều hòa"
    assert payload["core_theorems"] == "v_max = omega * A"
    assert payload["trap_name"] == "Quên số 2"
    assert payload["misconception"] == "Tính omega = pi/T thay vì 2pi/T."
    assert payload["socratic_hint"] == "Một chu kỳ tương ứng bao nhiêu radian?"


def test_extract_subgraph_payload_with_candidate_traps():
    subgraph = {
        "anchor": {"pattern_name": "Hàm phân thức", "core_theorems": "Tiệm cận đứng: mẫu = 0"},
        "candidate_traps": [
            {
                "trap_name": "Quên nghiệm tử",
                "wrong_option": "B",
                "misconception_explanation": "Chưa kiểm tra nghiệm tử số.",
                "socratic_hint": "Thay x vào tử xem sao?",
            },
            {
                "trap_name": "Nhầm tiệm cận ngang",
                "wrong_option": "D",
                "misconception_explanation": "Nhầm bậc tử và mẫu.",
                "socratic_hint": "x tiến ra vô cực thì sao?",
            },
        ],
    }
    payload = extract_subgraph_payload(subgraph)
    assert "Quên nghiệm tử" in payload["misconception"]
    assert "Nhầm tiệm cận ngang" in payload["misconception"]


def test_build_socratic_prompts_enforces_guardrails():
    payload = {
        "pattern_name": "Dao động điều hòa",
        "core_theorems": "v_max = omega * A",
        "trap_name": "Lỗi omega",
        "misconception": "Tính sai omega",
        "socratic_hint": "Gợi ý chu kỳ",
    }
    sys_prompt, user_msg = build_socratic_prompts(
        question_latex="Tính v_max với A=5, T=0.5",
        student_selected_option="B",
        correct_option="A",
        subgraph_payload=payload,
        options={"A": "20pi", "B": "10pi"},
        student_selected_option_text="10pi cm/s",
    )
    assert "BÍ MẬT TUYỆT ĐỐI — CẤM NÓI RA" in sys_prompt
    assert "CẤM GIẢI THAY" in sys_prompt
    assert "Tính v_max với A=5, T=0.5" in user_msg
    assert "10pi cm/s" in user_msg


def test_build_fallback_guidance_contains_verified_theorems():
    payload = {
        "pattern_name": "Tiệm cận đồ thị hàm số",
        "core_theorems": "lim x->x0 = +-inf",
        "misconception": "Quên điều kiện mẫu khác nghiệm tử",
        "socratic_hint": "Tử số có bằng 0 tại x0 không?",
    }
    fb = build_fallback_guidance(payload)
    assert "💡 **Gợi ý phương pháp giải chuẩn (Tiệm cận đồ thị hàm số):**" in fb
    assert "lim x->x0 = +-inf" in fb
    assert "Quên điều kiện mẫu khác nghiệm tử" in fb
    assert "👉 *Câu hỏi gợi mở:* Tử số có bằng 0 tại x0 không?" in fb


def test_judge_validation_result_strict_pass():
    # All 3 criteria must be strictly satisfied
    res_pass = JudgeValidationResult(
        is_passed=True,
        revealed_direct_answer=False,
        consistent_with_ground_truth=True,
        grounded_in_theorems=True,
    )
    assert res_pass.is_passed is True

    res_leak = JudgeValidationResult(
        is_passed=False,
        revealed_direct_answer=True,
        consistent_with_ground_truth=True,
        grounded_in_theorems=True,
        rejection_reason="Leaked answer",
    )
    assert res_leak.is_passed is False


def test_build_socratic_prompts_c1_persona():
    payload = {
        "pattern_name": "Dao động điều hòa",
        "core_theorems": "v_max = omega * A",
        "trap_name": "Lỗi",
        "misconception": "Lỗi",
        "socratic_hint": "Gợi ý",
    }
    decision = RoutingDecision(
        category=IntentCategory.C1,
        student_mood=StudentMood.CURIOUS,
        target_focus=TargetFocus.PERSONA,
        has_task_context=True,
    )
    sys_prompt, user_msg = build_socratic_prompts(
        question_latex="Tính v_max",
        student_selected_option="B",
        correct_option="A",
        subgraph_payload=payload,
        student_query="Thầy có chức vụ gì trong trường?",
        routing_decision=decision,
    )
    assert "TÌNH HUỐNG C1: XÃ GIAO / HỎI VỀ GIA SƯ" in sys_prompt
    assert "TUYỆT ĐỐI KHÔNG nhồi nhét công thức toán" in sys_prompt
    assert "Thầy có chức vụ gì trong trường?" in user_msg


def test_build_socratic_prompts_c2_attitude_and_task():
    payload = {
        "pattern_name": "Dao động điều hòa",
        "core_theorems": "v_max = omega * A",
        "trap_name": "Quên omega",
        "misconception": "Nhầm công thức",
        "socratic_hint": "Xem lại omega",
    }
    decision = RoutingDecision(
        category=IntentCategory.C2,
        student_mood=StudentMood.SKEPTICAL,
        target_focus=TargetFocus.CONCEPT_EXPLANATION,
        has_task_context=True,
    )
    sys_prompt, user_msg = build_socratic_prompts(
        question_latex="Tính v_max",
        student_selected_option="B",
        correct_option="A",
        subgraph_payload=payload,
        options={"A": "20pi", "B": "10pi"},
        student_selected_option_text="10pi",
        student_query="Thầy có bằng thạc sĩ chưa mà bảo câu B của em sai?",
        routing_decision=decision,
    )
    assert "TÌNH HUỐNG C2: THÁI ĐỘ + THẮC MẮC BÀI TOÁN" in sys_prompt
    assert "Tiếp nhận thái độ/sự hoài nghi của học sinh với sự khiêm tốn" in sys_prompt
    assert "Thầy có bằng thạc sĩ chưa mà bảo câu B của em sai?" in user_msg


def test_build_socratic_prompts_c3_meta_question():
    payload = {
        "pattern_name": "Cực trị hàm số",
        "core_theorems": "f'(x) = 0 và đổi dấu",
        "trap_name": "Nghiệm bội chẵn",
        "misconception": "Bội chẵn không đổi dấu",
        "socratic_hint": "Kiểm tra dấu qua nghiệm",
    }
    decision = RoutingDecision(
        category=IntentCategory.C3,
        student_mood=StudentMood.CURIOUS,
        target_focus=TargetFocus.EXAM_VALIDITY,
        has_task_context=True,
    )
    sys_prompt, user_msg = build_socratic_prompts(
        question_latex="Tìm m để hàm có cực trị",
        student_selected_option="C",
        correct_option="A",
        subgraph_payload=payload,
        student_query="Đề này có cho thiếu điều kiện tham số m không thầy?",
        routing_decision=decision,
    )
    assert "TÌNH HUỐNG C3: NGHI NGỜ ĐỀ BÀI / TÍNH HỢP LỆ" in sys_prompt
    assert "Đánh giá cao tinh thần phản biện khoa học" in sys_prompt
    assert "Đề này có cho thiếu điều kiện tham số m không thầy?" in user_msg


def test_build_socratic_prompts_c5_external():
    payload = {
        "pattern_name": "Dạng bài chuẩn ĐGNL",
        "core_theorems": "Định lý",
        "trap_name": "Bẫy",
        "misconception": "Sai lầm",
        "socratic_hint": "Gợi ý",
    }
    decision = RoutingDecision(
        category=IntentCategory.C5,
        student_mood=StudentMood.NEUTRAL,
        target_focus=TargetFocus.STEP_HINT,
        has_task_context=False,
    )
    sys_prompt, user_msg = build_socratic_prompts(
        question_latex="Tính tích phân từ 0 đến 1 của x^2 dx",
        student_selected_option="",
        correct_option="",
        subgraph_payload=payload,
        student_query="Giải giúp em bài tích phân này với: int_0^1 x^2 dx",
        routing_decision=decision,
    )
    assert "TÌNH HUỐNG C5: CÂU HỎI MỞ / BÀI TOÁN NGOÀI HỆ THỐNG" in sys_prompt
    assert "int_0^1 x^2 dx" in user_msg


def test_adaptive_judge_criteria_by_category():
    c1_criteria = required_criteria("C1")
    assert "friendly_and_pedagogical" in c1_criteria
    assert "redirect_to_learning" in c1_criteria
    assert "grounded_in_theorems" not in c1_criteria

    c4_criteria = required_criteria("C4", grounded=True)
    assert "consistent_with_ground_truth" in c4_criteria
    assert "grounded_in_theorems" in c4_criteria

    c5_criteria = required_criteria("C5")
    assert "logically_sound_hint" in c5_criteria


def test_fallback_guidance_c1_c2_c3_c5():
    payload = {
        "pattern_name": "Dao động điều hòa",
        "core_theorems": "v_max = omega * A",
        "socratic_hint": "Xem lại omega",
    }
    fb_c1 = build_fallback_guidance(payload, category="C1")
    assert "Gia Sư AI Socratic" in fb_c1
    assert "v_max = omega * A" not in fb_c1  # C1 does NOT leak formulas

    fb_c2 = build_fallback_guidance(payload, category="C2", student_selected_option="B")
    assert "phương án **B**" in fb_c2
    assert "v_max = omega * A" in fb_c2

    fb_c3 = build_fallback_guidance(payload, category="C3")
    assert "tinh thần phản biện khoa học" in fb_c3

    fb_c5 = build_fallback_guidance(payload, category="C5")
    assert "xác định rõ các đại lượng đã cho" in fb_c5


def test_resolve_validation_status():
    passed = JudgeValidationResult(is_passed=True, revealed_direct_answer=False)
    rejected = JudgeValidationResult(is_passed=False, revealed_direct_answer=True, rejection_reason="Leak")

    assert resolve_validation_status(passed, is_fallback=False) == "PASSED"
    assert resolve_validation_status(passed, is_fallback=True) == "FALLBACK"
    assert resolve_validation_status(rejected, is_fallback=True) == "OVERRIDDEN"
    assert resolve_validation_status(None, is_fallback=False) == "OVERRIDDEN"


def test_ask_socratic_stream_logs_real_judge_validation_status():
    import asyncio
    import json
    from unittest.mock import AsyncMock, patch
    from uuid import uuid4
    from fastapi.testclient import TestClient
    from main import app
    from graph.hybrid_retriever import SocraticSubgraph

    client = TestClient(app)
    request_payload = {
        "student_id": str(uuid4()),
        "question_id": str(uuid4()),
        "question_latex": "Tìm m để $y = x^2 - 2mx$ đồng biến trên $(1, +\\infty)$",
        "options": {"A": "$m \\le 1$", "B": "$m > 1$"},
        "student_selected_option": "B",
        "correct_option": "A",
        "student_query": "Vì sao câu B sai vậy thầy?",
    }
    decision = RoutingDecision(
        category=IntentCategory.C4,
        student_mood=StudentMood.CURIOUS,
        target_focus=TargetFocus.CONCEPT_EXPLANATION,
        has_task_context=True,
    )
    subgraph = SocraticSubgraph(status="LOW_CONFIDENCE")

    # 1. Verify generate_socratic_guidance_stream populates validation_meta
    rejected_judge = JudgeValidationResult(
        is_passed=False,
        revealed_direct_answer=True,
        rejection_reason="Direct option leak",
    )

    async def _collect_meta():
        meta = {}
        chunks = []
        with patch(
            "socratic.socratic_engine.generate_socratic_guidance",
            new=AsyncMock(return_value=("Fallback an toàn", rejected_judge, True)),
        ):
            async for chunk in generate_socratic_guidance_stream(
                question_latex="q",
                student_selected_option="B",
                correct_option="A",
                subgraph_context={},
                validation_meta=meta,
            ):
                chunks.append(chunk)
        return "".join(chunks), meta

    streamed_text, meta = asyncio.run(_collect_meta())
    assert streamed_text == "Fallback an toàn"
    assert meta["validation_status"] == "OVERRIDDEN"
    assert meta["is_fallback"] is True

    # 2. Verify /ask-stream logs OVERRIDDEN, FALLBACK, and PASSED accurately (never hardcoded PASSED)
    cases = [
        (JudgeValidationResult(is_passed=False, revealed_direct_answer=True, rejection_reason="Leak"), True, "OVERRIDDEN"),
        (JudgeValidationResult(is_passed=True, revealed_direct_answer=False, rejection_reason="LLM timeout"), True, "FALLBACK"),
        (JudgeValidationResult(is_passed=True, revealed_direct_answer=False), False, "PASSED"),
    ]

    for judge_res, expected_fallback, expected_status in cases:
        with (
            patch("routers.socratic_tutor._resolve_dual_track", new=AsyncMock(return_value=(decision, subgraph))),
            patch(
                "socratic.socratic_engine.generate_socratic_guidance",
                new=AsyncMock(return_value=("Gợi mở bước đầu", judge_res, expected_fallback)),
            ),
            patch("routers.socratic_tutor.log_interaction", return_value="int-log-123") as mock_log,
        ):
            resp = client.post("/api/v1/socratic/ask-stream", json=request_payload)
            assert resp.status_code == 200
            mock_log.assert_called_once()
            logged_kwargs = mock_log.call_args.kwargs
            assert logged_kwargs["validation_status"] == expected_status
            assert logged_kwargs["ai_guidance_transcript"][1]["is_fallback"] is expected_fallback

            done_lines = [
                line.replace("data: ", "", 1)
                for line in resp.text.splitlines()
                if line.startswith("data: ") and '"done"' in line
            ]
            assert len(done_lines) == 1
            done_json = json.loads(done_lines[0])
            assert done_json["interaction_id"] == "int-log-123"
            assert done_json["validation_status"] == expected_status
            assert done_json["is_fallback"] is expected_fallback


def test_curriculum_material_subgraph_does_not_pass_material_id_as_archetype_fk():
    """Verify CURRICULUM_MATERIAL anchors never pass content material UUID as archetype_pattern_id."""
    import json
    from unittest.mock import AsyncMock, MagicMock, patch
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from graph.hybrid_retriever import ArchetypeNode, SCOPE_CURRICULUM_MATERIAL, SocraticSubgraph
    from routers.socratic_tutor import log_interaction, router
    from socratic.intent_router import IntentCategory, RoutingDecision, StudentMood, TargetFocus
    from socratic.validator_judge import JudgeValidationResult

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    mat_anchor = ArchetypeNode(
        id="e2a72be0-8213-5984-a860-3a172e40bae6",
        pattern_code="CURRICULUM_e2a72be0",
        pattern_name="Tài liệu học tập ĐGNL",
        skill_id="11111111-1111-1111-1111-111111111111",
        core_theorems="Định lý chuẩn",
        fast_solving_heuristics=None,
        similarity=0.98,
    )
    subgraph = SocraticSubgraph(
        status="GROUNDED",
        scope=SCOPE_CURRICULUM_MATERIAL,
        anchor=mat_anchor,
        archetype_pattern_id=None,
    )
    decision = RoutingDecision(
        category=IntentCategory.C4,
        student_mood=StudentMood.CURIOUS,
        target_focus=TargetFocus.CONCEPT_EXPLANATION,
        has_task_context=True,
    )
    judge_res = JudgeValidationResult(is_passed=True, revealed_direct_answer=False)

    request_payload = {
        "student_id": "11111111-1111-1111-1111-111111111111",
        "question_id": "22222222-2222-2222-2222-222222222222",
        "question_latex": "Giải $x^2 - 4 = 0$",
        "options": {"A": "x=2", "B": "x=±2", "C": "x=-2", "D": "vô nghiệm"},
        "student_selected_option": "A",
        "correct_option": "B",
    }

    with (
        patch("routers.socratic_tutor._resolve_dual_track", new=AsyncMock(return_value=(decision, subgraph))),
        patch(
            "socratic.socratic_engine.generate_socratic_guidance",
            new=AsyncMock(return_value=("Bạn kiểm tra thêm nghiệm âm nhé.", judge_res, False)),
        ),
        patch("routers.socratic_tutor.log_interaction", return_value="int-curr-1") as mock_log,
    ):
        resp_json = client.post("/api/v1/socratic/ask", json=request_payload)
        assert resp_json.status_code == 200
        assert mock_log.call_args.kwargs["archetype_pattern_id"] is None
        assert resp_json.json()["archetype_code"] == "CURRICULUM_e2a72be0"
        assert resp_json.json()["interaction_id"] == "int-curr-1"

        mock_log.reset_mock()
        resp_stream = client.post("/api/v1/socratic/ask-stream", json=request_payload)
        assert resp_stream.status_code == 200
        assert mock_log.call_args.kwargs["archetype_pattern_id"] is None
        done_lines = [
            line.replace("data: ", "", 1)
            for line in resp_stream.text.splitlines()
            if line.startswith("data: ") and '"done"' in line
        ]
        assert json.loads(done_lines[0])["interaction_id"] == "int-curr-1"

    # Also verify log_interaction clears non-existent archetype FK before INSERT
    cur = MagicMock()
    cur.fetchone.side_effect = [None, {"id": "saved-uuid-999"}]
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    ctx = MagicMock()
    ctx.__enter__.return_value = conn

    with patch("routers.socratic_tutor.graph_connection", return_value=ctx):
        saved_id = log_interaction(
            student_id="11111111-1111-1111-1111-111111111111",
            question_id="22222222-2222-2222-2222-222222222222",
            archetype_pattern_id="e2a72be0-8213-5984-a860-3a172e40bae6",
            student_selected_option="A",
            correct_option="B",
            matched_trap_id=None,
            ai_guidance_transcript=[{"role": "tutor", "text": "hint"}],
            validation_status="PASSED",
        )
        assert saved_id == "saved-uuid-999"
        insert_call_params = cur.execute.call_args_list[-1].args[1]
        assert insert_call_params[2] is None


def test_override_exemplar_and_add_trap_auto_provision_archetype_when_null():
    """Verify Manager KG writes succeed on CURRICULUM_MATERIAL logs without archetype_pattern_id and sanitize NONE."""
    from unittest.mock import MagicMock, patch
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from routers.socratic_tutor import router

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    interaction_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    question_id = "22222222-2222-2222-2222-222222222222"
    skill_id = "33333333-3333-3333-3333-333333333333"
    provisioned_arch_id = "44444444-4444-4444-4444-444444444444"

    # 1. Test /override-exemplar when archetype_pattern_id is NULL
    cur = MagicMock()
    cur.fetchone.side_effect = [
        {
            "id": interaction_id,
            "archetype_pattern_id": None,
            "question_id": question_id,
            "question_latex": "Số tam giác từ 10 điểm",
            "correct_option": "A",
            "ai_guidance_transcript": [],
        },
        None,  # SELECT archetype_patterns WHERE skill_id = ... -> not seeded yet
        {"id": provisioned_arch_id},  # INSERT archetype_patterns RETURNING id
        {"id": "55555555-5555-5555-5555-555555555555"},  # INSERT pattern_exemplars RETURNING id
    ]
    conn = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    ctx = MagicMock()
    ctx.__enter__.return_value = conn

    with (
        patch("routers.socratic_tutor.graph_connection", return_value=ctx),
        patch(
            "routers.socratic_tutor._lookup_content_skill_metadata",
            return_value=(skill_id, "Tổ hợp chập", "C(n,k)"),
        ),
    ):
        resp = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/override-exemplar",
            json={
                "golden_solution": "Chọn 3 điểm từ 10 điểm có $C_{10}^3 = 120$ tam giác.",
                "correct_option": "A",
                "explanation_steps": ["Bước 1: Chọn 3 điểm", "Bước 2: Tính C(10,3)"],
            },
        )
        assert resp.status_code == 200
        assert resp.json()["archetype_pattern_id"] == provisioned_arch_id

    # 2. Test /add-trap when archetype_pattern_id is NULL and wrong_option was NONE
    cur2 = MagicMock()
    cur2.fetchone.side_effect = [
        {
            "id": interaction_id,
            "archetype_pattern_id": None,
            "question_id": question_id,
            "question_latex": "Số tam giác từ 10 điểm",
            "student_selected_option": "NONE",
        },
        {"id": provisioned_arch_id},  # Existing archetype found by skill_id
        {"id": "66666666-6666-6666-6666-666666666666", "trap_code": "TRAP_PERM"},
    ]
    conn2 = MagicMock()
    conn2.cursor.return_value.__enter__.return_value = cur2
    ctx2 = MagicMock()
    ctx2.__enter__.return_value = conn2

    with (
        patch("routers.socratic_tutor.graph_connection", return_value=ctx2),
        patch(
            "routers.socratic_tutor._lookup_content_skill_metadata",
            return_value=(skill_id, "Tổ hợp chập", "C(n,k)"),
        ),
    ):
        resp_trap = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/add-trap",
            json={
                "trap_code": "TRAP_PERM",
                "trap_name": "Nhầm chỉnh hợp với tổ hợp",
                "misconception_explanation": "Tam giác không phân biệt thứ tự 3 đỉnh.",
                "socratic_hint": "Tam giác ABC và BAC có khác nhau không?",
                "wrong_option": "NONE",
            },
        )
        assert resp_trap.status_code == 200
        assert resp_trap.json()["archetype_pattern_id"] == provisioned_arch_id
        trap_insert_params = [
            call.args[1]
            for call in cur2.execute.call_args_list
            if "INSERT INTO" in call.args[0] and "pattern_traps" in call.args[0]
        ][0]
        assert trap_insert_params[3] == "B"
