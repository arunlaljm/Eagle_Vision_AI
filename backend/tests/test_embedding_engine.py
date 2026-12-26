
from pathlib import Path
import sys

import _bootstrap  # noqa: F401

from ai_engine.rag.document_loader import load_pdf_document
from ai_engine.rag.text_chunker import chunk_documents
from ai_engine.rag.embedding_engine import (
    generate_embeddings,
    save_embeddings
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


BACKEND_DIR = Path(__file__).resolve().parents[1]

PDF_PATH = (
    BACKEND_DIR
    / "storage"
    / "documents"
    / "RBI_KYC_Directions_2025.PDF"
)

print("\n========== EMBEDDING ENGINE TEST ==========")

# 1. Load PDF
pages = load_pdf_document(PDF_PATH)

# 2. Create text chunks
chunks = chunk_documents(
    pages,
    chunk_size=1000,
    overlap=150
)

# 3. Generate embeddings
embeddings = generate_embeddings(chunks)

# 4. Validate embeddings
assert embeddings.shape[0] == len(chunks)
assert embeddings.shape[1] > 0

# 5. Save embeddings and metadata
embedding_path, metadata_path = save_embeddings(
    embeddings,
    chunks
)

assert embedding_path.exists()
assert metadata_path.exists()

print("\n========== TEST SUMMARY ==========")
print("PDF loading: PASSED")
print("Text chunking: PASSED")
print("Embedding generation: PASSED")
print("Embedding saving: PASSED")

print("\nAll embedding engine tests passed!")
