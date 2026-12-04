# UPDATE LOG - V-EVAL AI ENGINE

## [04/12/2026] Bổ sung IMemoryCache 15 phút cho API danh sách SGK & Chunks
- **`V-Eval-Ai_Engine.API/Program.cs` & `Endpoints/TextbookEndpoints.cs`**:
  - Đăng ký `AddMemoryCache()` và áp dụng cache 15 phút cho `GET /api/ai-engine/textbooks/sources` và `GET /api/ai-engine/textbooks/chunks/{sourceId}` nhằm loại bỏ độ trễ truy vấn lặp lại qua WAN tới Supabase `v_eval_ai`.
  - Tự động xóa cache (`cache.Remove`) khi gọi `POST /save-db` hoặc `DELETE /sources/{sourceId}` để đảm bảo dữ liệu luôn mới nhất.
