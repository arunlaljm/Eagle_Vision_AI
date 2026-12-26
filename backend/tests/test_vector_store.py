
import numpy as np
import sys

import _bootstrap  # noqa: F401

from ai_engine.rag.vector_store import (
    create_vector_store,
    save_vector_store,
    load_vector_store
)

from ai_engine.rag.embedding_engine import EMBEDDING_DIR


print("\n========== FAISS VECTOR STORE TEST ==========")

# 1. Load existing embeddings
embedding_path = EMBEDDING_DIR / "rbi_embeddings.npy"

embeddings = np.load(embedding_path)

print("Loaded embeddings:", embeddings.shape)

# 2. Create FAISS index
index = create_vector_store(embeddings)

assert index.ntotal == len(embeddings)

# 3. Save index
index_path = save_vector_store(index)

assert index_path.exists()

# 4. Load saved index
loaded_index = load_vector_store()

assert loaded_index.ntotal == len(embeddings)

# 5. Test similarity search using an existing vector
query_vector = embeddings[0:1].astype(np.float32)

scores, indices = loaded_index.search(
    query_vector,
    3
)

assert indices.shape == (1, 3)
assert indices[0][0] == 0

print("\nSimilarity search test:")
print("Matching chunk indices:", indices[0])
print("Similarity scores:", scores[0])

print("\n========== TEST SUMMARY ==========")
print("Embedding loading: PASSED")
print("FAISS index creation: PASSED")
print("Index saving: PASSED")
print("Index loading: PASSED")
print("Similarity search: PASSED")

print("\nAll FAISS vector store tests passed!")
