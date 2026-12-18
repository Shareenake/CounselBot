# CounselBot API

Run the API from `Backend`:

```powershell
uv run uvicorn app:app --reload
```

Set `GROQ_API_KEY`, `GROQ_MODEL`, and a persistent signing key before startup.
For local development, generate a key once and keep it unchanged across
restarts:

```powershell
$env:JWT_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The default user file is `configs/users.local.json` (ignored by Git). It must
contain a `users` array; each entry has `username`, `password_hash`, `role`, and
`matters`. Password hashes use PBKDF2-SHA256 and can be generated without
echoing the password:

```powershell
uv run python -c "from getpass import getpass; from src.auth import hash_password; print(hash_password(getpass()))"
```

Login returns a signed bearer token:

```http
POST /login
Content-Type: application/json

{"username":"adv.rao","password":"..."}
```

Use the token with `POST /chat`, `GET /me`, and `GET /collections/{role}`.
`/chat` accepts only `{"question":"..."}`; the role and matter assignments are
read from the signed token, not from request fields. A user can only request
collections for their own role. `GET /health` is unauthenticated.

The current physical document store is the `counsel_hybrid_docling` Qdrant
collection. The previous `counsel_hybrid` collection is left untouched.
Each indexed chunk carries a logical `collection`, `access_roles`, and
`matter_id`; the defaults map the three compliance policy PDFs to
`compliance`/`NONE` and the
Project Harbor report to `compliance`/`MTR-023`. Override these mappings with
`DOCUMENT_ACCESS_MAP`, a JSON object keyed by PDF or Markdown filename whose
values contain `collection`, `access_roles`, and `matter_id`, then reindex:

```powershell
$env:DATA_DIR = "path\to\veridian_legal_dataset"
uv run python index_documents.py
```

Existing Qdrant points do not have the new access metadata; reindex them before
using chat. Unmapped documents are excluded from scoped searches.
Visibility requires all three checks: the user's role can access the chunk's
collection, the role appears in `access_roles`, and the matter is `NONE`, one of
the user's assigned matters, or the user's matter assignment is `["*"]`.
Hybrid results are reranked with `cross-encoder/ms-marco-MiniLM-L-6-v2` by
default; set `RERANK_MODEL` to override it.

PDF and Markdown files are converted to Docling's structured document model
and chunked with `HybridChunker`. It preserves section, clause, and table
structure, repeats table headers when a table spans chunks, and includes heading
and caption context in each chunk's embedded text. The tokenizer is aligned to
the dense embedding model (`sentence-transformers/all-MiniLM-L6-v2`) with a
256-token chunk limit. Each chunk stores section headings, captions, and page
numbers along with its access metadata.

Reindex with `uv run python index_documents.py` before using the new collection.
Docling's PDF backend may require native components; Windows Code Integrity
policy must permit those components for PDF indexing.

Structured count/list/status questions about contracts, litigation, or a named
matter use SQL RAG; other questions use Qdrant hybrid retrieval and reranking.
SQL RAG opens `data/veridian_legal.db` read-only by default, or the path in
`VERIDIAN_SQLITE_PATH`. It supports `contracts_register` and `litigation_cases`.
SQL RAG is available only to `general_counsel` and `corporate_counsel`;
`corporate_counsel` can query contracts only. Rows are filtered by the signed-in
user's matter assignments before SQL generation/answering, with `NONE` rows
visible to all authorized users and `["*"]` granting access to all matters.
The LLM sees only matter-scoped in-memory views (`scoped_contracts_register`
and/or `scoped_litigation_cases`), never the raw database schema or tables.
Generated SQL must be one read-only `SELECT` and executes only against those
scoped views.

Set `CORS_ORIGINS` to a comma-separated list of frontend origins when needed;
localhost ports 3000 and 5173 are allowed by default.
