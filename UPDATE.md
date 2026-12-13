# CẬP NHẬT TIẾN ĐỘ (UPDATE) - V-EVAL AI ENGINE SERVICE

## [13/12/2026] - Chuẩn Hóa Luồng Kiểm Duyệt Gia Sư AI 2 Cấp (Teacher -> Academic Manager) & Hiển Thị Cho Học Sinh
- **Bảo Vệ Trạng Thái & Gộp Đề Xuất ([socratic_tutor.py](./rag-service/routers/socratic_tutor.py))**:
  - Cập nhật `teacher_handle_interaction`: chặn sửa khi đang `PENDING_MANAGER_REVIEW` hoặc đã `APPROVED_BY_MANAGER` (`409`), cho phép tiếp tục chỉnh sửa & gửi lại khi ở `PENDING_TEACHER_REVIEW` hoặc `REJECTED_RETURN_TO_TEACHER`.
  - Cập nhật `manager_review_interaction`: chỉ xét duyệt khi ở `PENDING_MANAGER_REVIEW`, bắt buộc lý do `manager_notes` (`>= 3` ký tự, trả `400` nếu thiếu) khi `REJECTED`, và lưu đồng bộ cả `golden_solution` (`pattern_exemplars`) lẫn `trap` (`pattern_traps`) khi `APPROVED` while giữ nguyên `teacher_proposal_json` cho học sinh xem lại.
  - Mở rộng `GET /api/v1/socratic/interactions` hỗ trợ lọc `student_id` (tăng `limit` tối đa lên `500`).
- **Kiểm Thử ([test_socratic_mentor.py](./rag-service/tests/test_socratic_mentor.py))**:
  - `pytest tests/test_socratic_mentor.py tests/test_socratic_engine.py -v`: **26 passed** (`0` failed, `9.96s`).
