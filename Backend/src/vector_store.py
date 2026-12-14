from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import (
    QdrantVectorStore,
    RetrievalMode,
    SparseEmbeddings,
)


class QdrantDocumentStore:
    def __init__(
        self,
        embedding: Embeddings,
        sparse_embedding: SparseEmbeddings,
        collection_name: str,
        path: str | Path,
    ) -> None:
        self.vector_store = QdrantVectorStore.construct_instance(
            embedding=embedding,
            sparse_embedding=sparse_embedding,
            retrieval_mode=RetrievalMode.HYBRID,
            client_options={"path": str(path)},
            collection_name=collection_name,
        )

    def from_documents(self, documents: list[Document]) -> list[str | int]:
        ids = [
            str(
                uuid5(
                    NAMESPACE_URL,
                    f"{document.metadata.get('source', '')}\0{document.page_content}",
                )
            )
            for document in documents
        ]
        return self.vector_store.add_documents(documents=documents, ids=ids)

    def close(self) -> None:
        self.vector_store.client.close()
