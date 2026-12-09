# UPDATE LOG — V-Eval AI Engine

## [09/12/2026] - Sửa Lỗi Khóa Ngoại `archetype_pattern_id` Khi Ghi Log Tương Tác Nhánh `CURRICULUM_MATERIAL`

- **Tách ID Học Liệu Khỏi `archetype_pattern_id` ([`hybrid_retriever.py`](./rag-service/graph/hybrid_retriever.py))**:
  - Thêm `SCOPE_CURRICULUM_MATERIAL`, `archetype_pattern_id` và `resolved_archetype_pattern_id` trên `SocraticSubgraph` để nhánh `CURRICULUM_MATERIAL` chỉ gắn `archetype_pattern_id` khi tra được bản ghi thật trong `v_eval_ai.archetype_patterns` (không lấy nhầm `material_id` gây lỗi FK `ai_tutor_interaction_logs_archetype_pattern_id_fkey`).
- **Chặn Lỗi FK Trước Khi `INSERT` ([`socratic_tutor.py`](./rag-service/routers/socratic_tutor.py))**:
  - Cập nhật `/ask` & `/ask-stream` dùng `subgraph.resolved_archetype_pattern_id`, đồng thời thêm `_resolve_existing_fk` trong `log_interaction` kiểm tra khóa ngoại hợp lệ trước khi ghi vào `v_eval_ai.ai_tutor_interaction_logs` (không còn rớt log trả `interaction_id = null`).
- **Kiểm Thử ([`test_hybrid_retriever.py`](./rag-service/tests/test_hybrid_retriever.py), [`test_socratic_engine.py`](./rag-service/tests/test_socratic_engine.py))**:
  - `python -m py_compile` exit `0`; `pytest` trên 5 suite (`test_hybrid_retriever.py`, `test_intent_router.py`, `test_novelty_detector.py`, `test_socratic_engine.py`, `test_diagnostic.py`) đạt **49 passed** (`0` failed).
