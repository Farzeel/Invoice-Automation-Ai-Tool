# BelegPilot

**AI invoice processing for German small businesses** — upload a PDF or image invoice, let AI extract the fields, validate them with deterministic German VAT/IBAN rules, review side by side with the original, and export approved invoices as CSV.

> Portfolio project, built and tested with **synthetic invoices only**. It is a working full-stack application you can run locally or with Docker, but it is not a deployed commercial product and has no real users. See [Limitations](#limitations).

## Status

Implemented end to end: validated upload, AI extraction, rule-based validation, human review and approval, duplicate detection, search/filtering, dashboard, and CSV export, backed by a database and covered by backend and frontend tests. Not yet implemented: user accounts/authentication, a public deployment, and a full evaluation run over all 50 synthetic invoices (see [Evaluation](#evaluation)).

## What it does

1. **Upload** a PDF, PNG, or JPEG (max 10 MB). The server checks the file signature (magic bytes), not the file name.
2. **Extract** supplier, invoice number, dates, amounts, VAT, IBAN, and line items with the OpenAI Responses API using a strict JSON schema.
3. **Validate** with plain Python rules (not the AI): missing fields, `net + VAT = total`, VAT rate, IBAN checksum (ISO 13616 mod-97), date plausibility, and line-item totals.
4. **Review**: the original file sits next to an editable form. Input uses German formats (`1.234,56`, `15.03.2026`); checks re-run after every save.
5. **Approve**: missing required fields block approval; other open issues need an explicit confirmation.
6. **Search and export**: search by supplier or invoice number, filter by status and date, and download approved invoices as CSV (semicolon-separated, UTF-8 with BOM for Excel, German decimal commas).
7. **Dashboard**: counts by status, totals per currency, evaluation accuracy, and the human correction rate.
8. **Duplicates**: the same supplier + invoice number, or supplier + total + date, raises a warning instead of silently storing the invoice twice.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | React 19, TypeScript, Vite, React Router, TanStack Query |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic |
| AI extraction | OpenAI Responses API with structured outputs (JSON schema) |
| Database | PostgreSQL via Docker Compose; SQLite fallback for local development |
| File storage | Local disk by default; optional private S3 bucket with presigned URLs (boto3) |
| Tests | pytest + httpx (backend), Vitest + Testing Library (frontend) |
| Sample data | ReportLab, pypdfium2, Pillow (synthetic invoice generation) |
| Deployment setup | Docker Compose (PostgreSQL + backend + nginx-served frontend); no public deployment yet |

## Architecture

```mermaid
flowchart LR
    User([Browser]) --> Nginx["nginx<br/>static React app<br/>/api proxy, size + rate limit"]
    Nginx -->|/api| API["FastAPI backend"]
    API --> Rules["validation.py<br/>business rules"]
    API --> AI["OpenAI Responses API<br/>structured output"]
    API --> DB[("PostgreSQL / SQLite<br/>invoices, line_items")]
    API --> Storage["storage.py"]
    Storage --> Local["backend/uploads<br/>(local)"]
    Storage --> S3[("S3 private bucket<br/>presigned URLs")]
```

**Upload flow:** check size and signature, store the file, run AI extraction, then validation and duplicate check, and save as a draft for human review.

### Key decisions

| Decision | Reason |
| --- | --- |
| `Decimal` in Python, `NUMERIC(12,2)` in PostgreSQL | Exact money values, never `float`. |
| The AI copies, Python checks | The AI must not "fix" a wrong total. Rules detect it and a human decides. |
| Business problems are *issues*, not HTTP errors | A suspicious invoice must reach human review; only broken requests fail. |
| Draft is saved before review | The AI call costs money, so the server keeps the original answer (`raw_ai_output`) and never re-runs it on edit. |
| Confidence from rules, not from the model | Models can be confidently wrong; rules are explainable. |
| One Pydantic schema for AI output and API | A single source of truth for the invoice shape. |

## Project structure

```text
backend/
  app/            FastAPI app: main, schemas, validation, extraction,
                  duplicates, dashboard, export, storage, uploads, ratelimit
  alembic/        Database migrations
  tests/          pytest suite (validation, uploads, extraction, API, ...)
  evaluate.py     Scores extraction against the ground-truth JSON
  eval_results/   Committed evaluation output
frontend/
  src/            React pages (upload, review, list, dashboard), API client,
                  German number/date formatting, Vitest tests
sample-data/
  generate_invoices.py    Generates the 50 synthetic invoices + ground truth
  generate_challenges.py  Renders rotated / low-contrast / stamped variants
  invoices/               Generated PDFs and images
  ground_truth/           Expected extraction result per invoice (JSON)
docker-compose.yml        PostgreSQL + backend + frontend
```

## Run it locally

You need Python 3.12+, Node.js 20+, and an OpenAI API key for extraction (the UI and tests run without one, but uploading an invoice calls the API).

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then set OPENAI_API_KEY in .env
uvicorn app.main:app --reload
```

The API runs at `http://localhost:8000` (interactive docs at `/docs`). Without `DATABASE_URL`, it uses a local SQLite file; tables are created on startup. See `backend/.env.example` for all settings (database, storage backend, S3, rate limit, CORS).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173` and proxies `/api` to the backend.

### Docker Compose

```bash
# put OPENAI_API_KEY in backend/.env first
docker compose up --build
```

This starts PostgreSQL, the backend, and the frontend (nginx) at `http://localhost:8080`. This is a local/self-hosted setup; the project is not publicly deployed.

## Tests

```bash
cd backend && python -m pytest        # validation, uploads, extraction, duplicates, API
cd frontend && npm test               # German formatting, review page, API client
```

Extraction tests mock the OpenAI client, so the suites need no API key and make no network calls.

## Evaluation

`sample-data/` contains 50 synthetic German invoices with ground-truth JSON: 30 normal invoices (19% and 7% VAT, Kleinbeträge, reverse charge, credit notes, discounts, several line items) and 20 difficult ones (rotated, low contrast, stamped, handwritten notes, deliberately wrong totals). The generators are committed, so the dataset is reproducible.

`backend/evaluate.py` runs extraction over the dataset and scores every field against the ground truth. A small smoke run over 2 difficult files is committed in `backend/eval_results/`; **the full 50-invoice evaluation has not been run yet, so no overall accuracy figure is claimed.**

```bash
cd backend
python evaluate.py            # full run (needs OPENAI_API_KEY)
python evaluate.py --limit 5  # cheaper smoke run
```

## Roadmap

- [ ] Run and publish the full 50-invoice evaluation, including per-field accuracy
- [ ] Add screenshots / a short demo recording to this README
- [ ] User accounts and authentication (currently single-user, no login)
- [ ] Public deployment with HTTPS
- [ ] DATEV-compatible export for German tax advisors
- [ ] Background processing for large batches instead of synchronous extraction

## Limitations

- **Synthetic data only.** All sample invoices are generated; no real invoices or personal data are in this repository.
- **No authentication.** Anyone who can reach the backend can use it. Do not expose it to the internet as-is.
- **Extraction depends on the OpenAI API** (cost per invoice, and invoice files are sent to OpenAI). There is no local/offline model.
- **No accuracy claim yet.** Only a 2-file smoke evaluation is committed; the full evaluation is still outstanding.
- **Not tax advice.** Validation rules check arithmetic and formats, not whether an invoice is legally correct.
- Amounts are stored per invoice currency; there is no currency conversion.
