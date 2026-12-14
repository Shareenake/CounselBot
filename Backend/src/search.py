import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_classic.chains.combine_documents import create_stuff_documents_chain
from langchain_classic.chains.retrieval import create_retrieval_chain
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langchain_qdrant import FastEmbedSparse, QdrantVectorStore, RetrievalMode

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
            api_key=groq_api_key,
        )

        qdrant_path = Path(os.getenv("QDRANT_PATH", str(QDRANT_PATH)))
        collection_name = os.getenv("COLLECTION_NAME", COLLECTION_NAME)
        self.vector_store = QdrantVectorStore.from_existing_collection(
            collection_name=collection_name,
            embedding=FastEmbedDenseEmbeddings(model_name=EMBED_MODEL),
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

    def search(self, query: str, top_k: int | None = None) -> list[Document]:
        if not query.strip():
            raise ValueError("query must not be empty")
        result_limit = self.top_k if top_k is None else top_k
        if result_limit < 1:
            raise ValueError("top_k must be at least 1")
        return self.vector_store.similarity_search(query, k=result_limit)

    def answer(self, query: str, top_k: int | None = None) -> str:
        result = self._invoke_hybrid(query, top_k)
        return result["answer"]

    def ask_hybrid(
        self, question: str, top_k: int | None = None
    ) -> dict[str, Any]:
        result = self._invoke_hybrid(question, top_k)
        print(f"Question: {question}")
        print(f"\nAnswer: {result['answer']}")
        print("\nSources retrieved:")
        for index, document in enumerate(result["context"], 1):
            source = document.metadata.get("source", "unknown")
            category = document.metadata.get("category", "")
            print(f"  [{index}] source={source}  category={category}")
            print(f"Document Content:\n{document.page_content}")
        print("-" * 60)
        return result

    def _invoke_hybrid(
        self, question: str, top_k: int | None
    ) -> dict[str, Any]:
        if not question.strip():
            raise ValueError("question must not be empty")
        result_limit = self.top_k if top_k is None else top_k
        if result_limit < 1:
            raise ValueError("top_k must be at least 1")

        retriever = self.vector_store.as_retriever(
            search_kwargs={"k": result_limit}
        )
        retrieval_chain = create_retrieval_chain(
            retriever,
            self.question_answer_chain,
        )
        return retrieval_chain.invoke({"input": question})

    def close(self) -> None:
        self.vector_store.client.close()


if __name__ == "__main__":
    rag_search = RAGSearch()
    try:
        rag_search.ask_hybrid("What approval is required before offering a gift or hospitality to a public official, and are facilitation payments allowed?")
    finally:
        rag_search.close()
