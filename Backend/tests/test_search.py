import unittest
from unittest.mock import Mock

from langchain_core.documents import Document

from src.search import RAGSearch


class RAGSearchAccessTests(unittest.TestCase):
    def setUp(self) -> None:
        self.search = RAGSearch.__new__(RAGSearch)
        self.search.top_k = 1
        self.search.vector_store = Mock()
        self.search.reranker = Mock()
        self.search.question_answer_chain = Mock()
        self.question_answer_chain_result = "answer"
        self.search.question_answer_chain.invoke.return_value = (
            self.question_answer_chain_result
        )

    def test_scoped_search_filters_matters_before_reranking(self) -> None:
        first = Document(page_content="lower match")
        second = Document(page_content="higher match")
        self.search.vector_store.similarity_search.return_value = [first, second]
        self.search.reranker.predict.return_value = [0.1, 0.9]

        result = self.search.ask_hybrid(
            "question",
            role="corporate_counsel",
            allowed_matters=["MTR-017"],
        )

        search_kwargs = self.search.vector_store.similarity_search.call_args.kwargs
        matter_filter = search_kwargs["filter"]
        self.assertEqual(matter_filter.must[0].key, "metadata.collection")
        self.assertEqual(
            matter_filter.must[0].match.any,
            ["contracts", "ip", "general"],
        )
        self.assertEqual(matter_filter.must[1].key, "metadata.access_roles")
        self.assertEqual(matter_filter.must[1].match.any, ["corporate_counsel"])
        self.assertEqual(
            matter_filter.must[2].key,
            "metadata.matter_id",
        )
        self.assertEqual(
            matter_filter.must[2].match.any,
            ["NONE", "MTR-017"],
        )
        self.assertEqual(result["context"], [second])
        self.assertEqual(result["answer"], self.question_answer_chain_result)

    def test_user_without_matters_cannot_search_unfiltered_documents(self) -> None:
        self.search.vector_store.similarity_search.return_value = []
        result = self.search.ask_hybrid(
            "question",
            role="compliance_officer",
            allowed_matters=[],
        )

        search_kwargs = self.search.vector_store.similarity_search.call_args.kwargs
        self.assertEqual(
            search_kwargs["filter"].must[2].match.any,
            ["NONE"],
        )
        self.search.reranker.predict.assert_not_called()
        self.assertEqual(result["context"], [])

    def test_wildcard_matter_access_still_applies_role_and_collection_filters(self) -> None:
        self.search.vector_store.similarity_search.return_value = []

        self.search.ask_hybrid(
            "question",
            role="general_counsel",
            allowed_matters=["*"],
        )

        access_filter = self.search.vector_store.similarity_search.call_args.kwargs[
            "filter"
        ]
        self.assertEqual(len(access_filter.must), 2)
        self.assertEqual(
            access_filter.must[0].match.any,
            ["contracts", "ip", "general", "litigation", "compliance"],
        )

    def test_search_and_answer_helpers_apply_access_filter(self) -> None:
        self.search.vector_store.similarity_search.return_value = []

        self.search.search(
            "question",
            role="compliance_officer",
            allowed_matters=["MTR-023"],
        )
        search_filter = self.search.vector_store.similarity_search.call_args.kwargs[
            "filter"
        ]
        self.assertEqual(search_filter.must[1].key, "metadata.access_roles")
        self.assertEqual(
            search_filter.must[2].match.any,
            ["NONE", "MTR-023"],
        )

        self.search.answer(
            "question",
            role="compliance_officer",
            allowed_matters=["MTR-023"],
        )
        answer_filter = self.search.vector_store.similarity_search.call_args.kwargs[
            "filter"
        ]
        self.assertEqual(answer_filter.must[1].key, "metadata.access_roles")
        self.assertEqual(
            answer_filter.must[2].match.any,
            ["NONE", "MTR-023"],
        )


if __name__ == "__main__":
    unittest.main()
