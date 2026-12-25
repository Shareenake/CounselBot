# CounselBot
CounselBot is a full-stack legal knowledge assistant with role-aware document retrieval and matter-level access controls. It combines a Next.js frontend with a FastAPI backend, Groq-powered answers, local Qdrant retrieval, and SQL-backed legal register queries.
## Features
- Role-based access to contracts, litigation, compliance, intellectual property, and general legal collections
- Matter-based filtering for authorized documents and SQLite records
- Hybrid dense and sparse document retrieval with cross-encoder reranking
- Structured PDF and Markdown indexing with Docling
- SQL routing for count, list, status, contract, and litigation questions
- Signed bearer-token authentication with per-user role and matter claims
- Responsive Next.js chat interface with source citations
## Repository Structure
```text
Backend/
  app.py                 FastAPI application and API routes
  index_documents.py     Document indexing entry point
  configs/               Roles and document access mappings
  data/                  Source documents and legal SQLite database
  src/                   Authentication, retrieval, SQL RAG, and access control
  tests/                 Backend unit and API tests
Frontend/
  app/                   Next.js pages and global styles
  package.json           Frontend scripts and dependencies
```
## Prerequisites
- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Node.js 18+ and npm
- A [Groq API key](https://console.groq.com/)
## Backend Setup
The backend uses `uv` and expects to run from the `Backend` directory.
```bash
cd Backend
uv sync
```
Create `Backend/.env`:
```dotenv
GROQ_API_KEY=your-groq-api-key
GROQ_MODEL=your-groq-model
JWT_SECRET_KEY=replace-with-a-random-secret-of-at-least-32-bytes
JWT_TTL_MINUTES=60
COUNSEL_USERS_FILE=configs/users.local.json
VERIDIAN_SQLITE_PATH=data/veridian_legal.db
```
Generate a persistent signing key:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```
Use the same `JWT_SECRET_KEY` across backend restarts.
### Configure Users
Create `Backend/configs/users.local.json`. This file is local configuration and should not be committed.
```json
{
  "users": [
    {
      "username": "example.user",
      "password_hash": "pbkdf2_sha256$...",
      "role": "corporate_counsel",
      "matters": ["MTR-017"]
    }
  ]
}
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
### Index Documents
Index the PDF and Markdown documents in `Backend/data` before starting the API:
```bash
cd Backend
uv run python index_documents.py
```
Document access metadata is defined in `configs/configurations.py` and can be overridden with a `DOCUMENT_ACCESS_MAP` JSON environment variable. Re-run indexing after changing access mappings.
### Start the API
```bash
cd Backend
uv run uvicorn app:app --reload --host 0.0.0.0 --port 8000
```
API documentation is available at `http://localhost:8000/docs`.
## Frontend Setup
Install dependencies and start the Next.js development server:
```bash
cd Frontend
npm install
npm run dev
```
The frontend runs at `http://localhost:3000` by default. To use a different backend URL, set:
```dotenv
NEXT_PUBLIC_COUNSELBOT_API_URL=http://localhost:8000
```
You can run it in `Frontend/.env.local`.
## Running Both Applications
From separate terminals:
```bash
# Terminal 1
cd Backend
uv run uvicorn app:app --reload --host 0.0.0.0 --port 8000
```
```bash
# Terminal 2
cd Frontend
npm run dev
```
Then open `http://localhost:3000`.
## API Overview
| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Backend health check |
| `POST` | `/login` | Authenticate and receive a bearer token |
| `GET` | `/me` | Return the signed-in user's role, matters, and collections |
| `GET` | `/collections/{role}` | Inspect collections available to the signed-in role |
| `POST` | `/chat` | Ask a retrieval or SQL-backed legal question |
The chat endpoint accepts:
```json
{
  "question": "How many active contracts are in the register?"
}
```
Send the login token as `Authorization: Bearer <token>`.
## Testing
Run the backend tests from the `Backend` directory:
```bash
cd Backend
uv run python -m unittest discover -s tests -v
```
Run frontend lint and production build checks:
```bash
cd Frontend
npm run lint
npm run build
```
## Security and Configuration Notes
- Keep `JWT_SECRET_KEY`, Groq credentials, and local user passwords out of source control.
- The backend derives document and matter visibility from the signed bearer token, not from chat request fields.
- SQL RAG only allows read-only `SELECT` statements against matter-scoped views.
- CORS origins can be configured with a comma-separated `CORS_ORIGINS` environment variable.
- Additional backend environment and indexing details are documented in [`Backend/README.md`](Backend/README.md).

<img width="944" height="462" alt="image" src="https://github.com/user-attachments/assets/6fc82c74-8dbe-47cb-9981-2e92c07af6e3" />

<img width="956" height="536" alt="image" src="https://github.com/user-attachments/assets/c651ad5f-55d5-48e2-9155-c2f0d8d6d0f7" />

<img width="941" height="530" alt="image" src="https://github.com/user-attachments/assets/49f48aaf-1f54-41bb-a0fc-7984c05d75b4" />

