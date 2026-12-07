# UPDATE LOG — V-Eval AI Engine

## [07/12/2026] - Sửa Lỗi Ghi Nhận `validation_status` Trong SSE Stream Gia Sư AI Socratic (`LOG-01`)

- **Đồng Bộ Kiểm Định LLM-as-a-Judge Cho `/api/v1/socratic/ask-stream` ([`socratic_engine.py`](./rag-service/socratic/socratic_engine.py), [`socratic_tutor.py`](./rag-service/routers/socratic_tutor.py))**:
  - Thêm hàm `resolve_validation_status(judge_result, is_fallback)` phân biệt chuẩn xác `PASSED`, `OVERRIDDEN` (khi Judge từ chối bản nháp) và `FALLBACK` (khi toàn bộ LLM draft lỗi/timeout).
  - Truyền `validation_meta` qua `generate_socratic_guidance_stream` để `ask_socratic_stream` bỏ hardcode `validation_status="PASSED"`, ghi đúng trạng thái thực vào `v_eval_ai.ai_tutor_interaction_logs`, gắn `is_fallback` vào `ai_guidance_transcript` và phát thêm trong sự kiện SSE `done`.
- **Kiểm Thử ([`test_socratic_engine.py`](./rag-service/tests/test_socratic_engine.py))**:
  - `python -m py_compile` đạt `exit code 0`; chạy 4 suite offline GraphRAG & Socratic (`test_hybrid_retriever.py`, `test_intent_router.py`, `test_novelty_detector.py`, `test_socratic_engine.py`) đạt **37 passed** (`0` failed).
