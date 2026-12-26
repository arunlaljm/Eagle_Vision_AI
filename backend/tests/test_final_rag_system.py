import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pymupdf

from ai_engine.rag.pdf_exporter import REPORT_DIR, export_investigation_report
from ai_engine.rag.rag_pipeline import RAGPipeline
from ai_engine.rag.report_generator import (
    generate_investigation_report,
    validate_investigation_report
)


def main():
    print("\n========== FINAL RAG SYSTEM TEST ==========")
    rag = RAGPipeline()

    query = "What are the KYC requirements for customer identity verification?"
    result = rag.generate_answer(query=query, top_k=5)
    assert result["evidence_found"]
    assert result["sources"]
    assert any(
        source["document"] == "RBI_KYC_Directions_2025.PDF"
        and source["page"] > 0
        for source in result["sources"]
    )
    print("Hybrid retrieval and evidence validation: PASSED")

    assert "Sources:" in result["answer"]
    print("LLM answer with source references: PASSED")

    report = generate_investigation_report(result)
    validate_investigation_report(report)
    print("Investigation report generation: PASSED")

    pdf_path = export_investigation_report(report)
    assert pdf_path.exists() and pdf_path.parent == REPORT_DIR
    with pymupdf.open(pdf_path) as document:
        pdf_text = "\n".join(page.get_text() for page in document)
    assert "FinSight AI" in pdf_text
    assert report["investigator_query"] in pdf_text
    assert any(
        source["document"] in pdf_text
        and f"Page {source['page']}" in pdf_text
        for source in report["supporting_sources"]
    )
    print("PDF export and report contents: PASSED")
    print("PDF path:", pdf_path)

    unsupported = rag.generate_answer(
        query="What RBI rules govern cryptocurrency mining rewards?",
        top_k=5
    )
    assert not unsupported["evidence_found"]
    assert not unsupported["sources"]
    assert "sufficient evidence" in unsupported["answer"].lower()
    print("Unsupported question handling: PASSED")
    print("\nFinal RAG system test passed!")


if __name__ == "__main__":
    main()
