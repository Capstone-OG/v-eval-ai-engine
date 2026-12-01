# CẬP NHẬT TIẾN ĐỘ - V-EVAL AI ENGINE

## [01/12/2026] - Gỡ Auto-DDL Bảng Legacy `public.documents` / `public.document_chunks` & Chuẩn Hóa `/health` Sang `v_eval_ai`

- **Làm sạch startup DDL & Health Check ([main.py](./rag-service/main.py))**:
  - Gỡ lời gọi `init_vector_store_table()` trong `lifespan` để không tự động tạo lại 2 bảng legacy rỗng `public.documents` và `public.document_chunks` khi container restart.
  - Cập nhật endpoint `/health` đọc số liệu thật từ `v_eval_ai."KnowledgeSources"` và `v_eval_ai."KnowledgeVectorChunks"`.
- **Kiểm thử**:
  - `python -m py_compile rag-service/main.py` pass `0` lỗi.
