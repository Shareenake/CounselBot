import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as app_module
from src.auth import hash_password


class FakeChatModel:
    def __init__(self) -> None:
        self.prompts: list[list[object]] = []
        self.sql_statement = (
            "SELECT contract_id, matter_id FROM scoped_contracts_register"
        )

    def invoke(self, messages: list[object]) -> SimpleNamespace:
        self.prompts.append(messages)
        if "Translate the user's question" in str(messages[0].content):
            return SimpleNamespace(content=self.sql_statement)
        return SimpleNamespace(content="Found authorized contracts.")


class FakeRAGSearch:
    def __init__(self) -> None:
        self.llm = FakeChatModel()
        self.role: str | None = None
        self.allowed_matters: tuple[str, ...] | None = None

    def ask_hybrid(
        self,
        question: str,
        role: str,
        allowed_matters: tuple[str, ...],
    ) -> dict[str, object]:
        self.role = role
        self.allowed_matters = allowed_matters
        return {
            "answer": f"Answer for: {question}",
            "context": [
                SimpleNamespace(
                    metadata={
                        "source": "policy.pdf",
                        "category": "policy",
                    }
                )
            ],
        }

    def close(self) -> None:
        pass


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.users_file = Path(self.temp_dir.name) / "users.json"
        self.users_file.write_text(
            json.dumps(
                {
                    "users": [
                        {
                            "username": "adv.rao",
                            "password_hash": hash_password("test-password"),
                            "role": "corporate_counsel",
                            "matters": ["MTR-017"],
                        },
                        {
                            "username": "gc.sharma",
                            "password_hash": hash_password("gc-password"),
                            "role": "general_counsel",
                            "matters": ["*"],
                        },
                        {
                            "username": "comp.bose",
                            "password_hash": hash_password("comp-password"),
                            "role": "compliance_officer",
                            "matters": [],
                        },
                        {
                            "username": "adv.empty",
                            "password_hash": hash_password("empty-password"),
                            "role": "corporate_counsel",
                            "matters": [],
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.database_path = Path(self.temp_dir.name) / "veridian_legal.db"
        connection = sqlite3.connect(self.database_path)
        try:
            connection.execute(
                "CREATE TABLE contracts_register "
                "(contract_id TEXT, counterparty TEXT, matter_id TEXT)"
            )
            connection.executemany(
                "INSERT INTO contracts_register VALUES (?, ?, ?)",
                [
                    ("C-001", "Shared vendor", "NONE"),
                    ("C-002", "Falcon vendor", "MTR-017"),
                    ("C-003", "Arbitration party", "MTR-031"),
                ],
            )
            connection.execute(
                "CREATE TABLE litigation_cases (case_id TEXT, matter_id TEXT)"
            )
            connection.execute(
                "INSERT INTO litigation_cases VALUES (?, ?)",
                ("L-001", "MTR-031"),
            )
            connection.commit()
        finally:
            connection.close()
        self.environment = patch.dict(
            os.environ,
            {
                "COUNSEL_USERS_FILE": str(self.users_file),
                "JWT_SECRET_KEY": "test-secret-key-that-is-at-least-32-bytes",
                "JWT_TTL_MINUTES": "60",
                "VERIDIAN_SQLITE_PATH": str(self.database_path),
            },
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

        self.fake_rag = FakeRAGSearch()
        self.rag_patch = patch.object(
            app_module, "RAGSearch", return_value=self.fake_rag
        )
        self.rag_patch.start()
        self.addCleanup(self.rag_patch.stop)

        self.client = TestClient(app_module.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.token = self._login("adv.rao", "test-password")
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def _login(self, username: str, password: str) -> str:
        response = self.client.post(
            "/login",
            json={"username": username, "password": password},
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["access_token"]

    def test_login_and_me_return_signed_user_scope(self) -> None:
        response = self.client.get("/me", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "username": "adv.rao",
                "role": "corporate_counsel",
                "matters": ["MTR-017"],
                "collections": ["contracts", "ip", "general"],
            },
        )

    def test_collections_are_limited_to_token_role(self) -> None:
        response = self.client.get(
            "/collections/corporate_counsel",
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["collections"],
            ["contracts", "ip", "general"],
        )

        denied = self.client.get(
            "/collections/general_counsel",
            headers=self.headers,
        )
        self.assertEqual(denied.status_code, 403)

    def test_chat_uses_token_matters_and_returns_sources(self) -> None:
        response = self.client.post(
            "/chat",
            json={"question": "What is the policy?"},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.fake_rag.role, "corporate_counsel")
        self.assertEqual(self.fake_rag.allowed_matters, ("MTR-017",))
        self.assertEqual(response.json()["answer"], "Answer for: What is the policy?")
        self.assertEqual(response.json()["sources"][0]["source"], "policy.pdf")

    def test_chat_rejects_client_supplied_access_scope(self) -> None:
        response = self.client.post(
            "/chat",
            json={"question": "What is the policy?", "matters": ["*"]},
            headers=self.headers,
        )
        self.assertEqual(response.status_code, 422)

    def test_authentication_is_required(self) -> None:
        self.assertEqual(self.client.get("/me").status_code, 401)
        self.assertEqual(
            self.client.get("/health").json(),
            {"status": "ok"},
        )
        invalid_login = self.client.post(
            "/login",
            json={"username": "adv.rao", "password": "wrong"},
        )
        self.assertEqual(invalid_login.status_code, 401)

    def test_sql_chat_filters_rows_by_matter_before_llm_answer(self) -> None:
        sql_response = self.client.post(
            "/chat",
            json={"question": "How many contracts can I access?"},
            headers=self.headers,
        )
        self.assertEqual(sql_response.status_code, 200)
        self.assertEqual(
            sql_response.json()["sources"][0]["source"],
            "contracts_register",
        )
        sql_prompt = self.fake_rag.llm.prompts[-2][-1].content
        self.assertIn("scoped_contracts_register:", sql_prompt)
        self.assertNotIn("\ncontracts_register:", sql_prompt)
        answer_prompt = self.fake_rag.llm.prompts[-1][-1].content
        self.assertIn("MTR-017", answer_prompt)
        self.assertNotIn("MTR-031", answer_prompt)

    def test_sql_aggregate_only_counts_authorized_rows(self) -> None:
        self.fake_rag.llm.sql_statement = (
            "SELECT COUNT(*) AS contract_count FROM scoped_contracts_register"
        )
        response = self.client.post(
            "/chat",
            json={"question": "How many contracts can I access?"},
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        answer_prompt = self.fake_rag.llm.prompts[-1][-1].content
        self.assertIn('"contract_count": 2', answer_prompt)
        self.assertNotIn("MTR-031", answer_prompt)

    def test_sql_rag_rejects_generated_write_statements(self) -> None:
        self.fake_rag.llm.sql_statement = (
            "DELETE FROM scoped_contracts_register"
        )
        response = self.client.post(
            "/chat",
            json={"question": "How many contracts can I access?"},
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 502)

    def test_corporate_litigation_question_is_role_restricted(self) -> None:
        self.fake_rag.llm.sql_statement = (
            "SELECT case_id, matter_id FROM scoped_litigation_cases"
        )
        response = self.client.post(
            "/chat",
            json={
                "question": (
                    "What is our total exposure in open cases where we are "
                    "the defendant?"
                )
            },
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn("role_restricted", response.json()["detail"])
        self.assertEqual(self.fake_rag.llm.prompts, [])

    def test_sql_is_restricted_to_general_and_corporate_counsel(self) -> None:
        token = self._login("comp.bose", "comp-password")
        response = self.client.post(
            "/chat",
            json={"question": "How many contracts are there?"},
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn("SQL RAG is available only", response.json()["detail"])

    def test_empty_matter_scope_exposes_only_none_rows(self) -> None:
        token = self._login("adv.empty", "empty-password")
        self.fake_rag.llm.sql_statement = (
            "SELECT COUNT(*) AS contract_count FROM scoped_contracts_register"
        )
        response = self.client.post(
            "/chat",
            json={"question": "How many contracts are there?"},
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        answer_prompt = self.fake_rag.llm.prompts[-1][-1].content
        self.assertIn('"contract_count": 1', answer_prompt)

    def test_general_counsel_wildcard_exposes_all_matter_rows(self) -> None:
        token = self._login("gc.sharma", "gc-password")
        self.fake_rag.llm.sql_statement = (
            "SELECT COUNT(*) AS contract_count FROM scoped_contracts_register"
        )
        response = self.client.post(
            "/chat",
            json={"question": "How many contracts are there?"},
            headers={"Authorization": f"Bearer {token}"},
        )

        self.assertEqual(response.status_code, 200)
        answer_prompt = self.fake_rag.llm.prompts[-1][-1].content
        self.assertIn('"contract_count": 3', answer_prompt)

    def test_sql_rag_rejects_multiple_statements(self) -> None:
        self.fake_rag.llm.sql_statement = (
            "SELECT contract_id FROM scoped_contracts_register; "
            "DELETE FROM scoped_contracts_register"
        )
        response = self.client.post(
            "/chat",
            json={"question": "How many contracts are there?"},
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()
