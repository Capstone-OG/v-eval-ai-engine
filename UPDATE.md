# UPDATE LOG — V-Eval AI Engine

## [10/12/2026] - Bổ Sung Trace Log Chi Tiết Thuật Toán IRT-MAP & BKT (100% Tiếng Anh) Trên `diagnostic_engine.py`
- **Log Trực Quan Quá Trình Tối Ưu ([`diagnostic_engine.py`](./rag-service/diagnostic_engine.py))**:
  - Bổ sung trace log 100% tiếng Anh theo từng bước chạy thuật toán trong `run_diagnostic_analysis` và `estimate_theta`:
    - `[IRT-MAP]` & `[IRT-INPUT]`: In bảng đầu vào từng câu gồm `question_id`, `skill`, `domain`, `bloom -> b`, `a_raw -> a_eff`, `correct`, `time` và cờ `[RAPID_GUESS <5s -> a=0.10]`.
    - `[IRT-BRENT]` & `[IRT-RESULT]`: In từng vòng lặp tối ưu (`iter`, `theta`, `mle_nll`, `map_prior`, `total_loss`) cho phạm vi `OVERALL` và từng miền `DOMAIN:*`, cùng kết quả hội tụ cuối cùng.
    - `[IRT-DOMAIN]`, `[BKT-PRIOR]`, `[IRT-DONE]`: In tóm tắt năng lực từng miền, `P(L0)` từng kỹ năng (`measured_mle`, `measured_1item_heuristic`, `inferred_from_domain`) và phân lớp `placement`.
  - Tái cấu trúc `_resolve_effective_discrimination` & `_evaluate_map_loss` dùng chung để tránh lặp công thức tính MAP loss, đồng thời truyền `overall_theta` từ Step 1 xuống `estimate_domain_thetas` để tránh chạy trùng vòng tối ưu `OVERALL`.
- **Kiểm Thử ([`test_diagnostic.py`](./rag-service/tests/test_diagnostic.py))**:
  - Bổ sung `test_diagnostic_emits_english_irt_trace_logs`; chạy `pytest tests/` toàn `rag-service` đạt **58 passed** (`0` failed, `0` skipped, `22.88s`).
