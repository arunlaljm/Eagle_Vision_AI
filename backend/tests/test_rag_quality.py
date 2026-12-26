
import sys

import _bootstrap  # noqa: F401

from ai_engine.rag.rag_pipeline import RAGPipeline

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

pipeline = RAGPipeline()

test_cases = [
    {
        "query": "How should a bank verify customer identity?",
        "expected_keywords": ["customer", "identification"]
    },
    {
        "query": "When should customer identification be performed?",
        "expected_keywords": ["account", "relationship"]
    },
    {
        "query": "How is OTP used during customer verification?",
        "expected_keywords": ["OTP"]
    }
]

print("\n========== RAG QUALITY EVALUATION ==========")

passed = 0

for index, test_case in enumerate(test_cases, start=1):

    query = test_case["query"]
    expected_keywords = test_case["expected_keywords"]

    results = pipeline.retriever.retrieve(
        query=query,
        top_k=5
    )

    retrieved_text = " ".join(
        result["text"] for result in results
    ).lower()

    matched = [
        keyword for keyword in expected_keywords
        if keyword.lower() in retrieved_text
    ]

    success = len(matched) == len(expected_keywords)

    if success:
        passed += 1

    print(f"\nTest {index}: {query}")
    print("Matched keywords:", matched)
    print("Result:", "PASSED" if success else "NEEDS REVIEW")

print("\n========== SUMMARY ==========")
print("Total tests:", len(test_cases))
print("Passed:", passed)
print("Needs review:", len(test_cases) - passed)
