import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.rag_pipeline import RAGPipeline

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

print("\n========== MULTI-DOCUMENT RAG + LLM TEST ==========")

pipeline = RAGPipeline()

test_cases = [
    {
        "name": "KYC Regulations",
        "query": (
            "How should banks verify customer identity and perform "
            "customer due diligence?"
        ),
        "expected_document": "RBI_KYC_Directions_2025.PDF",
    },
    {
        "name": "Fraud Risk Management",
        "query": (
            "What are the requirements for early warning signals "
            "and red flagging of accounts?"
        ),
        "expected_document": "RBI_Fraud_Risk_Management_2026.PDF",
    },
]

for test in test_cases:
    print("\n" + "=" * 60)
    print("TEST:", test["name"])
    print("Question:", test["query"])

    result = pipeline.generate_answer(
        query=test["query"],
        top_k=5
    )

    assert result["answer"].strip(), (
        f"No answer generated for {test['name']}."
    )
    assert result["sources"], (
        f"No sources returned for {test['name']}."
    )
    assert any(
        source["document"] == test["expected_document"]
        and source["page"] > 0
        for source in result["sources"]
    ), (
        f"Expected source {test['expected_document']} with a page "
        f"reference for {test['name']}."
    )

    print("\nFinSight AI Answer:")
    print(result["answer"])
    print("\nRegulatory Sources:")
    for source in result["sources"]:
        print(
            f"- {source['document']} | Page {source['page']} | "
            f"Similarity: {source['similarity']:.4f}"
        )

print("\nBoth multi-document RAG + LLM tests passed!")
