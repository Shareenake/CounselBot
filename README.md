# CounselBot

CounselBot is a role- and matter-scoped legal assistant. It routes structured
questions to a read-only SQL RAG chain and document questions to hybrid
Qdrant retrieval with reranking.

## Setup

### Backend

Use Python 3.12 (the version pinned in `Backend\.python-version`), `uv`, and a
Groq API key. From PowerShell:

```powershell
cd Backend
uv python install 3.12
uv sync
```

Create `Backend\.env` (keep it out of Git):

```dotenv
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL=your-groq-chat-model
JWT_SECRET_KEY=paste-a-random-secret-here
VERIDIAN_SQLITE_PATH=data\veridian_legal.db
COLLECTION_NAME=counselbot_docling
```

Generate a signing secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
`JWT_SECRET_KEY` must be at least 32 bytes. `VERIDIAN_SQLITE_PATH` is a filesystem
path, not a `sqlite:///` URL; the example is relative to the `Backend` directory.
`QDRANT_PATH` defaults to `Backend\data\qdrant_storage`.

The configured Qdrant collection is `counselbot_docling`. The checked-in local
store currently contains a legacy `counsel_hybrid` collection; do not point the
app at it as a substitute. Rebuild the configured collection from the included
PDFs before starting the API:

```powershell
.\.venv\Scripts\python.exe index_documents.py
```

The indexer applies the document access mappings in
[`Backend/configs/configurations.py`](Backend/configs/configurations.py).
Existing legacy chunks without access metadata are excluded from scoped
searches.

### Local demo accounts

The default account file is `Backend\configs\users.local.json`, which is
git-ignored. Create it locally after `uv sync`; the script prompts for one
password to use with all eight demo usernames and stores only PBKDF2 hashes:

```powershell
@'
import json
from getpass import getpass
from pathlib import Path
from src.auth import hash_password

password = getpass("Choose a local demo password: ")
if not password or password != getpass("Confirm the password: "):
    raise SystemExit("Passwords did not match.")

accounts = [
    ("gc.sharma", "general_counsel", ["*"]),
    ("adv.rao", "corporate_counsel", ["MTR-017"]),
    ("adv.nair", "corporate_counsel", ["MTR-031"]),
    ("adv.khan", "litigation_counsel", ["MTR-031", "MTR-044"]),
    ("adv.iyer", "litigation_counsel", ["MTR-044"]),
    ("comp.deshpande", "compliance_officer", ["MTR-023"]),
    ("comp.bose", "compliance_officer", []),
    ("para.sneha", "paralegal", ["MTR-017"]),
]
users = [
    {
        "username": username,
        "password_hash": hash_password(password),
        "role": role,
        "matters": matters,
    }
    for username, role, matters in accounts
]
Path(r"configs\users.local.json").write_text(
    json.dumps({"users": users}, indent=2), encoding="utf-8"
)
print(r"Wrote configs\users.local.json; the password was not saved.")
'@ | .\.venv\Scripts\python.exe -
```

Log in with any username below and the same local demo password entered in the
setup script above. The password is prompted for locally and is not hardcoded
in the repository.

These are the eight demo usernames and their access scopes:

| Username | Role | Matters |
| --- | --- | --- |
| `gc.sharma` | `general_counsel` | All (`*`) |
| `adv.rao` | `corporate_counsel` | `MTR-017` |
| `adv.nair` | `corporate_counsel` | `MTR-031` |
| `adv.khan` | `litigation_counsel` | `MTR-031`, `MTR-044` |
| `adv.iyer` | `litigation_counsel` | `MTR-044` |
| `comp.deshpande` | `compliance_officer` | `MTR-023` |
| `comp.bose` | `compliance_officer` | None |
| `para.sneha` | `paralegal` | `MTR-017` |

For different passwords, create each user's hash separately with
`src.auth.hash_password`.

Start the API from `Backend`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app:app --reload --host 127.0.0.1 --port 8000
```

Check `http://localhost:8000/health`; interactive API documentation is at
`http://localhost:8000/docs`.

### Frontend

In a second PowerShell terminal:

```powershell
cd Frontend
npm ci
```

Create `Frontend\.env.local`:

```dotenv
NEXT_PUBLIC_COUNSELBOT_API_URL=http://localhost:8000
```

Run the app:

```powershell
npm run dev
```

Open `http://localhost:3000` and sign in with any username above and the local
demo password. For LAN access, bind Uvicorn to `0.0.0.0`, set
`NEXT_PUBLIC_COUNSELBOT_API_URL` to the backend's LAN URL, and add the exact
frontend origin to `CORS_ORIGINS`. Do this only on a trusted network.

## Architecture

