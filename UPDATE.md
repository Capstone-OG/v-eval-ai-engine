# UPDATE LOG — V-Eval AI Engine

## [09/12/2026] - Sửa Lỗi Khóa Ngoại `archetype_pattern_id` & Tự Khởi Tạo Node Knowledge Graph Khi Ghi Exemplar/Trap

- **Tách ID Học Liệu & Chặn Lỗi FK Khi Ghi Log ([`hybrid_retriever.py`](./rag-service/graph/hybrid_retriever.py), [`socratic_tutor.py`](./rag-service/routers/socratic_tutor.py))**:
  - Thêm `SocraticSubgraph.resolved_archetype_pattern_id` và `_resolve_existing_fk` để nhánh `CURRICULUM_MATERIAL` không lấy nhầm `material_id` làm FK `archetype_pattern_id`, đảm bảo lưu đủ log và trả `interaction_id` thật.
- **Tự Gắn/Tạo Node `archetype_patterns` & Lọc `"NONE"` Khi Lưu Exemplar/Trap ([`socratic_tutor.py`](./rag-service/routers/socratic_tutor.py))**:
  - Thêm `_ensure_target_archetype_id` cho `/override-exemplar`, `/add-trap` và `/manager-review` (tự tra `skill_id`/`title`/`content` từ `v_eval_content` qua `content_connection`, tìm hoặc upsert nút `archetype_patterns` và cập nhật lại log) kèm `_sanitize_option_letter` chặn `"NONE"` ghi vào `pattern_traps.wrong_option`.
- **Kiểm Thử ([`test_hybrid_retriever.py`](./rag-service/tests/test_hybrid_retriever.py), [`test_socratic_engine.py`](./rag-service/tests/test_socratic_engine.py))**:
  - `python -m py_compile` exit `0`; `pytest` trên 5 suite đạt **50 passed** (`0` failed, `13.59s`).
