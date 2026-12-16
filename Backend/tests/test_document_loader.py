import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from docling.datamodel.base_models import ConversionStatus

from configs.configurations import EMBED_MODEL
from src.document_loader import DocumentLoader


class DocumentLoaderTests(unittest.TestCase):
    def _create_loader(
        self,
        converter: Mock,
        chunker: Mock,
    ) -> DocumentLoader:
        with (
            patch(
                "src.document_loader.DocumentConverter",
                return_value=converter,
            ),
            patch(
                "src.document_loader.AutoTokenizer.from_pretrained",
            ) as auto_tokenizer_factory,
            patch("src.document_loader.HuggingFaceTokenizer") as tokenizer_wrapper,
            patch(
                "src.document_loader.HybridChunker",
                return_value=chunker,
            ) as hybrid_chunker,
        ):
            loader = DocumentLoader()

        auto_tokenizer_factory.assert_called_once_with(EMBED_MODEL)
        tokenizer_wrapper.assert_called_once_with(
            tokenizer=auto_tokenizer_factory.return_value,
            max_tokens=256,
        )
        hybrid_chunker.assert_called_once_with(
            tokenizer=tokenizer_wrapper.return_value,
            merge_peers=True,
            repeat_table_header=True,
        )
        return loader

    def test_docling_chunks_keep_context_pages_and_access_metadata(self) -> None:
        access_map = {
            "policy.pdf": {
                "collection": "compliance",
                "access_roles": ["compliance_officer"],
                "matter_id": "NONE",
            },
            "policy.md": {
                "collection": "general",
                "access_roles": ["corporate_counsel"],
                "matter_id": "MTR-017",
            },
        }
        chunk = SimpleNamespace(
            meta=SimpleNamespace(
                headings=["Section 12", "Clause 12.1"],
                captions=["Table 1: Approval limits"],
                doc_items=[
                    SimpleNamespace(prov=[SimpleNamespace(page_no=3)])
                ],
            )
        )
        converter = Mock()
        converter.convert.return_value = SimpleNamespace(
            status=ConversionStatus.SUCCESS,
            document=object(),
            errors=[],
        )
        chunker = Mock()
        chunker.chunk.side_effect = lambda dl_doc: iter([chunk])
        chunker.contextualize.return_value = (
            "Section 12\nClause 12.1\nTable 1: Approval limits\nClause text"
        )

        with tempfile.TemporaryDirectory() as temporary_directory:
            data_dir = Path(temporary_directory)
            (data_dir / "policy.pdf").write_bytes(b"mock PDF")
            (data_dir / "policy.md").write_text(
                "# Policy\nClause text",
                encoding="utf-8",
            )
            with patch.dict(
                os.environ,
                {"DOCUMENT_ACCESS_MAP": json.dumps(access_map)},
            ):
                loader = self._create_loader(converter, chunker)
                documents = loader.load_and_chunk_documents(data_dir)

        self.assertEqual(len(documents), 2)
        by_name = {document.metadata["file_name"]: document for document in documents}
        pdf_document = by_name["policy.pdf"]
        self.assertIn("Section 12\nClause 12.1", pdf_document.page_content)
        self.assertEqual(
            pdf_document.metadata["section_headings"],
            ["Section 12", "Clause 12.1"],
        )
        self.assertEqual(
            pdf_document.metadata["captions"],
            ["Table 1: Approval limits"],
        )
        self.assertEqual(pdf_document.metadata["page_numbers"], [3])
        self.assertEqual(pdf_document.metadata["collection"], "compliance")
        self.assertEqual(
            pdf_document.metadata["access_roles"],
            ["compliance_officer"],
        )
        self.assertEqual(pdf_document.metadata["matter_id"], "NONE")
        self.assertIn("source", pdf_document.metadata)

        markdown_document = by_name["policy.md"]
        self.assertEqual(markdown_document.metadata["collection"], "general")
        self.assertEqual(
            markdown_document.metadata["access_roles"],
            ["corporate_counsel"],
        )
        self.assertEqual(markdown_document.metadata["matter_id"], "MTR-017")
        self.assertEqual(converter.convert.call_count, 2)

    def test_partial_docling_conversion_fails_explicitly(self) -> None:
        converter = Mock()
        converter.convert.return_value = SimpleNamespace(
            status=ConversionStatus.PARTIAL_SUCCESS,
            document=object(),
            errors=["Page 2 could not be parsed"],
        )
        chunker = Mock()

        with tempfile.TemporaryDirectory() as temporary_directory:
            pdf_path = Path(temporary_directory) / "policy.pdf"
            pdf_path.write_bytes(b"mock PDF")
            loader = self._create_loader(converter, chunker)

            with self.assertRaisesRegex(
                RuntimeError,
                "Page 2 could not be parsed",
            ):
                loader.load_and_chunk_documents(temporary_directory)


if __name__ == "__main__":
    unittest.main()
