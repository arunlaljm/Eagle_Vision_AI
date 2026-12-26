import re

from rank_bm25 import BM25Okapi


def _tokenize(text):
    return re.findall(r"\w+", text.lower())


class BM25Retriever:

    def __init__(self, documents):
        if not isinstance(documents, list) or not documents:
            raise ValueError("BM25 retrieval requires document metadata.")

        self.documents = [dict(document) for document in documents]
        self.tokens = [
            _tokenize(str(document.get("text", "")))
            for document in self.documents
        ]
        if not any(self.tokens):
            raise ValueError("BM25 documents must contain searchable text.")

        self.index = BM25Okapi(self.tokens)

    def retrieve(self, query, top_k=5):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Search query cannot be empty.")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k must be a positive integer.")

        query_tokens = _tokenize(query)
        if not query_tokens:
            return []

        scores = self.index.get_scores(query_tokens)
        query_terms = set(query_tokens)
        matching_indices = [
            index
            for index, document_tokens in enumerate(self.tokens)
            if query_terms.intersection(document_tokens)
        ]
        ranked_indices = sorted(
            matching_indices,
            key=lambda index: (scores[index], -index),
            reverse=True
        )[:top_k]

        results = []
        for index in ranked_indices:
            result = self.documents[index].copy()
            result["bm25_score"] = float(scores[index])
            results.append(result)

        return results
