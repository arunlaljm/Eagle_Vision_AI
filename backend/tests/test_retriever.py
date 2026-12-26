import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.retriever import RAGRetriever

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

print("\n========== MULTI-DOCUMENT RETRIEVAL TEST ==========")

retriever = RAGRetriever()

test_queries = [
    {
        "name": "KYC Document",
        "query": (
            "What customer due diligence measures should banks "
            "follow to verify customer identity?"
        ),
        "expected_source": "rbi_kyc_directions_2025.pdf",
    },
    {
        "name": "Fraud Risk Management Document",
        "query": (
            "What are the requirements for early warning signals "
            "and red flagging of accounts?"
        ),
        "expected_source": "rbi_fraud_risk_management_2026.pdf",
    },
]

for test in test_queries:
    print("\n" + "=" * 55)
    print("Testing:", test["name"])
    print("Query:", test["query"])

    results = retriever.retrieve(
        query=test["query"],
        top_k=5
    )

    assert results, f"No results retrieved for {test['name']}."
    assert all(
        "source" in result and "page" in result
        for result in results
    ), "Retrieved chunks must retain source and page metadata."
    assert any(
        result["source"].lower() == test["expected_source"]
        for result in results
    ), (
        f"Expected source {test['expected_source']} not found "
        f"for {test['name']}."
    )

    print("Expected document retrieval: PASSED")
    for result in results:
        print(
            f"- {result['source']} | Page {result['page']} | "
            f"Similarity: {result['similarity_score']:.4f}"
        )

print("\nBoth multi-document retrieval tests passed!")
