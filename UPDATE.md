# UPDATE LOG — V-Eval AI Engine

## [05/12/2026] Việt Hóa Nhận Xét Chẩn Đoán & Quy Trình 3 Cấp Báo Cáo Lỗi Gia Sư AI (`socratic_tutor.py`)

- **Cải Thiện Prompt & Fallback Nhận Xét Đầu Vào ([diagnostic.py](./rag-service/routers/diagnostic.py))**:
  - Chuyển toàn bộ tên lớp đề xuất trong `_generate_rule_based_commentary` và `_generate_ai_commentary` sang tiếng Việt tự nhiên (`Cơ bản (Nền tảng)`, `Tăng tốc`, `Bứt phá`), không truyền mã enum tiếng Anh vào prompt và yêu cầu LLM xuất văn bản thuần không kèm Markdown thô `**`.
- **Workflow 3 Cấp Báo Cáo Câu Trả Lời Gia Sư AI Trong PostgreSQL ([socratic_tutor.py](./rag-service/routers/socratic_tutor.py))**:
  - Bổ sung `_ensure_tutor_workflow_schema(cur)` tự động đảm bảo 17 cột workflow và ngữ cảnh câu hỏi trên `v_eval_ai.ai_tutor_interaction_logs` (`question_latex`, `options_json`, `report_reason`, `reported_by_student_id`, `reported_at`, `workflow_status`, thông tin Giáo viên xử lý & Manager duyệt).
  - Cập nhật `POST /api/v1/socratic/interactions/{interaction_id}/report` set `workflow_status = 'PENDING_TEACHER_REVIEW'` và giữ `mentor_resolution = NULL` để báo cáo mới luôn hiển thị ở hàng đợi chờ xử lý của Giáo viên.
  - Triển khai `POST /api/v1/socratic/interactions/{interaction_id}/teacher-handle` (`PENDING_MANAGER_REVIEW`), `POST /api/v1/socratic/interactions/{interaction_id}/manager-review` (`APPROVED_BY_MANAGER` kèm ghi `pattern_exemplars`/`pattern_traps` khi có `archetype_pattern_id`, hoặc `REJECTED_RETURN_TO_TEACHER`), và `POST /api/v1/socratic/interactions/{interaction_id}/resolve`.
- **Kiểm Thử**: `python -m py_compile rag-service/routers/socratic_tutor.py` thành công (`exit code 0`).
