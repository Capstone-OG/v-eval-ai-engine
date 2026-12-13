"""
test_socratic_mentor.py — Unit Tests for Mentor Human-in-the-Loop & Resolution APIs
=====================================================================================
Validates report flagging, interaction querying, exemplar override, and novel trap creation.
"""

from __future__ import annotations

import os
import sys
from unittest.mock import MagicMock, patch
from uuid import uuid4

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_report_interaction_success():
    interaction_id = uuid4()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {
        "id": str(interaction_id),
        "student_reported": True,
        "mentor_resolution": "REPORTED: AI gợi ý sai công thức",
    }
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        response = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/report",
            json={"reason": "AI gợi ý sai công thức"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(interaction_id)
        assert data["student_reported"] is True
        assert "REPORTED" in data["mentor_resolution"]


def test_report_interaction_not_found():
    interaction_id = uuid4()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        response = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/report",
            json={"reason": "Gợi ý sai"},
        )

        assert response.status_code == 404
        assert "not found" in response.json()["detail"]


def test_list_interactions_success():
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [
        {
            "id": str(uuid4()),
            "student_id": str(uuid4()),
            "question_id": str(uuid4()),
            "archetype_pattern_id": str(uuid4()),
            "student_selected_option": "B",
            "correct_option": "A",
            "matched_trap_id": str(uuid4()),
            "ai_guidance_transcript": [{"role": "tutor", "text": "Gợi ý"}],
            "validation_status": "PASSED",
            "student_reported": True,
            "mentor_resolution": "REPORTED_BY_STUDENT",
            "created_at": "2026-10-12T10:00:00Z",
            "pattern_code": "MATH_01",
            "pattern_name": "Tiệm cận",
            "core_theory_latex": "y = a/c",
            "trap_code": "TRAP_01",
            "trap_name": "Quên mẫu",
            "misconception_explanation": "Mẫu số khác không",
        }
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        response = client.get("/api/v1/socratic/interactions?reported_only=true&limit=10")

        assert response.status_code == 200
        items = response.json()
        assert len(items) == 1
        assert items[0]["pattern_code"] == "MATH_01"
        assert items[0]["student_reported"] is True


def test_override_exemplar_success():
    interaction_id = uuid4()
    archetype_id = uuid4()
    new_exemplar_id = uuid4()

    mock_cursor = MagicMock()
    # First fetch interaction, then verify archetype FK, then fetch inserted exemplar
    mock_cursor.fetchone.side_effect = [
        {
            "id": str(interaction_id),
            "archetype_pattern_id": str(archetype_id),
            "question_id": str(uuid4()),
            "correct_option": "A",
            "ai_guidance_transcript": [],
        },
        {"id": str(archetype_id)},
        # Fetch inserted exemplar
        {"id": str(new_exemplar_id)},
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        payload = {
            "golden_solution": "Lời giải chuẩn của mentor: $x = \\frac{1}{2}$",
            "explanation_steps": ["Bước 1: Tìm TXĐ", "Bước 2: Giải nghiệm"],
        }
        response = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/override-exemplar",
            json=payload,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["exemplar_id"] == str(new_exemplar_id)
        assert data["archetype_pattern_id"] == str(archetype_id)


def test_add_new_trap_success():
    interaction_id = uuid4()
    archetype_id = uuid4()
    new_trap_id = uuid4()

    mock_cursor = MagicMock()
    mock_cursor.fetchone.side_effect = [
        {
            "id": str(interaction_id),
            "archetype_pattern_id": str(archetype_id),
            "student_selected_option": "D",
        },
        {"id": str(archetype_id)},
        {"id": str(new_trap_id), "trap_code": "TRAP_MENTOR_CUSTOM_01"},
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        payload = {
            "trap_name": "Nhầm dấu trừ thành cộng",
            "misconception_explanation": "Học sinh quên đổi dấu khi chuyển vế",
            "socratic_hint": "Khi chuyển số hạng qua dấu bằng thì dấu của nó thay đổi như thế nào?",
            "wrong_option": "D",
            "trap_code": "TRAP_MENTOR_CUSTOM_01",
        }
        response = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/add-trap",
            json=payload,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["trap_id"] == str(new_trap_id)
        assert data["trap_code"] == "TRAP_MENTOR_CUSTOM_01"


def test_teacher_handle_blocks_when_pending_manager_or_approved():
    interaction_id = uuid4()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {
        "id": str(interaction_id),
        "workflow_status": "PENDING_MANAGER_REVIEW",
    }
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        response = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/teacher-handle",
            json={"action_type": "EXEMPLAR", "teacher_notes": "Thử sửa lại khi đang chờ duyệt", "golden_solution": "x = 2"},
        )

        assert response.status_code == 409


def test_teacher_handle_allows_resubmit_after_rejection():
    interaction_id = uuid4()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.side_effect = [
        {"id": str(interaction_id), "workflow_status": "REJECTED_RETURN_TO_TEACHER"},
        {
            "id": str(interaction_id),
            "workflow_status": "PENDING_MANAGER_REVIEW",
            "mentor_resolution": None,
            "teacher_action_type": "EXEMPLAR",
            "teacher_name": "GV Toán",
            "teacher_notes": "Đã bổ sung bước phân tích điều kiện",
        },
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        response = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/teacher-handle",
            json={
                "action_type": "EXEMPLAR",
                "teacher_name": "GV Toán",
                "teacher_notes": "Đã bổ sung bước phân tích điều kiện",
                "golden_solution": "Điều kiện x > 0 nên nghiệm là x = 2",
                "socratic_steps": ["Kiểm tra tập xác định", "Đối chiếu nghiệm"],
                "submit_to_manager": True,
            },
        )

        assert response.status_code == 200
        assert response.json()["workflow_status"] == "PENDING_MANAGER_REVIEW"


def test_manager_review_reject_requires_reason_and_returns_to_teacher():
    interaction_id = uuid4()
    mock_cursor = MagicMock()
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        empty_reject = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/manager-review",
            json={"decision": "REJECTED", "manager_notes": " "},
        )
        assert empty_reject.status_code == 400

        mock_cursor.fetchone.return_value = {
            "id": str(interaction_id),
            "workflow_status": "PENDING_MANAGER_REVIEW",
            "archetype_pattern_id": str(uuid4()),
            "question_id": str(uuid4()),
            "question_latex": "Giải phương trình",
            "correct_option": "A",
            "student_selected_option": "B",
            "teacher_action_type": "EXEMPLAR",
            "teacher_name": "GV Toán",
            "teacher_notes": "Chỉnh sửa bước 2",
            "teacher_proposal_json": {"golden_solution": "x = 1"},
            "matched_trap_id": None,
        }
        valid_reject = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/manager-review",
            json={"decision": "REJECTED", "manager_name": "Academic Manager", "manager_notes": "Thiếu bước kiểm tra điều kiện mẫu"},
        )
        assert valid_reject.status_code == 200
        assert valid_reject.json()["workflow_status"] == "REJECTED_RETURN_TO_TEACHER"
        assert "điều kiện mẫu" in valid_reject.json()["manager_notes"]


