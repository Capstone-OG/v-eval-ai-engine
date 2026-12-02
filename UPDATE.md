# CẬP NHẬT TIẾN ĐỘ - V-EVAL AI ENGINE

## [02/12/2026] - Tách Database `v_eval_ai` Độc Lập, Gỡ Sạch 3 Chỗ Hardcode DB & Hỗ Trợ `CONTENT_DATABASE_URL`

- **Gỡ bỏ hoàn toàn 3 chỗ hardcode chuỗi kết nối DB trong mã nguồn**:
  - [TextbookRepository.cs](./V-Eval-Ai_Engine.Infrastructure/Repositories/TextbookRepository.cs): Đọc hoàn toàn từ `IConfiguration` (`ConnectionStrings:DefaultConnection`), gỡ fallback hardcode mật khẩu/host DB.
  - [apply_graph_schema.py](./rag-service/database/apply_graph_schema.py) và [seed_archetypes.py](./rag-service/database/seed_archetypes.py): Gỡ `DEFAULT_SUPABASE_URI` hardcode, đọc trực tiếp từ `rag-service/.env` (`DATABASE_URL`).
- **Tách riêng DB `v_eval_ai` (`pgvector`) & giữ tra cứu liên-DB sang `v_eval_content`**:
  - Bổ sung `content_connection()` đọc `CONTENT_DATABASE_URL` (fallback `DATABASE_URL`) trong [graph_db.py](./rag-service/graph/graph_db.py) và [hybrid_retriever.py](./rag-service/graph/hybrid_retriever.py) để Gia sư AI vẫn tra cứu bài giảng/lời giải từ `v_eval_content` khi `v_eval_ai` chạy trên project Supabase riêng (`7/7` bảng khớp `100%`).
- **Kiểm thử**: `python -m py_compile` pass `0` lỗi; quét toàn bộ `.cs`/`.py` xác nhận `0` chuỗi DB hardcode.
