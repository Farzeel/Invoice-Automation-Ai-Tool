# BelegPilot

AI invoice processing for German small businesses. Upload an invoice (PDF or image), let the AI read it, check the numbers with clear rules, fix mistakes by hand, approve it, and export approved invoices for Excel.

> Portfolio project. It uses **synthetic invoices only**. Read [Limitations](#limitations) before using it with real data.

## What it does

1. **Upload** a PDF, PNG or JPEG (max 10 MB). The server checks the file signature, not the file name.
2. **Extract** supplier, invoice number, dates, amounts, VAT, IBAN and line items with the OpenAI Responses API (structured output).
3. **Validate** with plain Python rules (not the AI): missing fields, `net + VAT = total`, VAT rate, IBAN checksum, due date, suspicious values, duplicates.
4. **Review**: the original file sits next to an editable form. Input uses German formats (`1.234,56`, `31.12.2026`). Checks re-run on every save.
5. **Approve**: missing required fields block approval, other open issues need a confirmation.
6. **Search and export**: search by supplier or number, filter by status and date, and download approved invoices as a CSV for German Excel.
7. **Dashboard**: counts, totals per currency, AI test accuracy and the human correction rate.

## Architecture

```mermaid
flowchart LR
    User([Browser]) --> Nginx["nginx<br/>static React app<br/>/api proxy, size + rate limit"]
    Nginx -->|/api| API["FastAPI backend"]
    API --> Rules["validation.py<br/>business rules"]
    API --> AI["OpenAI Responses API<br/>structured output"]
    API --> DB[("PostgreSQL<br/>invoices, line_items")]
    API --> Storage["storage.py"]
    Storage --> Local["backend/uploads<br/>(local)"]
    Storage --> S3[("S3 private bucket<br/>eu-central-1<br/>presigned URLs")]
```

**Upload flow:** check size and signature → store the file → AI extraction → validation and duplicate check → save as `needs_review` → a human corrects and approves.

### Key decisions

| Decision | Reason |
|---|---|
| `Decimal` in Python, `NUMERIC(12,2)` in PostgreSQL | Exact money values. Never `float`. |
| The AI copies, Python checks | The AI must not "fix" a wrong total. Rules detect it and a human decides. |
| Business problems are *issues*, not HTTP errors | A suspicious invoice must reach human review. Only bad files get `413` / `415`. |
| Draft is saved before review | The AI call costs money. The server keeps the original answer (`raw_ai_output`) for audit and for the correction rate. |
| Confidence from rules, not from the model | Models can be confidently wrong. Rules are explainable. |
| Three duplicate checks | A file hash only catches identical files. Supplier + number catches a re-scan. Supplier + date + total catches a misread number. |
| Files behind `storage.py` | Local disk in development, private S3 with short-lived presigned URLs in production. One file changes. |
| Ground truth records what is printed, even if wrong | It tests extraction. The rules detect the wrong value. |
| CSV: semicolon, decimal comma, UTF-8 BOM, leading `'` on `= + - @` | German Excel opens it correctly, and extracted text cannot run as a formula. |
| Dates are ISO in the API, German only in the UI | One unambiguous format between systems. |

## Project layout

```text
backend/    FastAPI app, Alembic migrations, tests, evaluation script
frontend/   React + Vite + TypeScript + Tailwind, React Router, TanStack Query
sample-data/  50 synthetic invoices with ground truth (normal, scanned, difficult)
docker-compose.yml   PostgreSQL + backend + frontend
DEPLOYMENT.md        S3, hosting and safety checklist
```

## Run it locally (development)

Requirements: Python 3.11+, Node 22+, Docker (for PostgreSQL), an OpenAI API key.

```powershell
# 1. Database
docker compose up -d postgres

# 2. Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then put your OPENAI_API_KEY into .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

## Run everything in Docker

```powershell
copy backend\.env.example backend\.env     # add OPENAI_API_KEY
docker compose up --build                  # app on http://localhost:8080
```

Secrets are read from `backend/.env` when the container starts. They are not baked into any image. The database schema is migrated automatically on start.

## Tests

```powershell
cd backend;  pytest -q          # 64 tests: rules, upload, review, approve, CSV, dashboard, S3, rate limit
cd frontend; npm test           # 38 tests: German formats, input parsing, form conversion
cd frontend; npm run build; npm run lint
```

The OpenAI call and S3 are replaced by fakes in tests, so tests are free and need no network.

## Evaluation: how good is the extraction?

The 50 synthetic invoices have a ground-truth JSON next to each file. The evaluation script runs the real extraction and scores every field.

```powershell
cd backend
python evaluate.py --group difficult --limit 2   # cheap smoke test
python evaluate.py                               # all 50 files (costs API calls)
```

Reports are saved in `backend/eval_results/` with the model name and date. A failed extraction counts as wrong, it is never skipped.

### Results

_Not run yet._ After a full run, paste the summary table here (per group and per field), with the model name and date from the report.

> The test invoices are clean and look alike. Real invoices will score lower. The dashboard shows this "test set accuracy" separately from the **human correction rate**, which is measured on your own approved invoices.

## Limitations

- **No authentication.** Everyone who can open the app sees all invoices. Use it as a demo with synthetic data, or add access control first.
- **Invoice files are sent to OpenAI** for extraction (`store=False` is set). Storing files in the EU (S3 `eu-central-1`) alone does **not** make the app GDPR-compliant. Do not upload real personal or company data without a legal review and a data processing agreement.
- **Accuracy on real invoices is unknown.** Only synthetic invoices were evaluated.
- Mixed VAT rates are only partly supported (`vat_rate` is empty, totals are still checked).
- Only the first-level rules are implemented. There is no tax law validation, no XRechnung / ZUGFeRD, no OCR fallback.
- No limit on PDF page count. The rate limit is per backend process (fine for one container).
- Editing an approved invoice moves it back to `needs_review` on purpose.
- The CSV has one row per invoice, without line items.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md).

## Screenshots

Add screenshots to `docs/screenshots/` after you run the app: upload, review screen (file beside form), invoice list, dashboard.
