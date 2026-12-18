from fastembed import TextEmbedding
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import FastEmbedSparse, RetrievalMode

from configs.configurations import COLLECTION_NAME, EMBED_MODEL, QDRANT_PATH
from src.vector_store import QdrantDocumentStore


class FastEmbedDenseEmbeddings(Embeddings):
    def __init__(self, model_name: str = EMBED_MODEL) -> None:
        self.model = TextEmbedding(model_name=model_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(self.model.query_embed(text)).tolist()


class EmbeddingPipeline:
    def __init__(self) -> None:
        self.dense_embeddings = FastEmbedDenseEmbeddings(
            model_name=EMBED_MODEL
            # model_kwargs={"device": "cpu"},
            # encode_kwargs={"normalize_embeddings": True},
        )
        self.sparse_embeddings = FastEmbedSparse(
            model_name="Qdrant/bm25",
            batch_size=32,
        )
        self.vector_store = QdrantDocumentStore(
            embedding=self.dense_embeddings,
            sparse_embedding=self.sparse_embeddings,
            collection_name=COLLECTION_NAME,
            # retrieval_mode=RetrievalMode.HYBRID,
            path=QDRANT_PATH,
        )

    def index_documents(self, document: list[Document]) -> list[str | int]:
        if not document:
            return []
        return self.vector_store.from_documents(documents=document)

    def close(self) -> None:
        self.vector_store.close()
