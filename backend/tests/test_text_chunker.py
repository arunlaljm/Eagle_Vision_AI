
from pathlib import Path
import sys

import _bootstrap  # noqa: F401

from ai_engine.rag.document_loader import load_pdf_document
from ai_engine.rag.text_chunker import chunk_documents

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


BACKEND_DIR = Path(__file__).resolve().parents[1]

PDF_PATH = (
    BACKEND_DIR
    / "storage"
    / "documents"
    / "RBI_KYC_Directions_2025.PDF"
)

print("\n========== TEXT CHUNKER TEST ==========")

# Step 1: Extract PDF text
pages = load_pdf_document(PDF_PATH)

# Step 2: Create chunks
chunks = chunk_documents(
    pages,
    chunk_size=1000,
    overlap=150
)

# Step 3: Validate
assert len(chunks) > 0, "No chunks created!"

assert all(
    chunk["text"].strip()
    for chunk in chunks
), "Empty chunk found!"

assert all(
    "page" in chunk and "source" in chunk
    for chunk in chunks
), "Missing metadata!"

# Step 4: Display sample chunks
print("\n========== CHUNK PREVIEW ==========")

for chunk in chunks[:3]:

    print("\nChunk ID:", chunk["chunk_id"])
    print("Source:", chunk["source"])
    print("Page:", chunk["page"])
    print("Text:", chunk["text"][:300])

print("\n========== TEST SUMMARY ==========")
print("PDF extraction: PASSED")
print("Chunk creation: PASSED")
print("Metadata validation: PASSED")

print("\nAll text chunker tests passed!")
