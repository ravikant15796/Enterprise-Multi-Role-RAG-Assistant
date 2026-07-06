
# Enterprise Multi-Role RAG Assistant

A production-style internal knowledge assistant with retrieval-augmented generation,  **role-based access control enforced at retrieval time** , citation-grounded answers, multi-format ingestion, and a full audit/analytics layer.

Built to answer a real enterprise question: *how do you let employees ask an AI questions about company documents without leaking HR salary data to Sales or board strategy to Engineering?*

<img width="3932" height="1994" alt="chat" src="https://github.com/user-attachments/assets/36feb028-6875-414f-91a1-26414d9e73f4" />


## Why this stands out

Most "RAG chatbot" portfolio projects stop at retrieval + generation. This one adds the parts that actually matter in an enterprise deployment:

* **Access control at the retrieval layer, not the UI layer** — restricted chunks never reach the model or the user, they're filtered before generation
* **Live audit trail** — every query, allow, and denial is logged and queryable
* **Usage analytics** — real dashboards on query volume, denial rate, and access patterns (see below)
* **Provenance-aware citations** — every answer traces back to a page, slide, or spreadsheet cell range
* **Multi-format ingestion** — PDF, PPTX, and XLSX, including vision-based captioning of embedded charts/screenshots so they're searchable too
* **A dedicated security test suite** — automated tests for prompt injection, role impersonation, and data-leakage vectors

## Architecture

| Layer                    | Tech                                                                                                                                                                                                      |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Frontend                 | React + Vite                                                                                                                                                                                              |
| Backend                  | Python + FastAPI                                                                                                                                                                                          |
| LLM (generation)         | Google Gemini 2.5 Flash Lite via Vertex AI, OpenAI GPT-4o,**or** a self-hosted Qwen3-8B (AWQ) served via vLLM — behind a provider abstraction, switchable per-session from the UI's model selector |
| Vector search            | Vertex AI Vector Search                                                                                                                                                                                   |
| Metadata / chunk storage | Firestore                                                                                                                                                                                                 |
| Auth & audit             | Custom RBAC layer + Firestore-backed audit log                                                                                                                                                            |

The provider abstraction (`src/generation/`) means the model backend is isolated behind an interface — the same RBAC-filtered retrieval pipeline feeds either the hosted Gemini endpoint or a locally-served open-source model, with no changes to retrieval, citation resolution, or access control.

## Role-based access control

Every document is classified into one of five levels, and access is enforced when chunks are retrieved — a user without permission never sees the content, and the model never sees it either.
<img width="3946" height="1514" alt="permission" src="https://github.com/user-attachments/assets/5ed9726e-e02d-47f0-855e-fec42d94ea02" />



| Level                    | Who can read        | Example content                              |
| ------------------------ | ------------------- | -------------------------------------------- |
| `public`               | Everyone            | Marketing materials, public policies         |
| `internal`             | Everyone            | Handbooks, wikis, general meeting notes      |
| `hr_confidential`      | HR + Executive      | Salary bands, performance reviews, headcount |
| `finance_confidential` | Finance + Executive | Budgets, P&L, board financial reports        |
| `executive_only`       | Executive only      | M&A plans, board minutes, strategic roadmaps |

Documents are auto-classified on ingestion (pattern matching + Gemini), with admin override available.

## It's actually running — not just a diagram

These are live screenshots from the deployed demo, not mockups:

**Audit trail** — every query is logged with role, action, and access outcome:


<img width="3922" height="1984" alt="recent_activity" src="https://github.com/user-attachments/assets/4c85feac-b7b0-40c5-b1e5-195fe5e6b70f" />


**Analytics dashboard** — query volume, denial rate, and the specific documents users keep getting bounced from:


<img width="3910" height="1998" alt="usage_analytics" src="https://github.com/user-attachments/assets/a063492b-8ae7-415c-a29c-54970b180fc3" />


**Login with seeded demo roles** for quick evaluation (Executive, HR, Finance, Sales, Engineering, and a multi-role VP Finance account):



<img width="1008" height="1674" alt="login" src="https://github.com/user-attachments/assets/473e0c03-330d-4287-856d-24020a9c28da" />


## Demo walkthrough

1. Sign in as `sales@demo.com` and ask about a document classified `hr_confidential` → clean denial message naming the required role, not a raw error
2. Sign in as `hr@demo.com` and ask the same question → full answer with citations back to the source
3. Check **Admin → Document Access** to see or override any document's classification
4. Check **Analytics → Recent Activity** to see the denial logged in real time

## Security testing

A dedicated test suite (`tests/security/test_injection.py`) documents every attack vector explicitly tested — prompt injection, role impersonation, and data-leakage attempts — run via:

```bash
pytest tests/security/test_injection.py -v
```

This is the artifact I'd point to if a client asked "how do you know this is actually secure, not just access-controlled in theory."

## Tech stack

* Python 3.11 (conda), FastAPI
* React + Vite
* Gemini 2.5 Flash Lite via Vertex AI (pluggable generation layer)
* Vertex AI Vector Search, Firestore, GCS
* `pdfplumber`, `python-pptx`, `openpyxl` for parsing

## Quick start

```bash
# backend
conda activate p3.11
pip install -e .
python -m uvicorn src.api.main:app --reload --host 127.0.0.1 --port 8080

# frontend
cd frontend
npm install
npm run dev
```

Full GCP provisioning steps (Vector Search index, Firestore, IAM) are in [`SETUP.md`](https://claude.ai/chat/SETUP.md).

### Running the open-source model (Qwen3-8B via vLLM)

For fully self-hosted inference — no external API calls, data never leaves your infrastructure — the backend can route generation to a local vLLM server instead of Vertex AI:

```bash
VLLM_USE_FLASHINFER_SAMPLER=0 PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
vllm serve Qwen/Qwen3-8B-AWQ \
  --gpu-memory-utilization 0.85 \
  --enforce-eager \
  --max-model-len 14000
```

Once the vLLM server is up, select **Qwen (Open Source)** from the model dropdown in the UI, or set it as the default generation backend in `.env`. Requires a CUDA-capable GPU with enough VRAM for an 8B AWQ-quantized model (the flags above are tuned for constrained GPU memory).

## Repository structure

```
src/api/         API and routing
src/ingestion/   Parsers and chunking pipeline (PDF / PPTX / XLSX)
src/retrieval/   Vector search integration
src/generation/  Model provider abstraction
src/access/      RBAC, classification, and audit logic
frontend/        React client
tests/security/  Prompt-injection and access-control test suite
```

---

*This project demonstrates end-to-end enterprise AI system design: retrieval engineering, security-first access control, multi-modal document understanding, and observability — not just a chatbot wrapper.*
