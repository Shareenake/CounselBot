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

The current physical document store is the `counsel_hybrid` Qdrant collection.
Each indexed chunk carries a logical `collection`, `access_roles`, and
`matter_id`; the defaults map the three compliance policy PDFs to
`compliance`/`NONE` and the
Project Harbor report to `compliance`/`MTR-023`. Override these mappings with
`DOCUMENT_ACCESS_MAP`, a JSON object keyed by PDF filename whose values contain
`collection`, `access_roles`, and `matter_id`, then reindex:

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

PDF text is extracted with `pypdf`, avoiding a native PDF parser dependency.
The loader supports PDF and Markdown files.

Structured count/list/status questions about contracts, litigation, or a named
matter use SQL RAG; other questions use Qdrant hybrid retrieval and reranking.
SQL RAG opens `data/veridian_legal.db` read-only by default, or the path in
`VERIDIAN_SQLITE_PATH`. It supports `contracts_register` and `litigation_cases`.
Rows are filtered by the role's accessible collection and by `matter_id` before
SQL generation/answering; generated SQL runs only against an in-memory copy of
those authorized rows with read-only query restrictions.

Set `CORS_ORIGINS` to a comma-separated list of frontend origins when needed;
localhost ports 3000 and 5173 are allowed by default.
