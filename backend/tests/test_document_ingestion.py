import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_engine.rag.document_ingestion import ingest_all_documents

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

print("\n========== DOCUMENT INGESTION TEST ==========")

result = ingest_all_documents()

assert result["documents"] >= 1
print("\nDocument discovery: PASSED")

assert result["chunks"] > 0
print("Document chunking: PASSED")

assert len(result["sources"]) == result["documents"]
print("Source metadata tracking: PASSED")

print("\nDocuments indexed:")
for source in result["sources"]:
    print("-", source)

print("\nTotal chunks:", result["chunks"])
print("\nAll ingestion tests passed!")
