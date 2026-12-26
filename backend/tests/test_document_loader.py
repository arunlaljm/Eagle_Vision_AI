
from pathlib import Path
import sys

import _bootstrap  # noqa: F401

from ai_engine.rag.document_loader import (
    load_pdf_document,
    save_extracted_text
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BACKEND_DIR = Path(__file__).resolve().parents[1]

PDF_PATH = (
    BACKEND_DIR
    / "storage"
    / "documents"
    / "RBI_KYC_Directions_2025.pdf"
)

print("\n========== DOCUMENT LOADER TEST ==========")

# Step 1: Load PDF
pages = load_pdf_document(PDF_PATH)

# Step 2: Validate extraction
assert len(pages) > 0, "No pages extracted!"

assert any(
    page["text"].strip()
    for page in pages
), "No readable text found in PDF!"

# Step 3: Save extracted text
output_path = save_extracted_text(
    pages,
    "RBI_KYC_Directions_2025.txt"
)

# Step 4: Display preview
print("\n========== TEXT PREVIEW ==========")

print(pages[0]["text"][:1500])

print("\n========== TEST SUMMARY ==========")
print("PDF loading: PASSED")
print("Text extraction: PASSED")
print("Text saving: PASSED")

print("\nAll document loader tests passed!")