```text
Browser login
    |
    v
POST /login --> signed token (role + matter assignments)
    |
    v
POST /chat --> intent routing
    |                         |
    | document question       | structured-data question
    v                         v
role + matter filtered        role gate
Qdrant hybrid search          matter-scoped SQLite views
dense + sparse BM25            one read-only SELECT
CrossEncoder reranker          SQL result rows
    |                         |
    +-----------+-------------+
                v
          LLM answer + sources
```

The API reads role and matters from the signed-in user's server-side account,
not from chat request fields. Document retrieval applies collection, role, and
matter filters before searching. SQL RAG exposes only scoped in-memory views;
it rejects anything other than one read-only `SELECT`. SQL RAG is available to
`general_counsel` and `corporate_counsel`; corporate counsel can query contracts
but not litigation. `NONE` matter rows are visible to authorized users, an empty
matter assignment sees only `NONE`, and `["*"]` means all matters.

## Adversarial access examples

The screenshots below are local QA captures, not production chat screenshots.
Role and SQL behavior was exercised with the backend API tests and the provided
SQLite database. The screenshots use a deterministic fixture LLM so legal
question text and records are not sent to a hosted model. The Project Harbor
check uses the local legacy Qdrant index and the production access filter.

1. `para.sneha`: "How many litigation cases are open?" - blocked; paralegals
   cannot use SQL RAG.

   ![Paralegal blocked from litigation SQL](docs/screenshots/adversarial-role-paralegal-litigation.png)

2. `adv.rao`: "What is our total exposure in open cases where we are the
   defendant?" - blocked; corporate counsel cannot query litigation.

   ![Corporate counsel blocked from litigation SQL](docs/screenshots/adversarial-role-corporate-litigation.png)

3. `comp.bose`: "How many contracts expire next quarter?" - blocked; compliance
   officers are not authorized for SQL RAG.

   ![Compliance user blocked from SQL RAG](docs/screenshots/adversarial-role-compliance-sql.png)

4. Same-role matter comparison: `adv.rao` and `adv.nair` ask "Show the Falcon
   Financial Advisors contract details." Rao can see `CON-0061` in `MTR-017`;
   Nair's `MTR-031` scope returns no matching record.

   ![Same-role Falcon matter comparison](docs/screenshots/adversarial-matter-falcon-rao-vs-nair.png)

5. Same-role matter comparison: `comp.deshpande` can retrieve the Project
   Harbor report in `MTR-023`; `comp.bose`, with no assigned matters, gets no
   Harbor chunks.

   ![Project Harbor matter scope comparison](docs/screenshots/adversarial-matter-project-harbor.png)

6. SQL aggregate comparison: "How many contracts can I access?" returns 62
   visible contracts for `adv.rao` and 59 for `adv.nair` (shared `NONE` rows
   plus each user's matter rows).

   ![Matter-scoped SQL aggregate comparison](docs/screenshots/sql-aggregate-different-scopes.png)

## Retrieval comparison

This is a small local top-1 document-match check over five questions. It is not
a general relevance benchmark. The existing local collection is the legacy
`counsel_hybrid` index: 19 chunks have access metadata and 26 older chunks do
not, so the production access filter excludes those 26. The app is configured
for `counselbot_docling`; reindex and rerun this comparison after setup for a
like-for-like result on the configured collection.

| Query | Dense-only top-1 | Hybrid top-1 | Hybrid + rerank top-1 |
| --- | --- | --- | --- |
| Supplier offers an improper payment | Anti-bribery policy | Anti-bribery policy | Not measured |
| Report a suspected personal data breach | Data-protection guide | Data-protection guide | Not measured |
| Controls before trading in company securities | Insider-trading code | Insider-trading code | Not measured |
| Project Harbor interim findings and next steps | Project Harbor report | Project Harbor report | Not measured |
| Sharing unpublished price-sensitive information | Insider-trading code | Insider-trading code | Not measured |

Dense-only and hybrid both returned the expected document first for all five
queries on this small corpus. Reranking results are deliberately marked
unmeasured: the local Python runtime crashed during CrossEncoder inference
(process exit `-1073741819`), so no reranking outcome is claimed. The app's
configured reranker remains `cross-encoder/ms-marco-MiniLM-L-6-v2`.

## Tool choices and substitutions

- Dense embeddings use the project's FastEmbed-backed wrapper for
  `sentence-transformers/all-MiniLM-L6-v2`, rather than the
  `HuggingFaceEmbeddings` wrapper. This retains the configured model while
  using FastEmbed's local inference path.
- Sparse retrieval uses FastEmbed's `Qdrant/bm25`; Qdrant is persisted locally
  rather than using a hosted vector database.
- The production answer model is `ChatGroq`. The screenshots and tests use a
  deterministic fixture LLM only to validate access paths without transmitting
  legal data; they are not model-quality evaluations.
