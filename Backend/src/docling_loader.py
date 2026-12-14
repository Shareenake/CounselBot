from collections.abc import Iterator
from pathlib import Path

from docling.document_converter import DocumentConverter
from docling.chunking import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from docling_core.types.doc.document import DoclingDocument
from langchain_core.documents import Document

from configs.configurations import EMBED_MODEL


class DoclingLoader:
    def __init__(
        self,
        model_name: str = EMBED_MODEL,
        max_tokens: int = 128,
        merge_peers: bool = True,
    ) -> None:
        self.converter = DocumentConverter()
        tokenizer = HuggingFaceTokenizer.from_pretrained(
            model_name=model_name,
            max_tokens=max_tokens,
        )
        self.chunker = HybridChunker(
            tokenizer=tokenizer,
            merge_peers=merge_peers,
        )

    def _pdf_paths(self, data_dir: str | Path) -> list[Path]:
        data_path = Path(data_dir).resolve()
        if not data_path.is_dir():
            raise NotADirectoryError(f"PDF data directory does not exist: {data_path}")

        pdf_paths = sorted(data_path.rglob("*.pdf"))
        if not pdf_paths:
            raise FileNotFoundError(f"No PDF files found in {data_path}")
        return pdf_paths

    def _iter_converted_documents(
        self, data_dir: str | Path
    ) -> Iterator[tuple[Path, DoclingDocument]]:
        for pdf_path in self._pdf_paths(data_dir):
            result = self.converter.convert(pdf_path)
            yield pdf_path, result.document

    def load_docling_documents(self, data_dir: str | Path) -> list[DoclingDocument]:
        return [
            document
            for _, document in self._iter_converted_documents(data_dir)
        ]

    def chunk_document(
        self, document: DoclingDocument, source: str | Path
    ) -> list[Document]:
        source_path = Path(source)
        return [
            Document(
                page_content=self.chunker.serialize(chunk=chunk),
                metadata={
                    "source": str(source_path),
                    "file_name": source_path.name,
                },
            )
            for chunk in self.chunker.chunk(dl_doc=document)
        ]

    def load_and_chunk_documents(self, data_dir: str | Path) -> list[Document]:
        chunks: list[Document] = []
        for pdf_path, document in self._iter_converted_documents(data_dir):
            chunks.extend(self.chunk_document(document, source=pdf_path))
        return chunks
