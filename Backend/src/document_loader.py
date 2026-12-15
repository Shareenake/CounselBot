import json
import os
from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownTextSplitter
from pypdf import PdfReader

from configs.configurations import (
    DEFAULT_DOCUMENT_ACCESS_MAP,
    DOCUMENT_COLLECTIONS,
    ROLE_COLLECTIONS,
)


class DocumentLoader:
    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 64,
    ) -> None:
        if chunk_size < 1 or chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_size must be positive and exceed chunk_overlap")
        self.splitter = MarkdownTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        try:
            access_map = json.loads(os.getenv("DOCUMENT_ACCESS_MAP", "{}"))
        except json.JSONDecodeError as exc:
            raise ValueError("DOCUMENT_ACCESS_MAP must be valid JSON") from exc
        if not isinstance(access_map, dict) or any(
            not isinstance(filename, str)
            or not isinstance(metadata, dict)
            for filename, metadata in access_map.items()
        ):
            raise ValueError(
                "DOCUMENT_ACCESS_MAP must map filenames to access metadata"
            )
        self.document_access_map: dict[str, dict[str, object]] = {
            **DEFAULT_DOCUMENT_ACCESS_MAP,
            **access_map,
        }
        for filename, metadata in self.document_access_map.items():
            collection = metadata.get("collection")
            access_roles = metadata.get("access_roles")
            matter_id = metadata.get("matter_id")
            if (
                not isinstance(collection, str)
                or collection not in DOCUMENT_COLLECTIONS
                or not isinstance(access_roles, list)
                or any(
                    not isinstance(role, str) or role not in ROLE_COLLECTIONS
                    for role in access_roles
                )
                or not isinstance(matter_id, str)
                or not matter_id
            ):
                raise ValueError(
                    f"Invalid access metadata for document {filename!r}"
                )

    def _supported_paths(self, data_dir: str | Path) -> list[Path]:
        data_path = Path(data_dir).resolve()
        if not data_path.is_dir():
            raise NotADirectoryError(
                f"Document data directory does not exist: {data_path}"
            )
        source_paths = sorted(
            path
            for path in data_path.rglob("*")
            if path.is_file()
            and path.suffix.lower() in {".pdf", ".md", ".markdown"}
        )
        if not source_paths:
            raise FileNotFoundError(
                f"No PDF or Markdown files found in {data_path}"
            )
        return source_paths

    def _metadata_for(self, source_path: Path) -> dict[str, object]:
        return {
            "source": str(source_path),
            "file_name": source_path.name,
            **self.document_access_map.get(
                source_path.name,
                {
                    "collection": "unassigned",
                    "access_roles": [],
                    "matter_id": "NONE",
                },
            ),
        }

    def _read_pdf(self, source_path: Path) -> str:
        reader = PdfReader(str(source_path))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        if not text.strip():
            raise ValueError(
                f"No extractable text found in PDF: {source_path}"
            )
        return text

    def load_and_chunk_documents(self, data_dir: str | Path) -> list[Document]:
        documents: list[Document] = []
        for source_path in self._supported_paths(data_dir):
            if source_path.suffix.lower() == ".pdf":
                content = self._read_pdf(source_path)
            else:
                content = source_path.read_text(encoding="utf-8")
            documents.extend(
                Document(
                    page_content=chunk,
                    metadata=self._metadata_for(source_path),
                )
                for chunk in self.splitter.split_text(content)
            )
        return documents
