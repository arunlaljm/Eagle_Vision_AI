import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.rag_pipeline import RAGPipeline


def main():
    print("\n========== ANSWER GROUNDING TEST ==========")
    rag = RAGPipeline()
    test_cases = [
        {
            "name": "Supported Question",
            "query": (
                "What are the KYC requirements for customer identity "
                "verification?"
            ),
            "expected": "supported"
        },
        {
            "name": "Unsupported Question",
            "query": "What RBI rules govern cryptocurrency mining rewards?",
            "expected": "unsupported"
        },
        {
            "name": "Unrelated Question",
            "query": "Who won the FIFA World Cup in 2022?",
            "expected": "unsupported"
        }
    ]

    for test in test_cases:
        print(f"\nTEST: {test['name']}")
        print("Question:", test["query"])
        result = rag.generate_answer(
            query=test["query"],
            top_k=5
        )
        print("\nExpected:", test["expected"])
        print("Evidence Found:", result["evidence_found"])
        expected_evidence = test["expected"] == "supported"
        assert result["evidence_found"] is expected_evidence, (
            f"Expected evidence_found={expected_evidence} "
            f"for {test['name']}."
        )
        assert bool(result["sources"]) is expected_evidence, (
            f"Unexpected sources returned for {test['name']}."
        )
        print("\nGenerated Answer:")
        print(result["answer"])
        print("\nSources:")
        for source in result["sources"]:
            print(
                f"- {source['document']} | Page {source['page']}"
            )
        print("\n" + "-" * 60)


if __name__ == "__main__":
    main()
