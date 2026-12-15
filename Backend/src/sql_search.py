import json
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage

from configs.configurations import ROLE_COLLECTIONS

SQL_TABLE_COLLECTIONS = {
    "contracts_register": "contracts",
    "litigation_cases": "litigation",
}
ALLOWED_SQL_FUNCTIONS = {
    "abs",
    "avg",
    "coalesce",
    "count",
    "date",
    "ifnull",
    "like",
    "lower",
    "max",
    "min",
    "round",
    "strftime",
    "sum",
    "total",
    "upper",
}
SQL_INTENT_PATTERN = re.compile(
    r"\b(?:how many|count|total number of|total value of|average|sum|"
    r"list all|show all|status of|next hearing|claim amount|contract value|"
    r"expiry date|auto.?renew|risk tier|filing date)\b",
    re.IGNORECASE,
)
SQL_DOMAIN_PATTERN = re.compile(
    r"\b(?:contract|contracts|counterparty|litigation|case|cases|court|"
    r"claim|claims|hearing|hearings|matter|matters|renewal|expiry|filing)\b|"
    r"\bMTR-\d{3}\b",
    re.IGNORECASE,
)


class SQLRAGError(RuntimeError):
    pass


def should_route_to_sql(question: str) -> bool:
    return bool(
        re.search(r"\bMTR-\d{3}\b", question, re.IGNORECASE)
        or (
            SQL_INTENT_PATTERN.search(question)
            and SQL_DOMAIN_PATTERN.search(question)
        )
    )


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


