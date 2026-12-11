# V-Eval-Ai_Engine

> Dual-runtime **AI Subsystem** powering **Multimodal PDF OCR & Curriculum Ingestion (.NET 9)** and **GraphRAG Socratic AI Tutoring & Psychometrics (Python FastAPI)** for **V-Eval**.

- **Repository**: `https://github.com/Capstone-OG/v-eval-ai-engine.git`
- **Default Branch**: `main`

---

## Business Domain

`V-Eval-Ai_Engine` automates content digitization and provides grounded, pedagogically safe AI tutoring:

1. **High-Precision V-ACT Exam & Textbook Digitization**:
   - Converts full 120-question V-ACT exam PDFs and national high school textbooks into structured, LaTeX-preserving JSON entities (passages, questions, options, explanations, diagrams, and `Chapter → Lesson → Pattern` study chunks).
   - Enforces **Zero-Spoiler Prompting** so extracted figure descriptions never leak answer-choice keywords.
2. **Socratic AI Tutor (Pedagogical Guardrails)**:
   - Guides students step-by-step during P-L-A-R study and mistake review using Socratic questioning rather than giving direct answers.
   - Grounds responses in ingested textbook chunks and prerequisite relationships to prevent hallucinations.
3. **AI-Assisted Question Generation & Psychometric Support**:
   - Generates curriculum-aligned practice items for teacher/director approval and provides IRT 2PL psychometric helper services.

---

## Architecture & Technical Design

The subsystem intentionally splits workloads across two specialized runtimes sharing the AI knowledge database (`DB4: AI` with `pgvector`):

```mermaid
flowchart LR
    subgraph DotNetCore ["AI Engine Core (.NET 9 Clean Architecture)"]
        PdfPipeline["Async Background OCR Pipeline"]
        HybridRender["Hybrid PDF Renderer<br/>PdfPig + PDFium + SkiaSharp"]
        KeyRotator["Multi-Key Gemini Rotator + OpenAI Fallback"]
    end

    subgraph PythonRag ["AI RAG Service (Python FastAPI)"]
        VectorSearch["pgvector HNSW Semantic Search<br/>(3072-dim Embeddings)"]
        KnowledgeGraph["Academic Knowledge Graph Traversal"]
        SocraticStream["Socratic Tutor SSE Engine"]
    end

    DbAi[("DB4: PostgreSQL + pgvector")]
    CloudLLM["Google Gemini API / OpenAI Fallback"]

    PdfPipeline --> HybridRender
    PdfPipeline --> KeyRotator
    KeyRotator --> CloudLLM
    PdfPipeline --> DbAi

    SocraticStream --> VectorSearch
    SocraticStream --> KnowledgeGraph
    VectorSearch --> DbAi
    KnowledgeGraph --> DbAi
    SocraticStream --> CloudLLM
```

### Key Technical Highlights

- **Hybrid PDF Figure & Chart Extraction (.NET 9)**:
  - Uses `UglyToad.PdfPig` for binary PDF layout/bounding-box inspection, paired with `PDFtoImage` (Google PDFium native engine) and `SkiaSharp` to render high-DPI white-background PNG crops—handling transparent `smask` layers and stitching multi-step experimental diagrams into single coherent figures.
- **Deterministic Long-Context OCR**:
  - Executes 120-question exam extraction as an asynchronous background job (`202 Accepted`) with greedy deterministic decoding (`temperature = 0.0`, high output token budget) to prevent truncation and preserve LaTeX fidelity.
- **Resilient LLM Orchestration**:
  - Built-in multi-key rotation (`GeminiApiKeys`) automatically recovers from HTTP `429` rate limits and `503` transient faults, with OpenAI (`gpt-4o-mini`) fallback and a local Python parser fallback (`exam_parser.py`).
- **GraphRAG & Streaming Socratic Delivery (Python FastAPI)**:
  - Combines dense vector retrieval (`pgvector` HNSW, 3072-dim embeddings) with Knowledge Graph prerequisite hops and streams token-by-token responses over **Server-Sent Events (SSE)**.

---

## Project Structure & Tech Stack

- **AI Engine Core**: .NET 9 Clean Architecture (`Domain`, `Application`, `Infrastructure`, `API`), `UglyToad.PdfPig`, `PDFtoImage`, `SkiaSharp`, EF Core 9 / Npgsql.
- **AI RAG Service**: Python 3.10+, FastAPI, Uvicorn, `pgvector`, PostgreSQL.
- **LLM & Embedding Providers**: Google Gemini API (primary), OpenAI API (fallback).

```text
V-Eval-Ai_Engine/
├── V-Eval-Ai_Engine.Domain/          # Ingestion jobs, OCR contracts, AI entities
├── V-Eval-Ai_Engine.Application/     # Extraction workflows, prompt policies, background jobs
├── V-Eval-Ai_Engine.Infrastructure/  # Gemini/OpenAI clients, PDFium/SkiaSharp renderer
├── V-Eval-Ai_Engine.API/             # REST endpoints, interactive preview viewers (wwwroot)
├── rag-service/                      # Python FastAPI GraphRAG, Knowledge Graph & Socratic SSE
├── Dockerfile
└── V-Eval-Ai_Engine.sln
```
