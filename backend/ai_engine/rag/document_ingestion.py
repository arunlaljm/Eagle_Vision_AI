from ai_engine.rag.document_loader import (
    DOCUMENT_DIR,
    load_pdf_document
)
from ai_engine.rag.text_chunker import chunk_documents
from ai_engine.rag.embedding_engine import (
    EMBEDDING_DIR,
    generate_embeddings,
    save_embeddings
)
from ai_engine.rag.vector_store import (
    create_vector_store,
    save_vector_store
)


def ingest_all_documents():
    print("\n========== MULTI-DOCUMENT INGESTION ==========")

    if not DOCUMENT_DIR.exists():
        raise FileNotFoundError(
            f"Document directory not found: {DOCUMENT_DIR}"
        )

    pdf_files = sorted(
        (
            path
            for path in DOCUMENT_DIR.iterdir()
            if path.is_file() and path.suffix.lower() == ".pdf"
        ),
        key=lambda path: path.name.lower()
    )

    if not pdf_files:
        raise FileNotFoundError(
            f"No PDF documents found in {DOCUMENT_DIR}"
        )

    all_chunks = []
    sources = []

    print("\nDocuments found:", len(pdf_files))

    for pdf_path in pdf_files:
        print("\nIngesting:", pdf_path.name)
        pages = load_pdf_document(pdf_path)
        chunks = chunk_documents(
            pages,
            chunk_size=1000,
            overlap=150
        )
        all_chunks.extend(chunks)
        sources.append(pdf_path.name)

    if not all_chunks:
        raise ValueError("No text chunks generated from PDF documents")

    embeddings = generate_embeddings(all_chunks)
    embedding_path, metadata_path = save_embeddings(
        embeddings,
        all_chunks
    )
    index = create_vector_store(embeddings)
    index_path = save_vector_store(index)

    print("\nIngestion completed!")
    print("Embedding directory:", EMBEDDING_DIR)
    print("Embedding file:", embedding_path)
    print("Metadata file:", metadata_path)
    print("FAISS index:", index_path)

    return {
        "documents": len(pdf_files),
        "chunks": len(all_chunks),
        "sources": sources
    }
