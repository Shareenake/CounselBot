import json
import os
from pathlib import Path

from docling.chunking import HybridChunker
from docling.datamodel.base_models import ConversionStatus
from docling.document_converter import DocumentConverter
from docling_core.transforms.chunker.base import BaseChunk
from docling_core.transforms.chunker.tokenizer.huggingface import (
    HuggingFaceTokenizer,
)
from docling_core.types.doc import DoclingDocument
from langchain_core.documents import Document
from transformers import AutoTokenizer

from configs.configurations import (
    DEFAULT_DOCUMENT_ACCESS_MAP,
    DOCUMENT_COLLECTIONS,
    EMBED_MODEL,
    ROLE_COLLECTIONS,
)


class DocumentLoader:
    def __init__(self, max_tokens: int = 256) -> None:
        if max_tokens < 1:
            raise ValueError("max_tokens must be at least 1")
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

        self.converter = DocumentConverter()
        tokenizer = HuggingFaceTokenizer(
            tokenizer=AutoTokenizer.from_pretrained(EMBED_MODEL),
            max_tokens=max_tokens,
        )
        self.chunker = HybridChunker(
            tokenizer=tokenizer,
            merge_peers=True,
            repeat_table_header=True,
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

    def _convert(self, source_path: Path) -> DoclingDocument:
        result = self.converter.convert(source=source_path)
        if result.status != ConversionStatus.SUCCESS:
            details = "; ".join(str(error) for error in result.errors)
            raise RuntimeError(
                f"Docling conversion failed for {source_path} "
                f"({result.status.value}): "
                f"{details or 'no diagnostic details provided'}"
            )
        return result.document

    @staticmethod
    def _structural_metadata(chunk: BaseChunk) -> dict[str, object]:
        page_numbers = sorted(
            {
                provenance.page_no
                for item in chunk.meta.doc_items
                for provenance in item.prov
                if provenance.page_no is not None
            }
        )
        return {
            "section_headings": list(chunk.meta.headings or []),
            "captions": list(chunk.meta.captions or []),
            "page_numbers": page_numbers,
        }

    def load_and_chunk_documents(self, data_dir: str | Path) -> list[Document]:
        documents: list[Document] = []
        for source_path in self._supported_paths(data_dir):
            docling_document = self._convert(source_path)
            source_chunk_count = 0
            for chunk in self.chunker.chunk(dl_doc=docling_document):
                content = self.chunker.contextualize(chunk=chunk)
                if not content.strip():
                    raise ValueError(
                        f"Docling produced an empty chunk for {source_path}"
                    )
                documents.append(
                    Document(
                        page_content=content,
                        metadata={
                            **self._metadata_for(source_path),
                            **self._structural_metadata(chunk),
                        },
                    )
                )
                source_chunk_count += 1
            if source_chunk_count == 0:
                raise ValueError(
                    f"Docling produced no chunks for {source_path}"
                )
        return documents
