# UPDATE LOG — V-Eval AI Engine

## [05/12/2026] Việt Hóa Hoàn Toàn Tên Lớp & Bỏ Markdown Thô Trong Nhận Xét Chẩn Đoán (`diagnostic.py`)

- **Cải Thiện Prompt & Fallback Nhận Xét Đầu Vào ([diagnostic.py](./rag-service/routers/diagnostic.py))**:
  - Chuyển toàn bộ tên lớp đề xuất trong `_generate_rule_based_commentary` và `_generate_ai_commentary` sang tiếng Việt tự nhiên (`Cơ bản (Nền tảng)`, `Tăng tốc`, `Bứt phá`), không truyền mã enum tiếng Anh `FOUNDATION`/`ACCELERATION`/`BREAKTHROUGH` vào prompt và yêu cầu LLM xuất văn bản thuần không kèm ký tự Markdown thô `**`.
- **Kiểm Thử**: `pytest tests/test_diagnostic.py -q` đạt **10/10 Passed** (`0` Failed).
