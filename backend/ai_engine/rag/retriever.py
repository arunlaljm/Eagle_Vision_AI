
import json
import numpy as np

from ai_engine.rag.embedding_engine import (
    EMBEDDING_DIR,
    MODEL_NAME
)

from ai_engine.rag.vector_store import load_vector_store

from sentence_transformers import SentenceTransformer


class RAGRetriever:

    def __init__(self):

        print("\nInitializing RAG Retriever...")

        self.model = SentenceTransformer(MODEL_NAME)

        self.index = load_vector_store()

        metadata_path = EMBEDDING_DIR / "rbi_metadata.json"

        with open(metadata_path, "r", encoding="utf-8") as file:
            self.metadata = json.load(file)

        if self.index.ntotal != len(self.metadata):
            raise RuntimeError(
                "FAISS index and metadata count do not match!"
            )

        print("RAG Retriever initialized!")
        print("Available chunks:", len(self.metadata))

    def retrieve(self, query, top_k=5):

        if not query or not query.strip():
            raise ValueError("Search query cannot be empty!")

        if top_k <= 0:
            raise ValueError("top_k must be greater than zero!")

        query_embedding = self.model.encode(
            [query],
            convert_to_numpy=True,
            normalize_embeddings=True
        )

        query_embedding = np.asarray(
            query_embedding,
            dtype=np.float32
        )

        actual_k = min(top_k, self.index.ntotal)

        scores, indices = self.index.search(
            query_embedding,
            actual_k
        )

        results = []

        for score, index in zip(scores[0], indices[0]):

            if index < 0:
                continue

            chunk = self.metadata[int(index)].copy()

            chunk["similarity_score"] = float(score)

            results.append(chunk)

        return results
