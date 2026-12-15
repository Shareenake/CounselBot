import os
from pathlib import Path

from dotenv import load_dotenv

from src.document_loader import DocumentLoader
from src.embedding import EmbeddingPipeline


def main() -> None:
    load_dotenv(Path(__file__).resolve().parent / ".env")
    data_dir = Path(
        os.getenv("DATA_DIR", str(Path(__file__).resolve().parent / "data"))
    )
    documents = DocumentLoader().load_and_chunk_documents(data_dir)
    embedding_pipeline = EmbeddingPipeline()
    try:
        document_ids = embedding_pipeline.index_documents(document=documents)
    finally:
        embedding_pipeline.close()
    print(f"Indexed {len(document_ids)} document chunks")


if __name__ == "__main__":
    main()
