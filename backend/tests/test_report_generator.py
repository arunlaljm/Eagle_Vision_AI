import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.report_generator import (
    format_investigation_report,
    generate_investigation_report,
    display_investigation_report
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

print("\n========== REPORT GENERATOR TEST ==========")

sample_result = {
    "query": "How should a bank verify customer identity?",
    "answer": (
        "Banks must follow the applicable "
        "customer identification requirements."
    ),
    "evidence_found": True,
    "sources": [
        {
            "document": "RBI_KYC_Directions_2025.PDF",
            "page": 24,
            "similarity": 0.6175
        },
        {
            "document": "RBI_KYC_Directions_2025.PDF",
            "page": 21,
            "similarity": 0.5535
        }
    ]
}

report = generate_investigation_report(sample_result)

assert report["investigator_query"]
print("Query processing: PASSED")

assert report["ai_findings"]
print("Findings generation: PASSED")

assert len(report["supporting_sources"]) == 2
print("Source tracking: PASSED")

assert report["evidence_status"] == "Relevant evidence retrieved"
print("Evidence status: PASSED")

formatted_report = format_investigation_report(report)
for section in (
    "Investigator Query:",
    "AI Findings:",
    "Supporting Evidence:",
    "Evidence Status:",
    "Limitations:",
    "Generated At:"
):
    assert section in formatted_report
print("Readable report formatting: PASSED")

display_investigation_report(report)

print("\nAll report generator tests passed!")