def test_manager_review_approve_commits_combined_solution_and_trap():
    interaction_id = uuid4()
    archetype_id = uuid4()
    trap_id = uuid4()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.side_effect = [
        {
            "id": str(interaction_id),
            "workflow_status": "PENDING_MANAGER_REVIEW",
            "archetype_pattern_id": str(archetype_id),
            "question_id": str(uuid4()),
            "question_latex": "Tìm tiệm cận",
            "correct_option": "A",
            "student_selected_option": "B",
            "teacher_action_type": "EXEMPLAR",
            "teacher_name": "GV Toán",
            "teacher_notes": "Đã sửa đầy đủ",
            "teacher_proposal_json": {
                "golden_solution": "Tiệm cận đứng x = 1",
                "socratic_steps": ["Kiểm tra nghiệm tử và mẫu"],
                "trap_code": "TRAP_CUSTOM_02",
                "trap_name": "Quên rút gọn tử",
                "trap_option": "B",
                "trap_explanation": "Nghiệm mẫu trùng nghiệm tử",
                "trap_socratic_hint": "Hãy thế nghiệm mẫu vào tử",
            },
            "matched_trap_id": None,
        },
        {"id": str(archetype_id)},
        {"id": str(archetype_id)},
        {"id": str(trap_id)},
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    with patch("routers.socratic_tutor.graph_connection") as mock_ctx:
        mock_ctx.return_value.__enter__.return_value = mock_conn

        response = client.post(
            f"/api/v1/socratic/interactions/{interaction_id}/manager-review",
            json={"decision": "APPROVED", "manager_name": "Academic Manager", "manager_notes": "Đồng ý"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["workflow_status"] == "APPROVED_BY_MANAGER"
        assert data["mentor_resolution"] == "OVERRIDDEN_EXEMPLAR_SAVED"

