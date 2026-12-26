import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.bm25_retriever import BM25Retriever
from ai_engine.rag.hybrid_retriever import HybridRetriever
from ai_engine.rag.retriever import RAGRetriever


def main():
    query = "early warning signals red flagging accounts"
    semantic_retriever = RAGRetriever()
    bm25_retriever = BM25Retriever(semantic_retriever.metadata)

    keyword_results = bm25_retriever.retrieve(query, top_k=5)
    assert keyword_results, "BM25 returned no results."
    print("BM25 retrieval: PASSED")

    semantic_results = semantic_retriever.retrieve(query, top_k=5)
    assert semantic_results, "FAISS returned no results."
    print("FAISS retrieval: PASSED")

    semantic_keys = {
        (item["source"], item["page"], item["text"].strip())
        for item in semantic_results
    }
    keyword_keys = {
        (item["source"], item["page"], item["text"].strip())
        for item in keyword_results
    }
    assert semantic_keys.intersection(keyword_keys), (
        "Expected semantic and keyword results to overlap for this query."
    )

    hybrid_retriever = HybridRetriever(semantic_retriever)
    results = hybrid_retriever.retrieve(query, top_k=5)
    assert results, "Hybrid retriever returned no results."
    assert all(
        "rrf_score" in item and "similarity_score" in item
        for item in results
    )
    assert all(
        results[index]["rrf_score"] >= results[index + 1]["rrf_score"]
        for index in range(len(results) - 1)
    )
    print("Hybrid ranking: PASSED")

    keys = [
        (item["source"], item["page"], item["text"].strip())
        for item in results
    ]
    assert len(keys) == len(set(keys)), "Duplicate chunks were returned."
    print("Duplicate removal: PASSED")

    assert all(
        isinstance(item.get("source"), str)
        and isinstance(item.get("page"), int)
        and item.get("text")
        for item in results
    ), "Hybrid results lost source/page/text metadata."
    print("Metadata preservation: PASSED")


if __name__ == "__main__":
    main()
