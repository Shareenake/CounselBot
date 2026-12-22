import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator

from configs.configurations import ROLE_COLLECTIONS
from src.auth import (
    Principal,
    UserAccount,
    decode_session_token,
    hash_password,
    load_user_accounts,
    make_session_token,
    verify_password,
)
from src.search import RAGSearch, RAGSearchError
from src.sql_search import (
    SQLRAG,
    SQLRAGError,
    SQLRoleRestrictedError,
    should_route_to_sql,
)

load_dotenv(Path(__file__).resolve().parent / ".env")

bearer_scheme = HTTPBearer(auto_error=False)
dummy_password_hash = hash_password("invalid-login")


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)

    @field_validator("question")
    @classmethod
    def question_must_not_be_blank(cls, question: str) -> str:
        question = question.strip()
        if not question:
            raise ValueError("question must not be blank")
        return question


class SourceResponse(BaseModel):
    source: str
    category: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceResponse]


def _jwt_settings() -> tuple[str, int]:
    secret = os.getenv("JWT_SECRET_KEY", "")
    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes")
    try:
        ttl_minutes = int(os.getenv("JWT_TTL_MINUTES", "60"))
    except ValueError as exc:
        raise RuntimeError("JWT_TTL_MINUTES must be a positive integer") from exc
    if ttl_minutes < 1:
        raise RuntimeError("JWT_TTL_MINUTES must be a positive integer")
    return secret, ttl_minutes


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    users_file = Path(
        os.getenv(
            "COUNSEL_USERS_FILE",
            str(Path(__file__).resolve().parent / "configs" / "users.local.json"),
        )
    )
    users = load_user_accounts(users_file)
    jwt_secret, jwt_ttl_minutes = _jwt_settings()
    rag_search = RAGSearch()
    try:
        configured_database_path = os.getenv("VERIDIAN_SQLITE_PATH")
        database_path = Path(
            configured_database_path
            or str(
                Path(__file__).resolve().parent
                / "data"
                / "veridian_legal.db"
            )
        )
        if configured_database_path and not database_path.is_file():
            raise RuntimeError(
                f"VERIDIAN_SQLITE_PATH does not exist: {database_path}"
            )
        sql_rag = (
            SQLRAG(rag_search.llm, database_path)
            if database_path.is_file()
            else None
        )
        app.state.users = users
        app.state.jwt_secret = jwt_secret
        app.state.jwt_ttl_minutes = jwt_ttl_minutes
        app.state.rag_search = rag_search
        app.state.sql_rag = sql_rag
        yield
    finally:
        rag_search.close()


app = FastAPI(title="CounselBot API", lifespan=lifespan)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173,"
        "http://127.0.0.1:3000,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


def current_principal(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_session_token(
            credentials.credentials,
            request.app.state.jwt_secret,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@app.post("/login")
def login(payload: LoginRequest, request: Request) -> dict[str, str | int]:
    account: UserAccount | None = request.app.state.users.get(payload.username)
    password_hash = account.password_hash if account else dummy_password_hash
    password_matches = verify_password(payload.password, password_hash)
    if account is None or not password_matches:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    ttl_minutes: int = request.app.state.jwt_ttl_minutes
    token = make_session_token(
        Principal(
            username=account.username,
            role=account.role,
            matters=account.matters,
        ),
        request.app.state.jwt_secret,
        ttl_minutes * 60,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ttl_minutes * 60,
    }


@app.post("/chat", response_model=ChatResponse)
def chat(
    payload: QuestionRequest,
    request: Request,
    principal: Principal = Depends(current_principal),
) -> ChatResponse:
    if should_route_to_sql(payload.question):
        sql_rag = request.app.state.sql_rag
        if sql_rag is None:
            raise HTTPException(
                status_code=503,
                detail=(
                    "SQL RAG is unavailable. Configure VERIDIAN_SQLITE_PATH "
                    "to a supported SQLite database."
                ),
            )
        try:
            result = sql_rag.ask(
                payload.question,
                role=principal.role,
                allowed_matters=principal.matters,
            )
        except SQLRoleRestrictedError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except SQLRAGError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    else:
        try:
            result = request.app.state.rag_search.ask_hybrid(
                payload.question,
                role=principal.role,
                allowed_matters=principal.matters,
            )
        except RAGSearchError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    sources = [
        SourceResponse(
            source=str(
                document.metadata.get("file_name")
                or Path(str(document.metadata.get("source", "unknown"))).name
                or "unknown"
            ),
            category=(
                str(document.metadata["category"])
                if document.metadata.get("category") is not None
                else None
            ),
        )
        for document in result["context"]
    ]
    return ChatResponse(answer=result["answer"], sources=sources)


@app.get("/me")
def me(principal: Principal = Depends(current_principal)) -> dict[str, object]:
    return {
        "username": principal.username,
        "role": principal.role,
        "matters": list(principal.matters),
        "collections": list(ROLE_COLLECTIONS[principal.role]),
    }


@app.get("/collections/{role}")
def collections_for_role(
    role: str,
    principal: Principal = Depends(current_principal),
) -> dict[str, object]:
    if role not in ROLE_COLLECTIONS:
        raise HTTPException(status_code=404, detail="Role not found")
    if role != principal.role:
        raise HTTPException(
            status_code=403,
            detail="You may only inspect collections for your own role",
        )
    return {"role": role, "collections": list(ROLE_COLLECTIONS[role])}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