class SQLRAG:
    def __init__(self, llm: Any, database_path: str | Path) -> None:
        self.llm = llm
        self.database_path = Path(database_path).resolve()
        if not self.database_path.is_file():
            raise FileNotFoundError(
                f"SQL database file does not exist: {self.database_path}"
            )
        self.table_schemas = self._inspect_schema()

    def _connect_read_only(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path.as_uri() + "?mode=ro",
            uri=True,
            timeout=5,
        )
        connection.execute("PRAGMA query_only = ON")
        connection.row_factory = sqlite3.Row
        return connection

    def _inspect_schema(self) -> dict[str, list[tuple[str, str]]]:
        connection = self._connect_read_only()
        try:
            existing_tables = {
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            schemas: dict[str, list[tuple[str, str]]] = {}
            for table in SQL_TABLE_COLLECTIONS:
                if table not in existing_tables:
                    continue
                columns = [
                    (row["name"], row["type"] or "TEXT")
                    for row in connection.execute(
                        f"PRAGMA table_info({_quote_identifier(table)})"
                    )
                ]
                if "matter_id" not in {name for name, _ in columns}:
                    raise RuntimeError(
                        f"SQL table {table!r} is missing the required matter_id column"
                    )
                schemas[table] = columns
        finally:
            connection.close()

        if not schemas:
            raise RuntimeError(
                "The SQL database has no supported contracts or litigation tables"
            )
        return schemas

    def _tables_for_role(
        self,
        role: str,
        allowed_collections: tuple[str, ...],
        question: str,
    ) -> list[str]:
        role_collections = ROLE_COLLECTIONS.get(role)
        if role_collections is None or not set(allowed_collections).issubset(
            role_collections
        ):
            raise ValueError("Invalid SQL access scope")
        available_tables = [
            table
            for table, collection in SQL_TABLE_COLLECTIONS.items()
            if collection in allowed_collections
            and table in self.table_schemas
        ]
        question_tables: set[str] = set()
        if re.search(
            r"\b(?:contract|contracts|counterparty|vendor|renewal|expiry|agreement)\b",
            question,
            re.IGNORECASE,
        ):
            question_tables.add("contracts_register")
        if re.search(
            r"\b(?:litigation|case|cases|court|claim|hearing|filing|settlement)\b",
            question,
            re.IGNORECASE,
        ):
            question_tables.add("litigation_cases")
        if question_tables:
            return [table for table in available_tables if table in question_tables]
        return available_tables

    def _create_visible_database(
        self,
        tables: list[str],
        allowed_matters: tuple[str, ...],
    ) -> sqlite3.Connection:
        source = self._connect_read_only()
        visible = sqlite3.connect(":memory:")
        completed = False
        try:
            for table in tables:
                columns = self.table_schemas[table]
                definitions = []
                for name, declared_type in columns:
                    sql_type = declared_type.upper().split(" ", 1)[0]
                    if sql_type not in {"INTEGER", "REAL", "TEXT", "BLOB", "NUMERIC"}:
                        sql_type = "TEXT"
                    definitions.append(
                        f"{_quote_identifier(name)} {sql_type}"
                    )
                visible.execute(
                    f"CREATE TABLE {_quote_identifier(table)} "
                    f"({', '.join(definitions)})"
                )

                if "*" in allowed_matters:
                    rows = source.execute(
                        f"SELECT * FROM {_quote_identifier(table)}"
                    ).fetchall()
                else:
                    matter_values = ["NONE", *allowed_matters]
                    placeholders = ", ".join("?" for _ in matter_values)
                    rows = source.execute(
                        f"SELECT * FROM {_quote_identifier(table)} "
                        f"WHERE matter_id IN ({placeholders})",
                        matter_values,
                    ).fetchall()
                if rows:
                    column_names = [name for name, _ in columns]
                    insert_columns = ", ".join(
                        _quote_identifier(name) for name in column_names
                    )
                    placeholders = ", ".join("?" for _ in column_names)
                    visible.executemany(
                        f"INSERT INTO {_quote_identifier(table)} "
                        f"({insert_columns}) VALUES ({placeholders})",
                        [tuple(row) for row in rows],
                    )
            completed = True
            return visible
        finally:
            if not completed:
                visible.close()
            source.close()

    def _generate_sql(
        self,
        question: str,
        tables: list[str],
    ) -> str:
        schema = "\n".join(
            f"{table}: "
            + ", ".join(
                f"{name} ({declared_type})"
                for name, declared_type in self.table_schemas[table]
            )
            for table in tables
        )
        response = self.llm.invoke(
            [
                SystemMessage(
                    content=(
                        "Translate the user's question into exactly one SQLite "
                        "SELECT statement. Use only the listed table names and "
                        "columns. Do not use DDL, DML, PRAGMA, comments, or "
                        "multiple statements. Return only SQL."
                    )
                ),
                HumanMessage(
                    content=f"Available schema:\n{schema}\n\nQuestion:\n{question}"
                ),
            ]
        )
        content = response.content
        if not isinstance(content, str):
            raise SQLRAGError("SQL generation did not return plain SQL text")
        statement = content.strip()
        if statement.startswith("```"):
            statement = re.sub(r"^```(?:sql)?\s*|\s*```$", "", statement, flags=re.I)
        statement = re.sub(r"^(?:SQLQuery|SQL)\s*:\s*", "", statement, flags=re.I)
        statement = statement.strip()
        if not re.match(r"^SELECT\b", statement, flags=re.I) or ";" in statement:
            raise SQLRAGError("SQL generation returned a non-SELECT statement")
        return statement

    @staticmethod
    def _authorize_sql(
        action: int,
        first_argument: str | None,
        second_argument: str | None,
        database_name: str | None,
        trigger_name: str | None,
        allowed_tables: set[str],
    ) -> int:
        if database_name not in (None, "main") or trigger_name is not None:
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            return (
                sqlite3.SQLITE_OK
                if first_argument in allowed_tables
                else sqlite3.SQLITE_DENY
            )
        if action == sqlite3.SQLITE_FUNCTION:
            function_name = (second_argument or first_argument or "").lower()
            return (
                sqlite3.SQLITE_OK
                if function_name in ALLOWED_SQL_FUNCTIONS
                else sqlite3.SQLITE_DENY
            )
        return sqlite3.SQLITE_DENY

    def _execute_sql(
        self,
        connection: sqlite3.Connection,
        statement: str,
        tables: list[str],
    ) -> list[dict[str, Any]]:
        allowed_tables = set(tables)
        if not any(
            re.search(rf"\b{re.escape(table)}\b", statement, re.IGNORECASE)
            for table in tables
        ):
            raise SQLRAGError("Generated SQL must query an authorized table")
        connection.set_authorizer(
            lambda action, arg1, arg2, database, trigger: self._authorize_sql(
                action,
                arg1,
                arg2,
                database,
                trigger,
                allowed_tables,
            )
        )
        deadline = time.monotonic() + 2
        connection.set_progress_handler(
            lambda: int(time.monotonic() > deadline),
            1000,
        )
        try:
            cursor = connection.execute(statement)
            columns = [column[0] for column in cursor.description or ()]
            return [
                dict(zip(columns, row))
                for row in cursor.fetchmany(100)
            ]
        except sqlite3.Error as exc:
            raise SQLRAGError("The generated SQL query was rejected or invalid") from exc
        finally:
            connection.set_progress_handler(None, 0)
            connection.set_authorizer(None)

    def ask(
        self,
        question: str,
        role: str,
        allowed_collections: tuple[str, ...],
        allowed_matters: tuple[str, ...],
    ) -> dict[str, Any]:
        tables = self._tables_for_role(role, allowed_collections, question)
        if not tables:
            return {
                "answer": "No structured data is available in your accessible collections.",
                "context": [],
            }

        visible_database = self._create_visible_database(tables, allowed_matters)
        try:
            statement = self._generate_sql(question, tables)
            rows = self._execute_sql(visible_database, statement, tables)
        finally:
            visible_database.close()

        if not rows:
            return {
                "answer": "No matching records were found in your access scope.",
                "context": [],
            }

        table_name = next(
            (
                table
                for table in tables
                if re.search(rf"\b{re.escape(table)}\b", statement, re.I)
            ),
            tables[0],
        )
        collection = SQL_TABLE_COLLECTIONS[table_name]
        context = [
            Document(
                page_content=json.dumps(rows, ensure_ascii=True, default=str),
                metadata={
                    "source": table_name,
                    "file_name": table_name,
                    "category": collection,
                },
            )
        ]
        response = self.llm.invoke(
            [
                SystemMessage(
                    content=(
                        "Answer the question using only the authorized SQL result "
                        "rows supplied below. If the rows do not answer it, say so. "
                        "Do not infer missing legal facts."
                    )
                ),
                HumanMessage(
                    content=(
                        f"Question:\n{question}\n\nAuthorized SQL result rows:\n"
                        f"{context[0].page_content}"
                    )
                ),
            ]
        )
        if not isinstance(response.content, str):
            raise SQLRAGError("SQL answer generation did not return plain text")
        return {"answer": response.content, "context": context}
