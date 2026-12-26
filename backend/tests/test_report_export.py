import sys
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pymupdf

from ai_engine.rag.pdf_exporter import export_investigation_report
from ai_engine.rag.report_generator import generate_investigation_report


def main():
    sample_result = {
        "query": "What does the RBI document require?",
        "answer": "Banks must apply the stated requirements.",
        "evidence_found": True,
        "sources": [
            {
                "document": "RBI_KYC_Directions_2025.PDF",
                "page": 24,
                "similarity": 0.62
            }
        ]
    }
    report = generate_investigation_report(sample_result)

    with tempfile.TemporaryDirectory() as temporary_directory:
        output_path = Path(temporary_directory) / "report.pdf"
        saved_path = export_investigation_report(report, output_path)
        assert saved_path.exists() and saved_path.stat().st_size > 0
        print("PDF report generation: PASSED")

        with pymupdf.open(saved_path) as document:
            content = " ".join(
                " ".join(page.get_text().split())
                for page in document
            )

        for expected_text in (
            "FinSight AI",
            report["investigator_query"],
            report["ai_findings"],
            "RBI_KYC_Directions_2025.PDF",
            "Page 24",
            report["evidence_status"],
            report["limitations"],
            "Generated At",
            "Page 1"
        ):
            assert " ".join(expected_text.split()) in content, (
                f"PDF is missing expected content: {expected_text}"
            )

        print("Report content: PASSED")
        print("Source references: PASSED")
        print("PDF saved successfully!")


if __name__ == "__main__":
    main()
