import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_classic.chains.combine_documents import create_stuff_documents_chain
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langchain_qdrant import FastEmbedSparse, QdrantVectorStore, RetrievalMode
from sentence_transformers import CrossEncoder

from src.access_control import access_filter_for
from configs.configurations import COLLECTION_NAME, EMBED_MODEL, QDRANT_PATH
from src.embedding import FastEmbedDenseEmbeddings


class RAGSearch:
    def __init__(
        self,
        top_k: int = 5,
        model_name: str | None = None,
    ) -> None:
        if top_k < 1:
            raise ValueError("top_k must be at least 1")

        load_dotenv()
        groq_api_key = os.getenv("GROQ_API_KEY")
        if not groq_api_key:
            raise RuntimeError("Set GROQ_API_KEY in the environment or Backend/.env")

        groq_model = model_name or os.getenv("GROQ_MODEL")
        if not groq_model:
            raise RuntimeError("Set GROQ_MODEL in the environment or Backend/.env")

        self.top_k = top_k
        self.llm = ChatGroq(
            model=groq_model,
            temperature=0,
            max_tokens=None,
            reasoning_format="parsed",
            timeout=None,
            max_retries=2,
            api_key=groq_api_key,
        )
        

        self.reranker = CrossEncoder(
            os.getenv(
                "RERANK_MODEL",
                "cross-encoder/ms-marco-MiniLM-L-6-v2",
            )
        )

        qdrant_path = Path(os.getenv("QDRANT_PATH", str(QDRANT_PATH)))
        collection_name = os.getenv("COLLECTION_NAME", COLLECTION_NAME)
        self.vector_store = QdrantVectorStore.from_existing_collection(
            collection_name=collection_name,

            embedding=FastEmbedDenseEmbeddings(
                model_name=EMBED_MODEL,
                # model_kwargs={"device": "cpu"},
                # encode_kwargs={"normalize_embeddings": True},
            ),
            sparse_embedding=FastEmbedSparse(
                model_name="Qdrant/bm25",
                batch_size=32,
            ),
            path=str(qdrant_path),
            retrieval_mode=RetrievalMode.HYBRID,
        )

        prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "Answer using only the supplied document context. "
                    "If the context does not contain the answer, say so. "
                    "Do not invent facts or provide unsupported legal conclusions."
                    "\n\nContext:\n{context}",
                ),
                ("human", "{input}"),
            ]
        )
        self.question_answer_chain = create_stuff_documents_chain(self.llm, prompt)

    def search(
        self,
        query: str,
        role: str,
        allowed_matters: Sequence[str],
        top_k: int | None = None,
    ) -> list[Document]:
        if not query.strip():
            raise ValueError("query must not be empty")
        result_limit = self.top_k if top_k is None else top_k
        if result_limit < 1:
            raise ValueError("top_k must be at least 1")
        return self.vector_store.similarity_search(
            query,
            k=result_limit,
            filter=access_filter_for(role, allowed_matters),
        )

    def answer(
        self,
        query: str,
        role: str,
        allowed_matters: Sequence[str],
        top_k: int | None = None,
    ) -> str:
        result = self._invoke_hybrid(query, role, allowed_matters, top_k)
        return result["answer"]

    def ask_hybrid(
        self,
        question: str,
        role: str,
        allowed_matters: Sequence[str],
        top_k: int | None = None,
    ) -> dict[str, Any]:
        return self._invoke_hybrid(question, role, allowed_matters, top_k)

    def _invoke_hybrid(
        self,
        question: str,
        role: str,
        allowed_matters: Sequence[str],
        top_k: int | None = None,
    ) -> dict[str, Any]:
        if not question.strip():
            raise ValueError("question must not be empty")
        result_limit = self.top_k if top_k is None else top_k
        if result_limit < 1:
            raise ValueError("top_k must be at least 1")

        search_filter = access_filter_for(role, allowed_matters)
        documents = self.vector_store.similarity_search(
            question,
            k=max(result_limit * 4, 20),
            filter=search_filter,
        )

        if documents:
            scores = self.reranker.predict(
                [(question, document.page_content) for document in documents]
            )
            documents = [
                document
                for _, document in sorted(
                    zip(scores, documents),
                    key=lambda item: float(item[0]),
                    reverse=True,
                )[:result_limit]
            ]

        answer = self.question_answer_chain.invoke(
            {"input": question, "context": documents}
        )
        return {"answer": answer, "context": documents}

    def close(self) -> None:
        self.vector_store.client.close()
