# UPDATE LOG — V-Eval AI Engine

## [09/12/2026] - Chấm Hệ Số Phân Biệt IRT 4 Mốc (`0.65 / 1.20 / 1.55 / 1.85`) Ở AI Parser/Generator & Tiêu Chuẩn `item_discrimination_a` Trong Diagnostic Engine

- **AI Parser & Generator Phân Tách Độ Phân Biệt ([`ItemDiscriminationHelper.cs`](./V-Eval-Ai_Engine.Application/Helpers/ItemDiscriminationHelper.cs), [`MultiCloudExamParserService.cs`](./V-Eval-Ai_Engine.Infrastructure/Services/MultiCloudExamParserService.cs), [`CurriculumAiService.cs`](./V-Eval-Ai_Engine.Infrastructure/Services/CurriculumAiService.cs), [`PdfPigTextbookParserService.cs`](./V-Eval-Ai_Engine.Infrastructure/Services/PdfPigTextbookParserService.cs))**:
  - Mở rộng `ParsedQuestionDto`, `ImportQuestionDto`, `PatternExemplarQuestionDto`, `GeneratedExerciseDto` kèm 4 prompt templates (`BuildExamPrompt`, `PracticeQuestionGenerator.prompt.txt`, `PatternAnalysis.prompt.txt`, `CurriculumIngestion.prompt.txt`, `GeneratePatternExercisesAsync`) xuất `discrimination_tier` (`LOW`=0.65, `STANDARD`=1.20, `HIGH`=1.55, `VERY_HIGH`=1.85), `item_discrimination_a` (`[0.35, 2.50]`) và `discrimination_reason`.
- **Chẩn Đoán Đầu Vào Dùng Hệ Số Phân Biệt Riêng Từng Câu ([`schemas.py`](./rag-service/schemas.py), [`diagnostic_engine.py`](./rag-service/diagnostic_engine.py), [`diagnostic.py`](./rag-service/routers/diagnostic.py))**:
  - Nhận `item_discrimination_a` trên `DiagnosticAnswerItem` & `AnswerItem` khi tính hàm hợp lý MAP `theta_0` (giữ nguyên phạt khoanh vội `< 5s` về `a = 0.1`).
- **Kiểm Thử ([`ItemDiscriminationHelperTests.cs`](./V-Eval-Ai_Engine.Tests/Infrastructure/ItemDiscriminationHelperTests.cs), [`test_diagnostic.py`](./rag-service/tests/test_diagnostic.py))**:
  - `dotnet test` đạt **76/76 Passed** (`0` Failed), isolated API build **0 Warning(s), 0 Error(s)**; `py_compile` exit `0`, `pytest` 5 suite đạt **52 passed** (`0` failed, `27.01s`).
