import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.rag_pipeline import RAGPipeline
from ai_engine.rag.report_generator import generate_investigation_report


def main():
    print("\n========== FULL RAG INVESTIGATION TEST ==========")
    rag = RAGPipeline()
    query = "What are the KYC requirements for customer identity verification?"

    print("\n1. INVESTIGATOR QUERY")
    print(query)

    print("\n2. RETRIEVING EVIDENCE")
    result = rag.generate_answer(
        query=query,
        top_k=5
    )
    print("Evidence Found:", result["evidence_found"])

    print("\n3. LLM FINDINGS")
    print(result["answer"])

    print("\n4. GENERATING INVESTIGATION REPORT")
    report = generate_investigation_report(result)

    print("\n5. FINAL INVESTIGATION REPORT")
    print(report)
    print("\n========== TEST COMPLETED ==========")


if __name__ == "__main__":
    main()
