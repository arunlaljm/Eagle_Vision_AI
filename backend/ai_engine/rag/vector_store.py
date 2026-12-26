
import faiss
import numpy as np
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]

EMBEDDING_DIR = BACKEND_DIR / "storage" / "embeddings"


def create_vector_store(embeddings):

    if embeddings is None or len(embeddings) == 0:
        raise ValueError("No embeddings provided!")

    # FAISS requires float32 vectors
    embeddings = np.asarray(
        embeddings,
        dtype=np.float32
    )

    dimension = embeddings.shape[1]

    # Inner product on normalized vectors = cosine similarity
    index = faiss.IndexFlatIP(dimension)

    index.add(embeddings)

    print("\nFAISS vector store created!")
    print("Total vectors:", index.ntotal)
    print("Vector dimensions:", dimension)

    return index


def save_vector_store(index):

    EMBEDDING_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    index_path = EMBEDDING_DIR / "rbi_faiss.index"

    faiss.write_index(index, str(index_path))

    print("\nFAISS index saved!")
    print("Index path:", index_path)

    return index_path


def load_vector_store():

    index_path = EMBEDDING_DIR / "rbi_faiss.index"

    if not index_path.exists():
        raise FileNotFoundError(
            f"FAISS index not found: {index_path}"
        )

    index = faiss.read_index(str(index_path))

    print("\nFAISS index loaded!")
    print("Total vectors:", index.ntotal)

    return index
