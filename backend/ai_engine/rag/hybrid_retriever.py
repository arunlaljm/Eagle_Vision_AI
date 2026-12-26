from ai_engine.rag.bm25_retriever import BM25Retriever
from ai_engine.rag.retriever import RAGRetriever


class HybridRetriever:

    def __init__(self, semantic_retriever=None, rrf_constant=60):
        self.semantic_retriever = (
            semantic_retriever
            if semantic_retriever is not None
            else RAGRetriever()
        )
        if not hasattr(self.semantic_retriever, "metadata"):
            raise ValueError(
                "Semantic retriever must expose document metadata."
            )
        if (
            isinstance(rrf_constant, bool)
            or not isinstance(rrf_constant, int)
            or rrf_constant <= 0
        ):
            raise ValueError("rrf_constant must be a positive integer.")

        self.rrf_constant = rrf_constant
        self.metadata = self.semantic_retriever.metadata
        self.bm25_retriever = BM25Retriever(self.metadata)

    @staticmethod
    def _document_key(document):
        return (
            str(document.get("source", "")).casefold(),
            document.get("page"),
            str(document.get("text", "")).strip()
        )

    def retrieve(self, query, top_k=5):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty.")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k must be a positive integer.")

        semantic_results = self.semantic_retriever.retrieve(query, top_k)
        keyword_results = self.bm25_retriever.retrieve(query, top_k)
        fused = {}

        for retrieval_name, results in (
            ("semantic", semantic_results),
            ("keyword", keyword_results)
        ):
            seen = set()
            for rank, result in enumerate(results, start=1):
                key = self._document_key(result)
                if key in seen:
                    continue
                seen.add(key)

                if key not in fused:
                    fused[key] = result.copy()
                    fused[key]["similarity_score"] = 0.0
                    fused[key]["bm25_score"] = 0.0
                    fused[key]["rrf_score"] = 0.0

                entry = fused[key]
                entry["rrf_score"] += 1.0 / (
                    self.rrf_constant + rank
                )
                if retrieval_name == "semantic":
                    entry["similarity_score"] = float(
                        result["similarity_score"]
                    )
                else:
                    entry["bm25_score"] = float(result["bm25_score"])

        return sorted(
            fused.values(),
            key=lambda result: (
                result["rrf_score"],
                result["similarity_score"],
                result["bm25_score"]
            ),
            reverse=True
        )[:top_k]
