
from sentence_transformers import SentenceTransformer
import numpy as np
from pathlib import Path


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

BACKEND_DIR = Path(__file__).resolve().parents[2]

EMBEDDING_DIR = BACKEND_DIR / "storage" / "embeddings"


def generate_embeddings(chunks):

    if not chunks:
        raise ValueError("No text chunks provided!")

    print("\nLoading embedding model...")

    model = SentenceTransformer(MODEL_NAME)

    texts = [
        chunk["text"]
        for chunk in chunks
    ]

    print("Generating embeddings...")

    embeddings = model.encode(
        texts,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=True
    )

    print("\nEmbedding generation completed!")
    print("Number of chunks:", len(chunks))
    print("Embedding shape:", embeddings.shape)

    return embeddings


def save_embeddings(embeddings, chunks):

    EMBEDDING_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    embedding_path = EMBEDDING_DIR / "rbi_embeddings.npy"

    metadata_path = EMBEDDING_DIR / "rbi_metadata.json"

    np.save(embedding_path, embeddings)

    import json

    with open(metadata_path, "w", encoding="utf-8") as file:
        json.dump(
            chunks,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nEmbeddings saved!")
    print("Vector file:", embedding_path)
    print("Metadata file:", metadata_path)

    return embedding_path, metadata_path
